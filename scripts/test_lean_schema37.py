"""Run with TEMPO_SCHEMA36_BINARY and TEMPO_SCHEMA37_BINARY for real migration checks."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest

import lean_installation as host


class Schema37MigrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = [os.environ.get(f"TEMPO_SCHEMA{version}_BINARY") for version in (36, 37)]
        if not all(paths):
            raise unittest.SkipTest("Set the exact schema36/37 binaries for retained-database qualification")
        cls.old_binary, cls.new_binary = (Path(value).resolve(strict=True) for value in paths)
        cls.seed_directory = TemporaryDirectory()
        cls.addClassCleanup(cls.seed_directory.cleanup)
        root = Path(cls.seed_directory.name).resolve()
        cls.seed = root / "schema36.sqlite3"
        opening = root / "opening.json"
        opening.write_text(json.dumps({"name": "Retained Italian", "color": "white", "route": {
            "fen": "", "moves": ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "c2c3"]}}))
        subprocess.run([cls.old_binary, "import-content", cls.seed, "opening", opening],
                       check=True, capture_output=True, timeout=30)
        with closing(sqlite3.connect(cls.seed)) as db, db:
            assert db.execute("PRAGMA user_version").fetchone() == (36,)
            cls.cards = [row[0] for row in db.execute(
                "SELECT id FROM cards WHERE kind='opening' ORDER BY json_array_length(context,'$.moves')"
            )]
            db.execute("INSERT INTO cards(id,kind,title,color,fen,position_id,answers) "
                       "VALUES('tactic','tactic','Retained tactic','white',"
                       "'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1','tactic','[\"e2e4\"]')")
            db.execute("INSERT INTO learning VALUES(?,4.5,3.2,100,900000)", (cls.cards[0],))
            db.execute("INSERT INTO attempts(id,card_id,issued_answers) VALUES(11,'tactic','[\"e2e4\"]')")
            db.execute("INSERT INTO attempts(id,card_id,result) VALUES(12,?,'{\"accepted\":true}')", (cls.cards[0],))
            db.execute("INSERT INTO attempts(id,card_id) VALUES(13,?)", (cls.cards[3],))
            db.execute("UPDATE study SET active=11,last_kind='tactic'")
            db.execute("INSERT INTO repeat_obligation VALUES(12,?,'opening',100,9)", (cls.cards[0],))
            db.execute("INSERT INTO deck VALUES(1,?)", (cls.cards[1],))
            db.execute("INSERT INTO opening_next_study_day SELECT card_id,availability_version,'2026-12-02',700000 "
                       "FROM prepared_queue WHERE card_id=?", (cls.cards[0],))
            db.execute("INSERT INTO opening_line_run(id,day,segment,practice,revision,phase) "
                       "VALUES(99,'2026-12-01','{}',0,3,'complete')")
            db.execute("INSERT INTO opening_line_current VALUES(1,99)")
            db.execute("INSERT INTO opening_line_receipt VALUES(99,2,'{\"kind\":\"repeat\"}','{\"exact\":true}')")
            db.execute("INSERT INTO opening_review_claim SELECT card_id,99,'2026-12-01',schedule_version,availability_version "
                       "FROM prepared_queue WHERE card_id=?", (cls.cards[2],))
            db.execute("INSERT INTO opening_root_run(run,day,generation,route,prompts,work,teach_attempt) "
                       "VALUES(99,'2026-12-01',1,1,1,'[]',13)")
            db.execute("INSERT INTO approved_opening_edit VALUES('dataset','pending','{\"accepted\":true}','applying',NULL)")
            db.execute("INSERT INTO approved_opening_edit VALUES('dataset','published','{\"published\":true}','saved',NULL)")

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.before = self.root / "before.sqlite3"
        self.after = self.root / "after.sqlite3"
        host.sqlite_backup(self.seed, self.before)

    def migrate(self):
        host.sqlite_backup(self.before, self.after)
        host.migrate(self.new_binary, self.after)
        return host.compare_database(self.before, self.after, 37)

    def test_real_migration_preserves_tactic_archives_obligations_and_unrelated_rows(self):
        report = self.migrate()
        self.assertEqual(report["retained_study_attempt"], 11)
        self.assertNotIn("retained_opening_line", report)
        self.assertEqual(host.identity(self.after), host.migration_identity(self.before, 37))
        host.migrate(self.new_binary, self.after)
        self.assertEqual(host.compare_database(self.before, self.after, 37), report)

    def test_real_migration_requeues_old_ordinary_opening(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.execute("UPDATE study SET active=13,last_kind='opening'")
        self.assertIsNone(self.migrate()["retained_study_attempt"])
        with closing(host.read_db(self.after)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM queue_issued").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT count(*) FROM queue_pending WHERE card_id=?", (self.cards[3],)).fetchone(), (1,))

    def test_real_migration_materializes_only_addressed_missing_projection(self):
        with closing(sqlite3.connect(self.before)) as db, db:
            db.execute("DELETE FROM prepared_queue WHERE card_id IN (?,?)", self.cards[:2])
        self.migrate()

    def test_real_migration_rejects_each_corrupted_preserved_surface(self):
        self.migrate()
        corruptions = [
            "UPDATE learning SET stability=99",
            "UPDATE cards SET title='lost title' WHERE id='tactic'",
            "UPDATE attempts SET result=NULL WHERE id=12",
            "UPDATE opening_command_archive SET reply='{}'",
            "UPDATE retired_study_edits SET payload='{}' WHERE command='pending'",
            "UPDATE retired_study_edits SET state='saved' WHERE command='pending'",
            "UPDATE queue_pending SET available_after=999",
            "DELETE FROM queue_issued",
            "UPDATE queue_state SET selected=1",
            "UPDATE prepared_queue SET rank_a=999 WHERE card_id='tactic'",
            "UPDATE daily_clock SET priority=priority+1",
            "UPDATE opening_next_study_day SET due_day='2026-12-03'",
            "UPDATE sqlite_sequence SET seq=0 WHERE name='opening_session_run'",
            "CREATE TABLE unplanned_table(value TEXT)",
        ]
        for index, sql in enumerate(corruptions):
            with self.subTest(sql=sql):
                bad = self.root / f"bad-{index}.sqlite3"
                host.sqlite_backup(self.after, bad)
                with closing(sqlite3.connect(bad)) as db, db:
                    db.execute(sql)
                with self.assertRaises((ValueError, sqlite3.Error)):
                    host.compare_database(self.before, bad, 37)


if __name__ == "__main__":
    unittest.main()
