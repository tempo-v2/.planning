import os
import plistlib
from types import SimpleNamespace
from contextlib import ExitStack, closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lean_installation as host


class PresentationRegistrationTest(unittest.TestCase):
    def test_mixed_release_processes_verify_aggregate_listeners_before_stopping(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            installation = host.Installation(root / "state", root / "agents")
            pids = {label: 100 + index for index, label in enumerate(host.EXECUTABLES)}
            entries, states, executables = {}, {}, {}
            for label, (_, executable) in host.EXECUTABLES.items():
                release = root / ("new" if label == host.SERVER else "old")
                program = str(release / executable)
                args = [program, "fixture"]
                entries[label] = (plistlib.dumps({"ProgramArguments": args}), release)
                states[label] = ("\targuments = {\n\t\t" + "\n\t\t".join(args) + "\n\t}\n"
                                 f"\tpath = {installation.registration(label)}\n"
                                 f"\tworking directory = {release}\n"
                                 "\tproperties = keepalive | runatload\n"
                                 f"\tpid = {pids[label]}\n")
                executables[str(pids[label])] = f"n{program}\n"

            def command(*args, **kwargs):
                return SimpleNamespace(stdout=executables[args[args.index("-p") + 1]])

            with patch.object(host, "launch_state", side_effect=states.get), \
                 patch.object(host, "command", side_effect=command), \
                 patch.object(host, "listener_pids", return_value={pids[host.SERVER]}) as listeners, \
                 patch.object(host, "verify_runtime_locks") as locks, \
                 patch.object(host, "stop_verified_processes") as stop:
                host.stop_mixed(installation, entries)
                locks.assert_called_once_with(installation.database, pids)
                stop.assert_called_once_with(pids)
                stop.reset_mock()
                listeners.return_value = {999}
                with self.assertRaisesRegex(ValueError, "conflicting listener"):
                    host.stop_mixed(installation, entries)
                stop.assert_not_called()
                listeners.return_value = {pids[host.SERVER]}
                states[host.QUEUE] = states[host.QUEUE].replace(str(root / "old"), str(root / "unexpected"))
                with self.assertRaisesRegex(ValueError, "Loaded Lean registration differs"):
                    host.stop_mixed(installation, entries)
                stop.assert_not_called()


class CaptureRecallPreservationTest(unittest.TestCase):
    def test_exact_enrollment_and_pending_projection(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                ATTACH ':memory:' AS predecessor;
                CREATE TABLE predecessor.cards(id,kind,tactic_captured,retired);
                CREATE TABLE predecessor.learning(card_id);
                CREATE TABLE predecessor.prepared_queue(card_id,kind,availability_version,active);
                CREATE TABLE predecessor.queue_issued(card_id);
                CREATE TABLE predecessor.queue_pending(card_id);
                CREATE TABLE predecessor.study_order_state(singleton,revision,basis,captured_revision);
                CREATE TABLE capture_recall(card_id,after_completion);
                INSERT INTO predecessor.cards VALUES
                    ('a','tactic',1,0),('b','tactic',1,0),('c','tactic',0,0),
                    ('d','tactic',1,0),('e','tactic',1,0);
                INSERT INTO predecessor.learning VALUES ('a'),('b'),('c'),('e');
                INSERT INTO predecessor.prepared_queue VALUES
                    ('a','tactic',5,1),('b','tactic',6,1),('c','tactic',7,1),
                    ('d','tactic',8,1),('e','tactic',9,0);
                INSERT INTO predecessor.queue_issued VALUES ('b');
                INSERT INTO predecessor.study_order_state VALUES (1,10,10,11);
                INSERT INTO capture_recall VALUES ('a',NULL),('b',NULL),('e',NULL);
            """)
            self.assertEqual(host.stage_capture_recall_upgrade(db), 1)
            self.assertEqual(db.execute("SELECT * FROM temp.expected_capture_pending").fetchall(),
                             [('a','tactic',5,0,0,None,None,0)])
            db.executescript("""
                DROP TABLE temp.expected_capture_recall;
                DROP TABLE temp.expected_capture_pending;
                DELETE FROM capture_recall WHERE card_id='a';
            """)
            with self.assertRaisesRegex(ValueError, "captured recall confirmations"):
                host.stage_capture_recall_upgrade(db)


class MaterialStorageTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.before = self.root / "sealed.sqlite3"
        self.predecessor(self.before)
        self.hash = host.sha256(self.before)

    @staticmethod
    def predecessor(before):
        with closing(sqlite3.connect(before)) as db:
            db.executescript("""
                PRAGMA application_id=0x544D5032;
                PRAGMA user_version=113;
                CREATE TABLE metadata(dataset); INSERT INTO metadata VALUES ('test');
                CREATE TABLE study(active); INSERT INTO study VALUES (77);
                CREATE TABLE opening_session_current(singleton,run);
                CREATE TABLE opening_session_run(id INTEGER PRIMARY KEY AUTOINCREMENT,state);
                INSERT INTO opening_session_run VALUES (1, '{}');
                CREATE TABLE cards(id,kind,answer_version);
                CREATE TABLE prepared_queue(card_id,opening_due_at);
                CREATE TABLE opening_next_study_day(card,version,due_at);
                CREATE TABLE game_puzzle_collection(game TEXT, ply INTEGER, mate INTEGER);
                CREATE UNIQUE INDEX game_puzzle_single_mate ON game_puzzle_collection(game) WHERE mate=1;
                INSERT INTO game_puzzle_collection VALUES ('g',1,1);
                CREATE TABLE game_mate_findings(game_id TEXT, ply INTEGER, outcome TEXT);
                CREATE INDEX game_mate_first_miss ON game_mate_findings(game_id,ply) WHERE outcome!='played';
                CREATE TABLE game_tactic_cutoff_exclusions(game_id TEXT PRIMARY KEY);
                INSERT INTO game_tactic_cutoff_exclusions VALUES ('old');
                CREATE TABLE game_tactic_cutoff_repair(
                    game_id TEXT PRIMARY KEY, after_job INTEGER, core_done INTEGER,
                    target_excluded INTEGER, after_work INTEGER, reuse_done INTEGER
                ) STRICT, WITHOUT ROWID;
                INSERT INTO game_tactic_cutoff_repair VALUES
                    ('old',17,1,1,45,0), ('current',7,0,0,21,1);
                CREATE TABLE line_tactic_findings(id INTEGER PRIMARY KEY, game_id, outcome, evidence, cutoff_excluded);
                INSERT INTO line_tactic_findings VALUES
                    (1,'old','kept','engine evidence',1),(2,'current',NULL,NULL,1),(3,'old',NULL,NULL,0);
                CREATE TABLE simple_game_tactic_work(id INTEGER PRIMARY KEY, game_id, outcome, candidates,
                    legal, scores, engine, followups, exchange_progress, exchange_variations, generation);
                INSERT INTO simple_game_tactic_work VALUES
                    (1,'old','kept','{"fen":"old"}','[1]','[2]','e',1,2,3,1),
                    (2,'current',NULL,'{"fen":"here","lines":[1]}','[1]','[2]','e',1,2,3,1),
                    (3,'current','published','{"legal":[],"captures":[2]}','[1]','[2]','e',1,2,3,2),
                    (4,'old',NULL,'{}','[]','[]',NULL,NULL,NULL,NULL,0),
                    (5,'old',NULL,'{}','[1]','[2]','e',1,2,3,0),
                    (6,'old',NULL,'{}','[1]','[2]','e',1,2,3,0),
                    (7,'old',NULL,'{}','[1]','[2]','e',1,2,3,1),
                    (8,'old',NULL,'{}','[]','[]',NULL,NULL,NULL,NULL,0);
                ALTER TABLE simple_game_tactic_work ADD COLUMN cursor INTEGER DEFAULT 0;
                ALTER TABLE simple_game_tactic_work ADD COLUMN exchange_step INTEGER DEFAULT 0;
                UPDATE simple_game_tactic_work SET cursor=1 WHERE id=5;
                UPDATE simple_game_tactic_work SET exchange_step=1 WHERE id=6;
                CREATE TABLE simple_tactic_previous_generation(work, generation, cursor);
                INSERT INTO simple_tactic_previous_generation VALUES (1,0,3),(4,0,1);
                CREATE TABLE game_puzzle_reuse_pending(work);
                INSERT INTO game_puzzle_reuse_pending VALUES (1),(3),(4);
            """)

    @staticmethod
    def interrupt_archive(before, directory, phase):
        program = """
from pathlib import Path
import os, sys, lean_installation as host
before, directory = map(Path, sys.argv[1:3])
if sys.argv[3] == 'restore':
    original = host.sha256
    def stop(path):
        if path != before and str(path).endswith('.sqlite3'):
            os._exit(71)
        return original(path)
    host.sha256 = stop
else:
    def stop(self, data):
        self.fileobj.write(b'partial')
        self.fileobj.flush()
        os._exit(71)
    host.gzip.GzipFile.write = stop
host.archive_material_backup(before, directory, 'a'*40, host.sha256(before))
"""
        result = subprocess.run([sys.executable, "-c", program, before, directory, phase],
                                cwd=Path(__file__).parent, timeout=15)
        if result.returncode != 71:
            raise AssertionError(result.returncode)

    def test_archive_interrupted_gzip_does_not_publish_partial_data(self):
        self.interrupt_archive(self.before, self.root, "gzip")
        self.assertFalse((self.root / "tactic-predecessor.sqlite3.gz").exists())
        self.assertFalse((self.root / "tactic-predecessor.json").exists())
        host.cleanup_material_work(self.root, self.hash)
        self.assertFalse(list(self.root.glob(".tactic-*")))
        self.assertEqual(host.sha256(self.before), self.hash)

    def test_verified_archive_links_survive_interruption(self):
        with closing(sqlite3.connect(self.before)) as db:
            db.execute("PRAGMA journal_mode=WAL").fetchall()
        fingerprint = host.sha256(self.before)
        with patch.object(host, "cleanup_material_work", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                host.archive_material_backup(self.before, self.root, "a"*40, fingerprint)
        archive = self.root / "tactic-predecessor.sqlite3.gz"
        digest = host.sha256(archive)
        renamed = self.root / ".tactic-restore.sqlite3"
        displaced = self.root / "other"
        renamed.rename(displaced)
        renamed.write_bytes(b"unrelated")
        with self.assertRaisesRegex(ValueError, "was replaced"):
            host.cleanup_material_work(self.root, fingerprint)
        self.assertEqual(renamed.read_bytes(), b"unrelated")
        displaced.replace(renamed)
        host.cleanup_material_work(self.root, fingerprint)
        self.assertFalse(list(self.root.glob(".tactic-*")))
        self.assertEqual(host.sha256(archive), digest)
        self.assertTrue((self.root / "tactic-predecessor.json").exists())

    def test_archive_must_restore_before_destructive_command(self):
        database = self.root / "trial.sqlite3"
        host.sqlite_backup(self.before, database)
        with patch.object(host, "command") as invoke:
            evidence = host.migrate_material_storage("tempo", database, self.before, self.root, "a"*40, self.hash)
            invoke.assert_called_once_with("tempo", "migrate-tactic-storage", database, self.before, timeout=1800)
        archive = evidence["material_archive"]
        for name in (archive["archive"], "tactic-predecessor.json"):
            self.assertEqual((self.root / name).stat().st_mode & 0o777, 0o600)
        self.assertFalse(list(self.root.glob(".tactic-*")))
        self.assertEqual(archive["source"], {"schema":113, "dataset":"test", "active":77})
        self.assertEqual(archive["counts"]["line_tactic_findings"], 3)
        self.assertEqual(archive["sqlite_sha256"], self.hash)
        self.assertEqual(archive["sha256"], host.sha256(self.root / archive["archive"]))

    def test_invalid_archive_or_low_disk_never_starts_migration(self):
        with patch.object(host, "command") as invoke:
            with patch.object(host.shutil, "disk_usage", return_value=SimpleNamespace(free=500)):
                with self.assertRaisesRegex(ValueError, "Insufficient space"):
                    host.migrate_material_storage("tempo", None, self.before, self.root, "a"*40, self.hash)
            with self.assertRaisesRegex(ValueError, "independent restoration"):
                host.migrate_material_storage("tempo", None, self.before, self.root, "a"*40, "0"*64)
            invoke.assert_not_called()

    @staticmethod
    def upgraded(before, target):
        host.sqlite_backup(before, target)
        with closing(sqlite3.connect(target)) as db:
            db.executescript("""
                PRAGMA user_version=114;
                DROP TABLE main.simple_tactic_previous_generation;
                DROP TABLE main.game_puzzle_reuse_pending;
                DROP TABLE main.simple_game_tactic_work;
                DROP TABLE main.line_tactic_findings;
                CREATE TABLE retired_material_game(game_id TEXT PRIMARY KEY);
                INSERT INTO retired_material_game VALUES ('old');
                CREATE TABLE qualification_repair(
                    game_id TEXT PRIMARY KEY, target_excluded INTEGER, core_done INTEGER,
                    reuse_done INTEGER, after_work INTEGER
                ) STRICT, WITHOUT ROWID;
                INSERT INTO qualification_repair VALUES ('old',1,1,0,45), ('current',0,0,1,21);
                CREATE TABLE line_tactic_findings(id INTEGER PRIMARY KEY AUTOINCREMENT, game_id, outcome,
                                                 evidence, cutoff_excluded);
                INSERT INTO line_tactic_findings VALUES (1,'old','kept',NULL,1),(2,'current',NULL,NULL,1);
                UPDATE sqlite_sequence SET seq=3 WHERE name='line_tactic_findings';
                CREATE TABLE simple_game_tactic_work(id INTEGER PRIMARY KEY AUTOINCREMENT, game_id, outcome,
                    candidates, legal, scores, engine, followups, exchange_progress, exchange_variations, generation);
                INSERT INTO simple_game_tactic_work VALUES
                    (1,'old','kept','{}','[]','[]',NULL,NULL,NULL,NULL,1),
                    (2,'current',NULL,'{"lines":[1]}','[1]','[2]','e',1,2,3,1),
                    (3,'current','published','{"captures":[2]}','[1]','[2]','e',1,2,3,2);
                INSERT INTO simple_game_tactic_work VALUES
                    (4,'old','retired','{}','[]','[]',NULL,NULL,NULL,NULL,0),
                    (5,'old','retired','{}','[]','[]',NULL,NULL,NULL,NULL,0),
                    (6,'old','retired','{}','[]','[]',NULL,NULL,NULL,NULL,0),
                    (7,'old','retired','{}','[]','[]',NULL,NULL,NULL,NULL,1);
                ALTER TABLE simple_game_tactic_work ADD COLUMN cursor INTEGER DEFAULT 0;
                ALTER TABLE simple_game_tactic_work ADD COLUMN exchange_step INTEGER DEFAULT 0;
                UPDATE simple_game_tactic_work SET cursor=1 WHERE id=5;
                UPDATE simple_game_tactic_work SET exchange_step=1 WHERE id=6;
                UPDATE sqlite_sequence SET seq=8 WHERE name='simple_game_tactic_work';
                CREATE TABLE simple_tactic_previous_generation(work, generation, cursor);
                INSERT INTO simple_tactic_previous_generation VALUES (1,0,3),(4,0,1);
                CREATE TABLE game_puzzle_reuse_pending(work); INSERT INTO game_puzzle_reuse_pending VALUES (3);
            """)

    def test_storage_requires_missed_only_predecessor_and_preserves_its_schema(self):
        for predecessor in (112, 113000):
            with self.assertRaisesRegex(ValueError, "qualified schema 113"):
                host.require_migration_predecessor(predecessor, 114)
        target = self.root / "trial.sqlite3"
        self.upgraded(self.before, target)
        with patch.object(host, "cleanup_receipts", side_effect=AssertionError("replayed old cleanup")), \
             patch.object(host, "validate_game_puzzle_predecessor", side_effect=AssertionError("old preflight")):
            host.compare_database(self.before, target, 114)
        for damage in ("DROP INDEX game_puzzle_single_mate", "DROP INDEX game_mate_first_miss",
                       "ALTER TABLE game_puzzle_collection ADD COLUMN found INTEGER",
                       "DELETE FROM game_puzzle_collection"):
            with self.subTest(damage=damage):
                broken = self.root / f"broken-{damage.split()[-1]}.sqlite3"
                host.sqlite_backup(target, broken)
                with closing(sqlite3.connect(broken)) as db:
                    db.executescript(damage)
                with self.assertRaisesRegex(ValueError, "Retained rows differ"):
                    host.compare_database(self.before, broken, 114)
                broken.unlink()

    def test_retained_inputs_and_exact_work_survivors(self):
        target = self.root / "trial.sqlite3"
        self.upgraded(self.before, target)
        with closing(sqlite3.connect(target)) as db:
            db.execute("ATTACH ? AS predecessor", (str(self.before),))

            def verify():
                host.verify_material_retirement(db)
                for table in host.MATERIAL_WORK_TABLES:
                    columns = [r[1] for r in db.execute(f"PRAGMA predecessor.table_info({table})")]
                    host.verify_material_work(db, table, columns, True)

            verify()
            for damage in (
                "DELETE FROM retired_material_game",
                "DELETE FROM qualification_repair WHERE game_id='old'",
                "INSERT INTO qualification_repair VALUES ('other',0,0,0,0)",
                "UPDATE qualification_repair SET after_work=17 WHERE game_id='old'",
                "UPDATE qualification_repair SET target_excluded=1 WHERE game_id='current'",
                "UPDATE qualification_repair SET core_done=0 WHERE game_id='old'",
                "UPDATE qualification_repair SET reuse_done=0 WHERE game_id='current'",
                "DELETE FROM game_puzzle_reuse_pending",
                "DELETE FROM simple_game_tactic_work WHERE id=4",
                "DELETE FROM simple_game_tactic_work WHERE id=5",
                "UPDATE simple_game_tactic_work SET outcome='kept' WHERE id=6",
                "UPDATE simple_game_tactic_work SET scores='[2]' WHERE id=7",
                "DELETE FROM line_tactic_findings WHERE id=2",
                "UPDATE line_tactic_findings SET evidence='leaked' WHERE id=1",
                "UPDATE simple_game_tactic_work SET scores='[]' WHERE id=3",
                "UPDATE simple_game_tactic_work SET generation=0 WHERE id=1",
                "UPDATE simple_game_tactic_work SET candidates='{}' WHERE id=2",
                "UPDATE sqlite_sequence SET seq=2 WHERE name='line_tactic_findings'",
                "INSERT INTO line_tactic_findings(id) VALUES(3)",
            ):
                with self.subTest(damage=damage):
                    db.execute("SAVEPOINT fault")
                    db.execute(damage)
                    with self.assertRaises(ValueError):
                        verify()
                    db.execute("ROLLBACK TO fault")
                    db.execute("RELEASE fault")
            verify()
        self.assertEqual(host.compare_database(self.before, target, 114)["retired_material_games"], 1)
        with closing(sqlite3.connect(target)) as db:
            db.executescript("UPDATE game_tactic_cutoff_repair SET after_job=45 WHERE game_id='old'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in game_tactic_cutoff_repair"):
            host.compare_database(self.before, target, 114)
        with closing(sqlite3.connect(target)) as db:
            db.executescript("UPDATE game_tactic_cutoff_repair SET after_job=17 WHERE game_id='old';"
                             "DELETE FROM simple_tactic_previous_generation WHERE work=4")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in simple_tactic_previous_generation"):
            host.compare_database(self.before, target, 114)
        with closing(sqlite3.connect(target)) as db:
            db.executescript("INSERT INTO simple_tactic_previous_generation VALUES (4,0,1); UPDATE study SET rowid=9")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in study"):
            host.compare_database(self.before, target, 114)


class GamePuzzleMigrationTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.before = Path(directory.name).resolve() / "predecessor.sqlite3"
        self.after = self.before.with_name("trial.sqlite3")
        with closing(sqlite3.connect(self.before)) as db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=112;
                CREATE TABLE metadata(dataset);
                INSERT INTO metadata VALUES('test');
                CREATE TABLE study(active);
                INSERT INTO study VALUES (12);
                CREATE TABLE opening_session_current(singleton,run);
                CREATE TABLE opening_session_run(id,state);
                CREATE TABLE cards(id,kind,answer_version,source_game_id,personal_editable,tactic_captured,retired);
                CREATE TABLE opening_next_study_day(card,version,due_at);
                CREATE TABLE prepared_queue(card_id,opening_due_at);
                CREATE TABLE study_card_action_receipts(request,command,receipt);
                CREATE TABLE study_card_holds(card,until_day);
                CREATE TRIGGER protect_hold BEFORE UPDATE ON study_card_holds BEGIN SELECT raise(ABORT,'kept'); END;
                INSERT INTO study_card_holds VALUES('late',NULL);
                CREATE TABLE learning(card_id,last_at);
                INSERT INTO learning VALUES('late',7);
                CREATE TABLE game_mate_findings(game_id,ply,outcome);
                CREATE TABLE game_puzzle_collection(game,ply,puzzle,version,played_day,found,motif,mate,first_piece,verified_motif);
                INSERT INTO game_puzzle_collection VALUES
                  ('g',0,'played','v',1,1,'Mate in 1',1,'rook','Mate in 1'),
                  ('g',2,'early','v',1,0,'Mate in 2',1,'rook','Mate in 2'),
                  ('g',4,'late','v',1,0,'Mate in 1',1,'rook','Mate in 1'),
                  ('g',6,'win','v',1,0,'Pin',0,'rook','Pin'),
                  ('h',2,'early','v',2,1,'Mate in 2',1,'rook','Mate in 2');
                CREATE INDEX game_puzzle_collection_found ON game_puzzle_collection(found);
                CREATE INDEX game_puzzle_collection_motif_found ON game_puzzle_collection(motif,found);
                CREATE INDEX game_puzzle_collection_piece_found ON game_puzzle_collection(first_piece,found);
                CREATE INDEX game_puzzle_collection_motif_piece_found ON game_puzzle_collection(motif,first_piece,found);
                CREATE TABLE archived_game_puzzle_membership AS SELECT * FROM game_puzzle_collection WHERE 0;
                CREATE TABLE game_puzzle_study_occurrences AS
                  SELECT game,ply,puzzle,version,played_day FROM game_puzzle_collection;
                CREATE TRIGGER withdraw AFTER DELETE ON game_puzzle_collection BEGIN
                  DELETE FROM game_puzzle_study_occurrences WHERE game=old.game AND ply=old.ply;
                END;
                CREATE TABLE game_puzzle_study(puzzle,publication_version,card,owned,alias_puzzle,
                    bound_puzzle,bound_version,publication_current);
                CREATE TABLE game_puzzle_study_intake(puzzle,played_day);
                CREATE TABLE game_puzzle_day(card PRIMARY KEY,played_day);
                INSERT INTO game_puzzle_day VALUES('early',2);
                CREATE TABLE game_review_exercise AS SELECT game,ply,puzzle,version FROM game_puzzle_collection;
                CREATE TABLE lichess_cards AS SELECT DISTINCT puzzle,version,puzzle AS card FROM game_puzzle_collection;
                INSERT INTO cards SELECT card,'tactic',NULL,'g',0,0,0 FROM lichess_cards;
                CREATE TABLE tactics AS SELECT id,'g' AS game_id,0 AS retired FROM cards;
            """)
        host.sqlite_backup(self.before, self.after)

    def test_exact_transition_and_corruption(self):
        with closing(sqlite3.connect(self.after)) as db:
            db.executescript("""
                INSERT INTO archived_game_puzzle_membership SELECT * FROM game_puzzle_collection WHERE found OR ply=4;
                UPDATE game_review_exercise SET puzzle=NULL,version=NULL WHERE game='h' OR ply IN (0,4);
                UPDATE tactics SET retired=1 WHERE id IN ('played','late');
                UPDATE game_puzzle_day SET played_day=1;
                DELETE FROM game_puzzle_collection WHERE found OR ply=4;
                DROP INDEX game_puzzle_collection_found;
                DROP INDEX game_puzzle_collection_motif_found;
                DROP INDEX game_puzzle_collection_piece_found;
                DROP INDEX game_puzzle_collection_motif_piece_found;
                ALTER TABLE game_puzzle_collection DROP COLUMN found;
                CREATE UNIQUE INDEX game_puzzle_single_mate ON game_puzzle_collection(game) WHERE mate=1;
                CREATE INDEX game_mate_first_miss ON game_mate_findings(game_id,ply) WHERE outcome!='played';
                PRAGMA user_version=113;
            """)
        observed = host.compare_database(self.before, self.after, 113)
        self.assertEqual((observed["game_puzzles"], observed["excluded_game_occurrences"]), (2, 3))
        for mutation in ("DELETE FROM study_card_holds", "DELETE FROM learning", "UPDATE tactics SET retired=1",
                         "UPDATE game_puzzle_day SET played_day=2", "UPDATE game_puzzle_collection SET ply=4 WHERE ply=2",
                         "DELETE FROM game_review_exercise", "DELETE FROM archived_game_puzzle_membership",
                         "DROP INDEX game_puzzle_single_mate", "DELETE FROM game_puzzle_study_occurrences"):
            with self.subTest(mutation=mutation):
                broken = self.after.with_name("broken.sqlite3")
                host.sqlite_backup(self.after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, "Retained rows differ"):
                    host.compare_database(self.before, broken, 113)
                broken.unlink()
        with closing(sqlite3.connect(self.after)) as db:
            db.executescript("""
                DROP TRIGGER protect_hold;
                CREATE TRIGGER protect_hold BEFORE UPDATE ON study_card_holds BEGIN SELECT 1; END;
            """)
        with self.assertRaisesRegex(ValueError, "game puzzle schema"):
            host.compare_database(self.before, self.after, 113)

    def test_interruption_requires_exact_checkpoint_and_retained_rows(self):
        with closing(sqlite3.connect(self.after)) as db:
            db.executescript("""
                PRAGMA user_version=113000;
                CREATE TABLE puzzle_cleanup_progress(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),game TEXT NOT NULL,ply INTEGER NOT NULL
             ) STRICT;
                INSERT INTO puzzle_cleanup_progress VALUES(1,'',-1);
            """)
        host.verify_game_puzzle_transition(self.before, self.after, interrupted=True)
        with closing(sqlite3.connect(self.after)) as db, db:
            db.execute("UPDATE puzzle_cleanup_progress SET game='g',ply=2")
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            host.verify_game_puzzle_transition(self.before, self.after, interrupted=True)
        with closing(sqlite3.connect(self.after)) as db, db:
            db.execute("UPDATE puzzle_cleanup_progress SET game='h',ply=2")
        with self.assertRaisesRegex(ValueError, "Retained rows differ"):
            host.verify_game_puzzle_transition(self.before, self.after, interrupted=True)

        with closing(sqlite3.connect(self.after)) as db:
            db.executescript("""
                DROP TABLE puzzle_cleanup_progress;
                CREATE TABLE puzzle_cleanup_progress(singleton,game,ply);
                INSERT INTO puzzle_cleanup_progress VALUES(1,'',-1);
            """)
        with self.assertRaisesRegex(ValueError, "game puzzle schema"):
            host.verify_game_puzzle_transition(self.before, self.after, interrupted=True)

    def test_uuid_alone_cannot_authorize_a_bulk_hold_release(self):
        import json
        import uuid
        request = str(uuid.uuid5(uuid.NAMESPACE_URL, "testlatevcleanup-dec26"))
        command = {"request": request, "dataset": "test", "action": {
            "kind": "remove_tactic", "target": {"card": "late", "version": "puzzle:v"}}}
        with closing(sqlite3.connect(self.before)) as db:
            db.execute("INSERT INTO study_card_action_receipts VALUES(?,?,?)",
                       (request, json.dumps(command), '{"kind":"removed"}'))
            with self.assertRaisesRegex(ValueError, "removal cohort"):
                host.cleanup_receipts(db)


class GameTacticCutoffPreservationTest(unittest.TestCase):
    def test_only_cutoff_predecessor_gets_the_longer_migration_deadline(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            database = root / "trial.sqlite3"
            binary = root / "tempo"
            for schema, timeout in ((108, 120), (109, 900), (110, 120)):
                with self.subTest(schema=schema):
                    with closing(sqlite3.connect(database)) as db:
                        db.execute(f"PRAGMA user_version={schema}")
                    with patch.object(host, "command") as command:
                        host.migrate(binary, database)
                        command.assert_called_once_with(binary, "migrate-games", database, timeout=timeout)

    def test_scope_is_derived_independently_and_flags_are_verified(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                ATTACH ':memory:' AS predecessor;
                CREATE TABLE predecessor.games(id,played_on,occurrence);
                INSERT INTO predecessor.games VALUES
                    ('old','2026.09.01','["2026-08-31",null,"2026-09-01",null]'),
                    ('boundary','2026.09.01','[null,null,null,null]'),
                    ('recent','2026.09.02','[null,null,"2026-09-02",null]'),
                    ('unknown',NULL,'[null,null,null,null]'),
                    ('whitespace',NULL,'["2026-09-01 ",null,null,null]'),
                    ('extended',NULL,'["+10000-01-01",null,null,null]');
                CREATE TABLE game_tactic_cutoff_exclusions(game_id);
                INSERT INTO game_tactic_cutoff_exclusions VALUES ('old'),('unknown');
                CREATE TABLE game_tactic_cutoff_repair(game_id,after_job);
                CREATE TABLE game_tactic_cutoff_retired_seals(job,payload,game_id,detector_version,before_offset,after_offset,observations);
                CREATE TABLE game_tactic_cutoff_revision(singleton,revision);
                INSERT INTO game_tactic_cutoff_revision VALUES (1,0);
                CREATE TABLE simple_game_tactic_work(id,game_id,outcome,cutoff_excluded);
                INSERT INTO simple_game_tactic_work VALUES
                    (1,'old',NULL,1),(2,'old','published',1),(3,'boundary',NULL,0);
                CREATE TABLE game_puzzle_reuse_pending(work,cutoff_excluded);
                INSERT INTO game_puzzle_reuse_pending VALUES (1,1),(3,0);
                CREATE TABLE jobs(id,tactic_detector);
                INSERT INTO jobs VALUES (1,'mate'),(2,NULL);
                CREATE TABLE job_games(job_id,game_id,cutoff_excluded);
                INSERT INTO job_games VALUES (1,'old',1),(2,'old',0),(1,'recent',0);
            """)
            for table in ("capture_qualification", "capture_answer_recheck", "fork_findings",
                          "fork_payoff_recheck", "line_tactic_findings"):
                db.execute(f"CREATE TABLE {table}(game_id,outcome,cutoff_excluded)")
                db.execute(f"INSERT INTO {table} VALUES ('unknown',NULL,1),('recent',NULL,0)")
            evidence = host.verify_game_tactic_cutoff(db)
            self.assertEqual(evidence["excluded_games"], 2)
            self.assertEqual(evidence["excluded_unfinished_work"]["simple_game_tactic_work"], 1)
            db.execute("DROP TABLE temp.expected_cutoff_exclusions")
            db.execute("INSERT INTO game_tactic_cutoff_retired_seals VALUES (1,'fake','old',1,0,1,'[]')")
            with self.assertRaisesRegex(ValueError, "fabricated retired seal"):
                host.verify_game_tactic_cutoff(db)
            db.execute("DELETE FROM game_tactic_cutoff_retired_seals")
            db.execute("DROP TABLE temp.expected_cutoff_exclusions")
            db.execute("UPDATE simple_game_tactic_work SET cutoff_excluded=0 WHERE id=1")
            with self.assertRaisesRegex(ValueError, "Incorrect game tactic cutoff flags"):
                host.verify_game_tactic_cutoff(db)


class ReviewSchedulePreservationTest(unittest.TestCase):
    def test_date_only_migration_and_precise_queue_projection(self):
        with TemporaryDirectory() as directory:
            before = Path(directory) / "before.sqlite3"
            after = Path(directory) / "after.sqlite3"
            with closing(sqlite3.connect(before)) as db, db:
                db.executescript("""
                    PRAGMA application_id=0x544D5032;
                    PRAGMA user_version=107;
                    CREATE TABLE metadata(dataset); INSERT INTO metadata VALUES ('retained');
                    CREATE TABLE study(active); INSERT INTO study VALUES (NULL);
                    CREATE TABLE opening_session_current(singleton,run);
                    CREATE TABLE opening_session_run(id,state);
                    CREATE TABLE cards(id,kind,answer_version);
                    INSERT INTO cards VALUES ('a','opening','v1'),('b','tactic','v1'),('c','tactic','v1');
                    CREATE TABLE opening_learning_revision(card,revision);
                    INSERT INTO opening_learning_revision VALUES ('a',6);
                    CREATE TABLE opening_next_study_day(card,version,due_at);
                    INSERT INTO opening_next_study_day VALUES ('a','v1',86450);
                    CREATE TABLE learning(card_id TEXT PRIMARY KEY,stability REAL,difficulty REAL,last_at INTEGER,due_at INTEGER);
                    INSERT INTO learning VALUES ('a',10,3,100,900000),('b',1,5,100,86500),('c',20,4,100,900000);
                    CREATE TABLE prepared_queue(card_id,kind,due_at,opening_due_at,schedule_version,availability_version,active,reserved,
                        tactic_source,tactic_hold_until);
                    INSERT INTO prepared_queue VALUES ('a','opening',86450,86450,10,1,1,1,NULL,NULL),
                        ('b','tactic',86500,NULL,11,2,1,0,NULL,NULL),('c','tactic',900000,NULL,12,3,1,0,NULL,NULL),
                        ('capture-null','tactic',NULL,NULL,0,20,1,1,'captured',NULL),
                        ('capture-wait','tactic',NULL,NULL,0,21,1,1,'captured',NULL),
                        ('capture-held','tactic',NULL,NULL,0,22,1,1,'captured','tomorrow'),
                        ('capture-inactive','tactic',NULL,NULL,0,23,0,1,'captured',NULL),
                        ('capture-no-pending','tactic',NULL,NULL,0,24,1,0,'captured',NULL),
                        ('capture-stale','tactic',NULL,NULL,0,25,1,1,'captured',NULL),
                        ('capture-wrong-source','tactic',NULL,NULL,0,26,1,1,'games',NULL),
                        ('capture-issued','tactic',NULL,NULL,0,27,1,1,'captured',NULL),
                        ('capture-repair','tactic',NULL,NULL,0,28,1,0,'captured',NULL),
                        ('capture-dual','tactic',NULL,NULL,0,29,1,1,'captured',NULL);
                    CREATE TABLE capture_recall(card_id,after_completion);
                    INSERT INTO capture_recall VALUES ('capture-null',NULL),('capture-wait',1000),
                        ('capture-held',10),('capture-inactive',20),('capture-no-pending',30),
                        ('capture-stale',40),('capture-wrong-source',50),('capture-issued',1000),
                        ('capture-repair',60),('capture-dual',1000);
                    CREATE TABLE study_recent_completion(card,completed);
                    INSERT INTO study_recent_completion VALUES ('other-a',60),('other-b',70),
                        ('other-c',80),('capture-repair',90);
                    CREATE TABLE daily_clock(singleton,current_day,sequence,coverage,due_generation);
                    INSERT INTO daily_clock VALUES (1,'today',30,8,9);
                    CREATE TABLE daily_day(day,due_head,due_coverage,high_water,opening_new_head,tactic_new_head);
                    INSERT INTO daily_day VALUES ('today',8,8,20,4,5),('yesterday',2,7,19,3,4);
                    CREATE TABLE daily_due(day,generation,card_id,ordinal,schedule_version);
                    INSERT INTO daily_due VALUES ('today',8,'a',0,10),('today',8,'b',1,11),
                      ('today',9,'c',0,12),('yesterday',2,'c',0,12);
                    CREATE TABLE daily_due_size(day,generation,remaining);
                    INSERT INTO daily_due_size VALUES ('today',8,2),('today',9,1),('yesterday',2,1);
                    CREATE TABLE daily_new(day,card_id,generation,kind,committed);
                    CREATE TABLE queue_pending(card_id,kind,availability,available_after,accepted_at,
                        obligation,opening_focus,immediate);
                    INSERT INTO queue_pending VALUES ('a','opening',1,0,10,NULL,NULL,0),
                        ('capture-null','tactic',20,0,10,NULL,NULL,0),('capture-wait','tactic',21,0,11,NULL,NULL,0),
                        ('capture-held','tactic',22,0,12,NULL,NULL,0),('capture-inactive','tactic',23,0,13,NULL,NULL,0),
                        ('capture-stale','tactic',24,0,14,NULL,NULL,0),('capture-wrong-source','tactic',26,0,15,NULL,NULL,0),
                        ('capture-dual','tactic',29,0,16,NULL,NULL,0);
                    CREATE TABLE queue_issued(card_id,availability,schedule);
                    INSERT INTO queue_issued VALUES ('c',3,12),('capture-issued',27,0),('capture-dual',29,0);
                    CREATE TABLE study_order_state(singleton,revision,basis,captured_revision,head,required_stage,forecast_stage);
                    INSERT INTO study_order_state VALUES (1,50,50,51,4,2,3);
                """)
            host.sqlite_backup(before, after)
            with closing(sqlite3.connect(after)) as db, db:
                db.executescript("""
                    PRAGMA user_version=108;
                    CREATE TABLE learning_settings(singleton,retention_percent,revision);
                    INSERT INTO learning_settings VALUES (1,97,0);
                    CREATE TABLE review_schedule_rebase(day,sequence);
                    INSERT INTO review_schedule_rebase VALUES ('today',32);
                    CREATE TABLE capture_recall_candidates(card_id TEXT PRIMARY KEY,started_at_completion INTEGER);
                    INSERT INTO capture_recall_candidates VALUES ('capture-null',NULL),('capture-wait',1000),
                        ('capture-repair',60),('capture-dual',1000);
                    INSERT INTO queue_pending VALUES ('capture-repair','tactic',28,0,0,NULL,NULL,0);
                    UPDATE prepared_queue SET reserved=1 WHERE card_id='capture-repair';
                    UPDATE learning SET due_at=172900 WHERE card_id='a';
                    UPDATE learning SET due_at=345700 WHERE card_id='c';
                    UPDATE prepared_queue SET schedule_version=31 WHERE card_id='a';
                    UPDATE prepared_queue SET schedule_version=32,due_at=345700 WHERE card_id='c';
                    UPDATE daily_clock SET sequence=32,coverage=9;
                    UPDATE daily_day SET due_head=NULL,due_coverage=NULL WHERE day='today';
                    DELETE FROM daily_due WHERE day='today' AND card_id IN ('a','c');
                    DELETE FROM daily_due_size WHERE day='today' AND generation=9;
                    UPDATE daily_due_size SET remaining=1 WHERE day='today' AND generation=8;
                    UPDATE study_order_state SET revision=53,basis=NULL,captured_revision=NULL,
                        required_stage=NULL,forecast_stage=NULL;
                """)
            self.assertGreater(host.compare_database(before, after, 108)["predecessor_rows"], 0)
            # A version stamp alone on an older predecessor cannot bypass
            # the schema-108 projection and preference verification.
            older = Path(directory) / "older.sqlite3"
            stamped = Path(directory) / "stamped.sqlite3"
            host.sqlite_backup(before, older)
            with closing(sqlite3.connect(older)) as db, db:
                db.execute("PRAGMA user_version=106")
            host.sqlite_backup(older, stamped)
            with closing(sqlite3.connect(stamped)) as db, db:
                db.execute("PRAGMA user_version=108")
            with self.assertRaisesRegex(ValueError, "requires a qualified schema 107 predecessor"):
                host.compare_database(older, stamped, 108)
            # Earlier targets and same-schema restart comparisons stay available.
            self.assertEqual(host.migration_identity(older, 107)["schema"], 107)
            self.assertGreater(host.compare_database(after, after, 108)["predecessor_rows"], 0)
            mutations = (
                "UPDATE learning SET due_at=due_at+86400 WHERE card_id='a'",
                "UPDATE learning SET stability=11 WHERE card_id='a'",
                "UPDATE learning SET difficulty=2 WHERE card_id='b'",
                "UPDATE learning SET last_at=last_at+1 WHERE card_id='b'",
                "UPDATE opening_learning_revision SET revision=7",
                "UPDATE prepared_queue SET schedule_version=33 WHERE card_id='c'",
                "UPDATE prepared_queue SET due_at=172900 WHERE card_id='a'",
                "UPDATE prepared_queue SET availability_version=20 WHERE card_id='a'",
                "UPDATE daily_clock SET coverage=10",
                "UPDATE daily_day SET high_water=32 WHERE day='today'",
                "DELETE FROM daily_due WHERE day='yesterday'",
                "UPDATE daily_due_size SET remaining=2 WHERE day='today'",
                "UPDATE study_order_state SET revision=54",
                "DELETE FROM queue_issued",
                "DELETE FROM queue_pending",
                "UPDATE learning_settings SET retention_percent=98",
                "UPDATE review_schedule_rebase SET sequence=31",
                "DELETE FROM capture_recall_candidates WHERE card_id='capture-null'",
                "UPDATE capture_recall_candidates SET started_at_completion=999 WHERE card_id='capture-wait'",
                "INSERT INTO capture_recall_candidates VALUES ('capture-held',10)",
                "INSERT INTO capture_recall_candidates VALUES ('capture-inactive',20)",
                "INSERT INTO capture_recall_candidates VALUES ('capture-no-pending',30)",
                "INSERT INTO capture_recall_candidates VALUES ('capture-stale',40)",
                "INSERT INTO capture_recall_candidates VALUES ('capture-wrong-source',50)",
                "INSERT INTO capture_recall_candidates VALUES ('capture-issued',1000)",
                "INSERT INTO capture_recall_candidates VALUES ('unknown',NULL)",
                "DELETE FROM capture_recall_candidates WHERE card_id='capture-repair'",
                "DELETE FROM queue_pending WHERE card_id='capture-repair'",
                "UPDATE queue_pending SET accepted_at=1 WHERE card_id='capture-repair'",
                "UPDATE queue_pending SET available_after=2 WHERE card_id='capture-repair'",
                "UPDATE prepared_queue SET reserved=0 WHERE card_id='capture-repair'",
            )
            for index, mutation in enumerate(mutations):
                with self.subTest(mutation=mutation):
                    broken = Path(directory) / f"broken-{index}.sqlite3"
                    host.sqlite_backup(after, broken)
                    with closing(sqlite3.connect(broken)) as db, db:
                        db.execute(mutation)
                    with self.assertRaisesRegex(ValueError, "Retained rows differ"):
                        host.compare_database(before, broken, 108)
            absent = Path(directory) / "missing-projection.sqlite3"
            host.sqlite_backup(after, absent)
            with closing(sqlite3.connect(absent)) as db, db:
                db.execute("DROP TABLE capture_recall_candidates")
            with self.assertRaisesRegex(ValueError, "capture_recall_candidates is missing"):
                host.compare_database(before, absent, 108)
            # A sole missing reservation fences an otherwise coherent order
            # even when every Learning date already matches the 97% schedule.
            # The addressed marker's own recent completion at 90 must not
            # satisfy its three-other-card wait.
            repair_before = Path(directory) / "repair-only-predecessor.sqlite3"
            repair_after = Path(directory) / "repair-only-staged.sqlite3"
            host.sqlite_backup(before, repair_before)
            with closing(sqlite3.connect(repair_before)) as db, db:
                db.executescript("""
                    UPDATE learning SET due_at=172900 WHERE card_id='a';
                    UPDATE learning SET due_at=345700 WHERE card_id='c';
                    UPDATE prepared_queue SET due_at=345700 WHERE card_id='c';
                    DELETE FROM daily_due WHERE day='today';
                    DELETE FROM daily_due_size WHERE day='today';
                    UPDATE daily_day SET due_head=NULL,due_coverage=NULL WHERE day='today';
                    UPDATE study_order_state SET captured_revision=NULL;
                """)
            host.sqlite_backup(repair_before, repair_after)
            with closing(sqlite3.connect(repair_after)) as db, db:
                db.executescript("""
                    PRAGMA user_version=108;
                    CREATE TABLE learning_settings(singleton,retention_percent,revision);
                    INSERT INTO learning_settings VALUES (1,97,0);
                    CREATE TABLE review_schedule_rebase(day,sequence);
                    INSERT INTO review_schedule_rebase VALUES ('today',30);
                    CREATE TABLE capture_recall_candidates(card_id TEXT PRIMARY KEY,started_at_completion INTEGER);
                    INSERT INTO capture_recall_candidates VALUES ('capture-null',NULL),('capture-wait',1000),
                        ('capture-repair',60),('capture-dual',1000);
                    INSERT INTO queue_pending VALUES ('capture-repair','tactic',28,0,0,NULL,NULL,0);
                    UPDATE prepared_queue SET reserved=1 WHERE card_id='capture-repair';
                    UPDATE daily_clock SET coverage=9;
                    UPDATE study_order_state SET revision=52,basis=NULL,captured_revision=NULL,
                        required_stage=NULL,forecast_stage=NULL;
                """)
            self.assertGreater(host.compare_database(repair_before, repair_after, 108)["predecessor_rows"], 0)
            with closing(sqlite3.connect(repair_after)) as db, db:
                db.execute("UPDATE study_order_state SET revision=51")
            with self.assertRaisesRegex(ValueError, "Retained rows differ in study_order_state"):
                host.compare_database(repair_before, repair_after, 108)
            # A consistent pair of snapshots can still violate the migration
            # precondition. Each mutation leaves the staged candidate projection
            # exact under the membership join alone, which must not authorize it.
            malformed_predecessors = (
                ("UPDATE capture_recall SET after_completion=1000 WHERE card_id='capture-stale'", None),
                ("UPDATE prepared_queue SET reserved=0 WHERE card_id='capture-wait'", None),
                ("UPDATE queue_issued SET availability=26 WHERE card_id='capture-issued'", None),
                ("UPDATE queue_pending SET availability=28 WHERE card_id='capture-dual'",
                 "DELETE FROM capture_recall_candidates WHERE card_id='capture-dual'"),
                ("UPDATE queue_issued SET availability=28 WHERE card_id='capture-dual'", None),
            )
            for index, (mutation, staged_adjustment) in enumerate(malformed_predecessors):
                with self.subTest(precondition=mutation):
                    invalid_before = Path(directory) / f"invalid-predecessor-{index}.sqlite3"
                    invalid_after = Path(directory) / f"invalid-staged-{index}.sqlite3"
                    host.sqlite_backup(before, invalid_before)
                    host.sqlite_backup(after, invalid_after)
                    for path in (invalid_before, invalid_after):
                        with closing(sqlite3.connect(path)) as db, db:
                            db.executescript(mutation)
                    if staged_adjustment:
                        with closing(sqlite3.connect(invalid_after)) as db, db:
                            db.execute(staged_adjustment)
                    with self.assertRaisesRegex(ValueError, "Retained waiting capture confirmation lacks its reservation"):
                        host.compare_database(invalid_before, invalid_after, 108)


class RehearsalShutdownTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        self.identity = {"schema": 28, "dataset": "retained", "active": 12}
        self.installation = host.Installation(self.workspace / "state", self.workspace / "agents")
        self.study_readback = {"retained_attempt": 12, "observed_active_attempt": 12}

    def test_rehearsal_requires_the_disposable_server_to_stop_cleanly(self):
        cases = [
            ("ordinary_stderr", None, None),
            ("no_ack", ValueError, "without acknowledging a clean stop"),
            ("no_readiness", RuntimeError, "did not verify health and retained Study"),
            ("wrong_context", RuntimeError, "did not verify health and retained Study"),
            ("no_retained_study", RuntimeError, "did not verify health and retained Study"),
            ("early_exit", RuntimeError, "exited before readiness .*exit status 0"),
        ]
        for case, exception, message in cases:
            with self.subTest(case=case), ExitStack() as stack:
                child = self.workspace / "server"
                pidfile = self.workspace / "pid"
                child.write_text(f"""#!{sys.executable}
import os, signal, sys
from pathlib import Path

def stop(signum, frame):
    if {case!r} == "ordinary_stderr":
        print("a rejected input contained panicked at", file=sys.stderr)
    if {case!r} != "no_ack":
        print("Tempo stopped cleanly", flush=True)
    sys.exit(0)

signal.signal(signal.SIGTERM, stop)
Path({str(pidfile)!r}).write_text(str(os.getpid()))
if {case!r} == "early_exit":
    sys.exit(0)
print("Tempo at http://127.0.0.1:1", flush=True)
while True:
    signal.pause()
""")
                child.chmod(0o700)
                def api(route, _):
                    if route == "/api/health":
                        return None if case == "no_readiness" else host.HEALTH
                    self.assertEqual(route, "/api/context")
                    return {"dataset": "other" if case == "wrong_context" else self.identity["dataset"]}

                study = None if case == "no_retained_study" else self.study_readback
                wait_for = host.wait_for
                def check_until(probe, message, seconds):
                    timeout = .8 if case in ("no_readiness", "wrong_context", "no_retained_study") else seconds
                    return wait_for(probe, message, timeout)

                mocks = dict(rehearsal_backup={}, sqlite_backup={}, enable_wal={}, migrate={},
                           identity={"return_value": self.identity}, compare_database={"return_value": {}},
                           wait_for={"side_effect": check_until},
                           get_json={"side_effect": api}, observed_study={"return_value": study})
                for name, options in mocks.items():
                    stack.enter_context(patch.object(host, name, **options))
                if exception:
                    with self.assertRaisesRegex(exception, message):
                        host.rehearse(self.installation, child, 28, self.workspace)
                else:
                    self.assertEqual(host.rehearse(self.installation, child, 28, self.workspace), {})
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(pidfile.read_text()), 0)

    def test_schema102_retires_only_the_disposable_cache(self):
        before = self.workspace / "schema101.sqlite3"
        trial = self.workspace / "schema102.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=101;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES(9);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                CREATE TABLE prepared_queue(card_id TEXT,opening_due_at INTEGER);
                CREATE TABLE cards(id TEXT,kind TEXT,answer_version TEXT);
                CREATE TABLE opening_next_study_day(card TEXT,version TEXT,due_at INTEGER);
                CREATE TABLE accepted_receipt(id INTEGER PRIMARY KEY, value TEXT);
                INSERT INTO accepted_receipt VALUES(1,'preserved');
                CREATE TABLE stockfish_cache(sequence INTEGER PRIMARY KEY,digest TEXT,frame TEXT);
                INSERT INTO stockfish_cache VALUES(1,'cached','{}');
            """)
        host.sqlite_backup(before, trial)
        with closing(sqlite3.connect(trial)) as db, db:
            db.execute("PRAGMA user_version=102")
        with self.assertRaisesRegex(ValueError, "retired Stockfish cache remains"):
            host.compare_database(before, trial, 102)
        with closing(sqlite3.connect(trial)) as db, db:
            db.execute("DROP TABLE stockfish_cache")
        result = host.compare_database(before, trial, 102)
        self.assertEqual(result["retired_stockfish_cache_rows"], 1)
        self.assertEqual(result["predecessor_tables"], 8)
        self.assertEqual(result["predecessor_rows"], 3)
        self.assertEqual(result["retained_study_attempt"], 9)
        with closing(sqlite3.connect(trial)) as db, db:
            db.execute("DELETE FROM accepted_receipt")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in accepted_receipt"):
            host.compare_database(before, trial, 102)

    def test_seed_runs_only_for_the_legacy_cache_and_timeout_is_optional(self):
        binary = self.workspace / "tempo"
        before = self.workspace / "stopped-backup.sqlite3"
        trial = self.workspace / "trial.sqlite3"
        with patch.object(host, "command") as command:
            host.seed_stockfish_cache(binary, trial, before, 100, 102)
            host.seed_stockfish_cache(binary, trial, before, 102, 102)
            command.assert_not_called()
            host.seed_stockfish_cache(binary, trial, before, 101, 102)
            command.assert_called_once_with(binary, "seed-stockfish-cache", trial, before, timeout=10)
        timeout = subprocess.TimeoutExpired([binary, "seed-stockfish-cache"], 10)
        with patch.object(host, "command", side_effect=timeout), patch("builtins.print") as report:
            host.seed_stockfish_cache(binary, trial, before, 101, 102)
            self.assertIn("Stockfish cache seed unavailable", report.call_args.args[0])
            self.assertIs(report.call_args.kwargs["file"], sys.stderr)

    def test_fork_payoff_migration_accounts_for_exact_retirement_and_publication(self):
        for predecessor in (50, 51, 56):
            with self.subTest(schema=predecessor):
                self.check_fork_payoff_migration(predecessor)

    def check_fork_payoff_migration(self, predecessor):
        before = self.workspace / f"forks-{predecessor}.sqlite3"
        after = self.workspace / f"forks-{predecessor}-to-57.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
              PRAGMA application_id=1414352946;
              CREATE TABLE metadata(dataset TEXT);
              INSERT INTO metadata VALUES ('retained');
              CREATE TABLE study(active INTEGER);
              INSERT INTO study VALUES (9);
              CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
              CREATE TABLE opening_session_run(id INTEGER,state TEXT,exercise TEXT);
              CREATE TABLE opening_catalog_head(repertoire TEXT,color TEXT);
              CREATE TABLE repertoire_choices(repertoire_id TEXT,color TEXT,example_line TEXT);
              CREATE TABLE opening_reply_job(repertoire TEXT,color TEXT,state TEXT,generation INTEGER);
              CREATE VIEW current_opening_cards AS SELECT id FROM cards WHERE 0;
              CREATE TABLE tactics(id TEXT PRIMARY KEY, game_discovery INTEGER, retired INTEGER);
              INSERT INTO tactics VALUES ('no-payoff',1,0),('proved',1,0),('other',0,0);
              CREATE TABLE cards(id TEXT PRIMARY KEY, fen TEXT, quarantined INTEGER, retired INTEGER,
                                 kind TEXT DEFAULT 'tactic',repertoire_id TEXT,color TEXT);
              INSERT INTO cards(id,fen,quarantined,retired)
                VALUES ('no-payoff','old',0,0),('proved','root',0,0),('other','other',0,0);
              CREATE TABLE attempts(id INTEGER, card_id TEXT);
              INSERT INTO attempts VALUES (9,'no-payoff');
              CREATE TABLE learning(card_id TEXT PRIMARY KEY, schedule INTEGER);
              INSERT INTO learning VALUES ('no-payoff',17),('other',4);
              CREATE TABLE lichess_cards(puzzle TEXT,version TEXT,card TEXT);
              CREATE TABLE lichess_versions(puzzle TEXT,version TEXT,fen TEXT,moves TEXT);
              CREATE TABLE lichess_plays(id INTEGER,puzzle TEXT);
              CREATE TABLE queue_pending(card_id TEXT);
              INSERT INTO queue_pending VALUES ('no-payoff'),('other');
              CREATE TABLE queue_issued(card_id TEXT);
              INSERT INTO queue_issued VALUES ('no-payoff');
              CREATE TABLE prepared_queue(card_id TEXT,active INTEGER,kind TEXT);
              INSERT INTO prepared_queue VALUES ('no-payoff',1,'tactic'),('other',1,'tactic');
              CREATE TABLE daily_clock(tactics INTEGER);
              CREATE TABLE study_order_state(revision INTEGER);
              CREATE TABLE daily_due(card_id TEXT, day TEXT);
              CREATE TABLE daily_due_size(day TEXT, remaining INTEGER);
              INSERT INTO daily_due VALUES ('no-payoff','today'),('other','today');
              INSERT INTO daily_due_size VALUES ('today',2);
              INSERT INTO daily_clock VALUES (6);
              INSERT INTO study_order_state VALUES (8);
              CREATE TRIGGER retire_projection AFTER UPDATE OF retired ON tactics BEGIN
                UPDATE cards SET retired=new.retired WHERE id=new.id;
                UPDATE prepared_queue SET active=0 WHERE card_id=new.id;
                DELETE FROM queue_pending WHERE card_id=new.id;
                DELETE FROM queue_issued WHERE card_id=new.id;
                DELETE FROM daily_due WHERE card_id=new.id;
                UPDATE daily_clock SET tactics=tactics+1;
                UPDATE study_order_state SET revision=revision+1;
              END;
              CREATE TRIGGER release_due AFTER DELETE ON daily_due BEGIN
                UPDATE daily_due_size SET remaining=remaining-1 WHERE day=old.day;
              END;
            """)

            db.execute(f"PRAGMA user_version={predecessor}")
            if predecessor < 52:
                db.executescript("""
                  INSERT INTO cards VALUES ('old-opening','opening',0,0,'opening','saved','white');
                  INSERT INTO opening_reply_job VALUES ('saved','white','saved',1);
                  INSERT INTO prepared_queue VALUES ('old-opening',1,'opening');
                """)

        def migrate(_, database):
            with closing(sqlite3.connect(database)) as db, db:
                if predecessor < 56:
                    db.executescript("""
                      DELETE FROM prepared_queue WHERE card_id='old-opening';
                      ALTER TABLE opening_catalog_head ADD COLUMN study_label TEXT;
                      ALTER TABLE opening_session_run ADD COLUMN issued_repertoire_label TEXT;
                      CREATE TABLE position_notes(card TEXT);
                      CREATE TABLE position_note_receipts(card TEXT);
                    """)
                db.executescript("""
                  PRAGMA user_version=57;
                  ALTER TABLE lichess_versions ADD COLUMN branches TEXT;
                  ALTER TABLE lichess_plays ADD COLUMN branch TEXT;
                  INSERT INTO lichess_cards VALUES ('exercise:proved','1','proved');
                  INSERT INTO lichess_versions
                    VALUES ('exercise:proved','1','root','["a1b1"]','[{"moves":["a1b1"]}]');
                  UPDATE tactics SET retired=1 WHERE id='no-payoff';
                """)

        with patch.object(host, "migrate", migrate):
            witness = host.fork_payoff_expectation("reviewed-binary", before, predecessor, 57)
        host.sqlite_backup(before, after)
        migrate("reviewed-binary", after)
        observed = host.compare_database(before, after, 57, fork_payoffs=witness)
        self.assertEqual(observed["retired_fork_cards"], 1)
        self.assertEqual(observed["published_fork_solutions"], 1)
        self.assertEqual(observed["retained_study_attempt"], 9)
        mutations = [
            ("UPDATE tactics SET retired=1 WHERE id='proved'", "Retired fork cards differ"),
            ("UPDATE tactics SET retired=1 WHERE id='other'", "Retained rows differ"),
            ("DELETE FROM queue_pending WHERE card_id='other'", "Retained rows differ in queue_pending"),
            ("UPDATE learning SET schedule=0 WHERE card_id='no-payoff'", "Retained rows differ in learning"),
            ("UPDATE lichess_versions SET branches='[]'", "Retained rows differ in fork solution"),
            ("UPDATE daily_clock SET tactics=tactics+1", "Retained rows differ in daily_clock"),
        ]
        if predecessor < 52:
            mutations.append(("INSERT INTO prepared_queue VALUES ('old-opening',1,'opening')",
                              "Retained rows differ in prepared_queue"))
        for mutation, failure in mutations:
            with self.subTest(mutation=mutation), TemporaryDirectory() as directory:
                bad = Path(directory).resolve() / "bad.sqlite3"
                host.sqlite_backup(after, bad)
                with closing(sqlite3.connect(bad)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, failure):
                    host.compare_database(before, bad, 57, fork_payoffs=witness)

    def test_game_tactic_feedback_accepts_capture_without_fork_schema_and_rejects_baked_in_drift(self):
        scores = '[{"first_move":"a1a5","score":{"kind":"centipawns","white":90}}]'
        for title in ("Original capture", "Changed capture title", None):
            with self.subTest(title=title), closing(sqlite3.connect(":memory:")) as db:
                db.executescript("""
                  ATTACH ':memory:' AS predecessor;
                  CREATE TABLE predecessor.tactics(id TEXT, game_id TEXT, game_ply INTEGER, retired INTEGER, name TEXT);
                  CREATE TABLE predecessor.cards(id TEXT, fen TEXT, played_move TEXT, title TEXT, quarantined INTEGER, answers TEXT);
                  CREATE TABLE predecessor.capture_qualification(game_id TEXT, ply INTEGER, evidence TEXT, outcome TEXT);
                  INSERT INTO predecessor.tactics VALUES ('capture','game',0,0,'Original capture');
                  INSERT INTO predecessor.cards VALUES ('capture','root','e1e2','Original capture',0,'["a1a5"]');
                  CREATE TABLE game_tactic_feedback(card,fen,best,version,played,depth,scores,targets);
                  CREATE TABLE game_tactic_feedback_pending(card);
                  CREATE TABLE lichess_versions(puzzle,version,fen,moves,branches);
                """)
                db.execute("INSERT INTO predecessor.capture_qualification VALUES ('game',0,json_object('status','evaluated','depth',10,'lines',json(?)),'published')",
                           (scores,))
                row = ("capture", "root", "a1a5", "", "e1e2", 10, scores, "[]")
                if title is None:
                    with self.assertRaisesRegex(ValueError, "accepted unique-best verdict"):
                        host.stage_game_tactic_feedback(db, host.GameTacticExpectation(
                            ("capture",), (), {}, (), (), (), ()))
                    continue
                db.execute("INSERT INTO game_tactic_feedback VALUES (?,?,?,?,?,?,?,?)", row)
                content = ("capture", '{"fen":"root","moves":["a1a5"]}', title, title, '["a1a5"]', 0)
                witness = host.GameTacticExpectation((), (), {}, (row,), (), (content,), ())
                if title == "Original capture":
                    host.stage_game_tactic_feedback(db, witness)
                else:
                    with self.assertRaisesRegex(ValueError, "content differs"):
                        host.stage_game_tactic_feedback(db, witness)

    def test_fork_withdrawal_requires_no_predecessor_payoff_for_the_qualified_root(self):
        for matching_proof in (False, True):
            with self.subTest(matching_proof=matching_proof), closing(sqlite3.connect(":memory:")) as db:
                db.executescript("""
                  ATTACH ':memory:' AS predecessor;
                  CREATE TABLE predecessor.tactics(id,game_id,game_ply,retired,name,game_discovery);
                  CREATE TABLE predecessor.cards(id,fen,played_move,title,quarantined,answers);
                  CREATE TABLE predecessor.fork_findings(game_id,ply,fen,played_move,verified_move,outcome,evidence,roots);
                  CREATE TABLE predecessor.lichess_cards(puzzle,version,card);
                  CREATE TABLE predecessor.lichess_versions(puzzle,version,fen,moves,branches);
                  INSERT INTO predecessor.tactics VALUES ('fork','game',0,0,'Knight fork',1);
                  INSERT INTO predecessor.cards VALUES ('fork','root','e1e2','Knight fork',0,'["b1c3"]');
                  INSERT INTO predecessor.fork_findings VALUES ('game',0,'root','e1e2','b1a3','published',
                      '{"status":"evaluated","engine":"Stockfish","depth":10,"lines":[
                        {"first_move":"b1a3","score":{"kind":"centipawns","white":200}},
                        {"first_move":"b1c3","score":{"kind":"centipawns","white":140}},
                        {"first_move":"e1e2","score":{"kind":"centipawns","white":50}}]}',
                      '[{"movement":"b1a3","piece":"knight","targets":["b5","c4"]}]');
                  INSERT INTO predecessor.lichess_cards VALUES ('exercise:fork','1','fork');
                  CREATE TABLE game_tactic_feedback(card,fen,best,version,played,depth,scores,targets);
                  CREATE TABLE game_tactic_feedback_pending(card);
                  CREATE TABLE lichess_versions(puzzle,version,fen,moves,branches);
                  CREATE TABLE predecessor.missed_captures(game_id,ply);
                """)
                preferred = '{"moves":["b1c3","h8g7","c3d5"],"endings":[]}'
                best = '{"moves":["b1a3","h8g7","a3b5"],"endings":[]}'
                branches = f"[{preferred},{best}]" if matching_proof else f"[{preferred}]"
                db.execute("INSERT INTO predecessor.lichess_versions VALUES ('exercise:fork','1','root',?,?)",
                           ('["b1c3","h8g7","c3d5"]', branches))
                witness = host.GameTacticExpectation(("fork",), (), {}, (), (), (), ())
                if matching_proof:
                    with self.assertRaisesRegex(ValueError, "certified payoff for its qualified root"):
                        host.stage_game_tactic_feedback(db, witness)
                else:
                    host.stage_game_tactic_feedback(db, witness)

    def test_schema52_removes_only_addressed_withdrawn_queue_projections(self):
        before = self.workspace / "schema50.sqlite3"
        published_51 = self.workspace / "schema51.sqlite3"
        after = self.workspace / "schema52.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=50;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (NULL);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                CREATE TABLE cards(id TEXT PRIMARY KEY,kind TEXT,repertoire_id TEXT,color TEXT);
                INSERT INTO cards VALUES
                  ('withdrawn','opening','affected','white'),
                  ('pending','opening','affected','white'),
                  ('issued','opening','affected','white'),
                  ('current','opening','affected','white'),
                  ('inactive','opening','affected','white'),
                  ('other','opening','untouched','white'),
                  ('black','opening','affected','black'),
                  ('no_generation','opening','unpublished','white'),
                  ('pending_job','opening','editing','white'),
                  ('tactic','tactic','affected','white');
                CREATE TABLE opening_reply_job(state TEXT,generation INTEGER,repertoire TEXT,color TEXT);
                INSERT INTO opening_reply_job VALUES ('saved',2,'affected','white'),
                  ('saved',NULL,'unpublished','white'),('pending',3,'editing','white');
                CREATE TABLE current_cards(id TEXT PRIMARY KEY);
                INSERT INTO current_cards VALUES ('current');
                CREATE VIEW current_opening_cards AS SELECT id FROM current_cards;
                CREATE TABLE queue_pending(card_id TEXT PRIMARY KEY);
                INSERT INTO queue_pending VALUES ('pending');
                CREATE TABLE queue_issued(card_id TEXT PRIMARY KEY);
                INSERT INTO queue_issued VALUES ('issued');
                CREATE TABLE prepared_queue(card_id TEXT PRIMARY KEY,kind TEXT,active INTEGER,rank INTEGER);
                INSERT INTO prepared_queue SELECT id,kind,id<>'inactive',100 FROM cards;
            """)
        host.sqlite_backup(before, published_51)
        with closing(sqlite3.connect(published_51)) as db, db:
            db.executescript("""
                PRAGMA user_version=51;
                CREATE TABLE game_better_captures(game_id TEXT,ply INTEGER,movement TEXT);
                INSERT INTO game_better_captures VALUES ('retained_game',5,'e2e4');
            """)
        self.assertGreater(host.compare_database(before, published_51, 51)["predecessor_rows"], 0)
        host.sqlite_backup(published_51, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("PRAGMA user_version=52")
        for predecessor in (before, published_51):
            with self.assertRaisesRegex(ValueError, "Retained rows differ in prepared_queue"):
                host.compare_database(predecessor, after, 52)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("DELETE FROM prepared_queue WHERE card_id='withdrawn'")
        for predecessor in (before, published_51):
            self.assertGreater(host.compare_database(predecessor, after, 52)["predecessor_rows"], 0)

        for retained in ("pending", "issued", "current", "inactive", "other", "black",
                         "no_generation", "pending_job", "tactic"):
            with self.subTest(retained=retained), TemporaryDirectory(dir=self.workspace) as directory:
                broken = Path(directory) / "broken.sqlite3"
                host.sqlite_backup(after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute("DELETE FROM prepared_queue WHERE card_id=?", (retained,))
                with self.assertRaisesRegex(ValueError, "Retained rows differ in prepared_queue"):
                    host.compare_database(published_51, broken, 52)

        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE game_better_captures SET movement='a2a4'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in game_better_captures"):
            host.compare_database(published_51, after, 52)

    def test_schema54_backfills_only_addressed_issued_name(self):
        before = self.workspace / "schema53.sqlite3"
        after = self.workspace / "schema54.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=53;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (NULL);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                INSERT INTO opening_session_current VALUES (1,12);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT,exercise TEXT);
                INSERT INTO opening_session_run VALUES
                  (10,'{"revision":0,"phase":"prompt"}','{"repertoire":"same","color":"white"}'),
                  (12,'{"revision":4,"phase":"prompt"}','{"repertoire":"same","color":"black"}');
                CREATE TABLE repertoire_choices(repertoire_id TEXT,color TEXT,example_line TEXT);
                INSERT INTO repertoire_choices VALUES
                  ('same','white','Other side'),('same','black','Issued Black'),
                  ('oversized','black',CAST(zeroblob(4097) AS TEXT));
                CREATE TABLE opening_catalog_head(repertoire TEXT,color TEXT,generation INTEGER);
                INSERT INTO opening_catalog_head VALUES
                  ('same','white',4),('same','black',6),('oversized','black',3);
            """)
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.executescript("""
                PRAGMA user_version=54;
                ALTER TABLE opening_catalog_head ADD COLUMN study_label TEXT;
                ALTER TABLE opening_session_run ADD COLUMN issued_repertoire_label TEXT;
                UPDATE opening_catalog_head SET study_label='Other side' WHERE color='white';
                UPDATE opening_catalog_head SET study_label='Issued Black'
                  WHERE color='black' AND repertoire='same';
                UPDATE opening_session_run SET issued_repertoire_label='Issued Black' WHERE id=12;
            """)
        result = host.compare_database(before, after, 54)
        self.assertEqual(result["retained_opening_line"], {"run": 12, "revision": 4, "phase": "prompt"})
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE opening_session_run SET issued_repertoire_label='Other side' WHERE id=12")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in issued repertoire labels"):
            host.compare_database(before, after, 54)
        with closing(sqlite3.connect(after)) as db, db:
            db.executescript("""
                UPDATE opening_session_run SET issued_repertoire_label='Issued Black' WHERE id=12;
                UPDATE opening_session_run SET issued_repertoire_label='Other side' WHERE id=10;
            """)
        with self.assertRaisesRegex(ValueError, "Retained rows differ in issued repertoire labels"):
            host.compare_database(before, after, 54)
        with closing(sqlite3.connect(after)) as db, db:
            db.executescript("""
                UPDATE opening_session_run SET issued_repertoire_label=NULL WHERE id=10;
                UPDATE opening_catalog_head SET study_label='extra' WHERE repertoire='oversized';
            """)
        with self.assertRaisesRegex(ValueError, "Retained rows differ in Catalog head Study labels"):
            host.compare_database(before, after, 54)

    def test_fork_hold_preserves_pending_mate_and_capture_work(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                ATTACH ':memory:' AS predecessor;
                CREATE TABLE predecessor.tactics(id,game_id,game_ply,game_discovery,retired);
                INSERT INTO predecessor.tactics VALUES
                    ('ready','g',1,1,0), ('audit','g',2,1,1), ('capture','g',3,1,1),
                    ('retired','g',4,1,1), ('mate','g',5,1,0), ('drift','g',6,1,0);
                CREATE TABLE predecessor.cards(id,retired,quarantined);
                INSERT INTO predecessor.cards
                    SELECT id,CASE WHEN id='drift' THEN 1 ELSE retired END,0 FROM predecessor.tactics;
                CREATE TABLE predecessor.lichess_cards(card,version);
                INSERT INTO predecessor.lichess_cards SELECT id,'2' FROM predecessor.tactics;
                CREATE TABLE predecessor.metadata(dataset);
                INSERT INTO predecessor.metadata VALUES ('saved-dataset');
                CREATE TABLE predecessor.fork_findings(game_id,ply,detector_version,fen,position_id,played_move,roots,outcome);
                INSERT INTO predecessor.fork_findings
                    SELECT game_id,game_ply,1,'fen','position','played','roots','published' FROM predecessor.tactics;
                INSERT INTO predecessor.fork_findings
                    VALUES ('g',7,1,'pending-fen','pending-position','pending-played','pending-roots',NULL);
                CREATE TABLE retained_fork_verdicts(game_id,ply,dataset,detector_version,fen,position_id,
                                                   played_move,roots,outcome);
                INSERT INTO retained_fork_verdicts
                    SELECT game_id,ply,'saved-dataset',1,'fen','position','played','roots','published'
                    FROM predecessor.fork_findings WHERE ply BETWEEN 1 AND 6;
                CREATE TABLE predecessor.game_mate_audit(card,outcome);
                INSERT INTO predecessor.game_mate_audit VALUES
                    ('audit',NULL),('capture','awaiting_capture'),('retired','withdrawn'),('mate','replaced');
                CREATE TABLE predecessor.game_mate_findings(game_id,ply);
                INSERT INTO predecessor.game_mate_findings VALUES ('g',5);
                CREATE TABLE fork_payoff_recheck(game_id,ply,card,version,awaiting_mate,outcome,
                                                learner_mate INTEGER NOT NULL DEFAULT 0,
                                                retry_at,failures,last_error);
                INSERT INTO fork_payoff_recheck VALUES
                    ('g',1,'ready','2',0,NULL,0,0,0,NULL),
                    ('g',2,'audit','2',1,NULL,0,0,0,NULL),
                    ('g',3,'capture','2',1,NULL,0,0,0,NULL);
            """)
            self.assertEqual(host.stage_fork_followup_hold(db, False, False), ('ready',))
            for column, pending, changed in (
                ("awaiting_mate", 1, 0),
                ("learner_mate", 0, 1),
                ("outcome", None, "superseded"),
            ):
                with self.subTest(column=column):
                    db.execute("DROP TABLE temp.fork_followup_hold")
                    update = f"UPDATE fork_payoff_recheck SET {column}=? WHERE card='capture'"
                    db.execute(update, (changed,))
                    with self.assertRaisesRegex(ValueError, "pending fork payoff rechecks"):
                        host.stage_fork_followup_hold(db, False, False)
                    db.execute(update, (pending,))

            db.executescript("""
                DROP TABLE temp.fork_followup_hold;
                UPDATE retained_fork_verdicts SET roots='changed-roots' WHERE ply=1;
            """)
            with self.assertRaisesRegex(ValueError, "retained fork verdicts"):
                host.stage_fork_followup_hold(db, False, False)
            db.executescript("""
                DROP TABLE temp.fork_followup_hold;
                UPDATE retained_fork_verdicts SET roots='roots' WHERE ply=1;
                INSERT INTO retained_fork_verdicts VALUES
                    ('g',7,'saved-dataset',1,'pending-fen','pending-position','pending-played','pending-roots','published');
            """)
            with self.assertRaisesRegex(ValueError, "retained fork verdicts"):
                host.stage_fork_followup_hold(db, False, False)

    def test_schema68_revalidates_only_active_forks_and_preserves_accepted_effects(self):
        before = self.workspace / "schema67.sqlite3"
        after = self.workspace / "schema68.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=67;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (9);
                CREATE TABLE opening_session_current(singleton,run);
                CREATE TABLE opening_session_run(id,state);
                CREATE TABLE attempts(id,card_id,result);
                INSERT INTO attempts VALUES (9,'recheck','accepted');
                CREATE TABLE learning(card_id,due_at);
                INSERT INTO learning VALUES ('recheck',1000);
                CREATE TABLE tactics(id,game_id,game_ply,game_discovery,retired);
                INSERT INTO tactics VALUES ('new','g',1,1,0),('recheck','g',2,1,0),
                    ('pending','g',3,1,1),('mate','g',4,1,0),('quarantined','g',5,1,0);
                CREATE TABLE cards(id,retired,quarantined,kind,answer_version);
                INSERT INTO cards SELECT id,retired,id='quarantined','tactic','old' FROM tactics;
                CREATE TABLE prepared_queue(card_id,active,opening_due_at);
                INSERT INTO prepared_queue SELECT id,NOT (retired OR quarantined),NULL FROM cards;
                CREATE TABLE opening_next_study_day(card,version,due_at);
                CREATE TRIGGER project_retirement AFTER UPDATE OF retired ON tactics BEGIN
                    UPDATE cards SET retired=new.retired WHERE id=new.id;
                    UPDATE prepared_queue SET active=NOT new.retired WHERE card_id=new.id;
                END;
                CREATE TABLE lichess_cards(card,version);
                INSERT INTO lichess_cards SELECT id,'3' FROM tactics;
                CREATE TABLE game_mate_findings(game_id,ply);
                INSERT INTO game_mate_findings VALUES ('g',4);
                CREATE TABLE game_mate_audit(card,outcome);
                CREATE TABLE fork_findings(game_id,ply,detector_version,fen,position_id,played_move,roots,outcome);
                INSERT INTO fork_findings
                    SELECT game_id,game_ply,1,'fen','position','played','roots','published' FROM tactics;
                CREATE TABLE fork_payoff_recheck(game_id,ply,card,version,awaiting_mate,outcome,
                                                learner_mate,retry_at,failures,last_error);
                INSERT INTO fork_payoff_recheck VALUES
                    ('g',2,'recheck','2',0,'published',0,0,0,NULL),
                    ('g',3,'pending','2',0,NULL,0,777,2,'timeout');
            """)
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.executescript("""
                PRAGMA user_version=68;
                ALTER TABLE fork_findings ADD COLUMN learner_mate INTEGER NOT NULL DEFAULT 0;
                CREATE TABLE retained_fork_precedence_verdicts
                    (game_id,ply,dataset,detector_version,fen,position_id,played_move,roots,recheck_version,outcome);
                INSERT INTO retained_fork_precedence_verdicts
                    SELECT game_id,ply,'retained',detector_version,fen,position_id,played_move,roots,
                           CASE WHEN ply=2 THEN '2' END,outcome
                    FROM fork_findings WHERE ply<>3;
                INSERT INTO fork_payoff_recheck VALUES ('g',1,'new','3',0,NULL,0,0,0,NULL);
                UPDATE fork_payoff_recheck SET version='3',outcome=NULL WHERE card='recheck';
                UPDATE tactics SET retired=1 WHERE game_ply IN (1,2);
            """)
        result = host.compare_database(before, after, 68)
        self.assertEqual(result["held_for_fork_capture_precedence"], 2)
        self.assertEqual(result["retained_study_attempt"], 9)

        mutations = (
            ("DELETE FROM fork_payoff_recheck WHERE card='new'", "fork_payoff_recheck"),
            ("UPDATE fork_payoff_recheck SET retry_at=0 WHERE card='pending'", "fork_payoff_recheck"),
            ("UPDATE tactics SET retired=0 WHERE id='recheck'", "tactics"),
            ("UPDATE prepared_queue SET active=1 WHERE card_id='recheck'", "prepared_queue"),
            ("UPDATE retained_fork_precedence_verdicts SET recheck_version=NULL WHERE ply=2",
             "pre-precedence accepted fork verdicts"),
            ("UPDATE attempts SET result='changed'", "attempts"),
            ("UPDATE learning SET due_at=0", "learning"),
        )
        for change, guard in mutations:
            with self.subTest(guard=guard), TemporaryDirectory(dir=self.workspace) as directory:
                broken = Path(directory) / "broken.sqlite3"
                host.sqlite_backup(after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(change)
                with self.assertRaisesRegex(ValueError, f"Retained rows differ in {guard}"):
                    host.compare_database(before, broken, 68)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE fork_findings SET learner_mate=1 WHERE ply=2")
        with self.assertRaisesRegex(ValueError, "fabricated a learner mate verdict"):
            host.compare_database(before, after, 68)

    def test_schema69_releases_only_uncommitted_unscheduled_personal_slots(self):
        before = self.workspace / "schema68.sqlite3"
        after = self.workspace / "schema69.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=68;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (9);
                CREATE TABLE opening_session_current(singleton,run);
                CREATE TABLE opening_session_run(id,state);
                CREATE TABLE attempts(id,card_id,result);
                INSERT INTO attempts VALUES (9,'learned-game','accepted');
                CREATE TABLE learning(card_id,due_at);
                INSERT INTO learning VALUES ('learned-game',1000);
                CREATE TABLE tactic_capture_receipts(card_id,reply);
                INSERT INTO tactic_capture_receipts VALUES ('capture','accepted');
                CREATE TABLE opening_next_study_day(card,version,due_at);
                CREATE TABLE cards(id,kind,answer_version);
                CREATE TABLE prepared_queue(card_id,tactic_source,due_at,opening_due_at);
                INSERT INTO prepared_queue VALUES
                    ('capture','captured',NULL,NULL),('waiting-game','games',NULL,NULL),
                    ('charged-game','games',NULL,NULL),('learned-game','games',1000,NULL),
                    ('ordinary',NULL,NULL,NULL),('past-capture','captured',NULL,NULL);
                INSERT INTO cards SELECT card_id,'tactic','old' FROM prepared_queue;
                CREATE TABLE daily_clock(singleton,tactics,current_day);
                INSERT INTO daily_clock VALUES (1,20,'today');
                CREATE TABLE daily_day(day,opening_new_head,tactic_new_head,tactic_charged);
                INSERT INTO daily_day VALUES ('today',15,12,1),('past',1,2,0);
                CREATE TABLE daily_new(day,kind,generation,card_id,committed,waiting);
                INSERT INTO daily_new VALUES
                    ('today','tactic',12,'capture',0,0),('today','tactic',12,'waiting-game',0,1),
                    ('today','tactic',12,'charged-game',1,0),('today','tactic',12,'learned-game',0,0),
                    ('today','tactic',12,'ordinary',0,0),('past','tactic',2,'past-capture',0,0);
                CREATE TABLE daily_new_size(day,kind,generation,total,ready);
                INSERT INTO daily_new_size VALUES ('today','tactic',12,4,3),('past','tactic',2,1,1);
                CREATE TABLE study_order_state(singleton,revision,basis,captured_revision);
                INSERT INTO study_order_state VALUES (1,7,7,8);
                CREATE TABLE study_order_entry(generation,ordinal,card);
                INSERT INTO study_order_entry VALUES (4,0,'ordinary'),(4,1,'capture');
            """)
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.executescript("""
                PRAGMA user_version=69;
                ALTER TABLE daily_clock ADD COLUMN personal_tactics INTEGER NOT NULL DEFAULT 0;
                ALTER TABLE study_order_entry ADD COLUMN affects_kind_order INTEGER NOT NULL DEFAULT 1;
                DELETE FROM daily_new WHERE card_id IN ('capture','waiting-game','past-capture');
                UPDATE daily_new_size SET total=2,ready=2 WHERE day='today';
                UPDATE daily_new_size SET total=0,ready=0 WHERE day='past';
                UPDATE daily_clock SET tactics=21;
                UPDATE study_order_state SET revision=9;
            """)
        result = host.compare_database(before, after, 69)
        self.assertEqual(result["retained_study_attempt"], 9)

        mutations = (
            ("DELETE FROM daily_new WHERE card_id='charged-game'", "Retained rows differ in daily_new"),
            ("DELETE FROM daily_new WHERE card_id='learned-game'", "Retained rows differ in daily_new"),
            ("DELETE FROM daily_new WHERE card_id='ordinary'", "Retained rows differ in daily_new"),
            ("UPDATE daily_new_size SET ready=1 WHERE day='past'", "Retained rows differ in daily_new_size"),
            ("UPDATE study_order_state SET revision=8", "Retained rows differ in study_order_state"),
            ("UPDATE daily_clock SET tactics=22", "Retained rows differ in daily_clock"),
            ("UPDATE daily_clock SET personal_tactics=1", "Invalid initial personal_tactics"),
            ("UPDATE study_order_entry SET affects_kind_order=0 WHERE card='capture'",
             "Invalid initial affects_kind_order"),
            ("UPDATE learning SET due_at=0", "Retained rows differ in learning"),
            ("DELETE FROM tactic_capture_receipts", "Retained rows differ in tactic_capture_receipts"),
            ("UPDATE daily_day SET tactic_charged=0", "Retained rows differ in daily_day"),
        )
        for idx, (change, guard) in enumerate(mutations):
            with self.subTest(change=change):
                broken = self.workspace / f"broken-{idx}.sqlite3"
                host.sqlite_backup(after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(change)
                with self.assertRaisesRegex(ValueError, guard):
                    host.compare_database(before, broken, 69)

    def test_schema70_preserves_learning_and_fences_only_affected_game_plans(self):
        before = self.workspace / "schema69.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=69;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (9);
                CREATE TABLE opening_session_current(singleton,run);
                CREATE TABLE opening_session_run(id,state);
                CREATE TABLE opening_next_study_day(card,version,due_at);
                CREATE TABLE games(id PRIMARY KEY,played_on,occurrence);
                INSERT INTO games VALUES
                    ('utc','1999.01.01','["2024-02-29",null,"2024-02-28"]'),
                    ('date','1999.01.01','[null,null,"2024-03-01"]'),
                    ('display','2024.3.2','invalid-json'),
                    ('extended','-0001-3-2','[null,null,null]'),
                    ('ambiguous','2024.03.02','["2024-03-??",null,"2024-03-01"]'),
                    ('invalid','2023.02.29','[null,null,null]'),
                    ('undated',NULL,'[null,null,null]');
                CREATE TABLE cards(id PRIMARY KEY,kind,answer_version,source_game_id,source_ply);
                INSERT INTO cards
                    SELECT id,'tactic','old',id,4 FROM games;
                INSERT INTO cards VALUES ('missing','tactic','old','missing-game',4),
                    ('capture','tactic','old','utc',NULL),('opening','opening','old','utc',4);
                CREATE TABLE prepared_queue(card_id PRIMARY KEY,kind,tactic_source,active,reserved,
                    due_at,opening_due_at,availability_version,schedule_version);
                INSERT INTO prepared_queue VALUES
                    ('utc','tactic','games',1,1,1000,NULL,5,17),
                    ('date','tactic','games',1,0,1000,NULL,6,18),
                    ('display','tactic','games',0,0,1000,NULL,7,19),
                    ('undated','tactic','games',1,0,1000,NULL,8,20),
                    ('capture','tactic','captured',1,0,1000,NULL,9,21),
                    ('opening','opening',NULL,1,0,1000,NULL,10,22);
                CREATE TABLE daily_clock(singleton,current_day,coverage,tactics);
                INSERT INTO daily_clock VALUES (1,'today',15,20);
                CREATE TABLE daily_day(day PRIMARY KEY,due_head,due_coverage,tactic_charged,
                    opening_new_head,tactic_new_head);
                INSERT INTO daily_day VALUES ('today',15,15,1,10,11),('past',7,8,0,7,8);
                CREATE TABLE study_order_state(singleton,revision,basis,captured_revision);
                INSERT INTO study_order_state VALUES (1,7,7,8);
                CREATE TABLE attempts(id,card_id,result);
                INSERT INTO attempts VALUES (9,'utc','accepted');
                CREATE TABLE learning(card_id,due_at);
                INSERT INTO learning VALUES ('utc',1000);
                CREATE TABLE queue_issued(card_id,schedule_version,obligation);
                INSERT INTO queue_issued VALUES ('utc',17,12);
                CREATE TABLE tactic_capture_receipts(card_id,reply);
                INSERT INTO tactic_capture_receipts VALUES ('capture','accepted');
            """)

        cases = (
            ("backfill", "", 17, 9, True),
            ("undated-fallback", "UPDATE prepared_queue SET active=0 WHERE card_id IN ('utc','date')",
             15, 9, True),
            ("reserved-undated", """UPDATE prepared_queue SET active=(card_id='undated'),reserved=1
                                      WHERE tactic_source='games'""", 15, 7, False),
            ("unseen-only", """UPDATE prepared_queue SET active=(card_id='undated'),due_at=NULL
                                WHERE tactic_source='games'""", 15, 8, False),
            ("stale-order", "UPDATE study_order_state SET basis=6", 17, 7, True),
            ("dated-reservation-only", """UPDATE prepared_queue SET active=(card_id='utc')
                                           WHERE tactic_source='games'""", 16, 9, True),
        )
        for name, change, coverage, revision, clear_due in cases:
            with self.subTest(name=name):
                predecessor = self.workspace / f"{name}-before.sqlite3"
                after = self.workspace / f"{name}-after.sqlite3"
                host.sqlite_backup(before, predecessor)
                with closing(sqlite3.connect(predecessor)) as db, db:
                    db.executescript(change)
                host.sqlite_backup(predecessor, after)
                with closing(sqlite3.connect(after)) as db, db:
                    db.executescript("""
                        PRAGMA user_version=70;
                        CREATE TABLE game_puzzle_day(card PRIMARY KEY,played_day);
                        INSERT INTO game_puzzle_day VALUES ('utc','2024-02-29'),('date','2024-03-01'),
                            ('display','2024-03-02'),('extended','-0001-03-02'),('ambiguous',NULL),
                            ('invalid',NULL),('undated',NULL),('missing',NULL);
                        ALTER TABLE prepared_queue ADD COLUMN game_played_day TEXT;
                        UPDATE prepared_queue SET game_played_day=(
                            SELECT played_day FROM game_puzzle_day WHERE card=card_id);
                    """)
                    db.execute("UPDATE daily_clock SET coverage=?", (coverage,))
                    db.execute("UPDATE study_order_state SET revision=?", (revision,))
                    if clear_due:
                        db.execute("UPDATE daily_day SET due_head=NULL,due_coverage=NULL WHERE day='today'")
                self.assertEqual(host.compare_database(predecessor, after, 70)["retained_study_attempt"], 9)

        mutations = (
            ("UPDATE game_puzzle_day SET played_day='2024-03-01' WHERE card='ambiguous'", "game_puzzle_day"),
            ("UPDATE game_puzzle_day SET played_day='2024-02-28' WHERE card='utc'", "game_puzzle_day"),
            ("INSERT INTO game_puzzle_day VALUES ('capture',NULL)", "game_puzzle_day"),
            ("DELETE FROM game_puzzle_day WHERE card='missing'", "game_puzzle_day"),
            ("UPDATE prepared_queue SET game_played_day='2024-03-02' WHERE card_id='capture'", "prepared game day"),
            ("UPDATE prepared_queue SET game_played_day=NULL WHERE card_id='display'", "prepared game day"),
            ("UPDATE prepared_queue SET availability_version=0 WHERE card_id='utc'", "prepared_queue"),
            ("UPDATE daily_clock SET coverage=16", "daily_clock"),
            ("UPDATE daily_clock SET tactics=21", "daily_clock"),
            ("UPDATE daily_day SET due_coverage=15 WHERE day='today'", "daily_day"),
            ("UPDATE daily_day SET due_head=15 WHERE day='today'", "daily_day"),
            ("UPDATE daily_day SET due_head=NULL WHERE day='past'", "daily_day"),
            ("UPDATE study_order_state SET revision=8", "study_order_state"),
            ("UPDATE study_order_state SET revision=10", "study_order_state"),
            ("UPDATE learning SET due_at=0", "learning"),
            ("UPDATE queue_issued SET obligation=0", "queue_issued"),
            ("DELETE FROM tactic_capture_receipts", "tactic_capture_receipts"),
        )
        before = self.workspace / "backfill-before.sqlite3"
        after = self.workspace / "backfill-after.sqlite3"
        for idx, (change, guard) in enumerate(mutations):
            with self.subTest(change=change):
                broken = self.workspace / f"schema70-broken-{idx}.sqlite3"
                host.sqlite_backup(after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(change)
                with self.assertRaisesRegex(ValueError, f"Retained rows differ in {guard}"):
                    host.compare_database(before, broken, 70)

        for schema in (68, 69):
            with self.subTest(predecessor=schema, target=74):
                predecessor = self.workspace / f"combined-{schema}-before.sqlite3"
                trial = self.workspace / f"combined-{schema}-after.sqlite3"
                host.sqlite_backup(before, predecessor)
                host.sqlite_backup(after, trial)
                for path in (predecessor, trial):
                    with closing(sqlite3.connect(path)) as db, db:
                        db.execute("ALTER TABLE study_order_state ADD authored_prefix_ready INTEGER DEFAULT 1")
                        db.execute("CREATE TABLE study_order_entry(card TEXT)")
                        if schema == 68:
                            db.execute("UPDATE prepared_queue SET due_at=NULL WHERE card_id='date'")
                with closing(sqlite3.connect(predecessor)) as db, db:
                    db.execute(f"PRAGMA user_version={schema}")
                with closing(sqlite3.connect(trial)) as db, db:
                    db.execute("PRAGMA user_version=74")
                    if schema == 68:
                        db.execute("ALTER TABLE daily_clock ADD personal_tactics INTEGER DEFAULT 0")
                        db.execute("ALTER TABLE study_order_entry ADD affects_kind_order INTEGER DEFAULT 1")
                        db.execute("UPDATE daily_clock SET tactics=21,coverage=16")
                    db.execute("UPDATE study_order_state SET revision=10,basis=NULL,captured_revision=NULL")
                self.assertEqual(host.compare_database(predecessor, trial, 74)["retained_study_attempt"], 9)

                for change, table in (
                    ("UPDATE study_order_state SET revision=8", "study_order_state"),
                    ("UPDATE study_order_state SET revision=9,basis=7,captured_revision=8", "study_order_state"),
                    ("UPDATE study_order_state SET revision=11", "study_order_state"),
                    ("UPDATE daily_clock SET coverage=15", "daily_clock"),
                    ("UPDATE daily_day SET due_head=15,due_coverage=15 WHERE day='today'", "daily_day"),
                    ("DELETE FROM game_puzzle_day", "game_puzzle_day"),
                ):
                    with self.subTest(change=change):
                        broken = self.workspace / "combined-broken.sqlite3"
                        broken.unlink(missing_ok=True)
                        host.sqlite_backup(trial, broken)
                        with closing(sqlite3.connect(broken)) as db, db:
                            db.execute(change)
                        with self.assertRaisesRegex(ValueError, f"Retained rows differ in {table}"):
                            host.compare_database(predecessor, broken, 74)

    def test_schema77_preserves_work_while_fencing_opening_readiness(self):
        for schema in (73, 74, 75, 76):
            with self.subTest(schema=schema):
                before = self.workspace / f"canonical-{schema}-before.sqlite3"
                after = self.workspace / f"canonical-{schema}-after.sqlite3"
                with closing(sqlite3.connect(before)) as db, db:
                    db.executescript(f"""
                        PRAGMA application_id=1414352946;
                        PRAGMA user_version={schema};
                        CREATE TABLE metadata(dataset TEXT);
                        INSERT INTO metadata VALUES ('retained');
                        CREATE TABLE study(active INTEGER);
                        INSERT INTO study VALUES (9);
                        CREATE TABLE opening_session_current(singleton,run);
                        CREATE TABLE opening_session_run(id,state);
                        CREATE TABLE cards(id,kind,answer_version);
                        CREATE TABLE opening_next_study_day(card,version,due_at);
                        CREATE TABLE prepared_queue(card_id,opening_due_at);
                        CREATE TABLE daily_clock(openings, authoring, tactics);
                        INSERT INTO daily_clock VALUES (3,4,5);
                        CREATE TABLE study_order_state(singleton,revision,authored_prefix_ready,
                            basis,captured_revision);
                        INSERT INTO study_order_state VALUES (1,7,1,7,NULL);
                        CREATE TABLE openings(id,repertoire_id,route,canonical_route,alias_of,draft_payload);
                        INSERT INTO openings VALUES (1,'existing','original',NULL,NULL,0),
                            (2,'first-revision','original',printf('%32769s',' '),NULL,0),
                            (3,'healthy','original','canonical',NULL,0);
                        CREATE TABLE opening_catalog_head(repertoire,color,generation);
                        INSERT INTO opening_catalog_head VALUES ('existing','white',1),
                            ('first-revision','white',2),('healthy','white',3);
                        CREATE TABLE opening_catalog_line(repertoire,color,generation,line,drill_root,drill_path);
                        INSERT INTO opening_catalog_line VALUES ('existing','white',1,1,'start','null-route'),
                            ('first-revision','white',2,2,'start','oversized-route'),
                            ('healthy','white',3,3,'start','canonical-route'),
                            ('first-revision','white',4,2,'start','staged-oversized-route');
                        CREATE TABLE opening_line_label(line);
                        CREATE TABLE opening_catalog_route_label(line,generation);
                        CREATE TABLE opening_catalog_publication(generation);
                        CREATE VIEW active_opening_routes AS
                            SELECT id,repertoire_id,coalesce(canonical_route,route) AS route,
                                   'white' AS color,'Saved line' AS name,2 AS start_at,0 AS archived
                            FROM openings;
                        CREATE VIEW authored_openings AS SELECT * FROM active_opening_routes;
                        CREATE VIEW saved_opening_versions AS SELECT * FROM active_opening_routes;
                        CREATE VIEW published_opening_payloads AS
                            SELECT id,repertoire_id,color,name,start_at,route AS canonical_route
                            FROM active_opening_routes;
                        CREATE TABLE opening_line_revision(repertoire,revision);
                        INSERT INTO opening_line_revision VALUES ('existing',10),('healthy',25);
                        CREATE TABLE opening_study_branch_basis(source,ready);
                        INSERT INTO opening_study_branch_basis VALUES (20,20);
                        CREATE TABLE queue_issued(card_id,obligation);
                        INSERT INTO queue_issued VALUES ('opening',11);
                    """)
                    if schema >= 75:
                        db.executescript("""
                            CREATE TABLE opening_study_focus(request,day,repertoire,color,line,active);
                            INSERT INTO opening_study_focus
                            VALUES ('focus','2026-12-01','existing','white',1,1);
                            CREATE TABLE study_add_new(request,outcome,opening_focus);
                            INSERT INTO study_add_new VALUES ('addition',1,'focus');
                            CREATE TABLE queue_pending(card_id,obligation,opening_focus);
                            INSERT INTO queue_pending VALUES ('next',12,'focus');
                            ALTER TABLE queue_issued ADD COLUMN opening_focus;
                            UPDATE queue_issued SET opening_focus='focus';
                        """)
                host.sqlite_backup(before, after)
                with closing(sqlite3.connect(after)) as db, db:
                    db.executescript("""
                        PRAGMA user_version=77;
                        DROP VIEW active_opening_routes;
                        CREATE VIEW active_opening_routes AS SELECT id,repertoire_id,canonical_route AS route,
                            'white' AS color,'Saved line' AS name,2 AS start_at,0 AS archived
                            FROM openings;
                        UPDATE opening_catalog_line SET drill_root=NULL,drill_path=NULL WHERE line IN (1,2);
                    """)
                    db.execute("UPDATE daily_clock SET openings=6, authoring=7")
                    db.execute("UPDATE opening_line_revision SET revision=11 WHERE repertoire='existing'")
                    db.execute("INSERT INTO opening_line_revision VALUES ('first-revision',1)")
                    db.execute("UPDATE opening_study_branch_basis SET source=22")
                    db.execute("UPDATE study_order_state SET revision=8,basis=NULL")
                self.assertEqual(host.compare_database(before, after, 77)["retained_study_attempt"], 9)
                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("UPDATE opening_catalog_line SET drill_root='start' WHERE generation=4")
                with self.assertRaisesRegex(ValueError, "Retained rows differ in opening_catalog_line"):
                    host.compare_database(before, after, 77)
                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("UPDATE opening_catalog_line SET drill_root=NULL WHERE generation=4")
                if schema >= 75:
                    with closing(sqlite3.connect(after)) as db, db:
                        db.execute("UPDATE queue_issued SET opening_focus=NULL")
                    with self.assertRaisesRegex(ValueError, "Retained rows differ in queue_issued"):
                        host.compare_database(before, after, 77)
                    with closing(sqlite3.connect(after)) as db, db:
                        db.execute("UPDATE queue_issued SET opening_focus='focus'")
                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("UPDATE daily_clock SET openings=3")
                with self.assertRaisesRegex(ValueError, "Retained rows differ in daily_clock"):
                    host.compare_database(before, after, 77)
                with closing(sqlite3.connect(after)) as db, db:
                    db.executescript("""
                        UPDATE daily_clock SET openings=6,authoring=7;
                        DROP VIEW saved_opening_versions;
                        CREATE VIEW saved_opening_versions AS SELECT * FROM active_opening_routes WHERE 0;
                    """)
                with self.assertRaisesRegex(ValueError, "Retained rows differ in saved_opening_versions"):
                    host.compare_database(before, after, 77)
                with closing(sqlite3.connect(after)) as db, db:
                    db.executescript("""
                        DROP VIEW saved_opening_versions;
                        CREATE VIEW saved_opening_versions AS SELECT * FROM active_opening_routes;
                        UPDATE daily_clock SET openings=4,authoring=5;
                        UPDATE opening_study_branch_basis SET source=20;
                        UPDATE opening_line_revision SET revision=10 WHERE repertoire='existing';
                        DELETE FROM opening_line_revision WHERE repertoire='first-revision';
                        DROP VIEW active_opening_routes;
                        CREATE VIEW active_opening_routes AS
                            SELECT id,repertoire_id,coalesce(canonical_route,route) AS route,
                                   'white' AS color,'Saved line' AS name,2 AS start_at,0 AS archived
                            FROM openings;
                    """)
                with self.assertRaisesRegex(ValueError, "Retained rows differ in active_opening_routes"):
                    host.compare_database(before, after, 77)

    def test_study_order_migrations_fence_only_prepared_order_tokens(self):
        cases = (
            (73, 74, 1, 7, 8, (8, None, None)),
            (73, 74, 1, 6, None, (8, None, None)),
            (72, 74, 1, None, 6, (8, None, None)),
            (73, 74, 1, None, None, (7, None, None)),
            (73, 74, 0, 7, 8, (7, 7, 8)),
            (74, 74, 1, 7, 8, (7, 7, 8)),
            (82, 84, 1, 7, 8, (8, None, None)),
            (82, 84, 1, None, None, (7, None, None)),
            (84, 84, 1, 7, 8, (7, 7, 8)),
        )
        for index, (schema, target, ready, basis, captured, expected) in enumerate(cases):
            with self.subTest(schema=schema, target=target, ready=ready, basis=basis, captured=captured):
                before = self.workspace / f"order-{index}-before.sqlite3"
                after = self.workspace / f"order-{index}-after.sqlite3"
                with closing(sqlite3.connect(before)) as db, db:
                    db.executescript(f"""
                        PRAGMA application_id=1414352946;
                        PRAGMA user_version={schema};
                        CREATE TABLE metadata(dataset TEXT);
                        INSERT INTO metadata VALUES ('retained');
                        CREATE TABLE study(active INTEGER);
                        INSERT INTO study VALUES (9);
                        CREATE TABLE opening_session_current(singleton,run);
                        INSERT INTO opening_session_current VALUES (1,12);
                        CREATE TABLE opening_session_run(id,state);
                        INSERT INTO opening_session_run VALUES (12,'{{"revision":3,"phase":"prompt"}}');
                        CREATE TABLE cards(id,kind,answer_version);
                        CREATE TABLE opening_next_study_day(card,version,due_at);
                        CREATE TABLE prepared_queue(card_id,opening_due_at);
                        CREATE TABLE study_order_state(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                            revision INTEGER,authored_prefix_ready INTEGER,basis INTEGER,
                            captured_revision INTEGER,head INTEGER,cursor INTEGER);
                        CREATE TABLE study_order_entry(generation,ordinal,card);
                        INSERT INTO study_order_entry VALUES (8,0,'opening');
                        CREATE TABLE queue_issued(card_id,obligation);
                        INSERT INTO queue_issued VALUES ('opening',7);
                        CREATE TABLE learning(card_id,due_at);
                        INSERT INTO learning VALUES ('opening',1000);
                        CREATE TABLE opening_session_receipt(run,reply);
                        INSERT INTO opening_session_receipt VALUES (12,'accepted');
                    """)
                    db.execute("INSERT INTO study_order_state VALUES (1,7,?,?,?,8,2)",
                               (ready, basis, captured))
                host.sqlite_backup(before, after)
                with closing(sqlite3.connect(after)) as db, db:
                    db.execute(f"PRAGMA user_version={target}")
                    db.execute("UPDATE study_order_state SET revision=?,basis=?,captured_revision=?",
                               expected)
                    if schema < 84 <= target:
                        db.execute("CREATE TABLE study_order_route_defer(day,card,availability,schedule)")
                        db.execute("CREATE TABLE study_order_witness_progress(singleton,generation)")
                self.assertEqual(host.compare_database(before, after, target)["retained_study_attempt"], 9)

        # Keep the exact compared migration and introduce one unexpected effect at a time.
        before = self.workspace / "order-0-before.sqlite3"
        after = self.workspace / "order-0-after.sqlite3"
        mutations = (
            ("UPDATE study_order_state SET revision=7", "study_order_state"),
            ("UPDATE study_order_state SET revision=9", "study_order_state"),
            ("UPDATE study_order_state SET basis=7", "study_order_state"),
            ("UPDATE study_order_state SET captured_revision=8", "study_order_state"),
            ("UPDATE study_order_state SET authored_prefix_ready=0", "study_order_state"),
            ("UPDATE study_order_state SET cursor=0", "study_order_state"),
            ("DELETE FROM study_order_entry", "study_order_entry"),
            ("UPDATE queue_issued SET obligation=0", "queue_issued"),
            ("UPDATE learning SET due_at=0", "learning"),
            ("DELETE FROM opening_session_receipt", "opening_session_receipt"),
        )
        broken = self.workspace / "order-broken.sqlite3"
        for change, table in mutations:
            with self.subTest(change=change):
                broken.unlink(missing_ok=True)
                host.sqlite_backup(after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(change)
                with self.assertRaisesRegex(ValueError, f"Retained rows differ in {table}"):
                    host.compare_database(before, broken, 74)

        for change, reason in (
            ("DROP TABLE study_order_route_defer", "study_order_route_defer is missing"),
            ("INSERT INTO study_order_route_defer VALUES ('today','opening',1,1)",
             "study_order_route_defer has rows before startup"),
            ("DROP TABLE study_order_witness_progress", "study_order_witness_progress is missing"),
            ("INSERT INTO study_order_witness_progress VALUES (1,9)",
             "study_order_witness_progress has rows before startup"),
        ):
            with self.subTest(change=change):
                broken.unlink(missing_ok=True)
                host.sqlite_backup(self.workspace / "order-6-after.sqlite3", broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(change)
                with self.assertRaisesRegex(ValueError, reason):
                    host.compare_database(self.workspace / "order-6-before.sqlite3", broken, 84)

    def test_schema89_rehearsal_fences_only_unissued_opening_orders(self):
        cases = (
            ("ordinary", 88, 2, [(4, 2, "opening")], (7, None, None, None, None)),
            ("game", 88, 4, [(4, -1, "opening")], (7, None, None, None, None)),
            ("outside", 88, 2, [(4, 1, "opening"), (4, 2, "tactic"), (4, 4, "opening"),
                                 (3, -1, "opening"), (3, 2, "opening")], (7, 7, 8, 9, 10)),
            ("legacy-opening", 82, 2, [(4, 2, "opening")], (7, None, None, None, None)),
            ("legacy-tactic", 82, 2, [(4, 2, "tactic")], (8, None, None, 9, 10)),
        )
        for case, predecessor, cursor, entries, expected in cases:
            with self.subTest(case=case):
                before = self.workspace / f"order89-{case}-before.sqlite3"
                after = self.workspace / f"order89-{case}-after.sqlite3"
                with closing(sqlite3.connect(before)) as db, db:
                    db.executescript(f"""
                        PRAGMA application_id=1414352946;
                        PRAGMA user_version={predecessor};
                        CREATE TABLE metadata(dataset TEXT);
                        INSERT INTO metadata VALUES ('retained');
                        CREATE TABLE study(active INTEGER);
                        INSERT INTO study VALUES (9);
                        CREATE TABLE opening_session_current(singleton,run);
                        INSERT INTO opening_session_current VALUES (1,12);
                        CREATE TABLE opening_session_run(id,state);
                        INSERT INTO opening_session_run VALUES (12,'{{"revision":3,"phase":"accepted"}}');
                        CREATE TABLE opening_session_receipt(run,reply);
                        INSERT INTO opening_session_receipt VALUES (12,'accepted');
                        CREATE TABLE cards(id,kind,answer_version);
                        CREATE TABLE opening_next_study_day(card,version,due_at);
                        CREATE TABLE prepared_queue(card_id,opening_due_at);
                        CREATE TABLE study_order_state(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                            revision,basis,captured_revision,required_stage,forecast_stage,head,cursor,size);
                        CREATE TABLE study_order_entry(generation,ordinal,kind,PRIMARY KEY(generation,ordinal));
                        CREATE TABLE queue_opening_pass(singleton,day,work,plan,cursor);
                        INSERT INTO queue_opening_pass VALUES (1,'today',4,'retained-plan',2);
                        CREATE TABLE queue_issued(work,card_id,obligation);
                        INSERT INTO queue_issued VALUES (4,'opening',7);
                        CREATE TABLE learning(card_id,due_at);
                        INSERT INTO learning VALUES ('opening',1000);
                    """)
                    db.execute("INSERT INTO study_order_state VALUES (1,7,7,8,9,10,4,?,4)", (cursor,))
                    db.executemany("INSERT INTO study_order_entry VALUES (?,?,?)", entries)
                host.sqlite_backup(before, after)
                with closing(sqlite3.connect(after)) as db, db:
                    db.executescript("""
                        ALTER TABLE study_order_entry ADD COLUMN opening_prepared TEXT;
                        ALTER TABLE study_order_entry ADD COLUMN opening_singleton TEXT;
                        ALTER TABLE queue_opening_pass ADD COLUMN opening_prepared TEXT;
                        PRAGMA user_version=89;
                    """)
                    if predecessor < 84:
                        db.execute("CREATE TABLE study_order_route_defer(day,card,availability,schedule)")
                        db.execute("CREATE TABLE study_order_witness_progress(singleton,generation)")
                    db.execute("""UPDATE study_order_state SET revision=?,basis=?,captured_revision=?,
                                  required_stage=?,forecast_stage=?""", expected)
                self.assertEqual(host.compare_database(before, after, 89)["retained_opening_line"],
                                 {"run": 12, "revision": 3, "phase": "accepted"})

        mutations = (
            ("ordinary", "UPDATE study_order_entry SET opening_prepared='{}'", "populated opening content in study_order_entry"),
            ("ordinary", "UPDATE study_order_entry SET opening_singleton='{}'", "populated opening content in study_order_entry"),
            ("ordinary", "UPDATE queue_opening_pass SET opening_prepared='{}'", "populated opening content in queue_opening_pass"),
            ("ordinary", "UPDATE study_order_state SET required_stage=9", "Retained rows differ in study_order_state"),
            ("ordinary", "UPDATE study_order_state SET cursor=1", "Retained rows differ in study_order_state"),
            ("outside", "UPDATE study_order_state SET forecast_stage=NULL", "Retained rows differ in study_order_state"),
            ("legacy-opening", "UPDATE study_order_state SET revision=8", "Retained rows differ in study_order_state"),
            ("ordinary", "UPDATE study_order_entry SET ordinal=3", "Retained rows differ in study_order_entry"),
            ("ordinary", "UPDATE queue_opening_pass SET plan='replaced'", "Retained rows differ in queue_opening_pass"),
            ("ordinary", "UPDATE queue_issued SET obligation=0", "Retained rows differ in queue_issued"),
            ("ordinary", "UPDATE learning SET due_at=0", "Retained rows differ in learning"),
            ("ordinary", "DELETE FROM opening_session_receipt", "Retained rows differ in opening_session_receipt"),
        )
        broken = self.workspace / "order89-broken.sqlite3"
        for case, mutation, reason in mutations:
            with self.subTest(case=case, mutation=mutation):
                broken.unlink(missing_ok=True)
                host.sqlite_backup(self.workspace / f"order89-{case}-after.sqlite3", broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, reason):
                    host.compare_database(self.workspace / f"order89-{case}-before.sqlite3", broken, 89)

    def test_opening_due_projection_survives_both_upgrade_paths_to_schema62(self):
        for predecessor, schema in ((60, 61), (60, 62), (61, 62)):
            with self.subTest(predecessor=predecessor, schema=schema):
                self.check_opening_due_projection(predecessor, schema)

    def check_opening_due_projection(self, predecessor, schema):
        before = self.workspace / f"before-{predecessor}-to-{schema}.sqlite3"
        after = self.workspace / f"after-{predecessor}-to-{schema}.sqlite3"
        opening_due = """
            ALTER TABLE prepared_queue ADD COLUMN opening_due_at INTEGER;
            UPDATE prepared_queue SET opening_due_at=20 WHERE card_id='active';
        """
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (NULL);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT,exercise TEXT);
                CREATE TABLE cards(id TEXT,kind TEXT,answer_version TEXT,fen TEXT,played_move TEXT,
                                   answers TEXT,title TEXT);
                INSERT INTO cards(id,kind,answer_version) VALUES ('active','opening','v2'),
                    ('old','opening','v2'),('tactic','tactic','v2');
                CREATE TABLE tactics(id TEXT,game_id TEXT,game_ply INTEGER,name TEXT);
                CREATE TABLE missed_captures(game_id TEXT,ply INTEGER);
                CREATE TABLE lichess_cards(puzzle TEXT,version TEXT,card TEXT);
                CREATE TABLE lichess_versions(puzzle TEXT,version TEXT,fen TEXT,moves TEXT,branches TEXT);
                CREATE TABLE opening_next_study_day(card TEXT, version TEXT, due_at INTEGER);
                INSERT INTO opening_next_study_day VALUES ('active','v2',20),('old','v1',25),('tactic','v2',40);
                CREATE TABLE prepared_queue(card_id TEXT,due_at INTEGER);
                INSERT INTO prepared_queue VALUES ('active',20),('old',22),('tactic',30);
            """)
            if predecessor == 61:
                db.executescript(opening_due)
            db.execute(f"PRAGMA user_version={predecessor}")
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            if predecessor == 60:
                db.executescript(opening_due)
            if schema == 62:
                db.executescript("""
                    CREATE TABLE game_tactic_feedback(card,fen,best,version,played,depth,scores,targets);
                    CREATE TABLE game_tactic_feedback_pending(card);
                """)
            db.execute(f"PRAGMA user_version={schema}")
        witness = host.GameTacticExpectation((), (), {}, (), (), (), ()) if schema == 62 else None
        self.assertGreater(host.compare_database(before, after, schema, fork_payoffs=witness)["predecessor_rows"], 0)
        message = ("Retained rows differ in prepared_queue" if predecessor == 61
                   else "Retained rows differ in versioned opening due projection")
        for card, incorrect, restored in (("active", None, 20), ("old", 25, None), ("tactic", 40, None)):
            with self.subTest(card=card), closing(sqlite3.connect(after)) as db:
                with db:
                    db.execute("UPDATE prepared_queue SET opening_due_at=? WHERE card_id=?", (incorrect, card))
                with self.assertRaisesRegex(ValueError, message):
                    host.compare_database(before, after, schema, fork_payoffs=witness)
                with db:
                    db.execute("UPDATE prepared_queue SET opening_due_at=? WHERE card_id=?", (restored, card))


class GamesPayloadRehearsalTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name).resolve()
        self.installation = host.Installation(self.state, self.state)
        self.before = self.state / "before.sqlite3"
        self.trial = self.installation.database
        self.name = "a" * 32
        self.file_bytes = bytes(range(256)) * 1025
        self.inline = "1. e4 {♘}\n"
        self.provider_file = "b" * 32
        self.detector_file = "c" * 32
        payloads = (
            (1, "pgn", self.name, self.file_bytes),
            (2, "pgn", "inline", self.inline.encode()),
            (9, "provider", self.provider_file, b"retained provider page"),
            (10, "detector", self.detector_file, b"retained comparison feeder output"),
        )
        self.payload_bytes = sum(len(payload) for _, _, _, payload in payloads)
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=81;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (12);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT,exercise TEXT);
                CREATE TABLE cards(id TEXT,kind TEXT,answer_version INTEGER);
                CREATE TABLE prepared_queue(card_id TEXT,opening_due_at INTEGER);
                CREATE TABLE opening_next_study_day(card TEXT,version INTEGER,due_at INTEGER);
                CREATE TABLE jobs(id INTEGER PRIMARY KEY,provider TEXT,operation TEXT,upload_file TEXT,
                                  payload TEXT,status TEXT,cursor INTEGER,window_offset INTEGER,window_rejected INTEGER);
                CREATE TABLE repertoire_feedback(game_id TEXT,repertoire_id TEXT,job_id INTEGER UNIQUE,
                    generation INTEGER,completed_generation INTEGER,repertoire_revision INTEGER,
                    comparator_version INTEGER,report BLOB,PRIMARY KEY(game_id,repertoire_id));
                INSERT INTO repertoire_feedback VALUES ('game-pending','rep',6,1,NULL,NULL,NULL,NULL),
                    ('game-complete','rep',11,4,4,18,2,X'7B7D');
                CREATE TABLE mismatches(game_id TEXT,ply INTEGER,position_id TEXT,repertoire_id TEXT,
                    answer_version TEXT,played_move TEXT,detector_version INTEGER,
                    PRIMARY KEY(game_id,ply,repertoire_id,answer_version,detector_version));
                INSERT INTO mismatches VALUES ('game-complete',9,'position','rep','answers','e2e4',2);
                CREATE TABLE game_upload_receipt(request TEXT PRIMARY KEY,fingerprint TEXT,job INTEGER);
                INSERT INTO game_upload_receipt VALUES ('request','fingerprint',1);
                CREATE TABLE fork_findings(game_id TEXT,ply INTEGER,roots TEXT,verified_move TEXT,
                                           PRIMARY KEY(game_id,ply));
                INSERT INTO fork_findings VALUES
                    ('game-complete',1,'[{"piece":"knight","movement":"a1b3"},
                                         {"piece":"rook","movement":"h1h8"}]','a1b3'),
                    ('game-complete',3,'[{"piece":"rook","movement":"h1h8"}]','h1h8'),
                    ('game-pending',1,'poisoned pending roots',NULL);
                CREATE TABLE coverage_report(id TEXT PRIMARY KEY,report TEXT NOT NULL) STRICT;
                INSERT INTO coverage_report VALUES
                    ('projected','{"reach":{"a":1.0,"b":0.5}}'),
                    ('unprojected','{"reach":{"c":0.3}}'),
                    ('empty','{"reach":{}}'),
                    ('unused','{"reach":{"a":1.0,"b":0.5}}');
                CREATE TABLE coverage_rank_input(report_id TEXT PRIMARY KEY REFERENCES coverage_report(id),
                    reach TEXT NOT NULL,card_count INTEGER NOT NULL CHECK(card_count>=0)) STRICT;
                INSERT INTO coverage_rank_input VALUES ('projected','{"a":1.0,"b":0.5}',2);
                CREATE TABLE applied_forecast(command TEXT PRIMARY KEY,
                    report TEXT NOT NULL REFERENCES coverage_report(id)) STRICT;
                INSERT INTO applied_forecast VALUES ('projected-command','projected'),
                    ('unprojected-command','unprojected'),('empty-command','empty');
            """)
            db.executemany("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)", [
                (1, "pgn", "upload", self.name, None, "queued", 10, 21, 7),
                (2, "pgn", "upload", None, self.inline, "running", 0, 0, 0),
                (3, "lichess", "new", None, None, "queued", 0, 0, 0),
                (4, "archive", "mate_backfill", None, None, "failed", 10, 0, 0),
                (5, "archive", "scan", None, None, "running", 20, 0, 0),
                (6, "archive", "compare_game", None, None, "queued", 0, 0, 0),
                (7, "archive", "compare_new", None, None, "failed", 40, 0, 0),
                (8, "lichess", "all", None, None, "done", 90, 0, 0),
                (9, "chesscom", "all", self.provider_file, None, "done", 2, 17, 3),
                (10, "archive", "compare_all", self.detector_file, None, "running", 8, 11, 1),
                (11, "archive", "compare_game", None, None, "done", 0, 0, 0),
            ])
        self.before.with_suffix(".uploads").mkdir()
        for _, _, name, payload in payloads:
            if name != "inline":
                (self.before.with_suffix(".uploads") / name).write_bytes(payload)
        host.disposable_migration_copy(self.before, self.trial)
        with closing(sqlite3.connect(self.trial)) as db, db:
            db.executescript("""
                PRAGMA user_version=82;
                CREATE TABLE game_fork_review(game_id TEXT,ply INTEGER,piece TEXT,movement TEXT,
                                              PRIMARY KEY(game_id,ply));
                INSERT INTO game_fork_review VALUES ('game-complete',1,'knight','a1b3'),
                                                    ('game-complete',3,'rook','h1h8');
                CREATE TABLE game_payload(id TEXT PRIMARY KEY,kind TEXT,size INTEGER,written INTEGER,state INTEGER,
                                          reap_after INTEGER,grandfathered INTEGER,output_job INTEGER,output_basis TEXT);
                CREATE TABLE game_output_lease(job INTEGER PRIMARY KEY,kind TEXT,grandfathered INTEGER);
                INSERT INTO game_output_lease VALUES (3,'provider',1),(4,'detector',1),(6,'comparison',1),
                    (7,'feeder',1),(9,'provider',1),(10,'detector',1);
                CREATE TABLE game_payload_quota(singleton INTEGER PRIMARY KEY,files INTEGER,bytes INTEGER,
                    worker_files INTEGER,worker_bytes INTEGER,provider_files INTEGER,detector_files INTEGER,
                    comparison_files INTEGER);
                CREATE TABLE game_payload_chunk(payload TEXT,ordinal INTEGER,bytes BLOB,
                                                sha256 BLOB NOT NULL CHECK(length(sha256)=32),
                                                PRIMARY KEY(payload,ordinal));
                CREATE TABLE game_payload_legacy_archive(job INTEGER PRIMARY KEY,source TEXT,bytes INTEGER,digest TEXT);
                CREATE TABLE game_payload_migration(singleton INTEGER PRIMARY KEY,ready INTEGER,last_job INTEGER);
                INSERT INTO game_payload_migration VALUES (1,1,10);
                ALTER TABLE jobs ADD COLUMN game_payload_id TEXT;
                ALTER TABLE jobs ADD COLUMN intake_visible INTEGER NOT NULL DEFAULT 1;
                ALTER TABLE jobs ADD COLUMN deferred_intake TEXT;
                ALTER TABLE repertoire_feedback ADD COLUMN checkpoint_damaged INTEGER NOT NULL DEFAULT 0
                    CHECK(checkpoint_damaged IN (0,1));
                DROP TABLE applied_forecast;
                CREATE TABLE applied_forecast(command TEXT PRIMARY KEY,
                    report TEXT NOT NULL REFERENCES coverage_report(id),
                    cards INTEGER NOT NULL CHECK(cards>=0)) STRICT;
                INSERT INTO applied_forecast VALUES ('projected-command','projected',2),
                    ('unprojected-command','unprojected',1),('empty-command','empty',0);
            """)
            db.execute("INSERT INTO game_payload_quota VALUES (1,?,?,0,0,0,0,0)",
                       (len(payloads), self.payload_bytes))
            for job, kind, source, payload in payloads:
                identity = f"legacy-{job}"
                output_job, output_basis = (None, None) if kind == "pgn" else (job, "predecessor")
                db.execute("INSERT INTO game_payload VALUES (?,?,?,?,1,0,1,?,?)",
                           (identity, kind, len(payload), len(payload), output_job, output_basis))
                db.execute("INSERT INTO game_payload_legacy_archive VALUES (?,?,?,?)",
                           (job, source, len(payload), sha256(payload).hexdigest()))
                db.execute("UPDATE jobs SET payload=NULL,upload_file=NULL,game_payload_id=? WHERE id=?",
                           (identity, job))
                for ordinal, offset in enumerate(range(0, len(payload), host.GAME_PAYLOAD_CHUNK)):
                    chunk = payload[offset:offset + host.GAME_PAYLOAD_CHUNK]
                    db.execute("INSERT INTO game_payload_chunk VALUES (?,?,?,?)",
                               (identity, ordinal, chunk, sha256(chunk).digest()))

    def test_game_fork_review_preserves_exact_retained_membership_and_moves(self):
        observed = host.compare_database(self.before, self.trial, host.GAME_FORK_REVIEW_SCHEMA)
        self.assertEqual(observed["retained_game_fork_reviews"], 2)
        for index, mutation in enumerate((
            "UPDATE game_fork_review SET game_id='game-pending' WHERE ply=1",
            "UPDATE game_fork_review SET ply=2 WHERE ply=1",
            "UPDATE game_fork_review SET piece='pawn' WHERE ply=1",
            "UPDATE game_fork_review SET movement='h1h8' WHERE ply=1",
            "DELETE FROM game_fork_review WHERE ply=3",
            "INSERT INTO game_fork_review VALUES ('game-pending',1,'knight','a1b3')",
        )):
            with self.subTest(mutation=mutation):
                broken = self.state / f"broken-fork-review-{index}.sqlite3"
                host.sqlite_backup(self.trial, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, "Retained rows differ in Games fork review facts"):
                    host.compare_database(self.before, broken, host.GAME_FORK_REVIEW_SCHEMA)

    def test_coverage_apply_receipts_preserve_exact_command_report_and_count(self):
        observed = host.compare_database(self.before, self.trial, host.COVERAGE_APPLY_RECEIPT_SCHEMA)
        self.assertEqual(observed["retained_coverage_apply_receipts"], 3)
        mutations = (
            "UPDATE applied_forecast SET command='changed' WHERE command='projected-command'",
            # The reports have the same count, so verifying only counts would miss this.
            "UPDATE applied_forecast SET report='unused' WHERE command='projected-command'",
            "UPDATE applied_forecast SET cards=3 WHERE command='projected-command'",
            "DELETE FROM applied_forecast WHERE command='empty-command'",
            "INSERT INTO applied_forecast VALUES ('invented','projected',2)",
        )
        for index, mutation in enumerate(mutations):
            with self.subTest(mutation=mutation):
                broken = self.state / f"broken-coverage-receipt-{index}.sqlite3"
                host.sqlite_backup(self.trial, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, "Retained rows differ in Coverage Apply receipts"):
                    host.compare_database(self.before, broken, host.COVERAGE_APPLY_RECEIPT_SCHEMA)

    def test_coverage_apply_receipt_comparison_rejects_unprovable_predecessor(self):
        mutations = (
            "UPDATE coverage_rank_input SET card_count=3 WHERE report_id='projected'",
            "UPDATE coverage_report SET report='malformed' WHERE id='projected'",
            """UPDATE coverage_report SET report='{"reach":[]}' WHERE id='projected'""",
            """UPDATE coverage_report SET report='{"reach":{"a":1.0,"a":0.5}}' WHERE id='projected'""",
            "DELETE FROM coverage_report WHERE id='projected'",
        )
        for index, mutation in enumerate(mutations):
            with self.subTest(mutation=mutation):
                broken = self.state / f"broken-coverage-proof-{index}.sqlite3"
                host.disposable_migration_copy(self.before, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, "Predecessor Coverage Apply receipt proof"):
                    host.compare_database(broken, self.trial, host.COVERAGE_APPLY_RECEIPT_SCHEMA)

    def test_snapshot_copy_and_comparison_preserve_payload_bytes_offsets_and_receipts(self):
        reference = self.state / "reference.sqlite3"
        host.disposable_migration_copy(self.before, reference)
        trial_upload = self.trial.with_suffix(".uploads") / self.name
        self.assertEqual((reference.with_suffix(".uploads") / self.name).read_bytes(), self.file_bytes)
        trial_upload.unlink()
        result = host.compare_database(self.before, self.trial, 82)
        self.assertEqual(result["retained_game_payloads"], 4)
        self.assertEqual(result["retained_game_output_leases"], 6)
        self.assertEqual(result["retained_game_payload_bytes"], self.payload_bytes)
        self.assertEqual(len(result["retained_game_payload_sha256"]), 64)
        self.assertEqual(host.compare_database(self.before, self.trial, 82), result)
        cases = (
            ("UPDATE game_payload_chunk SET bytes=zeroblob(length(bytes)) "
             "WHERE payload='legacy-1' AND ordinal=1", "bytes differ .* offset 262144"),
            ("UPDATE game_payload_chunk SET sha256=zeroblob(32) "
             "WHERE payload='legacy-1' AND ordinal=1", "chunk digest differs .* offset 262144"),
            ("UPDATE game_payload_legacy_archive SET digest='" + "a" * 64 + "' WHERE job=1",
             "archive digest differs for job 1"),
            ("UPDATE jobs SET window_offset=22 WHERE id=1", "Retained rows differ in jobs"),
            ("UPDATE game_upload_receipt SET fingerprint='another'", "differ in game_upload_receipt"),
            ("UPDATE game_payload_migration SET ready=0", "migration did not finish"),
            ("UPDATE game_payload_migration SET last_job=9", "migration checkpoint differs"),
            ("DELETE FROM game_output_lease WHERE job=3", "output leases differ"),
            ("DELETE FROM game_output_lease WHERE job=4", "output leases differ"),
            ("INSERT INTO game_output_lease VALUES (5,'feeder',1)", "output leases differ"),
            ("INSERT INTO game_output_lease VALUES (8,'provider',1)", "output leases differ"),
            ("UPDATE game_output_lease SET kind='detector' WHERE job=7", "output leases differ"),
            ("UPDATE game_output_lease SET kind='feeder' WHERE job=10", "output leases differ"),
            ("UPDATE game_output_lease SET grandfathered=0 WHERE job=6", "output leases differ"),
            ("UPDATE jobs SET deferred_intake='feeder' WHERE id=7", "Games admission or visibility"),
            ("UPDATE jobs SET intake_visible=0 WHERE id=3", "Games admission or visibility"),
            ("UPDATE game_payload SET output_basis='another' WHERE id='legacy-10'", "attachment differs for job 10"),
            ("UPDATE game_payload SET output_job=7 WHERE id='legacy-2'", "attachment differs for job 2"),
            ("UPDATE game_payload_quota SET worker_bytes=1", "payload quota differs"),
        )
        for index, (mutation, reason) in enumerate(cases):
            with self.subTest(mutation=mutation):
                broken = self.state / f"broken-{index}.sqlite3"
                host.sqlite_backup(self.trial, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, reason):
                    host.compare_database(self.before, broken, 82)

    def test_failed_pre_activation_migration_restores_stopped_backup(self):
        with closing(sqlite3.connect(self.trial)) as db, db:
            db.execute("UPDATE game_payload_migration SET ready=0")
            db.execute("DELETE FROM game_payload_chunk")
        with self.assertRaisesRegex(ValueError, "migration did not finish"):
            host.compare_database(self.before, self.trial, 82)
        upload_inventory = host.upload_inventory(self.before.with_suffix(".uploads"))
        evidence = self.state / "failed-migration"
        host.restore(self.installation, self.before, evidence, upload_inventory, 82)
        host.compare_database(self.before, self.trial, 81)
        self.assertEqual(host.upload_inventory(self.trial.with_suffix(".uploads")), upload_inventory)
        self.assertEqual(host.identity(evidence / self.trial.name)["schema"], 82)
        self.assertEqual(host.identity(self.before)["schema"], 81)

    def test_schema77_rehearsal_accepts_only_the_declared_intervening_projections(self):
        for path in (self.before, self.trial):
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript("""
                    CREATE TABLE new_opening_settings(singleton INTEGER,paused INTEGER);
                    INSERT INTO new_opening_settings VALUES (1,0);
                    CREATE TABLE daily_clock(authoring INTEGER,priority INTEGER,openings INTEGER);
                    INSERT INTO daily_clock VALUES (2,5,6);
                    CREATE TABLE study_order_state(singleton INTEGER,basis TEXT,captured_revision INTEGER,
                                                   revision INTEGER);
                    INSERT INTO study_order_state VALUES (1,'old-order',7,9);
                    ALTER TABLE prepared_queue ADD COLUMN availability_version INTEGER;
                    ALTER TABLE prepared_queue ADD COLUMN schedule_version INTEGER;
                    ALTER TABLE prepared_queue ADD COLUMN kind TEXT;
                    ALTER TABLE prepared_queue ADD COLUMN active INTEGER;
                    INSERT INTO prepared_queue VALUES ('card',NULL,4,6,'opening',1);
                    CREATE TABLE current_opening_catalog_reply(card TEXT,epoch INTEGER);
                    INSERT INTO current_opening_catalog_reply VALUES ('card',11);
                    CREATE TABLE opening_priority(id INTEGER,target TEXT,availability INTEGER,state TEXT);
                    INSERT INTO opening_priority VALUES (1,'card',4,'pending'),(2,'card',3,'blocked');
                """)
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("PRAGMA user_version=77; DROP TABLE game_upload_receipt;")
        with closing(sqlite3.connect(self.trial)) as db, db:
            db.executescript("""
                ALTER TABLE new_opening_settings ADD COLUMN revision INTEGER DEFAULT 0;
                CREATE TABLE opening_miss_legacy_basis(card TEXT,availability INTEGER,authoring INTEGER,epoch INTEGER);
                INSERT INTO opening_miss_legacy_basis VALUES ('card',4,2,11);
                CREATE TABLE opening_learning_revision(card TEXT,revision INTEGER);
                INSERT INTO opening_learning_revision VALUES ('card',6);
                ALTER TABLE opening_priority RENAME COLUMN availability TO reply_epoch;
                ALTER TABLE opening_priority ADD COLUMN legacy_availability INTEGER;
                UPDATE opening_priority SET legacy_availability=reply_epoch,
                    reply_epoch=CASE id WHEN 1 THEN 11 ELSE -1 END;
                UPDATE daily_clock SET priority=6,openings=7;
                UPDATE study_order_state SET basis=NULL,captured_revision=NULL,revision=10;
                DELETE FROM game_upload_receipt;
            """)
        self.assertEqual(host.compare_database(self.before, self.trial, 82)["retained_game_payloads"], 4)
        for index, (mutation, reason) in enumerate((
            ("UPDATE new_opening_settings SET revision=1", "queue settings revision differs"),
            ("UPDATE opening_miss_legacy_basis SET authoring=3", "differ in opening miss legacy basis"),
            ("UPDATE opening_priority SET reply_epoch=11 WHERE id=2", "differ in opening_priority"),
            ("UPDATE daily_clock SET priority=7", "differ in daily_clock"),
            ("UPDATE study_order_state SET basis='retained'", "differ in study_order_state"),
            ("INSERT INTO game_upload_receipt VALUES ('request','fingerprint',1)", "fabricated .* receipt"),
            ("UPDATE repertoire_feedback SET checkpoint_damaged=1 WHERE job_id=6",
             "repertoire feedback damage status differs"),
            ("UPDATE repertoire_feedback SET report=X'7B207D' WHERE job_id=11", "differ in repertoire_feedback"),
            ("UPDATE repertoire_feedback SET completed_generation=3 WHERE job_id=11", "differ in repertoire_feedback"),
            ("UPDATE mismatches SET played_move='e2e3'", "differ in mismatches"),
        )):
            with self.subTest(mutation=mutation):
                broken = self.state / f"broken-{index}.sqlite3"
                host.sqlite_backup(self.trial, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, reason):
                    host.compare_database(self.before, broken, 82)

    def test_restore_retries_every_archive_and_promotion_move_without_overwriting_evidence(self):
        for fault in ("journal", "archive-main", "archive-wal", "archive-shm", "archive-journal",
                      "archive-uploads", "promoting", "promote-uploads", "promote-main", "verified"):
            with self.subTest(fault=fault):
                state = self.state / fault
                state.mkdir()
                installation = host.Installation(state, state)
                database = installation.database
                uploads = database.with_suffix(".uploads")
                uploads.mkdir()
                (uploads / self.name).write_bytes(b"failed migrated sidecar")
                host.sqlite_backup(self.trial, database)
                evidence = state / "failed-migration"
                expected = host.upload_inventory(self.before.with_suffix(".uploads"))
                actual_replace = os.replace
                failed = False

                def interrupt_after_move(source, destination):
                    nonlocal failed
                    source, destination = Path(source), Path(destination)
                    event = None
                    actual_replace(source, destination)
                    if destination == evidence:
                        event = "journal"
                        for suffix in ("wal", "shm", "journal"):
                            Path(f"{database}-{suffix}").write_bytes(f"failed {suffix}".encode())
                    elif destination == evidence / "restore.json":
                        event = host.json.loads(destination.read_bytes())["phase"]
                    elif destination.parent == evidence:
                        event = f"archive-{destination.name.rsplit('-', 1)[-1]}" if "-" in destination.name else (
                            "archive-main" if destination.name == database.name else "archive-uploads")
                    elif destination in (uploads, database):
                        event = "promote-uploads" if destination == uploads else "promote-main"
                    if event == fault and not failed:
                        failed = True
                        raise InterruptedError(event)

                with patch.object(host.os, "replace", side_effect=interrupt_after_move):
                    with self.assertRaisesRegex(InterruptedError, fault):
                        host.restore(installation, self.before, evidence, expected, 82)
                self.assertTrue(failed)
                host.restore(installation, self.before, evidence, expected, 82)
                host.restore(installation, self.before, evidence, expected, 82)
                host.compare_database(self.before, database, 81)
                self.assertEqual(host.upload_inventory(uploads), expected)
                self.assertEqual((evidence / uploads.name / self.name).read_bytes(), b"failed migrated sidecar")
                for suffix in ("wal", "shm", "journal"):
                    self.assertEqual((evidence / f"{database.name}-{suffix}").read_bytes(),
                                     f"failed {suffix}".encode())
                other = state / "impostor.sqlite3"
                host.disposable_migration_copy(self.before, other)
                with self.assertRaisesRegex(ValueError, "Restore evidence differs from the stopped backup"):
                    host.restore(installation, other, evidence, expected, 82)

    def test_stopped_backup_seal_blocks_a_committed_wal_overlay_with_unchanged_main(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.executescript("CREATE TABLE learning(card TEXT,schedule INTEGER);"
                             "INSERT INTO learning VALUES ('retained-card',7);")
        host.enable_wal(self.before)
        original = host.identity(self.before)
        fingerprint = host.sha256(self.before)
        attacker = self.state / "overlay-source.sqlite3"
        host.disposable_database_copy(self.before, attacker)
        with closing(sqlite3.connect(attacker)) as db:
            db.execute("PRAGMA wal_autocheckpoint=0")
            with db:
                db.execute("UPDATE learning SET schedule=99")
                db.execute("UPDATE game_upload_receipt SET fingerprint='altered'")
            self.assertGreater(Path(f"{attacker}-wal").stat().st_size, 0)
            overlay = Path(f"{attacker}-wal").read_bytes()

        wal = Path(f"{self.before}-wal")
        wal.write_bytes(overlay)
        with closing(host.read_db(self.before)) as db:
            self.assertEqual(db.execute("SELECT schedule FROM learning").fetchone(), (99,))
            self.assertEqual(db.execute("SELECT fingerprint FROM game_upload_receipt").fetchone(), ("altered",))
        self.assertEqual(host.sha256(self.before), fingerprint)
        expected_uploads = host.upload_inventory(self.before.with_suffix(".uploads"))
        evidence = self.state / "failed-migration"

        def restore():
            host.restore(self.installation, self.before, evidence, expected_uploads, 82,
                         expected_sha256=fingerprint, expected_identity=original)

        with self.assertRaisesRegex(ValueError, "unsealed SQLite overlay"):
            restore()
        self.assertFalse(evidence.exists())
        self.assertEqual(host.identity(self.trial)["schema"], 82)
        wal.unlink()

        # A WAL introduced after the seal check cannot enter SQLite on the private clone.
        # Interrupt after the database archive, then retry with and without the overlay.
        check = host.require_no_backup_overlay
        replace_file = os.replace
        checks = 0

        def inject_after_seal(path):
            nonlocal checks
            check(path)
            checks += 1
            if checks == 2:
                wal.write_bytes(overlay)

        def interrupt_after_archive(source, destination):
            replace_file(source, destination)
            if Path(destination) == evidence / self.trial.name:
                raise InterruptedError("stop after failed database archival")

        with patch.object(host, "require_no_backup_overlay", side_effect=inject_after_seal), \
             patch.object(host.os, "replace", side_effect=interrupt_after_archive):
            with self.assertRaisesRegex(InterruptedError, "failed database archival"):
                restore()
        self.assertFalse(self.trial.exists())
        self.assertTrue(wal.is_file())
        with self.assertRaisesRegex(ValueError, "unsealed SQLite overlay"):
            restore()
        wal.unlink()
        checks = 0
        with patch.object(host, "require_no_backup_overlay", side_effect=inject_after_seal):
            restore()
        self.assertTrue(wal.is_file())
        wal.unlink()
        restore()
        with closing(sqlite3.connect(self.trial)) as db:
            self.assertEqual(db.execute("SELECT schedule FROM learning").fetchone(), (7,))
            self.assertEqual(db.execute("SELECT fingerprint FROM game_upload_receipt").fetchone(), ("fingerprint",))

    def test_restore_rejects_sidecar_bytes_changed_between_inventory_check_and_copy(self):
        saved_upload = self.before.with_suffix(".uploads") / self.name
        uploads = self.trial.with_suffix(".uploads")
        (uploads / self.name).write_bytes(b"failed candidate sidecar")
        expected = host.upload_inventory(saved_upload.parent)
        evidence = self.state / "failed-migration"
        copy_uploads = host.backup_uploads

        def change_before_copy(source, destination):
            saved_upload.write_bytes(b"replacement with an internally consistent inventory")
            return copy_uploads(source, destination)

        with patch.object(host, "backup_uploads", side_effect=change_before_copy):
            with self.assertRaisesRegex(ValueError, "Copied upload inventory differs"):
                host.restore(self.installation, self.before, evidence, expected, 82)
        self.assertFalse(uploads.exists())
        self.assertFalse(self.trial.exists())
        archived_upload = evidence / uploads.name / self.name
        self.assertEqual(archived_upload.read_bytes(), b"failed candidate sidecar")
        archived_database = evidence / self.trial.name
        archived_fingerprint = host.sha256(archived_database)

        saved_upload.write_bytes(self.file_bytes)
        host.restore(self.installation, self.before, evidence, expected, 82)
        host.restore(self.installation, self.before, evidence, expected, 82)
        self.assertEqual(host.upload_inventory(uploads), expected)
        self.assertEqual((uploads / self.name).read_bytes(), self.file_bytes)
        self.assertEqual(archived_upload.read_bytes(), b"failed candidate sidecar")
        self.assertEqual(host.sha256(archived_database), archived_fingerprint)
        host.compare_database(self.before, self.trial, 81)
