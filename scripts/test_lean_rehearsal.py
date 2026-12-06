import os
from contextlib import ExitStack, closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lean_installation as host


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

    def test_schema74_fences_only_authored_prepared_order_tokens(self):
        cases = (
            (73, 1, 7, 8, (8, None, None)),
            (73, 1, 6, None, (8, None, None)),
            (72, 1, None, 6, (8, None, None)),
            (73, 1, None, None, (7, None, None)),
            (73, 0, 7, 8, (7, 7, 8)),
            (74, 1, 7, 8, (7, 7, 8)),
        )
        for index, (schema, ready, basis, captured, expected) in enumerate(cases):
            with self.subTest(schema=schema, ready=ready, basis=basis, captured=captured):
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
                    db.execute("PRAGMA user_version=74")
                    db.execute("UPDATE study_order_state SET revision=?,basis=?,captured_revision=?",
                               expected)
                self.assertEqual(host.compare_database(before, after, 74)["retained_study_attempt"], 9)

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
