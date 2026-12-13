from contextlib import closing
import json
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
                    quarantined INTEGER,title TEXT,answers TEXT,title_after_answer INTEGER,retired INTEGER,
                    source_game_id TEXT,source_ply INTEGER);
                CREATE TABLE lichess_cards(puzzle TEXT PRIMARY KEY,version TEXT,card TEXT UNIQUE);
                CREATE TABLE lichess_versions(puzzle TEXT,version TEXT,fen TEXT,moves TEXT,branches TEXT,
                    PRIMARY KEY(puzzle,version));
                INSERT INTO lichess_versions VALUES
                    ('game-puzzle:saved','1','test-position','["d1d5"]','[{"moves":["d1d5"]}]');
                CREATE TABLE game_puzzle_collection(game TEXT,ply INTEGER,puzzle TEXT,version TEXT,mate INTEGER,
                    found INTEGER NOT NULL DEFAULT 0,played_day TEXT NOT NULL DEFAULT '2026-12-13',
                    PRIMARY KEY(game,ply));
                INSERT INTO game_puzzle_collection(game,ply,puzzle,version,mate)
                    VALUES ('accepted',0,'game-puzzle:saved','1',0), ('unavailable',0,'game-puzzle:saved','1',0);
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
                    game_played_day TEXT,availability_version INTEGER,kind TEXT,due_at INTEGER,reserved INTEGER,
                    tactic_source TEXT);
                CREATE TABLE opening_next_study_day(card TEXT,version TEXT,due_at INTEGER);
                CREATE TABLE daily_due(card_id TEXT,day TEXT,generation INTEGER);
                CREATE TABLE daily_due_size(day TEXT,generation INTEGER,remaining INTEGER,PRIMARY KEY(day,generation));
                CREATE TABLE daily_clock(current_day TEXT,personal_tactics INTEGER,sequence INTEGER,due_generation INTEGER);
                INSERT INTO daily_clock VALUES ('2026-12-13',0,0,1);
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
                CREATE TABLE game_review_exercise(game TEXT,ply INTEGER,puzzle TEXT,version TEXT,material_gain INTEGER,
                    PRIMARY KEY(game,ply));
                CREATE TABLE archived_review_only_game_tactics AS
                    SELECT * FROM missed_game_tactics WHERE game_id='unavailable';
                DELETE FROM missed_game_tactics WHERE game_id='unavailable';
                CREATE TABLE archived_game_puzzle_membership AS
                    SELECT * FROM game_puzzle_collection WHERE game='unavailable';
                DELETE FROM game_puzzle_collection WHERE game='unavailable';
                INSERT INTO tactics VALUES
                    ('card','accepted',0,'{"fen":"test-position","moves":["d1d5"]}','Material',0,1);
                INSERT INTO cards VALUES ('card','tactic','test-position',NULL,0,'Material','["d1d5"]',1,0,'accepted',0);
                INSERT INTO lichess_cards VALUES ('game-puzzle:saved','1','card');
                INSERT INTO prepared_queue VALUES ('card',1,NULL,'2026-12-13',1,'tactic',NULL,0,'games');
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

    def test_adjacent_schema_pairs_use_existing_comparison_without_replay(self):
        for prior, target in ((96, 98), (97, 99), (98, 98)):
            with self.subTest(prior=prior, target=target):
                with (patch.object(host, "identity", return_value={"schema": prior}),
                      patch.object(host, "compare_database_rows", return_value={"retained": True}) as compare,
                      patch.object(host, "migrate") as migrate):
                    self.assertEqual(host.compare_database(self.before, self.after, target,
                                                          reconciliation_binary=self.sealed), {"retained": True})
                compare.assert_called_once_with(self.before, self.after, target, capture_fens=None, fork_payoffs=None)
                migrate.assert_not_called()

    def test_candidate_cannot_change_a_replayed_projection(self):
        self.execute(self.after, "UPDATE study_order_state SET revision=3")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in study_order_state"):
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
            ("INSERT INTO game_puzzle_collection VALUES ('fabricated',0,'game-puzzle:saved','1',0,0,'2026-12-13')",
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

    def seed_mate_promotion(self, published, *, roots=("d1d5",)):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                INSERT INTO game_puzzle_collection VALUES ('promotion',2,'game-puzzle:mate','1',1,0,'2026-12-13');
                INSERT INTO tactics VALUES
                    ('promoted','promotion',2,'{"fen":"test-position","moves":["d1d5"]}','Material',0,1);
                INSERT INTO cards VALUES ('promoted','tactic','test-position',NULL,0,'Material','["d1d5"]',1,0,'promotion',2);
                INSERT INTO lichess_versions VALUES
                    ('exercise:promoted','older','test-position','["d1d5"]','[{"moves":["d1d5"]}]');
            """)
            db.execute("""
                INSERT INTO lichess_versions VALUES ('game-puzzle:mate','1','test-position',?,?)
            """, (self.compact_json([roots[0]]), self.compact_json([{"moves": [root]} for root in roots])))
            if published:
                db.execute("INSERT INTO lichess_cards VALUES ('exercise:promoted','older','promoted')")

    @staticmethod
    def compact_json(value):
        return json.dumps(value, separators=(",", ":"))

    def promoted(self, archived_version, *, rewrite_payload=False, published=True):
        def migrate(binary, database):
            self.migrate(binary, database)
            with closing(sqlite3.connect(database)) as db, db:
                if archived_version is not None:
                    db.execute("""
                        INSERT INTO archived_game_tactic_content
                        SELECT t.id,?,t.name,t.route,c.title,c.answers,c.title_after_answer
                        FROM tactics t JOIN cards c USING(id) WHERE t.id='promoted'
                    """, (archived_version,))
                if rewrite_payload:
                    db.execute("UPDATE tactics SET name='Mate in 1' WHERE id='promoted'")
                    db.execute("UPDATE cards SET title='Mate in 1' WHERE id='promoted'")
                if published:
                    db.execute("UPDATE lichess_cards SET version='reconciled' WHERE card='promoted'")
                else:
                    db.execute("INSERT INTO lichess_cards VALUES ('exercise:promoted','reconciled','promoted')")
                db.executescript("""
                    INSERT INTO lichess_versions
                    SELECT 'exercise:promoted','reconciled',fen,moves,branches
                    FROM lichess_versions WHERE puzzle='game-puzzle:mate' AND version='1';
                    UPDATE game_puzzle_collection
                    SET puzzle='exercise:promoted',version='reconciled' WHERE game='promotion';
                    INSERT INTO game_mate_cards VALUES ('mate-position','promoted',1);
                    INSERT INTO game_mate_findings VALUES ('promotion',2,'mate-position',1,'published','promoted');
                    UPDATE tactics SET route=(
                        SELECT json_object('fen',fen,'moves',json(moves)) FROM lichess_versions
                        WHERE puzzle='exercise:promoted' AND version='reconciled'
                    ) WHERE id='promoted';
                    UPDATE cards SET answers=(
                        SELECT json_group_array(json_extract(value,'$.moves[0]'))
                        FROM lichess_versions,json_each(branches)
                        WHERE puzzle='exercise:promoted' AND version='reconciled'
                    ) WHERE id='promoted';
                """)
        return migrate

    def use_migration(self, migrate):
        self.after.unlink()
        host.sqlite_backup(self.before, self.after)
        migrate(self.binary, self.after)

    def test_displaced_lesson_needs_its_own_archive_even_when_the_payload_is_identical(self):
        self.seed_mate_promotion(published=True)
        for version, changed, rejection in (
            (None, True, "displaced predecessor lesson"),
            (None, False, "displaced predecessor lesson"),
            ("puzzle:other", False, "exact predecessor archive addresses"),
        ):
            with self.subTest(version=version, changed=changed):
                migrate = self.promoted(version, rewrite_payload=changed)
                self.use_migration(migrate)
                # Candidate and reference make the same omission or mistake.
                with self.assertRaisesRegex(ValueError, rejection):
                    self.compare(migrate)

        migrate = self.promoted("puzzle:older", rewrite_payload=True)
        self.use_migration(migrate)
        self.assertEqual(self.compare(migrate)["retained_study_attempt"], 21)

    def test_legacy_archive_address_is_bound_to_the_replay(self):
        self.seed_mate_promotion(published=False)
        version = "single:" + "a" * 64
        migrate = self.promoted(version, published=False)
        self.use_migration(migrate)
        self.assertEqual(self.compare(migrate)["retained_study_attempt"], 21)
        self.execute(self.after, "UPDATE archived_game_tactic_content SET version='single:" + "b" * 64 + "'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in archived_game_tactic_content"):
            self.compare(migrate)

    def test_promoted_lesson_uses_the_exact_mate_route_and_branch_order(self):
        self.seed_mate_promotion(published=True, roots=("d1d5", "a1a2"))
        promote = self.promoted("puzzle:older", rewrite_payload=True)
        self.use_migration(promote)
        self.assertEqual(self.compare(promote)["retained_study_attempt"], 21)
        for statement in (
            "UPDATE cards SET answers='[\"a1a2\",\"d1d5\"]' WHERE id='promoted'",
            "UPDATE cards SET answers='[\"g1f1\"]' WHERE id='promoted'",
            "UPDATE tactics SET route='{\"fen\":\"test-position\",\"moves\":[\"g1f1\"]}' WHERE id='promoted'",
        ):
            with self.subTest(statement=statement):
                def poisoned(binary, database):
                    promote(binary, database)
                    self.execute(database, statement)

                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, "active and exact saved collection recipe"):
                    self.compare(poisoned)

    def test_retired_predecessor_cannot_be_revived_by_mate_promotion(self):
        self.seed_mate_promotion(published=True)
        self.execute(self.before, "UPDATE tactics SET retired=1 WHERE id='promoted'")
        self.execute(self.before, "UPDATE cards SET retired=1 WHERE id='promoted'")

        def revived(binary, database):
            self.promoted("puzzle:older")(binary, database)
            self.execute(database, "UPDATE tactics SET retired=0 WHERE id='promoted'")
            self.execute(database, "UPDATE cards SET retired=0 WHERE id='promoted'")

        self.use_migration(revived)
        with self.assertRaisesRegex(ValueError, "outside mate promotion"):
            self.compare(revived)

    def test_retirement_needs_the_occurrences_known_canonical_mate(self):
        self.seed_mate_promotion(published=True)
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                INSERT INTO tactics VALUES
                    ('canonical','origin',0,'{"fen":"test-position","moves":["d1d5"]}','Mate in 1',0,1);
                INSERT INTO cards VALUES ('canonical','tactic','test-position',NULL,0,'Mate in 1','["d1d5"]',1,0,'origin',0);
                INSERT INTO lichess_versions VALUES
                    ('exercise:canonical','1','test-position','["d1d5"]','[{"moves":["d1d5"]}]');
                INSERT INTO lichess_cards VALUES ('exercise:canonical','1','canonical');
                INSERT INTO game_mate_cards VALUES ('canonical-position','canonical',1);
            """)

        def retire(binary, database):
            self.migrate(binary, database)
            self.execute(database, "UPDATE tactics SET retired=1 WHERE id='promoted'")
            self.execute(database, "UPDATE cards SET retired=1 WHERE id='promoted'")

        def retire_with_mate(binary, database):
            retire(binary, database)
            self.execute(database, """
                UPDATE game_puzzle_collection SET puzzle='exercise:canonical',version='1' WHERE game='promotion'
            """)
            self.execute(database, """
                INSERT INTO game_mate_findings VALUES ('promotion',2,'canonical-position',1,'published','canonical')
            """)

        self.use_migration(retire_with_mate)
        self.assertEqual(self.compare(retire_with_mate)["retained_study_attempt"], 21)
        self.use_migration(retire)
        with self.assertRaisesRegex(ValueError, "without an active canonical mate replacement"):
            self.compare(retire)

    def test_new_mate_finding_needs_the_same_occurrences_canonical_position_and_card(self):
        self.seed_mate_promotion(published=True)
        promote = self.promoted("puzzle:older")
        self.use_migration(promote)
        self.assertEqual(self.compare(promote)["retained_study_attempt"], 21)
        for statement in (
            "UPDATE game_mate_findings SET card='card' WHERE game_id='promotion'",
            "UPDATE game_mate_findings SET position_id='wrong-position' WHERE game_id='promotion'",
            "UPDATE game_mate_findings SET distance=2 WHERE game_id='promotion'",
        ):
            with self.subTest(statement=statement):
                def poisoned(binary, database):
                    promote(binary, database)
                    self.execute(database, statement)

                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, "exact active canonical binding"):
                    self.compare(poisoned)

    def test_retained_duplicate_mate_can_link_the_canonical_card(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                INSERT INTO tactics VALUES ('canonical','origin',0,'["d1d5"]','Mate in 1',0,1);
                INSERT INTO cards VALUES ('canonical','tactic','test-position',NULL,0,'Mate in 1','["d1d5"]',1,0,'origin',0);
                INSERT INTO lichess_cards VALUES ('exercise:canonical','1','canonical');
                INSERT INTO lichess_versions VALUES
                    ('exercise:canonical','1','test-position','["d1d5"]','[{"moves":["d1d5"]}]');
                INSERT INTO game_mate_cards VALUES ('position','canonical',1);
                INSERT INTO game_mate_findings VALUES ('duplicate',3,'position',1,'duplicate','canonical');
            """)

        def migrate(binary, database):
            self.migrate(binary, database)
            self.execute(database, """
                INSERT INTO game_puzzle_collection VALUES ('duplicate',3,'exercise:canonical','1',1,0,'2026-12-13')
            """)
            self.execute(database, """
                INSERT INTO missed_game_tactics VALUES
                    ('duplicate',3,1,1,'g1f1','d1d5','mate','["d1d5"]',NULL,NULL,NULL)
            """)
            self.execute(database, """
                INSERT INTO game_review_exercise VALUES ('duplicate',3,'exercise:canonical','1',NULL)
            """)

        self.use_migration(migrate)
        self.assertEqual(self.compare(migrate)["retained_study_attempt"], 21)
        self.execute(self.before, "UPDATE cards SET quarantined=1 WHERE id='canonical'")
        self.use_migration(migrate)
        with self.assertRaisesRegex(ValueError, "accepted occurrence"):
            self.compare(migrate)

    def test_due_counts_only_follow_real_current_due_removals(self):
        self.seed_mate_promotion(published=True, roots=("g1f1",))
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                INSERT INTO prepared_queue VALUES ('promoted',1,NULL,NULL,1,'tactic',10,0,'games');
                INSERT INTO daily_day VALUES ('2026-12-12',2,5);
                INSERT INTO daily_due VALUES ('promoted','2026-12-12',2), ('promoted','2026-12-13',1);
                INSERT INTO daily_due_size VALUES ('2026-12-12',2,1), ('2026-12-13',1,1);
                CREATE TRIGGER daily_due_removed AFTER DELETE ON daily_due BEGIN
                    DELETE FROM daily_due_size WHERE day=old.day AND generation=old.generation AND remaining=1;
                    UPDATE daily_due_size SET remaining=remaining-1 WHERE day=old.day AND generation=old.generation;
                END;
            """)

        def definition_change(binary, database):
            self.promoted("puzzle:older")(binary, database)
            self.execute(database, "DELETE FROM daily_due WHERE card_id='promoted' AND day='2026-12-13'")

        self.use_migration(definition_change)
        self.assertEqual(self.compare(definition_change)["retained_study_attempt"], 21)
        for statement, error in (
            ("DELETE FROM daily_due_size WHERE day='2026-12-12'", "reconciled due counts"),
            ("DELETE FROM daily_due WHERE day='2026-12-12'", "outside its definition or availability change"),
        ):
            with self.subTest(statement=statement):
                def poisoned(binary, database):
                    definition_change(binary, database)
                    self.execute(database, statement)

                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, error):
                    self.compare(poisoned)

    def test_live_reviews_need_a_missed_occurrence_and_exact_attached_route(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.execute("INSERT INTO lichess_versions VALUES (?,?,?,?,?)",
                       ("game-puzzle:other", "1", "test-position", '["d1d5"]', '[{"moves":["d1d5"]}]'))

        def attached_review(binary, database):
            self.migrate(binary, database)
            self.execute(database, """
                INSERT INTO missed_game_tactics VALUES
                    ('accepted',0,1,0,'g1f1','d1d5','capture','["d1d5"]',NULL,NULL,NULL)
            """)
            self.execute(database, "INSERT INTO game_review_exercise VALUES ('accepted',0,'game-puzzle:saved','1',NULL)")

        self.use_migration(attached_review)
        self.assertEqual(self.compare(attached_review)["retained_study_attempt"], 21)
        for statement, error in (
            ("INSERT INTO missed_game_tactics SELECT * FROM archived_review_only_game_tactics", "exact route"),
            ("UPDATE missed_game_tactics SET movement='d1d4', continuation='[\"d1d4\"]'", "exact route"),
            ("UPDATE game_review_exercise SET puzzle='game-puzzle:other'", "exact route"),
            ("UPDATE missed_game_tactics SET played_cp=0,chosen_cp=100,best_cp=100", "invented scored Games review"),
        ):
            with self.subTest(statement=statement):
                def poisoned(binary, database):
                    attached_review(binary, database)
                    self.execute(database, statement)

                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, error):
                    self.compare(poisoned)

    def test_live_review_cannot_reuse_an_orphan_or_another_games_collection_address(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                INSERT INTO lichess_versions VALUES
                    ('game-puzzle:orphan','1','test-position','["d1d5"]','[{"moves":["d1d5"]}]');
                INSERT INTO game_puzzle_collection(game,ply,puzzle,version,mate) VALUES
                    ('orphan',0,'game-puzzle:orphan','1',0),
                    ('other',0,'game-puzzle:saved','1',0);
            """)

        for game, recipe in (("orphan", "game-puzzle:orphan"), ("other", "game-puzzle:saved")):
            with self.subTest(game=game):
                def poisoned(binary, database):
                    self.migrate(binary, database)
                    with closing(sqlite3.connect(database)) as db, db:
                        db.execute("""
                            INSERT INTO missed_game_tactics VALUES
                                (?,0,1,0,'g1f1','d1d5','capture','["d1d5"]',NULL,NULL,NULL)
                        """, (game,))
                        db.execute("INSERT INTO game_review_exercise VALUES (?,0,?,'1',NULL)", (game,recipe))

                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, "without its accepted occurrence and exact route"):
                    self.compare(poisoned)

    def test_first_binding_of_retained_capture_uses_the_predecessor_fen_and_roots(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                INSERT INTO tactics VALUES
                  ('legacy','legacy-game',0,'{"fen":"test-position","moves":["d1d5"]}','Capture',0,0);
                INSERT INTO cards VALUES
                  ('legacy','tactic','test-position',NULL,0,'Capture','["d1d5"]',1,0,'legacy-game',0);
                INSERT INTO lichess_versions VALUES
                  ('exercise:legacy','other-fen','wrong-position','["d1d5"]','[{"moves":["d1d5"]}]'),
                  ('exercise:legacy','other-root','test-position','["a1a2"]','[{"moves":["a1a2"]}]'),
                  ('exercise:legacy','other-line','test-position','["d1d5","g8f8"]','[{"moves":["d1d5","g8f8"]}]');
            """)

        def bind(version):
            def migrate(binary, database):
                self.migrate(binary, database)
                with closing(sqlite3.connect(database)) as db, db:
                    if version == "capture":
                        db.execute("""
                            INSERT INTO lichess_versions VALUES
                                ('exercise:legacy','capture','test-position','["d1d5"]','[{"moves":["d1d5"]}]')
                        """)
                    db.execute("INSERT INTO lichess_cards VALUES ('exercise:legacy',?,'legacy')", (version,))
                    db.execute("""
                        INSERT INTO game_puzzle_collection(game,ply,puzzle,version,mate)
                        VALUES ('legacy-game',0,'exercise:legacy',?,0)
                    """, (version,))
            return migrate

        migrate = bind("capture")
        self.use_migration(migrate)
        self.assertEqual(self.compare(migrate)["retained_study_attempt"], 21)
        for version in ("other-fen", "other-root", "other-line"):
            with self.subTest(version=version):
                poisoned = bind(version)
                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, "first bound a retained capture to a different recipe"):
                    self.compare(poisoned)

    def test_added_game_cards_match_the_saved_recipe_and_live_membership(self):
        for statement, error in (
            ("DELETE FROM game_puzzle_collection WHERE game='accepted'", "active and exact saved collection recipe"),
            ("UPDATE cards SET fen='different-position' WHERE id='card'", "active and exact saved collection recipe"),
            ("UPDATE cards SET answers='[\"g1f1\"]' WHERE id='card'", "active and exact saved collection recipe"),
            ("UPDATE tactics SET route='{\"fen\":\"test-position\",\"moves\":[\"g1f1\"]}'",
             "active and exact saved collection recipe"),
            ("UPDATE prepared_queue SET reserved=1 WHERE card_id='card'", "without its accepted Game eligibility"),
        ):
            with self.subTest(statement=statement):
                def poisoned(binary, database):
                    self.migrate(binary, database)
                    if statement.startswith("DELETE FROM game_puzzle_collection"):
                        self.execute(database, """
                            INSERT INTO archived_game_puzzle_membership SELECT * FROM game_puzzle_collection
                            WHERE game='accepted'
                        """)
                    self.execute(database, statement)

                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, error):
                    self.compare(poisoned)

    def test_existing_game_projections_need_their_own_catalog_and_games_facts(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                INSERT INTO tactics VALUES
                  ('unlinked','other',0,'{"fen":"test-position","moves":["d1d5"]}','Material',0,1);
                INSERT INTO tactics VALUES
                  ('linked','linked',0,'{"fen":"test-position","moves":["d1d5"]}','Material',0,1);
                INSERT INTO cards VALUES
                  ('unlinked','tactic','test-position',NULL,0,'Material','["d1d5"]',1,0,'other',0),
                  ('linked','tactic','test-position',NULL,0,'Material','["d1d5"]',1,0,'linked',0);
                INSERT INTO lichess_versions VALUES
                  ('exercise:linked','1','test-position','["d1d5"]','[{"moves":["d1d5"]}]'),
                  ('exercise:other','other','different-position','["d1d5"]','[{"moves":["d1d5"]}]');
                INSERT INTO lichess_cards VALUES ('exercise:linked','1','linked'),('exercise:other','other','unlinked');
                INSERT INTO game_puzzle_collection VALUES ('linked',0,'exercise:linked','1',0,0,'2026-12-13');
                INSERT INTO game_puzzle_day VALUES ('linked','2026-12-13'),('unlinked','2026-12-13');
                INSERT INTO prepared_queue VALUES
                  ('linked',1,NULL,'2026-12-13',1,'tactic',NULL,0,'games'),
                  ('unlinked',1,NULL,'2026-12-13',1,'tactic',NULL,0,'games');
            """)

        def accepted_recency(binary, database):
            self.migrate(binary, database)
            self.execute(database, "UPDATE game_puzzle_collection SET played_day='2026-12-14' WHERE game='linked'")
            self.execute(database, "UPDATE game_puzzle_day SET played_day='2026-12-14' WHERE card='linked'")
            self.execute(database, "UPDATE prepared_queue SET game_played_day='2026-12-14' WHERE card_id='linked'")

        self.use_migration(accepted_recency)
        self.assertEqual(self.compare(accepted_recency)["retained_study_attempt"], 21)
        for statement, error in (
            ("UPDATE game_puzzle_collection SET puzzle='exercise:other',version='other' WHERE game='linked'",
             "accepted occurrence for a changed live collection link"),
            ("UPDATE game_puzzle_day SET played_day='2026-12-15' WHERE card='unlinked'", "without a linked Games day"),
            ("UPDATE prepared_queue SET active=0 WHERE card_id='unlinked'", "without its owning fact"),
            ("UPDATE prepared_queue SET game_played_day='2026-12-15' WHERE card_id='unlinked'",
             "without its owning fact"),
        ):
            with self.subTest(statement=statement):
                def poisoned(binary, database):
                    accepted_recency(binary, database)
                    self.execute(database, statement)

                self.use_migration(poisoned)
                with self.assertRaisesRegex(ValueError, error):
                    self.compare(poisoned)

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
