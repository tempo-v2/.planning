from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lean_installation as host


class GameReconciliationPreservationTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()
        self.before = self.directory / "before.sqlite3"
        self.after = self.directory / "after.sqlite3"
        self.binary = self.directory / "sealed-tempo"
        self.binary.write_bytes(b"pinned executable")
        self.sealed = host.ReconciliationBinary(self.binary, host.sha256(self.binary))
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=97;
                CREATE TABLE metadata(dataset TEXT PRIMARY KEY);
                INSERT INTO metadata VALUES ('disposable');
                CREATE TABLE opening_session_current(singleton INTEGER PRIMARY KEY,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER PRIMARY KEY,state TEXT);
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (21);
                CREATE TABLE attempts(id INTEGER PRIMARY KEY,result TEXT);
                INSERT INTO attempts VALUES (21,NULL);
                CREATE TABLE jobs(id INTEGER PRIMARY KEY,status TEXT);
                INSERT INTO jobs VALUES (1,'queued');
                CREATE TABLE tactics(id TEXT PRIMARY KEY,game_id TEXT,game_ply INTEGER,route TEXT,name TEXT,
                    retired INTEGER,game_discovery INTEGER);
                CREATE TABLE cards(id TEXT PRIMARY KEY,kind TEXT,fen TEXT,answer_version TEXT,
                    quarantined INTEGER,title TEXT,answers TEXT,title_after_answer INTEGER,retired INTEGER);
                CREATE TABLE lichess_cards(puzzle TEXT PRIMARY KEY,version TEXT,card TEXT UNIQUE);
                CREATE TABLE lichess_versions(puzzle TEXT,version TEXT,fen TEXT,moves TEXT,branches TEXT,
                    PRIMARY KEY(puzzle,version));
                INSERT INTO lichess_versions VALUES
                    ('game-puzzle:saved','1','test-position','["d1d5"]','[{"moves":["d1d5"]}]');
                CREATE TABLE game_puzzle_collection(game TEXT,ply INTEGER,puzzle TEXT,version TEXT,mate INTEGER,
                    PRIMARY KEY(game,ply));
                INSERT INTO game_puzzle_collection VALUES ('accepted',0,'game-puzzle:saved','1',0);
                INSERT INTO game_puzzle_collection VALUES ('unavailable',0,'game-puzzle:saved','1',0);
                CREATE TABLE missed_game_tactics(game_id TEXT,ply INTEGER,revision INTEGER,mate INTEGER,played TEXT,
                    movement TEXT,motif TEXT,continuation TEXT,played_cp INTEGER,chosen_cp INTEGER,best_cp INTEGER,
                    PRIMARY KEY(game_id,ply));
                INSERT INTO missed_game_tactics VALUES
                    ('unavailable',0,1,0,'g1f1','d1d5','capture','["d1d5"]',0,100,100);
                CREATE TABLE game_mate_cards(position_id TEXT PRIMARY KEY,card TEXT,distance INTEGER);
                CREATE TABLE game_mate_findings(game_id TEXT,ply INTEGER,position_id TEXT,distance INTEGER,
                    outcome TEXT,card TEXT,PRIMARY KEY(game_id,ply));
                CREATE TABLE game_tactic_feedback(card TEXT,fen TEXT,best TEXT,version TEXT,played TEXT,depth INTEGER,
                    scores TEXT,targets TEXT,arrows TEXT,PRIMARY KEY(card,fen,best,version));
                CREATE TABLE archived_game_tactic_content(card TEXT,version TEXT,name TEXT,route TEXT,title TEXT,
                    answers TEXT,title_after_answer INTEGER,PRIMARY KEY(card,version));
                CREATE TABLE game_line_tactic_publication(card TEXT PRIMARY KEY,preference INTEGER);
                CREATE TABLE game_puzzle_day(card TEXT PRIMARY KEY,played_day TEXT);
                CREATE TABLE prepared_queue(card_id TEXT PRIMARY KEY,active INTEGER,opening_due_at INTEGER,
                    game_played_day TEXT,availability_version INTEGER);
                CREATE TABLE opening_next_study_day(card TEXT,version TEXT,due_at INTEGER);
                CREATE TABLE daily_due(card_id TEXT,day TEXT,generation INTEGER);
                CREATE TABLE daily_clock(current_day TEXT,personal_tactics INTEGER,sequence INTEGER);
                INSERT INTO daily_clock VALUES ('2026-12-13',0,0);
                CREATE TABLE daily_day(day TEXT PRIMARY KEY,due_head INTEGER,due_coverage INTEGER);
                INSERT INTO daily_day VALUES ('2026-12-13',1,2);
                CREATE TABLE study_order_state(singleton INTEGER PRIMARY KEY,revision INTEGER);
                INSERT INTO study_order_state VALUES (1,1);
                CREATE TABLE simple_game_tactic_work(id INTEGER PRIMARY KEY);
                INSERT INTO simple_game_tactic_work VALUES(1);
            """)
        host.sqlite_backup(self.before, self.after)
        self.migrate(self.binary, self.after)

    def migrate(self, binary, database):
        self.assertEqual(binary, self.binary)
        self.assertNotEqual(database, self.before)
        with closing(sqlite3.connect(database)) as db, db:
            schema, = db.execute("PRAGMA user_version").fetchone()
            if schema == 98:
                db.execute("DELETE FROM game_tactic_reconciliation")
                return
            db.executescript("""
                PRAGMA user_version=98;
                CREATE TABLE game_material_review_verdicts(marker INTEGER);
                CREATE TABLE catalog_game_material_verdicts(marker INTEGER);
                CREATE TABLE game_material_mate_facts(marker INTEGER);
                CREATE TABLE game_tactic_demonstrations(marker INTEGER);
                CREATE TABLE game_tactic_reconciliation(singleton INTEGER PRIMARY KEY);
                CREATE TABLE game_review_exercise(marker INTEGER);
                CREATE TABLE archived_review_only_game_tactics AS
                    SELECT * FROM missed_game_tactics WHERE game_id='unavailable';
                DELETE FROM missed_game_tactics WHERE game_id='unavailable';
                CREATE TABLE archived_game_puzzle_membership AS
                    SELECT * FROM game_puzzle_collection WHERE game='unavailable';
                DELETE FROM game_puzzle_collection WHERE game='unavailable';
                INSERT INTO tactics VALUES ('card','accepted',0,'["d1d5"]','Material',0,1);
                INSERT INTO cards VALUES ('card','tactic','test-position',NULL,0,'Material','["d1d5"]',1,0);
                INSERT INTO lichess_cards VALUES ('game-puzzle:saved','1','card');
                INSERT INTO prepared_queue VALUES ('card',1,NULL,'2026-12-13',1);
                INSERT INTO game_puzzle_day VALUES ('card','2026-12-13');
                UPDATE daily_clock SET sequence=1,personal_tactics=1;
                UPDATE study_order_state SET revision=2;
                ALTER TABLE simple_game_tactic_work ADD COLUMN exchange_variations TEXT;
                ALTER TABLE simple_game_tactic_work ADD COLUMN exchange_step INTEGER DEFAULT 0;
                ALTER TABLE simple_game_tactic_work ADD COLUMN exchange_progress TEXT;
            """)

    def compare(self, migrate=None):
        with patch.object(host, "migrate", side_effect=migrate or self.migrate) as command:
            result = host.compare_database(self.before, self.after, 98, reconciliation_binary=self.sealed)
        command.assert_called_once()
        copy = command.call_args.args[1]
        self.assertNotIn(copy, (self.before, self.after))
        self.assertFalse(copy.exists())
        return result

    def execute(self, path, statement):
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(statement)

    def test_stopped_reconciliation_matches_independent_replay(self):
        with self.assertRaisesRegex(ValueError, "Missing sealed"):
            host.compare_database(self.before, self.after, 98)
        result = self.compare()
        self.assertEqual(result["retained_study_attempt"], 21)
        self.assertEqual(self.compare(), result)

    def test_candidate_cannot_change_a_replayed_projection(self):
        self.execute(self.after, "UPDATE game_puzzle_day SET played_day='2026-12-14'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in game_puzzle_day"):
            self.compare()

    def test_substituted_executable_cannot_run_reference_or_recovery(self):
        self.execute(self.after, "INSERT INTO game_tactic_reconciliation VALUES (1)")
        self.binary.write_bytes(b"replacement executable")
        with patch.object(host, "migrate") as command:
            with self.assertRaisesRegex(ValueError, "sealed game reconciliation executable changed"):
                host.compare_database(self.before, self.after, 98, reconciliation_binary=self.sealed)
            with self.assertRaisesRegex(ValueError, "sealed game reconciliation executable changed"):
                host.verify_interrupted_game_reconciliation(self.before, self.after, self.sealed)
            command.assert_not_called()

    def test_migration_cannot_self_authorize_losing_data_or_new_content(self):
        cases = (
            ("UPDATE jobs SET status='done'", "Retained rows differ in jobs"),
            ("UPDATE archived_review_only_game_tactics SET chosen_cp=200", "predecessor payloads"),
            ("UPDATE lichess_versions SET branches=NULL", "Reconciliation lost or changed lichess_versions"),
            ("INSERT INTO game_puzzle_collection VALUES ('fabricated',0,'game-puzzle:saved','1',0)",
             "accepted occurrence"),
        )
        for statement, rejection in cases:
            with self.subTest(statement=statement):
                def changed(binary, database):
                    self.migrate(binary, database)
                    self.execute(database, statement)

                self.after.unlink()
                host.sqlite_backup(self.before, self.after)
                changed(self.binary, self.after)
                with self.assertRaisesRegex(ValueError, rejection):
                    self.compare(changed)

    def test_interrupted_reconciliation_resumes_only_a_disposable_copy(self):
        self.execute(self.after, "INSERT INTO game_tactic_reconciliation VALUES (1)")
        with patch.object(host, "migrate", side_effect=self.migrate) as command:
            host.verify_interrupted_game_reconciliation(self.before, self.after, self.sealed)
        self.assertEqual(command.call_count, 2)
        self.assertNotIn(self.after, [call.args[1] for call in command.call_args_list])
        with closing(host.read_db(self.after)) as db:
            self.assertEqual(db.execute("SELECT singleton FROM game_tactic_reconciliation").fetchall(), [(1,)])

        self.execute(self.after, "UPDATE jobs SET status='done'")
        with patch.object(host, "migrate", side_effect=self.migrate):
            with self.assertRaisesRegex(ValueError, "Retained rows differ in jobs"):
                host.verify_interrupted_game_reconciliation(self.before, self.after, self.sealed)


if __name__ == "__main__":
    unittest.main()
