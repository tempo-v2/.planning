"""macOS registration, backup and verification for the managed Lean installation."""

from calendar import monthrange
from collections import Counter
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from ctypes import CDLL, c_float
from io import BytesIO
import fcntl
import gzip
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import plistlib
import re
import shutil
import signal
import socket
import sqlite3
from stat import S_ISREG
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory, TemporaryFile
import time
import uuid

from check_lean_release import (PREDECESSOR_PRIVATE_BROWSER_SURFACE, SHARED_PRIVATE_BROWSER_SURFACE,
                                regular_file, require)

SERVER = "com.tempo-v2.lean"
TACTICS = SERVER + ".tactics"
QUEUE = SERVER + ".daily-queue"
EXECUTABLES = {
    SERVER: (0, "bin/tempo"),
    TACTICS: (3, "bin/tempo-tactic-worker"),
    QUEUE: (0, "bin/tempo"),
}
PORT = 41823
PRIVATE_PORT = 41824
HEALTH = {"status": "ready", "profile": "lean"}
OPENING_LINE_SCHEMA = 32
OPENING_SESSION_SCHEMA = 37
QUEUE_SETTINGS_REVISION_SCHEMA = 78
OPENING_MISS_AUTHORITY_SCHEMA = 79
GAME_UPLOAD_RECEIPT_SCHEMA = 80
OPENING_WITNESS_FENCE_SCHEMA = 81
GAME_PAYLOAD_SCHEMA = 82
RESPONSIVE_STUDY_ORDER_SCHEMA = 86
COVERAGE_APPLY_RECEIPT_SCHEMA = 82
GAME_FORK_REVIEW_SCHEMA = 82
GAME_PAYLOAD_INCOMPLETE_SCHEMA = 83
STUDY_ORDER_ROUTE_DEFER_SCHEMA = 84
PREPARED_OPENING_CONTENT_SCHEMA = 89
STOCKFISH_DATASET_CACHE_SCHEMA = 101
STOCKFISH_SEPARATE_CACHE_SCHEMA = 102
REVIEW_RETENTION_SCHEMA = 108
GAME_TACTIC_CUTOFF_SCHEMA = 110
MATERIAL_STORAGE_SCHEMA = 114
MATERIAL_WORK_TABLES = ("simple_game_tactic_work", "line_tactic_findings")
MISSED_GAME_PUZZLES_SCHEMA = 113
MISSED_GAME_PUZZLES_INCOMPLETE = 113000
GAME_PAYLOAD_CHUNK = 262144
STUDY_37_RETIRED = frozenset("""
    approved_opening_edit opening_line_receipt opening_line_assessment opening_review_claim
    opening_line_current opening_root_run opening_line_run opening_root_step opening_root_anchor
    opening_root_route opening_root_seen opening_direct_seen opening_recall_seen opening_route_completion
    opening_review_singleton opening_review_setup study_opening_setup opening_review_plan
    opening_review_head opening_due_deck repeat_order repeat_obligation deck
""".split())
STUDY_37_ADDED = frozenset("""
    queue_state queue_pending queue_issued study_work opening_command_archive retired_study_edits
    opening_session_run opening_session_current opening_session_receipt opening_session_coverage
""".split())
RETIRED_EDIT_ERROR = ("Study editing was retired during schema 37 migration. This edit was not published. "
                      "Re-enter it in Openings.")


@dataclass(frozen=True)
class Installation:
    state: Path
    agents: Path

    @property
    def database(self):
        return self.state / "tempo.sqlite3"

    @property
    def receipt(self):
        return self.state / "installed.json"

    @property
    def journal(self):
        return self.state / "managed-cutover.json"

    def release(self, commit):
        require(re.fullmatch(r"[0-9a-f]{40}", commit), "Expected a full Lean commit")
        return self.state / "releases" / commit

    def registration(self, label):
        return self.agents / f"{label}.plist"


def command(*args, timeout=20, **options):
    return subprocess.run(args, check=options.pop("check", True), capture_output=True,
                          text=True, timeout=timeout, **options)


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path, contents, mode=0o600):
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        pending = Path(file.name)
        try:
            os.fchmod(file.fileno(), mode)
            file.write(contents)
            file.flush()
            os.fsync(file.fileno())
            os.replace(pending, path)
            sync_directory(path.parent)
        finally:
            pending.unlink(missing_ok=True)


def write_json(path, value):
    atomic_write(path, (json.dumps(value, indent=2) + "\n").encode())


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read_db(path):
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)


def current_opening_line(db, schema):
    if schema < OPENING_LINE_SCHEMA:
        return None
    if schema >= OPENING_SESSION_SCHEMA:
        row = db.execute(
            "SELECT c.run,json_extract(r.state,'$.revision'),json_extract(r.state,'$.phase') "
            "FROM opening_session_current c LEFT JOIN opening_session_run r ON r.id=c.run "
            "WHERE c.singleton=1"
        ).fetchone()
    else:
        row = db.execute(
            "SELECT c.run,r.revision,r.phase FROM opening_line_current c "
            "LEFT JOIN opening_line_run r ON r.id=c.run WHERE c.singleton=1"
        ).fetchone()
    if row is None:
        return None
    run, revision, phase = row
    require(type(run) is int and run > 0 and type(revision) is int and revision >= 0
            and phase in ("prompt", "accepted", "correction", "complete", "changed"),
            "The current opening line has an invalid stored run")
    return {"run": run, "revision": revision, "phase": phase}


def identity(path):
    with closing(read_db(path)) as db:
        return connection_identity(db)


def connection_identity(db):
    db.execute("BEGIN")
    require(db.execute("PRAGMA application_id").fetchone() == (0x544D5032,),
            "The registered database is not Tempo Lean")
    schema, = db.execute("PRAGMA user_version").fetchone()
    dataset, = db.execute("SELECT dataset FROM metadata").fetchone()
    active, = db.execute("SELECT active FROM study").fetchone()
    opening = current_opening_line(db, schema)
    result = {"schema": schema, "dataset": dataset, "active": active}
    if opening is not None:
        result["opening_line"] = opening
    return result


def require_migration_predecessor(predecessor, schema):
    if predecessor < MATERIAL_STORAGE_SCHEMA <= schema or schema == MATERIAL_STORAGE_SCHEMA < predecessor:
        require(predecessor == MATERIAL_STORAGE_SCHEMA - 1 and schema == MATERIAL_STORAGE_SCHEMA,
                "Schema 114 tactical storage requires a qualified schema 113 predecessor")
    if predecessor < REVIEW_RETENTION_SCHEMA <= schema:
        require(predecessor == REVIEW_RETENTION_SCHEMA - 1 and schema == REVIEW_RETENTION_SCHEMA,
                "Schema 108 review retention requires a qualified schema 107 predecessor")


def migration_identity(before, schema):
    """Expected identity for the one supported controller-retirement transition."""
    predecessor = identity(before)
    require_migration_predecessor(predecessor["schema"], schema)
    expected = {**predecessor, "schema": schema}
    if predecessor["schema"] < OPENING_SESSION_SCHEMA <= schema:
        require(34 <= predecessor["schema"] <= 36 and schema == OPENING_SESSION_SCHEMA,
                "Study retirement requires a qualified schema 34, 35 or 36 predecessor")
        expected.pop("opening_line", None)
        with closing(read_db(before)) as db:
            opening = db.execute(
                "SELECT c.kind FROM attempts a JOIN cards c ON c.id=a.card_id WHERE a.id=?",
                (predecessor["active"],),
            ).fetchone()
        if opening == ("opening",):
            expected["active"] = None
    return expected


def equal_rows(db, old, new, name):
    for left, right in ((old, new), (new, old)):
        difference = f"SELECT * FROM ({left}) EXCEPT SELECT * FROM ({right})"
        require(db.execute(f"SELECT 1 FROM ({difference}) LIMIT 1").fetchone() is None,
                f"Retained rows differ in {name}")
    require(db.execute(f"SELECT count(*) FROM ({old})").fetchone()
            == db.execute(f"SELECT count(*) FROM ({new})").fetchone(),
            f"Unexpected row count in {name}")


def study_37_preservation(db, predecessor_tables):
    """Finite schema-37 transformation; every unnamed table is compared unchanged."""
    actual = {r[0] for r in db.execute(
        "SELECT name FROM main.sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'"
    )}
    require(actual == (predecessor_tables - STUDY_37_RETIRED) | STUDY_37_ADDED,
            "Unexpected table additions or retirements in schema 37")
    equal_rows(db, "SELECT run,revision,action,reply FROM predecessor.opening_line_receipt",
               "SELECT run,revision,action,reply FROM main.opening_command_archive", "opening_command_archive")
    edits = ("SELECT dataset,command,payload,CASE WHEN state IN ('queued','applying') THEN 'failed' ELSE state END,"
             "CASE WHEN state IN ('queued','applying') THEN " + repr(RETIRED_EDIT_ERROR) + " ELSE error END "
             "FROM predecessor.approved_opening_edit") if "approved_opening_edit" in predecessor_tables else (
                 "SELECT NULL,NULL,NULL,NULL,NULL WHERE 0")
    equal_rows(db, edits, "SELECT dataset,command,payload,state,error FROM main.retired_study_edits",
               "retired_study_edits")
    for name in ("opening_session_run", "opening_session_current", "opening_session_receipt", "opening_session_coverage"):
        require(db.execute(f"SELECT 1 FROM main.{name} LIMIT 1").fetchone() is None,
                f"Migration unexpectedly created state in {name}")
    maximum = db.execute("SELECT coalesce(max(id),0) FROM predecessor.opening_line_run").fetchone()
    require(db.execute("SELECT seq FROM main.sqlite_sequence WHERE name='opening_session_run'").fetchone() == maximum,
            "Retired opening command identities can collide with new sessions")

    # Materialize only the predecessor's addressed deck/retry targets missing
    # from its disposable projection. All existing content/versions stay exact.
    missing = ("SELECT c.id AS card_id,c.kind,a.id IS NOT NULL AS active,l.due_at,o.rank,c.capture_order "
               "FROM (SELECT card_id FROM predecessor.deck UNION SELECT card_id FROM predecessor.repeat_obligation) q "
               "JOIN predecessor.cards c ON c.id=q.card_id LEFT JOIN predecessor.active_cards a ON a.id=c.id "
               "LEFT JOIN predecessor.learning l ON l.card_id=c.id "
               "LEFT JOIN predecessor.opening_order o ON o.card_id=c.id "
               "WHERE NOT EXISTS(SELECT 1 FROM predecessor.prepared_queue p WHERE p.card_id=c.id)")
    equal_rows(db, missing,
               "SELECT p.card_id,p.kind,p.active,p.due_at,p.rank,p.capture_order FROM main.prepared_queue p "
               "WHERE NOT EXISTS(SELECT 1 FROM predecessor.prepared_queue o WHERE o.card_id=p.card_id)",
               "prepared_queue addressed additions")
    added = db.execute(f"SELECT count(*),coalesce(sum(active=1 AND kind='opening'),0),"
                       f"coalesce(sum(active=1 AND kind='tactic'),0) FROM ({missing})").fetchone()
    # Qualify the sequence range without relying on the insert query's row order.
    old_sequence = db.execute("SELECT sequence FROM predecessor.daily_clock").fetchone()[0]
    versions = [r[0] for r in db.execute(
        "SELECT p.availability_version FROM main.prepared_queue p "
        "WHERE NOT EXISTS(SELECT 1 FROM predecessor.prepared_queue o WHERE o.card_id=p.card_id)"
    )]
    require(sorted(versions) == list(range(old_sequence + 1, old_sequence + added[0] + 1)),
            "Addressed Queue additions have invalid availability versions")
    increments = {"sequence": added[0], "openings": added[1], "authoring": added[1], "tactics": added[2]}
    clock_columns = [r[1] for r in db.execute("PRAGMA predecessor.table_info(daily_clock)")]
    clock = ",".join('"' + name + '"' + (f"+{increments[name]}" if name in increments else "")
                     for name in clock_columns)
    equal_rows(db, f"SELECT {clock} FROM predecessor.daily_clock", "SELECT * FROM main.daily_clock", "daily_clock")
    prepared_columns = [r[1] for r in db.execute("PRAGMA predecessor.table_info(prepared_queue)") if r[1] != "reserved"]
    columns = ",".join('"' + name.replace('"', '""') + '"' for name in prepared_columns)
    equal_rows(db, f"SELECT {columns} FROM predecessor.prepared_queue",
               f"SELECT {columns} FROM main.prepared_queue WHERE card_id IN (SELECT card_id FROM predecessor.prepared_queue)",
               "prepared_queue retained facts")
    require(db.execute("SELECT 1 FROM main.prepared_queue p WHERE NOT EXISTS "
                       "(SELECT 1 FROM predecessor.prepared_queue o WHERE o.card_id=p.card_id) "
                       "AND p.schedule_version<>0 LIMIT 1").fetchone() is None,
            "Addressed Queue additions changed schedule versions")
    for name in ("rank_a", "scope_a", "slot_a", "rank_b", "scope_b", "slot_b"):
        if name in prepared_columns:
            require(db.execute(f"SELECT 1 FROM main.prepared_queue p WHERE p.{name} IS NOT NULL "
                               "AND NOT EXISTS(SELECT 1 FROM predecessor.prepared_queue o WHERE o.card_id=p.card_id) "
                               "LIMIT 1").fetchone() is None,
                    "Addressed Queue additions unexpectedly contain forecast data")

    pending = {}
    for card, kind, availability, slot in db.execute(
        "SELECT d.card_id,p.kind,p.availability_version,d.slot FROM predecessor.deck d "
        "JOIN main.prepared_queue p ON p.card_id=d.card_id WHERE p.active=1"
    ):
        pending[card] = (card, kind, availability, 0, slot, None)
    for row in db.execute(
        "SELECT r.card_id,p.kind,p.availability_version,r.draw,r.accepted_at,r.attempt_id "
        "FROM predecessor.repeat_obligation r JOIN main.prepared_queue p ON p.card_id=r.card_id WHERE p.active=1"
    ):
        pending[row[0]] = row
    sources = (
        "SELECT c.id FROM predecessor.study s JOIN predecessor.attempts a ON a.id=s.active "
        "JOIN predecessor.cards c ON c.id=a.card_id WHERE c.kind='opening' AND a.result IS NULL",
        "SELECT g.card FROM predecessor.opening_review_claim g JOIN predecessor.opening_line_current x ON x.run=g.run "
        "JOIN main.prepared_queue p ON p.card_id=g.card WHERE p.availability_version=g.availability AND p.schedule_version=g.schedule",
        "SELECT a.card_id FROM predecessor.opening_root_run r JOIN predecessor.opening_line_current x ON x.run=r.run "
        "JOIN predecessor.attempts a ON a.id=r.teach_attempt WHERE a.result IS NULL",
    )
    for source in sources:
        for row in db.execute("SELECT p.card_id,p.kind,p.availability_version,0,0,NULL FROM main.prepared_queue p "
                              f"WHERE p.active=1 AND p.card_id IN ({source})"):
            pending.setdefault(row[0], row)
    issued = db.execute(
        "SELECT 1,c.id,c.kind,p.availability_version,p.schedule_version,0 FROM predecessor.study s "
        "JOIN predecessor.attempts a ON a.id=s.active JOIN predecessor.cards c ON c.id=a.card_id "
        "JOIN main.prepared_queue p ON p.card_id=c.id WHERE c.kind='tactic' AND a.result IS NULL"
    ).fetchall()
    require(db.execute("SELECT work,card_id,kind,availability,schedule,issued_at FROM main.queue_issued").fetchall() == issued,
            "Retained tactical lease differs")
    for row in issued:
        pending.pop(row[1], None)
    require(sorted(db.execute("SELECT * FROM main.queue_pending").fetchall()) == sorted(pending.values()),
            "Retained Queue obligations differ")
    equal_rows(db, "SELECT s.active,1 FROM predecessor.study s JOIN predecessor.attempts a ON a.id=s.active "
               "WHERE EXISTS(SELECT 1 FROM main.queue_issued q WHERE q.card_id=a.card_id)",
               "SELECT attempt,work FROM main.study_work", "study_work")
    equal_rows(db, "SELECT singleton,0,last_kind FROM predecessor.study",
               "SELECT singleton,selected,last_kind FROM main.queue_state", "queue_state")
    require(db.execute("SELECT 1 FROM main.prepared_queue p WHERE p.reserved <> "
                       "(EXISTS(SELECT 1 FROM main.queue_pending q WHERE q.card_id=p.card_id) OR "
                       "EXISTS(SELECT 1 FROM main.queue_issued q WHERE q.card_id=p.card_id)) LIMIT 1").fetchone() is None,
            "Queue reservation projection differs from retained work")
    equal_rows(db, "SELECT s.singleton,CASE WHEN c.kind='opening' THEN NULL ELSE s.active END "
               "FROM predecessor.study s LEFT JOIN predecessor.attempts a ON a.id=s.active "
               "LEFT JOIN predecessor.cards c ON c.id=a.card_id", "SELECT singleton,active FROM main.study", "study")
    equal_rows(db, "SELECT o.card,c.answer_version,o.due_day,o.due_at FROM predecessor.opening_next_study_day o "
               "JOIN predecessor.cards c ON c.id=o.card JOIN main.prepared_queue p ON p.card_id=c.id "
               "AND p.availability_version=o.availability WHERE c.answer_version IS NOT NULL",
               "SELECT card,version,due_day,due_at FROM main.opening_next_study_day", "opening_next_study_day")
    return STUDY_37_RETIRED | {"study", "prepared_queue", "daily_clock", "opening_next_study_day"}


def check_initial_line_membership(db):
    # The content adapter verifies exact chess identities. At cutover also
    # check the new projection against the actual retained publication scope.
    require(db.execute("SELECT 1 FROM main.opening_line_label LIMIT 1").fetchone() is None,
            "Schema 44 introduced an opening line label during migration")
    require(db.execute("SELECT 1 FROM main.gap_batch WHERE indexed <> 0 LIMIT 1").fetchone() is None,
            "Schema 44 marked a predecessor gap import prefix as already indexed")
    # All predecessors eligible for managed cutover to 44 already publish
    # authored_openings. Keep that original relation as the independent basis.
    fields = "id,repertoire_id,color,name,route,start_at"
    equal_rows(db, f"SELECT {fields} FROM predecessor.authored_openings",
               f"SELECT {fields} FROM main.authored_openings", "published line content")
    equal_rows(db, "SELECT id FROM predecessor.authored_openings",
               "SELECT DISTINCT line FROM main.opening_reply_line", "published line membership")
    invalid = db.execute("""
        SELECT 1 FROM main.opening_reply_line m
        JOIN predecessor.authored_openings o ON o.id=m.line
        LEFT JOIN predecessor.cards c ON c.id=m.card
        WHERE c.kind IS NOT 'opening' OR c.repertoire_id IS NOT o.repertoire_id OR c.color IS NOT o.color
        LIMIT 1
    """).fetchone()
    require(invalid is None, "Schema 44 indexed a reply outside the saved line's repertoire or color")


def preserved_capture_rows(columns):
    # Mask only the newly derived field on an existing detector row.
    joined = ("FROM main.missed_captures m LEFT JOIN predecessor.missed_captures p "
              "USING(game_id,ply,detector_version)")
    recovered = "p.game_id IS NOT NULL AND p.fen IS NULL"
    retained = [f"CASE WHEN {recovered} THEN NULL ELSE m.{column} END" if column == '"fen"'
                else f"m.{column}" for column in columns]
    return f"SELECT {', '.join(retained)} {joined}"


def recovered_capture_fens(db):
    return {(game, ply, version): fen for game, ply, version, fen in db.execute("""
        SELECT p.game_id,p.ply,p.detector_version,m.fen
        FROM predecessor.missed_captures p
        LEFT JOIN main.missed_captures m USING(game_id,ply,detector_version)
        WHERE p.fen IS NULL
    """)}


def capture_recovery_kind(predecessor, target):
    if predecessor < 46 == target:
        return "inline"
    if predecessor < 47 <= target:
        return "archive"
    return None


def archived_capture_fens(db):
    return {(game, ply, version): fen for game, ply, version, fen in db.execute(
        "SELECT game_id,ply,detector_version,fen FROM main.archived_capture_positions"
    )}


def retained_queue_after_reply_cleanup(columns):
    # Only saved repertoire replacements in the predecessor can account for
    # a withdrawal. Keep every other projection and every outstanding ticket.
    fields = ", ".join(f"p.{column}" for column in columns)
    return f"""
        SELECT {fields} FROM predecessor.prepared_queue p
        WHERE NOT (
          p.kind='opening' AND p.active=1
          AND EXISTS(
            SELECT 1 FROM predecessor.opening_reply_job j
            JOIN predecessor.cards c ON c.repertoire_id=j.repertoire AND c.color=j.color
            WHERE j.state='saved' AND j.generation IS NOT NULL
              AND c.id=p.card_id AND c.kind='opening'
          )
          AND NOT EXISTS(SELECT 1 FROM predecessor.current_opening_cards c WHERE c.id=p.card_id)
          AND NOT EXISTS(SELECT 1 FROM predecessor.queue_pending q WHERE q.card_id=p.card_id)
          AND NOT EXISTS(SELECT 1 FROM predecessor.queue_issued q WHERE q.card_id=p.card_id)
        )
    """


def verify_issued_repertoire_labels(db):
    equal_rows(
        db,
        """SELECT h.repertoire,h.color,CAST((
               SELECT names.example_line
               FROM main.repertoire_choices names
               WHERE names.repertoire_id=h.repertoire AND names.color=h.color
                 AND octet_length(names.repertoire_id)<=256 AND names.color IN ('black','white')
                 AND octet_length(names.example_line)<=4096
           ) AS BLOB)
           FROM main.opening_catalog_head h""",
        "SELECT repertoire,color,CAST(study_label AS BLOB) FROM main.opening_catalog_head",
        "Catalog head Study labels",
    )
    equal_rows(
        db,
        """SELECT r.id,CAST(CASE WHEN r.id=c.run THEN (
               SELECT h.study_label FROM main.opening_catalog_head h
               WHERE h.repertoire=json_extract(r.exercise,'$.repertoire')
                 AND h.color=json_extract(r.exercise,'$.color')
           ) END AS BLOB)
           FROM main.opening_session_run r
           LEFT JOIN main.opening_session_current c ON c.run=r.id AND c.singleton=1""",
        "SELECT id,CAST(issued_repertoire_label AS BLOB) FROM main.opening_session_run",
        "issued repertoire labels",
    )


def verify_opening_due_projection(db):
    equal_rows(
        db,
        """SELECT p.card_id,n.due_at
           FROM main.prepared_queue p
           JOIN main.cards c ON c.id=p.card_id AND c.kind='opening'
           JOIN main.opening_next_study_day n ON n.card=c.id AND n.version=c.answer_version""",
        """SELECT card_id,opening_due_at FROM main.prepared_queue
           WHERE opening_due_at IS NOT NULL""",
        "versioned opening due projection",
    )


FORK_PAYOFF_SCHEMA = 57
FORK_ELIGIBLE = """SELECT t.id AS card
                   FROM predecessor.tactics t JOIN predecessor.cards c ON c.id=t.id
                   WHERE t.game_discovery=1 AND t.retired=0 AND c.quarantined=0"""
FORK_QUEUE_SCOPE = {
    "prepared_queue": "card_id IN (SELECT card FROM temp.fork_retired)",
    "queue_pending": "card_id IN (SELECT card FROM temp.fork_retired)",
    "queue_issued": "card_id IN (SELECT card FROM temp.fork_retired)",
    "daily_due": "card_id IN (SELECT card FROM temp.fork_retired)",
    "daily_due_size": "1",
    "daily_clock": "1",
    "study_order_state": "1",
}


@dataclass(frozen=True)
class ForkPayoffExpectation:
    retired: tuple
    solutions: tuple
    queue: dict


def fork_retired_ids(db):
    db.execute("CREATE TEMP TABLE fork_retired(card TEXT PRIMARY KEY)")
    db.execute(f"""INSERT INTO temp.fork_retired
                   SELECT current.id FROM main.tactics current
                   JOIN ({FORK_ELIGIBLE}) eligible ON eligible.card=current.id
                   WHERE current.retired=1""")
    return tuple(card for card, in db.execute("SELECT card FROM temp.fork_retired ORDER BY card"))


def fork_solution_rows(db, expected):
    require(expected is not None, "Missing exact retained fork payoff replay")
    require(fork_retired_ids(db) == expected.retired, "Retired fork cards differ from the disposable migration")
    bindings = f"""SELECT 'exercise:' || e.card AS puzzle,'1' AS version,e.card
                   FROM ({FORK_ELIGIBLE}) e
                   WHERE e.card NOT IN (SELECT card FROM temp.fork_retired)"""
    equal_rows(db, bindings, """SELECT puzzle,version,card FROM main.lichess_cards
                                WHERE puzzle GLOB 'exercise:*'""", "fork solution bindings")
    db.execute("CREATE TEMP TABLE fork_solutions(puzzle TEXT, version TEXT, fen TEXT, moves TEXT, branches TEXT)")
    db.executemany("INSERT INTO temp.fork_solutions VALUES (?,?,?,?,?)", expected.solutions)
    equal_rows(
        db, "SELECT * FROM temp.fork_solutions",
        "SELECT puzzle,version,fen,moves,branches FROM main.lichess_versions WHERE puzzle GLOB 'exercise:*'",
        "fork solution versions and branches",
    )
    equal_rows(db, f"SELECT puzzle,version FROM ({bindings})",
               "SELECT puzzle,version FROM temp.fork_solutions", "fork solution version identities")
    require(db.execute(f"""SELECT 1 FROM ({bindings}) e
                           JOIN predecessor.cards c ON c.id=e.card
                           LEFT JOIN temp.fork_solutions v USING(puzzle,version)
                           WHERE v.puzzle IS NULL OR v.fen IS NOT c.fen
                              OR json_array_length(v.branches)<1 OR v.branches IS NULL
                              OR json_extract(v.branches,'$[0].moves') IS NOT json(v.moves)
                           LIMIT 1""").fetchone() is None, "Invalid migrated fork solution")
    return {
        "lichess_cards": bindings,
        "lichess_versions": "SELECT puzzle,version,fen,moves FROM temp.fork_solutions",
    }


def fork_retirement_projection(db, name, quoted, old, expected, scope_table="fork_retired"):
    # Only the predecessor's own availability triggers are allowed to change
    # Queue rows. An unrelated or out-of-scope candidate write fails comparison.
    if name in ("tactics", "cards"):
        selectors = [f"o.{column}" for column in quoted]
        selectors[quoted.index('"retired"')] = (
            "CASE WHEN o.id IN (SELECT card FROM temp.fork_retired) THEN 1 ELSE o.retired END"
        )
        return f"SELECT {', '.join(selectors)} FROM predecessor.{name} o"
    if name not in expected.queue or not expected.retired:
        return old
    scope = FORK_QUEUE_SCOPE[name].replace("temp.fork_retired", f"temp.{scope_table}")
    columns = ", ".join(quoted)
    stage = f"fork_expected_{name}"
    db.execute(f"CREATE TEMP TABLE {stage} AS SELECT {columns} FROM predecessor.{name} LIMIT 0")
    placeholders = ", ".join("?" for _ in quoted)
    db.executemany(f"INSERT INTO temp.{stage} VALUES ({placeholders})", expected.queue[name])
    return (f"SELECT {columns} FROM ({old}) AS retained WHERE NOT ({scope}) "
            f"UNION ALL SELECT {columns} FROM temp.{stage}")


GAME_TACTIC_FEEDBACK_SCHEMA = 62


def game_tactic_scope(db):
    def column(table, name, default):
        fields = {row[1] for row in db.execute(f"PRAGMA predecessor.table_info({table})")}
        return name if name.split(".")[-1] in fields else default
    return f"""SELECT t.id AS card
               FROM predecessor.tactics t JOIN predecessor.cards c ON c.id=t.id
               WHERE t.game_id IS NOT NULL AND {column("tactics", "t.retired", "0")}=0
                 AND {column("cards", "c.quarantined", "0")}=0"""


@dataclass(frozen=True)
class GameTacticExpectation:
    retired: tuple
    solutions: tuple
    queue: dict
    feedback: tuple
    pending: tuple
    content: tuple
    bindings: tuple


def stage_game_tactic_feedback(db, expected):
    require(isinstance(expected, GameTacticExpectation), "Missing exact game tactic feedback replay")
    for table, columns, rows in (
        ("fork_retired", "card", expected.retired),
        ("feedback_solutions", "puzzle,version,fen,moves,branches", expected.solutions),
        ("feedback_records", "card,fen,best,version,played,depth,scores,targets", expected.feedback),
        ("feedback_pending", "card", expected.pending),
        ("feedback_content", "card,route,name,title,answers,hidden", expected.content),
        ("feedback_bindings", "puzzle,version,card", expected.bindings),
    ):
        db.execute(f"CREATE TEMP TABLE {table}({columns})")
        placeholders = ",".join("?" for _ in columns.split(","))
        db.executemany(f"INSERT INTO temp.{table} VALUES ({placeholders})",
                       ((card,) for card in rows) if table == "fork_retired" else rows)
    equal_rows(db, "SELECT * FROM temp.feedback_records", "SELECT * FROM main.game_tactic_feedback",
               "immutable game tactic feedback")
    equal_rows(db, "SELECT * FROM temp.feedback_pending",
               "SELECT * FROM main.game_tactic_feedback_pending", "deferred captures")
    scope = f"SELECT card FROM temp.fork_retired UNION SELECT card FROM temp.feedback_records"
    equal_rows(db, f"SELECT card FROM ({game_tactic_scope(db)})", scope, "game tactic migration scope")
    tables = {table for table, in db.execute("SELECT name FROM predecessor.sqlite_schema WHERE type='table'")}
    forks = "fork_findings" in tables
    capture = "capture_qualification" in tables
    fork_join = ("LEFT JOIN predecessor.fork_findings k ON k.game_id=t.game_id AND k.ply=t.game_ply"
                 if forks else "LEFT JOIN (SELECT NULL evidence, NULL roots) k ON 0")
    capture_join = ("LEFT JOIN predecessor.capture_qualification q ON q.game_id=t.game_id AND q.ply=t.game_ply"
                    if capture else "LEFT JOIN (SELECT NULL evidence, NULL outcome) q ON 0")
    kind = "t.game_discovery" if forks else "0"
    hide_title = ("c.title_after_answer" if any(
        name == "title_after_answer" for _, name, *_ in db.execute("PRAGMA predecessor.table_info(cards)"))
        else "0")
    equal_rows(db, "SELECT * FROM temp.feedback_solutions",
               """SELECT v.puzzle,v.version,v.fen,v.moves,v.branches FROM main.lichess_versions v
                  JOIN temp.feedback_solutions e USING(puzzle,version)""", "published game tactic solution details")
    require(db.execute(f"""
        SELECT 1 FROM temp.feedback_records f
        JOIN predecessor.tactics t ON t.id=f.card
        JOIN predecessor.cards c ON c.id=t.id
        {capture_join}
        {fork_join}
        LEFT JOIN temp.feedback_content n ON n.card=f.card
        LEFT JOIN temp.feedback_solutions v ON v.puzzle='exercise:' || f.card AND v.version=f.version
        WHERE f.fen IS NOT c.fen OR f.played IS NOT c.played_move OR f.best=f.played
           OR f.depth<>10 OR json_extract(f.scores,'$[0].first_move') IS NOT f.best
           OR f.scores IS NOT json_extract(CASE WHEN {kind} THEN k.evidence ELSE q.evidence END,'$.lines')
           OR n.answers IS NOT json_array(f.best) OR json_extract(n.route,'$.fen') IS NOT f.fen
           OR json_extract(n.route,'$.moves[0]') IS NOT f.best
           OR CASE WHEN {kind} THEN (
               f.version<>'2' OR json_array_length(f.targets)<>2 OR v.fen IS NOT f.fen
               OR json_array_length(v.branches) IS NOT 1 OR json_extract(v.branches,'$[0].moves') IS NOT v.moves
               OR json_extract(n.route,'$.moves') IS NOT v.moves OR n.hidden IS NOT 1 OR n.name IS NOT n.title
               OR NOT EXISTS(SELECT 1 FROM json_each(k.roots) root
                    WHERE json_extract(root.value,'$.movement')=f.best
                      AND json_extract(root.value,'$.targets')=f.targets
                      AND n.title=upper(substr(json_extract(root.value,'$.piece'),1,1))
                                  || substr(json_extract(root.value,'$.piece'),2) || ' fork')
           ) ELSE (
               f.version<>'' OR f.targets<>'[]' OR n.name IS NOT t.name OR n.title IS NOT c.title
               OR n.hidden IS NOT {hide_title} OR json_array_length(n.route,'$.moves') IS NOT 1
           ) END
        LIMIT 1
    """).fetchone() is None, "Game tactic content differs from its saved qualification")
    if capture:
        require(db.execute(f"""
            SELECT 1 FROM temp.fork_retired r JOIN predecessor.tactics t ON t.id=r.card
            JOIN predecessor.cards c ON c.id=r.card
            JOIN predecessor.capture_qualification q ON q.game_id=t.game_id AND q.ply=t.game_ply
            WHERE {kind}=0 AND q.outcome IN ('kept','narrowed','published')
              AND CASE WHEN json_valid(q.evidence) THEN
                   json_extract(q.evidence,'$.status')='evaluated'
                   AND json_extract(q.evidence,'$.depth')=10
                   AND json_extract(q.evidence,'$.lines[0].first_move')<>c.played_move
                   AND EXISTS(SELECT 1 FROM json_each(c.answers) a
                       WHERE a.value=json_extract(q.evidence,'$.lines[0].first_move'))
                  ELSE 0 END
            LIMIT 1
        """).fetchone() is None, "Retired a capture with an accepted unique-best verdict")
    if forks and any(name == "branches" for _, name, *_ in db.execute("PRAGMA predecessor.table_info(lichess_versions)")):
        # The pinned predecessor solution is independent proof that the same
        # qualified root has a payoff. An alternate-only proof permits retirement.
        require(db.execute("""
            SELECT 1 FROM temp.fork_retired r JOIN predecessor.tactics t ON t.id=r.card
            JOIN predecessor.cards c ON c.id=r.card
            JOIN predecessor.fork_findings k ON k.game_id=t.game_id AND k.ply=t.game_ply
            JOIN predecessor.lichess_cards p ON p.card=r.card AND p.puzzle='exercise:' || r.card
            JOIN predecessor.lichess_versions v ON v.puzzle=p.puzzle AND v.version=p.version
            WHERE t.game_discovery=1 AND k.outcome='published'
              AND k.fen=c.fen AND v.fen=c.fen AND k.played_move=c.played_move
              AND k.verified_move<>c.played_move
              AND CASE WHEN json_valid(k.evidence) THEN
                   json_extract(k.evidence,'$.status')='evaluated'
                   AND json_extract(k.evidence,'$.depth')=10
                   AND length(json_extract(k.evidence,'$.engine')) BETWEEN 1 AND 128
                   AND json_extract(k.evidence,'$.lines[0].first_move')=k.verified_move
                   AND EXISTS(SELECT 1 FROM json_each(k.evidence,'$.lines') root
                       WHERE json_extract(root.value,'$.first_move')=c.played_move)
                  ELSE 0 END
              AND EXISTS(SELECT 1 FROM json_each(CASE WHEN json_valid(v.branches) THEN v.branches END) branch
                  WHERE json_type(branch.value,'$.moves')='array'
                    AND json_array_length(branch.value,'$.moves')>=3
                    AND json_extract(branch.value,'$.moves[0]')=k.verified_move)
            LIMIT 1
        """).fetchone() is None, "Retired a fork with a certified payoff for its qualified root")
    bindings = "SELECT 'exercise:' || card AS puzzle,version,card FROM temp.feedback_records WHERE version='2'"
    equal_rows(db, bindings, "SELECT * FROM temp.feedback_bindings", "game tactic feedback bindings")
    equal_rows(db, f"SELECT puzzle,version FROM ({bindings})",
               "SELECT puzzle,version FROM temp.feedback_solutions", "game tactic feedback solution identities")
    pending_scope = ("""EXISTS(SELECT 1 FROM predecessor.capture_qualification q
                       WHERE q.game_id=t.game_id AND q.ply=t.game_ply AND q.outcome IS NULL)"""
                     if capture else """EXISTS(SELECT 1 FROM predecessor.missed_captures q
                       WHERE q.game_id=t.game_id AND q.ply=t.game_ply)""")
    equal_rows(db, f"""SELECT t.id FROM predecessor.tactics t JOIN temp.fork_retired r ON r.card=t.id
                      WHERE {kind}=0 AND {pending_scope}""", "SELECT * FROM temp.feedback_pending",
               "deferred capture source scope")


def game_tactic_preserved_rows(db, name, quoted, prior, expected):
    if name in ("cards", "tactics"):
        changed = ({"title": "title", "answers": "answers", "title_after_answer": "hidden"}
                   if name == "cards" else {"name": "name", "route": "route"})
        values = []
        for column in quoted:
            key = column.strip('"')
            if key == "retired":
                values.append(f"CASE WHEN r.card IS NOT NULL THEN 1 ELSE o.retired END AS {column}")
            elif key in changed:
                values.append(f"CASE WHEN f.card IS NOT NULL THEN f.{changed[key]} ELSE o.{column} END AS {column}")
            else:
                values.append(f"o.{column}")
        return (f"SELECT {', '.join(values)} FROM ({prior}) o "
                "LEFT JOIN temp.feedback_content f ON f.card=o.id "
                "LEFT JOIN temp.fork_retired r ON r.card=o.id")
    if name == "lichess_cards":
        return (f"SELECT * FROM ({prior}) o WHERE o.card NOT IN (SELECT card FROM temp.feedback_bindings) "
                "UNION ALL SELECT puzzle,version,card FROM temp.feedback_bindings")
    if name == "lichess_versions":
        fields = ", ".join(quoted)
        projected = (f"SELECT {fields} FROM temp.feedback_solutions")
        return f"{prior} UNION ALL {projected}"
    return fork_retirement_projection(db, name, quoted, prior, expected)


GAME_MATE_SCHEMA = 63


def stage_game_mate_audit(db, feedback_upgrade):
    scope = game_tactic_scope(db)
    if feedback_upgrade:
        scope = f"SELECT card FROM ({scope}) WHERE card NOT IN (SELECT card FROM temp.fork_retired)"
    db.execute(f"CREATE TEMP TABLE expected_mate_audit AS {scope}")
    equal_rows(db, "SELECT card,NULL AS outcome FROM temp.expected_mate_audit",
               "SELECT card,outcome FROM main.game_mate_audit", "unresolved game mate audits")
    for table in ("game_mate_cards", "game_mate_findings", "archived_game_tactic_content"):
        require(db.execute(f"SELECT 1 FROM main.{table} LIMIT 1").fetchone() is None,
                f"Migration unexpectedly published {table}")
    db.execute("""CREATE TEMP TABLE expected_mate_jobs AS
                  SELECT * FROM main.jobs WHERE 0""")
    columns = """id,provider,username,operation,payload,cursor,status,added,existing,rejected,
                 found,error,parent_id,upload_file,ready_order,window_offset,window_rejected,
                 replay_upload,detector_game,detector_version,feedback_cursor"""
    next_id, = db.execute("SELECT coalesce(max(id),0)+1 FROM predecessor.jobs").fetchone()
    ready_order, = db.execute("SELECT last_order FROM predecessor.job_ready_clock").fetchone()
    audit_id = None
    if db.execute("SELECT 1 FROM temp.expected_mate_audit LIMIT 1").fetchone():
        audit_id = next_id
        ready_order += 1
        db.execute(f"""INSERT INTO temp.expected_mate_jobs({columns})
                    VALUES (?,'archive','','mate_audit',NULL,NULL,'queued',0,0,0,0,
                            NULL,NULL,NULL,?,0,0,0,NULL,1,NULL)""", (audit_id, ready_order))
        next_id += 1
    through, = db.execute("SELECT coalesce(max(ordinal),0) FROM main.games").fetchone()
    if through:
        ready_order += 1
        cursor = json.dumps({"v2": {"after_ordinal": 0, "legacy_after_id": None, "through": through}},
                            separators=(",", ":"), sort_keys=True)
        db.execute(f"""INSERT INTO temp.expected_mate_jobs({columns})
                    VALUES (?,'archive','','mate_backfill',NULL,?,'queued',0,0,0,0,
                            NULL,NULL,NULL,?,0,0,0,NULL,1,NULL)""", (next_id, cursor, ready_order))
    equal_rows(db, f"SELECT {columns} FROM temp.expected_mate_jobs",
               f"SELECT {columns} FROM main.jobs WHERE operation IN ('mate_audit','mate_backfill')",
               "game mate jobs and frozen archive cutoff")
    db.execute("""CREATE TEMP TABLE expected_mate_job_games AS
                  SELECT DISTINCT ? AS job_id,t.game_id,0 AS scanned
                  FROM temp.expected_mate_audit a JOIN predecessor.tactics t ON t.id=a.card""",
               (audit_id,))
    return tuple(card for card, in db.execute("SELECT card FROM temp.expected_mate_audit ORDER BY card"))


def game_mate_preserved_rows(db, name, quoted, prior, queue):
    if name in ("cards", "tactics") and '"retired"' in quoted:
        columns = [f"o.{column}" for column in quoted]
        columns[quoted.index('"retired"')] = (
            "CASE WHEN o.id IN (SELECT card FROM temp.expected_mate_audit) THEN 1 ELSE o.retired END AS retired"
        )
        return f"SELECT {', '.join(columns)} FROM ({prior}) o"
    if name in queue:
        columns = ", ".join(quoted)
        stage = f"mate_expected_{name}"
        db.execute(f"CREATE TEMP TABLE {stage} AS SELECT {columns} FROM predecessor.{name} LIMIT 0")
        placeholders = ", ".join("?" for _ in quoted)
        db.executemany(f"INSERT INTO temp.{stage} VALUES ({placeholders})", queue[name])
        scope = FORK_QUEUE_SCOPE[name].replace("temp.fork_retired", "temp.mate_projection_cards")
        return (f"SELECT {columns} FROM ({prior}) AS retained WHERE NOT ({scope}) "
                f"UNION ALL SELECT {columns} FROM temp.{stage}")
    if name == "job_ready_clock":
        return (f"SELECT singleton,last_order+(SELECT count(*) FROM temp.expected_mate_jobs) "
                f"AS last_order FROM ({prior})")
    extra = {"jobs": "expected_mate_jobs", "job_games": "expected_mate_job_games"}.get(name)
    if extra:
        return f"{prior} UNION ALL SELECT {', '.join(quoted)} FROM temp.{extra}"
    return prior


FORK_FOLLOWUP_SCHEMA = 64
FORK_CAPTURE_PRECEDENCE_SCHEMA = 68


def stage_fork_followup_hold(db, feedback_upgrade, mate_upgrade):
    db.execute("CREATE TEMP TABLE fork_followup_hold(game_id,ply,card PRIMARY KEY,version,awaiting_mate)")
    tables = {name for name, in db.execute("SELECT name FROM predecessor.sqlite_schema WHERE type='table'")}
    if "fork_findings" in tables:
        bindings = "temp.feedback_bindings" if feedback_upgrade else "predecessor.lichess_cards"
        pending = ("temp.expected_mate_audit" if mate_upgrade else
                   "(SELECT card FROM predecessor.game_mate_audit WHERE outcome IS NULL OR outcome='awaiting_capture')")
        mate_outcome = ("" if mate_upgrade else
                        """AND NOT EXISTS(SELECT 1 FROM predecessor.game_mate_findings m
                                          WHERE m.game_id=t.game_id AND m.ply=t.game_ply)""")
        db.execute(f"""INSERT INTO temp.fork_followup_hold
            SELECT t.game_id,t.game_ply,t.id,l.version,a.card IS NOT NULL
            FROM predecessor.tactics t JOIN predecessor.cards c ON c.id=t.id
            JOIN {bindings} l ON l.card=t.id
            JOIN predecessor.fork_findings f ON f.game_id=t.game_id AND f.ply=t.game_ply
            LEFT JOIN {pending} a ON a.card=t.id
            WHERE t.game_discovery=1 AND t.retired=c.retired AND c.quarantined=0
              AND (t.retired=0 OR a.card IS NOT NULL)
              AND f.outcome='published' {mate_outcome}""")
    equal_rows(db, "SELECT game_id,ply,card,version,awaiting_mate,NULL,0,0,0,NULL FROM temp.fork_followup_hold",
               "SELECT game_id,ply,card,version,awaiting_mate,outcome,learner_mate,retry_at,failures,last_error "
               "FROM main.fork_payoff_recheck",
               "pending fork payoff rechecks")
    archived = ("SELECT game_id,ply,dataset,detector_version,fen,position_id,played_move,roots,outcome "
                "FROM main.retained_fork_verdicts")
    expected = """SELECT f.game_id,f.ply,m.dataset,f.detector_version,f.fen,f.position_id,
                         f.played_move,f.roots,f.outcome
                  FROM predecessor.fork_findings f CROSS JOIN predecessor.metadata m
                  WHERE f.outcome IS NOT NULL""" if "fork_findings" in tables else f"{archived} WHERE 0"
    equal_rows(db, expected, archived, "retained fork verdicts")
    return tuple(card for card, in db.execute(
        "SELECT card FROM temp.fork_followup_hold WHERE awaiting_mate=0 ORDER BY card"))


def stage_fork_capture_precedence(db):
    db.execute("""CREATE TEMP TABLE precedence_reopened AS
        SELECT t.game_id,t.game_ply AS ply,t.id AS card,l.version,
               EXISTS(SELECT 1 FROM predecessor.game_mate_audit a
                      WHERE a.card=t.id AND (a.outcome IS NULL OR a.outcome='awaiting_capture'))
               AS awaiting_mate
        FROM predecessor.tactics t
        JOIN predecessor.cards c ON c.id=t.id
        JOIN predecessor.lichess_cards l ON l.card=t.id
        JOIN predecessor.fork_findings f ON f.game_id=t.game_id AND f.ply=t.game_ply
        WHERE t.game_discovery=1 AND t.retired=0 AND c.retired=0 AND c.quarantined=0
          AND f.outcome='published'
          AND NOT EXISTS(SELECT 1 FROM predecessor.game_mate_findings m
                         WHERE m.game_id=t.game_id AND m.ply=t.game_ply)
          AND NOT EXISTS(SELECT 1 FROM predecessor.fork_payoff_recheck r
                         WHERE r.game_id=t.game_id AND r.ply=t.game_ply AND r.outcome IS NULL)
    """)
    db.execute("""CREATE TEMP TABLE expected_precedence_rechecks AS
        SELECT r.game_id,r.ply,r.card,r.version,r.awaiting_mate,r.outcome,
               r.learner_mate,r.retry_at,r.failures,r.last_error
        FROM predecessor.fork_payoff_recheck r
        WHERE NOT EXISTS(SELECT 1 FROM temp.precedence_reopened h
                         WHERE h.game_id=r.game_id AND h.ply=r.ply)
        UNION ALL
        SELECT game_id,ply,card,version,awaiting_mate,NULL,0,0,0,NULL
        FROM temp.precedence_reopened
    """)
    equal_rows(db, """SELECT f.game_id,f.ply,m.dataset,f.detector_version,f.fen,f.position_id,
                             f.played_move,f.roots,r.version,coalesce(r.outcome,f.outcome)
                      FROM predecessor.fork_findings f CROSS JOIN predecessor.metadata m
                      LEFT JOIN predecessor.fork_payoff_recheck r USING(game_id,ply)
                      WHERE (r.card IS NULL AND f.outcome IS NOT NULL)
                         OR r.outcome IN ('kept','published')""",
               """SELECT game_id,ply,dataset,detector_version,fen,position_id,
                         played_move,roots,recheck_version,outcome
                  FROM main.retained_fork_precedence_verdicts""",
               "pre-precedence accepted fork verdicts")
    db.execute("""CREATE TEMP TABLE fork_followup_hold AS
        SELECT r.card FROM temp.expected_precedence_rechecks r
        JOIN predecessor.cards c ON c.id=r.card
        WHERE r.outcome IS NULL AND r.awaiting_mate=0 AND c.retired=0 AND c.quarantined=0
    """)
    return tuple(card for card, in db.execute("SELECT card FROM temp.fork_followup_hold ORDER BY card"))


def fork_followup_hold_projection(db, name, columns, prior, queue):
    if name in ("tactics", "cards"):
        selected = ", ".join(
            "CASE WHEN h.card IS NULL THEN o.retired ELSE 1 END" if column == '"retired"'
            else f"o.{column}" for column in columns)
        return (f"SELECT {selected} FROM ({prior}) o "
                "LEFT JOIN temp.fork_followup_hold h ON h.card=o.id")
    return fork_retirement_projection(db, name, columns, prior, queue, "fork_combined_retired")


PERSONAL_TACTIC_ORDER_SCHEMA = 69


def stage_personal_tactic_order(db, schema, tables):
    """Derive the removed introductions from the predecessor, never the trial."""
    db.execute("CREATE TEMP TABLE unscheduled_personal_tactics(card TEXT PRIMARY KEY)")
    if "prepared_queue" in tables:
        if schema >= 67:
            expected = """SELECT card_id FROM predecessor.prepared_queue
                          WHERE tactic_source IS NOT NULL AND due_at IS NULL"""
        else:
            accepted = ["(c.source_game_id IS NOT NULL AND c.source_ply IS NOT NULL)"]
            if schema >= 23:
                accepted.extend((
                    "c.capture_order IS NOT NULL",
                    "EXISTS(SELECT 1 FROM predecessor.tactic_capture_receipts r WHERE r.card_id=c.id)",
                ))
            if schema >= 38:
                accepted.append("EXISTS(SELECT 1 FROM predecessor.captured_tactic_repairs r WHERE r.corrected_card=c.id)")
            expected = f"""SELECT p.card_id FROM predecessor.prepared_queue p
                           JOIN predecessor.cards c ON c.id=p.card_id
                           WHERE p.kind='tactic' AND p.due_at IS NULL AND ({' OR '.join(accepted)})"""
        db.execute(f"INSERT INTO temp.unscheduled_personal_tactics {expected}")

    db.execute("""CREATE TEMP TABLE released_ordinary_slots(
                    day TEXT, kind TEXT, generation INTEGER, total INTEGER, ready INTEGER,
                    PRIMARY KEY(day,kind,generation))""")
    if "daily_new_size" in tables:
        db.execute("""INSERT INTO temp.released_ordinary_slots
            SELECT n.day,n.kind,n.generation,count(*),sum(n.waiting=0)
            FROM predecessor.daily_new n
            JOIN temp.unscheduled_personal_tactics p ON p.card=n.card_id
            WHERE n.committed=0 GROUP BY n.day,n.kind,n.generation""")

    for table, column, value in (("daily_clock", "personal_tactics", 0),
                                 ("study_order_entry", "affects_kind_order", 1)):
        require(db.execute(f"SELECT 1 FROM main.{table} WHERE {column} IS NOT ? LIMIT 1",
                           (value,)).fetchone() is None,
                f"Invalid initial {column} in schema 69")


def personal_tactic_order_projection(name, columns, prior):
    personal = "SELECT card FROM temp.unscheduled_personal_tactics"
    if name == "daily_new":
        return (f"SELECT o.* FROM ({prior}) o "
                f"WHERE NOT (o.committed=0 AND o.card_id IN ({personal}))")
    changed = {}
    join = ""
    if name == "daily_clock":
        changed = {"tactics": f"o.tactics+EXISTS({personal})"}
    elif name == "daily_new_size":
        join = """LEFT JOIN temp.released_ordinary_slots d
            ON (d.day,d.kind,d.generation)=(o.day,o.kind,o.generation)"""
        changed = {"total": "o.total-coalesce(d.total,0)", "ready": "o.ready-coalesce(d.ready,0)"}
    elif name == "study_order_state":
        # The tactic clock invalidates the captured or published revision
        # first. A subsequent slot removal can invalidate the other token
        # only if it exactly matches that newly incremented revision.
        changed = {"revision": f"""o.revision + CASE WHEN EXISTS({personal})
            AND (o.basis=o.revision OR o.captured_revision=o.revision) THEN 1 + CASE
                WHEN (o.basis=o.revision+1 OR o.captured_revision=o.revision+1)
                AND EXISTS(SELECT 1 FROM temp.released_ordinary_slots s
                           JOIN predecessor.daily_day d ON d.day=s.day
                           JOIN predecessor.daily_clock c ON c.current_day=d.day
                           WHERE s.generation=CASE s.kind WHEN 'opening'
                                 THEN d.opening_new_head ELSE d.tactic_new_head END)
                THEN 1 ELSE 0 END
            ELSE 0 END"""}
    if not changed:
        return prior
    values = []
    for column in columns:
        field = changed.get(column.strip('"'), f"o.{column}")
        values.append(f"{field} AS {column}")
    return f"SELECT {', '.join(values)} FROM ({prior}) o {join}"


GAME_PUZZLE_RECENCY_SCHEMA = 70
STUDY_ORDER_FENCE_SCHEMA = 74
CANONICAL_OPENING_ROUTE_SCHEMA = 77


def archived_game_day(display, utc, date):
    require(all(value is None or isinstance(value, str) for value in (display, utc, date)),
            "Unexpected archived game date type")
    recorded = utc if utc is not None else date
    value = display if recorded is None else recorded
    if value is None:
        return None

    # Match the migration's Chrono calendar formats. Only the recorded ISO
    # format permits whitespace immediately before separators or at the end.
    space = r"[^\S\x1c-\x1f]*"
    gap = space if recorded is not None else ""
    separator = "-" if recorded is not None else r"[.-]"
    match = re.fullmatch(rf"{space}([+-][0-9]+|[0-9]{{1,4}}){gap}({separator})"
                         rf"{space}([0-9]{{1,2}}){gap}\2{space}([0-9]{{1,2}}){gap}", value)
    if not match:
        return None
    year, _, month, day = match.groups()
    digits = year.lstrip("+-0") or "0"
    if len(digits) > 6:
        return None
    year = -int(digits) if year.startswith("-") else int(digits)
    month, day = int(month), int(day)
    if not (-262143 <= year <= 262142 and 1 <= month <= 12
            and 1 <= day <= monthrange(year, month)[1]):
        return None
    iso_year = f"{year:04d}" if 0 <= year <= 9999 else f"{year:+05d}"
    return f"{iso_year}-{month:02d}-{day:02d}"


def stage_game_puzzle_recency(db):
    """Verify new dates and derive only the permitted schema-70 projection changes."""
    db.execute("CREATE TEMP TABLE expected_game_puzzle_day(card TEXT PRIMARY KEY, played_day TEXT)")
    sources = db.execute("""SELECT c.id,substr(g.played_on,1,64),
                  CASE WHEN json_valid(g.occurrence) THEN json_extract(g.occurrence,'$[0]') END,
                  CASE WHEN json_valid(g.occurrence) THEN json_extract(g.occurrence,'$[2]') END
              FROM predecessor.cards c LEFT JOIN predecessor.games g ON g.id=c.source_game_id
              WHERE c.kind='tactic' AND c.source_game_id IS NOT NULL AND c.source_ply IS NOT NULL""")
    db.executemany("INSERT INTO temp.expected_game_puzzle_day VALUES (?,?)",
                   ((card, archived_game_day(display, utc, date)) for card, display, utc, date in sources))
    equal_rows(db, "SELECT card,played_day FROM temp.expected_game_puzzle_day",
               "SELECT card,played_day FROM main.game_puzzle_day", "game_puzzle_day")
    equal_rows(db, """SELECT p.card_id,g.played_day FROM predecessor.prepared_queue p
                     LEFT JOIN temp.expected_game_puzzle_day g ON g.card=p.card_id""",
               "SELECT card_id,game_played_day FROM main.prepared_queue", "prepared game day")

    dated, dated_due, unreserved, unreserved_due = db.execute("""
        SELECT count(*) FILTER (WHERE g.played_day IS NOT NULL),
               count(*) FILTER (WHERE g.played_day IS NOT NULL AND p.due_at IS NOT NULL),
               count(*) FILTER (WHERE p.reserved=0),
               count(*) FILTER (WHERE p.reserved=0 AND p.due_at IS NOT NULL)
        FROM predecessor.prepared_queue p
        LEFT JOIN temp.expected_game_puzzle_day g ON g.card=p.card_id
        WHERE p.active=1 AND p.tactic_source='games'""").fetchone()
    current_day = "(SELECT current_day FROM predecessor.daily_clock WHERE singleton=1)"
    clear_due = bool(dated_due or unreserved_due) and db.execute(f"""
        SELECT 1 FROM predecessor.daily_day WHERE day={current_day} AND due_head IS NOT NULL
    """).fetchone() is not None

    # Each dated active row offers a revision fence. Clearing the current
    # due head and the final unreserved-game check each offer one more. Only
    # a consecutive match to existing published or captured tokens advances it.
    fences = dated + int(clear_due) + int(unreserved > 0)
    order_revision = f"""o.revision + CASE
        WHEN {fences}>0 AND o.revision IN (o.basis,o.captured_revision) THEN 1 + CASE
            WHEN {fences}>1 AND o.revision+1 IN (o.basis,o.captured_revision) THEN 1 ELSE 0 END
        ELSE 0 END"""
    changes = {"daily_clock": {"coverage": f"o.coverage+{dated_due}"},
               "study_order_state": {"revision": order_revision}}
    if clear_due:
        changes["daily_day"] = {column: f"CASE WHEN o.day={current_day} THEN NULL ELSE o.{column} END"
                                for column in ("due_head", "due_coverage")}
    return changes


def retained_game_output_kind(provider, operation, has_source):
    if provider in ("lichess", "chesscom") and operation in ("new", "all"):
        return "provider"
    if provider != "archive":
        return None
    if operation == "compare_game":
        return "comparison"
    if operation in ("compare_all", "compare_new"):
        return "detector" if has_source else "feeder"
    if operation in ("capture_all", "capture_new", "fork_all", "fork_new",
                     "mate_all", "mate_backfill", "mate_new", "mate_audit"):
        return "detector"
    return None


def retained_game_payloads(db, before):
    migration = db.execute("SELECT singleton,ready,last_job FROM main.game_payload_migration").fetchall()
    require(len(migration) == 1 and migration[0][:2] == (1, 1), "Games payload migration did not finish")
    leases = []
    for job, provider, operation, has_source in db.execute(
        """SELECT id,provider,operation,upload_file IS NOT NULL OR payload IS NOT NULL
           FROM predecessor.jobs WHERE status<>'done' OR upload_file IS NOT NULL OR payload IS NOT NULL
           ORDER BY id"""
    ):
        kind = retained_game_output_kind(provider, operation, has_source)
        if kind is not None:
            leases.append((job, kind, 1))
    require(db.execute("SELECT job,kind,grandfathered FROM main.game_output_lease ORDER BY job").fetchall()
            == leases, "Retained Games output leases differ")
    require(db.execute("""SELECT 1 FROM main.jobs
                          WHERE deferred_intake IS NOT NULL OR intake_visible IS NOT 1 LIMIT 1""").fetchone()
            is None, "Migration changed predecessor Games admission or visibility")
    source_rows = db.execute(
        """SELECT id,provider,operation,upload_file,length(CAST(payload AS BLOB))
           FROM predecessor.jobs WHERE upload_file IS NOT NULL OR payload IS NOT NULL ORDER BY id"""
    )
    expected = set()
    byte_count = 0
    witness = hashlib.sha256()
    last_job = None
    caps = {"pgn": 64 * 1024**2, "provider": 32 * 1024**2, "detector": 32 * 1024**2,
            "comparison": GAME_PAYLOAD_CHUNK}
    for job, provider, operation, file, inline_size in source_rows:
        last_job = job
        kind = "pgn" if (provider, operation) == ("pgn", "upload") else retained_game_output_kind(
            provider, operation, has_source=True)
        require(kind in caps, f"Unexpected retained Games payload owner for job {job}")
        cap = caps[kind]
        if file is None:
            require(kind == "pgn" and 0 <= inline_size <= cap, f"Invalid inline Games payload for job {job}")
            inline, = db.execute("SELECT CAST(payload AS BLOB) FROM predecessor.jobs WHERE id=?", (job,)).fetchone()
            size = inline_size
            source = BytesIO(inline)
        else:
            require(inline_size is None and re.fullmatch(r"[0-9a-fA-F]{32}", file),
                    f"Invalid retained Games sidecar identity for job {job}")
            path = regular_file(before.with_suffix(".uploads"), file)
            size = path.stat().st_size
            source = path.open("rb")
        identity = f"legacy-{job}"
        with source:
            require(size <= cap, f"Retained Games payload exceeds its limit for job {job}")
            output_job, basis = (None, None) if kind == "pgn" else (job, "predecessor")
            require(db.execute(
                """SELECT kind,size,written,state,reap_after,grandfathered,output_job,output_basis
                   FROM main.game_payload WHERE id=?""", (identity,)
            ).fetchone() == (kind, size, size, 1, 0, 1, output_job, basis),
                    f"Games payload attachment differs for job {job}")
            require(db.execute("SELECT game_payload_id FROM main.jobs WHERE id=?", (job,)).fetchone()
                    == (identity,), f"Retained Games payload identity differs for job {job}")
            archive = db.execute(
                "SELECT source,bytes,digest FROM main.game_payload_legacy_archive WHERE job=?", (job,)
            ).fetchone()
            require(archive is not None and archive[:2] == (file or "inline", size),
                    f"Games payload archive differs for job {job}")
            source_sha = hashlib.sha256()
            stored_sha = hashlib.sha256()
            chunks = db.execute(
                "SELECT ordinal,bytes,sha256 FROM main.game_payload_chunk WHERE payload=? ORDER BY ordinal",
                (identity,)
            )
            for ordinal, offset in enumerate(range(0, size, GAME_PAYLOAD_CHUNK)):
                length = min(GAME_PAYLOAD_CHUNK, size - offset)
                data = source.read(length)
                chunk = chunks.fetchone()
                require(len(data) == length and chunk is not None and chunk[:2] == (ordinal, data),
                        f"Retained Games payload bytes differ for job {job} at offset {offset}")
                require(chunk[2] == hashlib.sha256(chunk[1]).digest(),
                        f"Retained Games payload chunk digest differs for job {job} at offset {offset}")
                source_sha.update(data)
                stored_sha.update(chunk[1])
            require(chunks.fetchone() is None and source.read(1) == b"",
                    f"Retained Games payload length differs for job {job}")
            require(archive[2] == source_sha.hexdigest() == stored_sha.hexdigest(),
                    f"Retained Games payload archive digest differs for job {job}")
        witness.update(f"{job}:{kind}:{size}:{source_sha.hexdigest()}\n".encode("ascii"))
        expected.add(identity)
        byte_count += size
    require(migration[0][2] == last_job, "Games payload migration checkpoint differs")
    require(db.execute("""SELECT singleton,files,bytes,worker_files,worker_bytes,
                                 provider_files,detector_files,comparison_files
                          FROM main.game_payload_quota""").fetchall() == [(1, len(expected), byte_count, 0, 0, 0, 0, 0)],
            "Retained Games payload quota differs")
    actual = {identity for identity, in db.execute("SELECT id FROM main.game_payload")}
    require(actual == expected, "Unexpected retained Games payloads")
    require(db.execute("SELECT count(*) FROM main.game_payload_legacy_archive").fetchone() == (len(expected),),
            "Unexpected retained Games payload archive entries")
    require(db.execute(
        """SELECT 1 FROM main.jobs WHERE game_payload_id IS NOT NULL AND NOT EXISTS
           (SELECT 1 FROM main.game_payload_legacy_archive a
            WHERE a.job=jobs.id AND jobs.game_payload_id='legacy-' || a.job) LIMIT 1"""
    ).fetchone() is None, "A job gained an unexpected retained Games payload attachment")
    return {"retained_game_payloads": len(expected), "retained_game_output_leases": len(leases),
            "retained_game_payload_bytes": byte_count,
            "retained_game_payload_sha256": witness.hexdigest()}


def verify_opening_miss_authority(db):
    basis = """SELECT r.card,p.availability_version AS availability,d.authoring,r.epoch
               FROM predecessor.current_opening_catalog_reply r
               JOIN predecessor.prepared_queue p ON p.card_id=r.card AND p.active=1 AND p.kind='opening'
               CROSS JOIN predecessor.daily_clock d"""
    equal_rows(db, basis, "SELECT card,availability,authoring,epoch FROM main.opening_miss_legacy_basis",
               "opening miss legacy basis")
    equal_rows(db,
               "SELECT card_id,schedule_version FROM predecessor.prepared_queue "
               "WHERE kind='opening' AND schedule_version<>0",
               "SELECT card,revision FROM main.opening_learning_revision", "opening Learning revisions")
    epoch = ("coalesce((SELECT b.epoch FROM (" + basis + ") b "
             "WHERE b.card=o.target AND b.availability=o.availability),-1)")
    return epoch


def verify_coverage_apply_receipts(db, predecessor_tables):
    destination = "SELECT command,report,cards FROM main.applied_forecast"
    if "applied_forecast" not in predecessor_tables:
        equal_rows(db, "SELECT NULL,NULL,NULL WHERE 0", destination, "Coverage Apply receipts")
        return 0

    rank_exists = "coverage_rank_input" in predecessor_tables
    rank_count = "p.card_count" if rank_exists else "NULL"
    rank_join = ("LEFT JOIN predecessor.coverage_rank_input p ON p.report_id=a.report"
                 if rank_exists else "")
    source = f"""
        SELECT a.command,a.report,{rank_count} AS projected_cards,
               CASE WHEN json_valid(r.report) THEN
                   CASE WHEN json_type(r.report,'$.reach')='object' THEN
                       (SELECT CASE WHEN count(*)=count(DISTINCT entry.key) THEN count(*) END
                        FROM json_each(r.report,'$.reach') entry)
                   END
               END AS cards
        FROM predecessor.applied_forecast a
        LEFT JOIN predecessor.coverage_report r ON r.id=a.report
        {rank_join}
    """
    require(db.execute(
        f"SELECT 1 FROM ({source}) WHERE cards IS NULL "
        "OR (projected_cards IS NOT NULL AND projected_cards IS NOT cards) LIMIT 1"
    ).fetchone() is None, "Predecessor Coverage Apply receipt proof differs or is unavailable")
    equal_rows(db, f"SELECT command,report,cards FROM ({source})", destination, "Coverage Apply receipts")
    return db.execute("SELECT count(*) FROM predecessor.applied_forecast").fetchone()[0]


def verify_game_fork_review(db, predecessor_schema, predecessor_tables):
    destination = "SELECT game_id,ply,piece,movement FROM main.game_fork_review"
    if "fork_findings" not in predecessor_tables:
        source = "SELECT NULL,NULL,NULL,NULL WHERE 0"
    else:
        # Schema 49 first persisted the already accepted move. Earlier eligible
        # results recorded it as the first move of their verified evidence.
        movement = ("f.verified_move" if predecessor_schema >= 49 else
                    """CASE WHEN f.outcome IN ('published','kept','played_best')
                           THEN json_extract(f.evidence,'$.lines[0].first_move') END""")
        source = f"""
            SELECT f.game_id,f.ply,r.value ->> '$.piece',{movement}
            FROM predecessor.fork_findings f
            CROSS JOIN json_each(CASE WHEN {movement} IS NULL THEN '[]' ELSE f.roots END) r
            WHERE {movement} = (r.value ->> '$.movement')
        """
    equal_rows(db, source, destination, "Games fork review facts")
    return db.execute(f"SELECT count(*) FROM ({source})").fetchone()[0]


def fence_unvalidated_order(changes):
    basis = changes.get("basis", "o.basis")
    captured = changes.get("captured_revision", "o.captured_revision")
    revision = changes.get("revision", "o.revision")
    fence = f"o.singleton=1 AND (({basis}) IS NOT NULL OR ({captured}) IS NOT NULL)"
    return {
        **changes,
        "basis": f"CASE WHEN {fence} THEN NULL ELSE ({basis}) END",
        "captured_revision": f"CASE WHEN {fence} THEN NULL ELSE ({captured}) END",
        "revision": f"({revision}) + CASE WHEN {fence} THEN 1 ELSE 0 END",
    }


GAME_MATERIAL_MATE_SAFETY_SCHEMA = 95
GAME_TACTIC_RECONCILIATION_SCHEMA = 98
GAME_RECONCILIATION_PROJECTIONS = frozenset("""
    tactics cards lichess_cards lichess_versions game_tactic_feedback archived_game_tactic_content
    game_line_tactic_publication game_mate_cards game_mate_findings game_puzzle_collection
    missed_game_tactics game_puzzle_day prepared_queue daily_clock daily_day daily_due
    daily_due_size study_order_state
""".split())
GAME_RECONCILIATION_ADDITIONS = frozenset("""
    game_material_review_verdicts catalog_game_material_verdicts game_material_mate_facts
    game_tactic_demonstrations game_tactic_reconciliation archived_review_only_game_tactics
    archived_game_puzzle_membership game_review_exercise
""".split())


@dataclass(frozen=True)
class ReconciliationBinary:
    path: Path
    digest: str

    def verified_path(self):
        binary = regular_file(self.path.parent, self.path.name)
        require(sha256(binary) == self.digest, "The sealed game reconciliation executable changed")
        return binary


def game_tactic_reconciliation_upgrade(predecessor, schema):
    return (predecessor, schema) == (97, GAME_TACTIC_RECONCILIATION_SCHEMA)


def require_retained_rows(db, old, new, name):
    require(db.execute(f"SELECT 1 FROM (SELECT * FROM ({old}) EXCEPT SELECT * FROM ({new})) LIMIT 1").fetchone()
            is None,
            f"Reconciliation lost or changed {name}")


def verify_game_tactic_reconciliation(db):
    # This is an install audit of persisted effects. Chess and Catalog still
    # decide which recipe, route and comparison represent an occurrence.
    require(
        {name for name, in db.execute("""
            SELECT name FROM main.sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'
            EXCEPT SELECT name FROM predecessor.sqlite_schema WHERE type='table'
        """)} == GAME_RECONCILIATION_ADDITIONS,
        "Unexpected schema-98 reconciliation table inventory",
    )
    for table in sorted(GAME_RECONCILIATION_ADDITIONS):
        equal_rows(db, f"SELECT * FROM reconciled.{table}", f"SELECT * FROM main.{table}", table)
    for table in ("game_tactic_reconciliation", "game_tactic_demonstrations"):
        require(db.execute(f"SELECT 1 FROM main.{table} LIMIT 1").fetchone() is None,
                f"Stopped reconciliation left unexpected rows in {table}")
    require(db.execute("""SELECT 1 FROM main.simple_game_tactic_work
        WHERE exchange_variations IS NOT NULL OR exchange_step<>0 OR exchange_progress IS NOT NULL
        LIMIT 1""").fetchone() is None, "Stopped reconciliation admitted exchange work")

    db.executescript("""
        CREATE TEMP TABLE reconciliation_occurrences(game TEXT, ply INTEGER, PRIMARY KEY(game,ply)) WITHOUT ROWID;
        INSERT INTO reconciliation_occurrences
        SELECT game,ply FROM predecessor.game_puzzle_collection;
        INSERT OR IGNORE INTO reconciliation_occurrences
        SELECT t.game_id,t.game_ply FROM predecessor.tactics t
        JOIN predecessor.cards c ON c.id=t.id
        WHERE t.game_id IS NOT NULL AND t.game_ply IS NOT NULL AND t.retired=0 AND c.quarantined=0;
        INSERT OR IGNORE INTO reconciliation_occurrences
        SELECT f.game_id,f.ply FROM predecessor.game_mate_findings f
        JOIN predecessor.tactics t ON t.id=f.card AND t.retired=0
        JOIN predecessor.cards c ON c.id=t.id AND c.quarantined=0;
        CREATE TEMP TABLE reconciliation_cards(id TEXT PRIMARY KEY) WITHOUT ROWID;
        INSERT INTO reconciliation_cards
        SELECT t.id FROM main.tactics t JOIN reconciliation_occurrences o
        ON (o.game,o.ply)=(t.game_id,t.game_ply);
        CREATE TEMP TABLE reconciliation_promotions(id TEXT PRIMARY KEY) WITHOUT ROWID;
        INSERT INTO reconciliation_promotions
        SELECT t.id FROM predecessor.tactics t JOIN predecessor.game_puzzle_collection p
        ON (p.game,p.ply)=(t.game_id,t.game_ply)
        JOIN predecessor.cards c ON c.id=t.id
        WHERE p.mate=1 AND t.retired=0 AND c.retired=0 AND c.quarantined=0;
    """)
    for table, key, scope in (
        ("cards", "id", "reconciliation_cards"),
        ("tactics", "id", "reconciliation_cards"),
        ("lichess_cards", "card", "reconciliation_cards"),
        ("game_puzzle_day", "card", "reconciliation_cards"),
        ("prepared_queue", "card_id", "reconciliation_cards"),
        ("game_line_tactic_publication", "card", "reconciliation_promotions"),
        ("daily_due", "card_id", "reconciliation_promotions"),
    ):
        outside = f"WHERE NOT EXISTS(SELECT 1 FROM temp.{scope} s WHERE s.id=o.{key})"
        equal_rows(db, f"SELECT o.* FROM predecessor.{table} o {outside}",
                   f"SELECT o.* FROM main.{table} o {outside}", f"{table} outside reconciliation scope")

    # A source occurrence identifies the only rows whose mutable game content
    # can change. Old identity, issued recipes and accepted feedback survive.
    for table, updates in (
        ("tactics", {"name", "route", "retired", "game_discovery"}),
        ("cards", {"title", "answers", "title_after_answer", "retired"}),
        ("prepared_queue", {"active", "availability_version", "game_played_day"}),
    ):
        columns = ", ".join(f'"{row[1]}"' for row in db.execute(f"PRAGMA predecessor.table_info({table})")
                            if row[1] not in updates)
        require_retained_rows(db, f"SELECT {columns} FROM predecessor.{table}",
                              f"SELECT {columns} FROM main.{table}", f"{table} identity")
        if table != "prepared_queue":
            equal_rows(
                db, f"SELECT o.* FROM predecessor.{table} o "
                    "WHERE NOT EXISTS(SELECT 1 FROM temp.reconciliation_promotions p WHERE p.id=o.id)",
                f"SELECT o.* FROM main.{table} o JOIN predecessor.{table} old ON old.id=o.id "
                    "WHERE NOT EXISTS(SELECT 1 FROM temp.reconciliation_promotions p WHERE p.id=o.id)",
                f"{table} outside mate promotion",
            )
    for table in ("lichess_versions", "game_mate_cards", "game_tactic_feedback", "archived_game_tactic_content"):
        require_retained_rows(db, f"SELECT * FROM predecessor.{table}", f"SELECT * FROM main.{table}", table)
    require_retained_rows(db, "SELECT puzzle,card FROM predecessor.lichess_cards",
                          "SELECT puzzle,card FROM main.lichess_cards", "published card binding identities")
    require_retained_rows(db, """SELECT puzzle,version,card FROM predecessor.lichess_cards
                                WHERE card NOT IN (SELECT id FROM temp.reconciliation_promotions)""",
                          "SELECT puzzle,version,card FROM main.lichess_cards",
                          "published card versions outside mate promotion")
    require_retained_rows(db, "SELECT * FROM main.game_line_tactic_publication",
                          "SELECT * FROM predecessor.game_line_tactic_publication", "game line claims")
    verify_reconciled_due_counts(db)

    verify_reconciled_game_publication(db)
    require(db.execute("""
        SELECT 1 FROM main.lichess_versions v
        LEFT JOIN predecessor.lichess_versions prior USING(puzzle,version)
        LEFT JOIN main.lichess_cards l USING(puzzle,version)
        LEFT JOIN temp.reconciliation_cards addressed ON addressed.id=l.card
        WHERE prior.puzzle IS NULL AND addressed.id IS NULL LIMIT 1
    """).fetchone() is None, "Reconciliation added a version without its game tactic binding")
    require(db.execute("""
        SELECT 1 FROM main.game_mate_cards m
        LEFT JOIN predecessor.game_mate_cards prior USING(position_id)
        LEFT JOIN main.tactics t ON t.id=m.card
        LEFT JOIN predecessor.game_puzzle_collection p ON (p.game,p.ply)=(t.game_id,t.game_ply)
        WHERE prior.position_id IS NULL AND (p.game IS NULL OR p.mate<>1) LIMIT 1
    """).fetchone() is None, "Reconciliation added a canonical mate without a saved mate recipe")
    require(db.execute("""
        SELECT 1 FROM main.game_tactic_feedback f
        WHERE NOT EXISTS (
            SELECT 1 FROM predecessor.game_tactic_feedback old
            WHERE (old.card,old.fen,old.best,old.played,old.depth,old.scores,old.targets,old.arrows)
               IS (f.card,f.fen,f.best,f.played,f.depth,f.scores,f.targets,f.arrows)
        ) LIMIT 1
    """).fetchone() is None, "Reconciliation created comparison evidence")
    require(db.execute("""
        SELECT 1 FROM main.game_tactic_feedback f
        LEFT JOIN predecessor.game_tactic_feedback prior USING(card,fen,best,version)
        LEFT JOIN main.lichess_cards l USING(card,version)
        LEFT JOIN main.lichess_versions v ON (v.puzzle,v.version)=(l.puzzle,l.version)
        WHERE prior.card IS NULL AND (v.puzzle IS NULL OR v.fen IS NOT f.fen
                                     OR json_extract(v.moves,'$[0]') IS NOT f.best)
        LIMIT 1
    """).fetchone() is None, "Reconciliation retargeted feedback without the exact bound recipe")
    verify_reconciled_game_lesson_archives(db)

    for table in ("game_puzzle_collection", "missed_game_tactics"):
        keys = "game,ply" if table == "game_puzzle_collection" else "game_id,ply"
        require_retained_rows(db, f"SELECT {keys} FROM main.{table}",
                              "SELECT game,ply FROM temp.reconciliation_occurrences",
                              f"accepted occurrence for {table}")
    for table, archive, fields in (
        ("game_puzzle_collection", "archived_game_puzzle_membership", "game,ply"),
        ("missed_game_tactics", "archived_review_only_game_tactics",
         "game_id,ply,revision,mate,played,movement,continuation,played_cp,chosen_cp,best_cp"),
    ):
        require_retained_rows(db, f"SELECT * FROM main.{archive}",
                              f"SELECT * FROM predecessor.{table}", f"{archive} predecessor payloads")
        require_retained_rows(db, f"SELECT {fields} FROM predecessor.{table}",
                              f"SELECT {fields} FROM main.{table} UNION SELECT {fields} FROM main.{archive}",
                              f"{table} retained or archived payloads")
    verify_reconciled_game_reviews(db)

    require(db.execute("""
        SELECT 1 FROM predecessor.game_mate_findings o LEFT JOIN main.game_mate_findings n USING(game_id,ply)
        LEFT JOIN main.game_mate_cards m ON m.card=n.card
        WHERE (n.position_id,n.distance,n.outcome) IS NOT (o.position_id,o.distance,o.outcome)
           OR (n.card IS NOT o.card AND
               (o.card IS NOT NULL OR o.outcome<>'played'
                OR (m.position_id,m.distance) IS NOT (o.position_id,o.distance)))
        LIMIT 1
    """).fetchone() is None, "Reconciliation changed a predecessor mate verdict or existing card")
    require_retained_rows(db, "SELECT game_id,ply FROM main.game_mate_findings",
                          """SELECT game_id,ply FROM predecessor.game_mate_findings
                             UNION SELECT game,ply FROM predecessor.game_puzzle_collection WHERE mate=1
                             UNION SELECT t.game_id,t.game_ply FROM predecessor.tactics t
                             JOIN predecessor.game_mate_cards m ON m.card=t.id""",
                          "accepted mate occurrences")
    require(db.execute("""
        SELECT 1 FROM main.game_mate_findings n LEFT JOIN predecessor.game_mate_findings o USING(game_id,ply)
        WHERE (o.game_id IS NULL OR (o.card IS NULL AND n.card IS NOT NULL))
          AND NOT EXISTS (
              SELECT 1 FROM temp.reconciled_collection_bindings p
              JOIN main.lichess_cards l USING(puzzle,version)
              JOIN main.game_mate_cards m ON m.card=l.card
              WHERE (p.game,p.ply,p.mate)=(n.game_id,n.ply,1)
                AND (m.card,m.position_id,m.distance)=(n.card,n.position_id,n.distance)
                AND n.outcome=CASE WHEN p.found=1 THEN 'played' ELSE 'published' END
          ) LIMIT 1
    """).fetchone() is None, "Reconciliation attached a mate verdict without its exact active canonical binding")

    for table, updates in (
        ("daily_clock", {"sequence", "tactics", "personal_tactics", "coverage"}),
        ("daily_day", {"due_head", "due_coverage"}),
        ("study_order_state", {"revision"}),
    ):
        columns = ", ".join(f'"{row[1]}"' for row in db.execute(f"PRAGMA predecessor.table_info({table})")
                            if row[1] not in updates)
        equal_rows(db, f"SELECT {columns} FROM predecessor.{table}",
                   f"SELECT {columns} FROM main.{table}", f"{table} retained scheduling state")
    require(db.execute("""
        SELECT 1 FROM predecessor.daily_day o JOIN main.daily_day n USING(day)
        WHERE (n.due_head,n.due_coverage) IS NOT (o.due_head,o.due_coverage)
          AND (n.due_head IS NOT NULL OR n.due_coverage IS NOT NULL
               OR n.day IS NOT (SELECT current_day FROM predecessor.daily_clock))
        LIMIT 1
    """).fetchone() is None, "Reconciliation changed an unrelated due head")


def verify_reconciled_due_counts(db):
    require_retained_rows(db, "SELECT * FROM main.daily_due", "SELECT * FROM predecessor.daily_due",
                          "existing due entries")
    db.execute("""
        CREATE TEMP VIEW reconciliation_due_removals AS
        SELECT * FROM predecessor.daily_due
        EXCEPT SELECT * FROM main.daily_due
    """)
    require(db.execute("""
        SELECT 1 FROM temp.reconciliation_due_removals removed
        LEFT JOIN predecessor.cards old ON old.id=removed.card_id
        LEFT JOIN main.cards current ON current.id=removed.card_id
        LEFT JOIN predecessor.prepared_queue old_queue ON old_queue.card_id=removed.card_id
        LEFT JOIN main.prepared_queue new_queue ON new_queue.card_id=removed.card_id
        LEFT JOIN predecessor.daily_day day ON day.day=removed.day
        WHERE removed.day IS NOT (SELECT current_day FROM predecessor.daily_clock)
           OR (removed.generation IS NOT (SELECT due_generation FROM predecessor.daily_clock)
               AND removed.generation IS NOT day.due_head)
           OR (old.answers IS current.answers
               AND (old_queue.card_id IS NULL OR new_queue.card_id IS NULL
                    OR old_queue.active IS new_queue.active))
        LIMIT 1
    """).fetchone() is None, "Reconciliation removed a due entry outside its definition or availability change")
    # The existing DELETE trigger decrements the predecessor counter and
    # removes the key at zero. Unaffected keys retain their exact values.
    equal_rows(db, """
        WITH removed AS (
            SELECT day,generation,count(*) AS count FROM temp.reconciliation_due_removals GROUP BY day,generation
        )
        SELECT o.day,o.generation,o.remaining-coalesce(r.count,0)
        FROM predecessor.daily_due_size o LEFT JOIN removed r USING(day,generation)
        WHERE o.remaining>coalesce(r.count,0)
    """, "SELECT day,generation,remaining FROM main.daily_due_size", "reconciled due counts")


def verify_reconciled_game_publication(db):
    # Published FEN has already been normalized by Chess. Retained cards and
    # canonical mate aliases can share a board with different game counters.
    db.create_function("reconciliation_board", 1, lambda fen: fen.rsplit(" ", 2)[0] if fen else None,
                       deterministic=True)
    require(db.execute("""
        SELECT 1 FROM main.tactics t LEFT JOIN predecessor.tactics old ON old.id=t.id
        LEFT JOIN predecessor.game_puzzle_collection p ON (p.game,p.ply)=(t.game_id,t.game_ply)
        LEFT JOIN predecessor.lichess_versions saved USING(puzzle,version)
        LEFT JOIN main.lichess_cards binding ON binding.card=t.id
        LEFT JOIN main.lichess_versions issued ON (issued.puzzle,issued.version)=(binding.puzzle,binding.version)
        LEFT JOIN main.game_puzzle_collection active ON (active.game,active.ply)=(t.game_id,t.game_ply)
        LEFT JOIN main.cards c ON c.id=t.id
        LEFT JOIN predecessor.cards previous ON previous.id=old.id
        LEFT JOIN predecessor.lichess_cards old_binding ON old_binding.card=old.id
        LEFT JOIN predecessor.game_mate_cards old_mate ON old_mate.card=old.id
        LEFT JOIN main.game_mate_cards mate ON mate.card=t.id
        WHERE (
            old.id IS NULL OR (p.mate=1 AND (
                (t.name,t.route,t.game_discovery,c.title,c.answers,c.title_after_answer)
                   IS NOT (old.name,old.route,old.game_discovery,previous.title,previous.answers,previous.title_after_answer)
                OR (old_binding.version IS NOT NULL AND old_binding.version IS NOT binding.version)
                OR (old_mate.card IS NULL AND mate.card IS NOT NULL)
            ))
        ) AND (
            p.game IS NULL OR issued.puzzle IS NULL OR c.kind IS NOT 'tactic'
            OR t.retired IS NOT 0 OR c.retired IS NOT 0 OR c.quarantined IS NOT 0
            OR (c.source_game_id,c.source_ply) IS NOT (t.game_id,t.game_ply)
            OR (active.puzzle,active.version) IS NOT (issued.puzzle,issued.version)
            OR (old.id IS NOT NULL AND (active.mate IS NOT 1 OR mate.card IS NULL OR old_mate.card IS NOT NULL))
            OR (issued.fen,issued.moves,issued.branches) IS NOT (saved.fen,saved.moves,saved.branches)
            OR (old.id IS NULL AND c.fen IS NOT issued.fen)
            OR (old.id IS NOT NULL AND reconciliation_board(c.fen) IS NOT reconciliation_board(issued.fen))
            OR json_extract(t.route,'$.fen') IS NOT issued.fen
            OR json(json_extract(t.route,'$.moves')) IS NOT json(issued.moves)
            OR coalesce(json_array_length(c.answers),0)=0 OR json(c.answers) IS NOT CASE
                WHEN old.id IS NULL THEN (
                    SELECT json_group_array(root) FROM (
                        SELECT DISTINCT json_extract(value,'$.moves[0]') AS root
                        FROM json_each(issued.branches) ORDER BY root
                    )
                ) ELSE (
                    SELECT json_group_array(root) FROM (
                        SELECT json_extract(value,'$.moves[0]') AS root
                        FROM json_each(issued.branches) ORDER BY key
                    )
                )
            END
        ) LIMIT 1
    """).fetchone() is None, "Reconciliation published a tactic without its active and exact saved collection recipe")
    require(db.execute("""
        SELECT 1 FROM predecessor.tactics t
        JOIN predecessor.cards c ON c.id=t.id
        JOIN main.lichess_cards binding ON binding.card=t.id
        LEFT JOIN predecessor.lichess_cards prior ON prior.card=t.id
        LEFT JOIN predecessor.game_mate_cards old_mate ON old_mate.card=t.id
        LEFT JOIN main.game_mate_cards mate ON mate.card=t.id
        LEFT JOIN main.lichess_versions v ON (v.puzzle,v.version)=(binding.puzzle,binding.version)
        WHERE prior.card IS NULL AND (mate.card IS NULL OR old_mate.card IS NOT NULL)
          AND (
              t.retired<>0 OR t.game_discovery<>0 OR c.quarantined<>0 OR c.kind IS NOT 'tactic'
              OR v.fen IS NOT c.fen
              OR coalesce(json_array_length(c.answers),0)=0
              OR json(c.answers) IS NOT (
                  SELECT json_group_array(root) FROM (
                      SELECT json_extract(value,'$.moves[0]') AS root FROM json_each(v.branches) ORDER BY key
                  )
              )
              OR json(v.moves) IS NOT json_array(json_extract(v.branches,'$[0].moves[0]'))
              OR EXISTS(
                  SELECT 1 FROM json_each(v.branches) b
                  WHERE json_array_length(b.value,'$.moves') IS NOT 1
                     OR coalesce(json_array_length(b.value,'$.endings'),0)<>0
                     OR coalesce(json_extract(b.value,'$.checkmate_finish'),0)<>0
              )
          ) LIMIT 1
    """).fetchone() is None, "Reconciliation first bound a retained capture to a different recipe")
    require_retained_rows(db, """SELECT id FROM main.cards EXCEPT SELECT id FROM predecessor.cards""",
                          "SELECT id FROM main.tactics EXCEPT SELECT id FROM predecessor.tactics",
                          "added Study tactics")
    require_retained_rows(db, """SELECT card_id FROM main.prepared_queue
                                EXCEPT SELECT card_id FROM predecessor.prepared_queue""",
                          "SELECT id FROM main.cards EXCEPT SELECT id FROM predecessor.cards",
                          "added game Queue cards")
    require(db.execute("""
        SELECT 1 FROM main.prepared_queue n
        LEFT JOIN predecessor.prepared_queue o USING(card_id)
        LEFT JOIN main.cards c ON c.id=n.card_id
        LEFT JOIN main.game_puzzle_day d ON d.card=n.card_id
        WHERE o.card_id IS NULL AND (
            n.kind IS NOT 'tactic' OR n.active IS NOT (NOT (c.retired OR c.quarantined))
            OR n.due_at IS NOT NULL OR n.reserved IS NOT 0 OR n.tactic_source IS NOT 'games'
            OR d.card IS NULL OR n.game_played_day IS NOT d.played_day
        ) LIMIT 1
    """).fetchone() is None, "Reconciliation added a Queue card without its accepted Game eligibility")

    db.execute("""
        CREATE TEMP VIEW reconciled_collection_bindings AS
        SELECT p.game,p.ply,p.puzzle,p.version,p.mate,p.found,p.played_day
        FROM main.game_puzzle_collection p
        JOIN main.lichess_cards binding USING(puzzle,version)
        JOIN main.tactics t ON t.id=binding.card AND t.retired=0
        JOIN main.cards c ON c.id=t.id AND c.retired=0 AND c.quarantined=0
        LEFT JOIN predecessor.game_mate_findings finding ON (finding.game_id,finding.ply)=(p.game,p.ply)
        LEFT JOIN predecessor.game_puzzle_collection old ON (old.game,old.ply)=(p.game,p.ply)
        LEFT JOIN predecessor.lichess_versions prior_mate
            ON (prior_mate.puzzle,prior_mate.version)=(old.puzzle,old.version)
        JOIN main.lichess_versions linked
            ON (linked.puzzle,linked.version)=(p.puzzle,p.version)
        LEFT JOIN main.game_mate_cards canonical ON canonical.card=binding.card
        WHERE (t.game_id,t.game_ply)=(p.game,p.ply) OR (
            p.mate=1 AND (finding.card=binding.card OR (
                old.mate=1 AND canonical.card IS NOT NULL AND prior_mate.fen IS NOT NULL
                AND reconciliation_board(prior_mate.fen)=reconciliation_board(linked.fen)
            ))
        )
    """)
    require_retained_rows(db, """
        SELECT game,ply,puzzle,version,mate,found,played_day FROM (
            SELECT * FROM main.game_puzzle_collection EXCEPT SELECT * FROM predecessor.game_puzzle_collection
        )
    """, "SELECT * FROM temp.reconciled_collection_bindings",
        "accepted occurrence for a changed live collection link")
    require(db.execute("""
        SELECT 1 FROM predecessor.tactics o JOIN main.tactics n USING(id)
        JOIN predecessor.cards prior ON prior.id=o.id JOIN main.cards current ON current.id=n.id
        WHERE (o.retired,prior.retired) IS NOT (n.retired,current.retired)
          AND (
              (o.retired,prior.retired,n.retired,current.retired) IS NOT (0,0,1,1)
              OR NOT EXISTS (
                  SELECT 1 FROM temp.reconciled_collection_bindings alias
                  JOIN main.lichess_cards binding USING(puzzle,version)
                  JOIN main.game_mate_cards canonical ON canonical.card=binding.card
                  JOIN main.lichess_versions mate USING(puzzle,version)
                  JOIN predecessor.game_puzzle_collection old
                    ON (old.game,old.ply)=(alias.game,alias.ply)
                  JOIN predecessor.lichess_versions saved ON (saved.puzzle,saved.version)=(old.puzzle,old.version)
                  WHERE (alias.game,alias.ply)=(o.game_id,o.game_ply)
                    AND old.mate=1 AND alias.mate=1 AND canonical.card<>o.id
                    AND reconciliation_board(saved.fen)=reconciliation_board(mate.fen)
                    AND NOT EXISTS(SELECT 1 FROM predecessor.game_mate_cards m WHERE m.card=o.id)
              )
          ) LIMIT 1
    """).fetchone() is None, "Reconciliation changed game eligibility without an active canonical mate replacement")

    require_retained_rows(db, "SELECT card FROM predecessor.game_puzzle_day",
                          "SELECT card FROM main.game_puzzle_day", "predecessor game recency keys")
    require(db.execute("""
        SELECT 1 FROM main.game_puzzle_day n LEFT JOIN predecessor.game_puzzle_day o USING(card)
        LEFT JOIN main.lichess_cards l ON l.card=n.card
        WHERE (o.card IS NULL OR n.played_day IS NOT o.played_day) AND (
          (o.played_day IS NOT NULL AND (n.played_day IS NULL OR n.played_day<o.played_day))
          OR NOT EXISTS (
              SELECT 1 FROM temp.reconciled_collection_bindings p
              WHERE (p.puzzle,p.version)=(l.puzzle,l.version) AND nullif(p.played_day,'') IS n.played_day
              UNION
              SELECT 1 FROM main.game_review_exercise a
              JOIN main.game_puzzle_collection p USING(game,ply)
              WHERE (a.puzzle,a.version)=(l.puzzle,l.version) AND nullif(p.played_day,'') IS n.played_day
          ))
        LIMIT 1
    """).fetchone() is None, "Reconciliation changed game recency without a linked Games day")
    require(db.execute("""
        SELECT 1 FROM predecessor.prepared_queue o JOIN main.prepared_queue n USING(card_id)
        JOIN predecessor.cards old ON old.id=o.card_id JOIN main.cards current ON current.id=o.card_id
        LEFT JOIN main.game_puzzle_day d ON d.card=o.card_id
        LEFT JOIN predecessor.game_puzzle_day previous_day ON previous_day.card=o.card_id
        WHERE (n.game_played_day IS NOT o.game_played_day
               AND (d.card IS NULL OR n.game_played_day IS NOT d.played_day
                    OR (d.card,d.played_day) IS (previous_day.card,previous_day.played_day)))
           OR (n.active IS NOT o.active
               AND (n.active IS NOT (NOT (current.retired OR current.quarantined))
                    OR (old.retired,old.quarantined) IS (current.retired,current.quarantined)))
           OR (n.availability_version IS NOT o.availability_version
               AND n.active IS o.active AND current.answers IS old.answers)
        LIMIT 1
    """).fetchone() is None, "Reconciliation changed Queue eligibility or recency without its owning fact")


def verify_reconciled_game_reviews(db):
    require(db.execute("""
        SELECT 1 FROM main.missed_game_tactics r
        LEFT JOIN main.game_review_exercise a ON (a.game,a.ply)=(r.game_id,r.ply)
        LEFT JOIN main.lichess_versions v ON (v.puzzle,v.version)=(a.puzzle,a.version)
        LEFT JOIN main.game_puzzle_collection p ON (p.game,p.ply)=(r.game_id,r.ply)
        WHERE v.puzzle IS NULL OR json(r.continuation) IS NOT json(v.moves)
           OR r.movement IS NOT json_extract(v.moves,'$[0]') OR a.material_gain IS NOT NULL
           OR (
               NOT EXISTS(
                   SELECT 1 FROM temp.reconciled_collection_bindings active
                   WHERE (active.game,active.ply,active.puzzle,active.version,active.mate,active.found)
                       = (r.game_id,r.ply,a.puzzle,a.version,r.mate,0)
               )
               AND NOT EXISTS(
                   -- A material lesson can retain its addressed version when
                   -- the collection preserves its predecessor mate reference.
                   SELECT 1 FROM predecessor.game_puzzle_collection old
                   JOIN main.lichess_cards l ON (l.puzzle,l.version)=(a.puzzle,a.version)
                   JOIN main.tactics t ON t.id=l.card AND t.retired=0
                   JOIN main.cards c ON c.id=t.id AND c.retired=0 AND c.quarantined=0
                   WHERE (old.game,old.ply,old.puzzle,old.version)=(p.game,p.ply,p.puzzle,p.version)
                     AND (t.game_id,t.game_ply)=(r.game_id,r.ply)
                     AND old.mate=1 AND p.mate=1 AND r.mate=0
               )
           )
        LIMIT 1
    """).fetchone() is None, "Reconciliation kept a Games review without its accepted occurrence and exact route")
    require(db.execute("""
        SELECT 1 FROM main.missed_game_tactics r LEFT JOIN predecessor.missed_game_tactics o USING(game_id,ply)
        WHERE CASE
            WHEN (r.revision,r.played,r.movement,r.mate,r.continuation)
                   IS (o.revision,o.played,o.movement,o.mate,o.continuation)
            THEN (r.played_cp,r.chosen_cp,r.best_cp) IS NOT (o.played_cp,o.chosen_cp,o.best_cp)
            ELSE r.played_cp IS NOT NULL OR r.chosen_cp IS NOT NULL OR r.best_cp IS NOT NULL
        END LIMIT 1
    """).fetchone() is None, "Reconciliation changed or invented scored Games review evidence")


def verify_reconciled_game_lesson_archives(db):
    # Published versions and matching saved single-move archives supply their
    # own addresses. A previously unaddressed single-move lesson takes its
    # digest from the sealed Catalog replay. The full archived payload must
    # still match the predecessor independently of that replay.
    db.execute("""
        CREATE TEMP VIEW retained_game_lesson_archives AS
        SELECT a.card,a.version
        FROM main.archived_game_tactic_content a
        JOIN predecessor.tactics t ON t.id=a.card
        JOIN predecessor.cards c ON c.id=a.card
        LEFT JOIN predecessor.lichess_cards b ON b.card=a.card
        WHERE (a.name,a.route,a.title,a.answers,a.title_after_answer)
               IS (t.name,t.route,c.title,c.answers,c.title_after_answer)
          AND (
              (b.version IS NOT NULL AND a.version='puzzle:' || b.version)
              OR (
                  b.version IS NULL AND length(a.version)=71 AND substr(a.version,1,7)='single:'
                  AND substr(a.version,8) NOT GLOB '*[^0-9a-f]*'
                  AND NOT EXISTS (
                      SELECT 1 FROM predecessor.archived_game_tactic_content saved
                      WHERE saved.card=a.card AND saved.answers=c.answers
                        AND length(saved.version)=71 AND substr(saved.version,1,7)='single:'
                        AND substr(saved.version,8) NOT GLOB '*[^0-9a-f]*'
                        AND saved.version<>a.version
                  )
              )
          )
    """)
    require_retained_rows(db, "SELECT card,version FROM main.archived_game_tactic_content",
                          """SELECT card,version FROM predecessor.archived_game_tactic_content
                             UNION SELECT card,version FROM temp.retained_game_lesson_archives""",
                          "exact predecessor archive addresses and payloads")
    require_retained_rows(db, """
        SELECT p.id FROM temp.reconciliation_promotions p
        JOIN predecessor.tactics t ON t.id=p.id
        JOIN predecessor.cards c ON c.id=p.id
        JOIN main.tactics n ON n.id=p.id
        JOIN main.cards d ON d.id=p.id
        LEFT JOIN predecessor.lichess_cards b ON b.card=p.id
        LEFT JOIN main.lichess_cards v ON v.card=p.id
        WHERE (n.name,n.route,d.title,d.answers,d.title_after_answer,v.puzzle,v.version)
               IS NOT (t.name,t.route,c.title,c.answers,c.title_after_answer,b.puzzle,b.version)
    """, "SELECT card FROM temp.retained_game_lesson_archives", "displaced predecessor lesson")


def material_mate_safety_upgrade(predecessor, schema):
    # These ready-to-serve predecessors keep Catalog material eligibility
    # through the additive prepared-order and Games migrations to schema 94.
    return PREPARED_OPENING_CONTENT_SCHEMA <= predecessor < GAME_MATERIAL_MATE_SAFETY_SCHEMA <= schema


def material_withdrawal_expectation(binary, before, predecessor, schema):
    if not material_mate_safety_upgrade(predecessor, schema):
        return None
    audit = command(binary, "audit-game-material", before, timeout=120)
    cards = tuple(json.loads(line) for line in audit.stdout.splitlines())
    require(all(isinstance(card, str) and re.fullmatch(r"[0-9a-f]{64}", card) for card in cards)
            and cards == tuple(sorted(set(cards))), "Invalid retained material audit output")
    return cards


def game_puzzle_upgrade(predecessor, schema):
    return (predecessor, schema) == (112, MISSED_GAME_PUZZLES_SCHEMA)


def cleanup_receipts(db):
    """Authorize the two December batches from immutable accepted commands only."""
    dataset, = db.execute("SELECT dataset FROM metadata").fetchone()
    candidates = []
    removals = Counter()
    digest = hashlib.sha256()
    for request, payload in db.execute("""
            SELECT request,command FROM study_card_action_receipts
            WHERE json_extract(receipt,'$.kind')='removed' ORDER BY request"""):
        command = json.loads(payload)
        action = command["action"]
        require(command["dataset"] == dataset and command["request"] == request
                and action["kind"] == "remove_tactic", "Invalid accepted puzzle removal")
        card, version = action["target"]["card"], action["target"]["version"]
        removals[card] += 1
        if version.startswith("puzzle:") and request == str(uuid.uuid5(
                uuid.NAMESPACE_URL, dataset + card + version[7:] + "cleanup-dec26")):
            candidates.append((card, version[7:]))
            digest.update((payload + "\n").encode())
    # Ordered, newline-terminated accepted bytes from the two verified removal logs.
    require(not candidates or (len(candidates) == 5842 and digest.hexdigest() ==
            "f0a8a470f767159021e9e3b8ee143aeea7b246aee7dda175e39672c49869e4f5"),
            "Unexpected game puzzle removal cohort")
    return [item for item in candidates if removals[item[0]] == 1]


def validate_game_puzzle_predecessor(db):
    """Require the same proof inputs for stopped cutover, verification and recovery."""
    holds = cleanup_receipts(db)
    # The selected predecessor uses exact, non-owned Catalog addresses. A different
    # binding model needs its own independently reviewed preservation proof.
    require(db.execute("""
        SELECT 1 FROM game_puzzle_collection p
        LEFT JOIN lichess_cards l USING(puzzle,version)
        LEFT JOIN cards c ON c.id=l.card LEFT JOIN tactics t ON t.id=c.id
        LEFT JOIN game_puzzle_study s ON s.puzzle=p.puzzle
        WHERE c.id IS NULL OR t.game_id IS NULL OR c.source_game_id IS NULL OR c.retired
          OR t.retired OR c.personal_editable OR c.tactic_captured
          OR (s.puzzle IS NOT NULL AND (s.owned OR s.card<>l.card OR s.publication_version<>p.version
              OR s.bound_puzzle<>p.puzzle OR s.bound_version<>p.version OR NOT s.publication_current))
        LIMIT 1""").fetchone() is None and db.execute(
            "SELECT 1 FROM game_puzzle_study WHERE alias_puzzle IS NOT NULL LIMIT 1").fetchone() is None,
        "Unproved game puzzle ownership or version")
    equal_rows(db, "SELECT game,ply,puzzle,version,played_day FROM game_puzzle_collection",
               "SELECT game,ply,puzzle,version,played_day FROM game_puzzle_study_occurrences",
               "predecessor game puzzle membership")
    return holds


def project_game_puzzles(db, interrupted):
    """Independent first-miss oracle. Only the stopped predecessor's triggers derive Queue effects."""
    holds = validate_game_puzzle_predecessor(db)
    cursor = None
    if interrupted:
        progress = db.execute("SELECT singleton,game,ply FROM observed.puzzle_cleanup_progress").fetchall()
        require(len(progress) == 1 and progress[0][0] == 1, "Invalid game puzzle checkpoint")
        cursor = progress[0][1:]
        db.execute("""CREATE TABLE puzzle_cleanup_progress(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),game TEXT NOT NULL,ply INTEGER NOT NULL
             ) STRICT""")
        db.execute("INSERT INTO puzzle_cleanup_progress VALUES(1,?,?)", cursor)
    # Snapshot the decision before replay. The order is significant for the
    # per-card availability versions produced by the existing clock triggers.
    rows = db.execute("""
        SELECT p.game,p.ply,p.puzzle,p.version,l.card,p.found,
          min(p.ply) FILTER (WHERE p.mate AND NOT p.found) OVER (PARTITION BY p.game),p.mate
        FROM game_puzzle_collection p JOIN lichess_cards l USING(puzzle,version)
        ORDER BY p.game,p.ply""").fetchall()
    end = len(rows)
    if interrupted:
        end = sum(row[:2] <= cursor for row in rows)
        require((cursor == ("", -1) if end == 0 else rows[end - 1][:2] == cursor)
                and (end == len(rows) or end % 250 == 0), "Uncommitted game puzzle checkpoint")
    for game, ply, puzzle, version, card, found, first, mate in rows[:end]:
        if not found and (not mate or ply == first):
            continue
        db.execute("INSERT INTO archived_game_puzzle_membership SELECT * FROM game_puzzle_collection "
                   "WHERE game=? AND ply=?", (game, ply))
        db.execute("DELETE FROM game_puzzle_collection WHERE game=? AND ply=?", (game, ply))
        db.execute("UPDATE game_review_exercise SET puzzle=NULL,version=NULL WHERE game=? AND ply=?",
                   (game, ply))
        day, = db.execute("SELECT max(played_day) FROM game_puzzle_study_occurrences "
                          "WHERE puzzle=? AND version=?", (puzzle, version)).fetchone()
        if day is not None:
            db.execute("UPDATE game_puzzle_study_intake SET played_day=? WHERE puzzle=?", (day, puzzle))
            db.execute("INSERT INTO game_puzzle_day VALUES(?,?) ON CONFLICT(card) DO UPDATE "
                       "SET played_day=excluded.played_day WHERE played_day IS NOT excluded.played_day",
                       (card, day))
        else:
            db.execute("UPDATE game_puzzle_study SET publication_current=0 WHERE puzzle=?", (puzzle,))
            db.execute("DELETE FROM game_puzzle_study WHERE puzzle=?", (puzzle,))
            db.execute("DELETE FROM game_puzzle_study_intake WHERE puzzle=?", (puzzle,))
            db.execute("UPDATE tactics SET retired=1 WHERE id=?", (card,))
    # A stopped conversion may be between hold pages. The first unprocessed
    # eligible hold determines the prefix. Full row comparison proves all others.
    released = 0
    if end == len(rows):
        for start in range(0, len(holds), 250):
            page = []
            for card, version in holds[start:start + 250]:
                if db.execute("""
                    SELECT 1 FROM study_card_holds h JOIN cards c ON c.id=h.card
                    JOIN lichess_cards l ON l.card=h.card
                    WHERE h.card=? AND h.until_day IS NULL AND l.version=? AND c.kind='tactic'
                        AND NOT c.personal_editable AND NOT c.tactic_captured AND c.source_game_id IS NOT NULL
                        AND (c.retired OR EXISTS(SELECT 1 FROM game_puzzle_collection p
                                                WHERE p.puzzle=l.puzzle AND p.version=l.version))
                    """, (card, version)).fetchone():
                    page.append((card,))
            if not page:
                continue
            if interrupted and db.execute("SELECT 1 FROM observed.study_card_holds WHERE card=?", page[0]).fetchone():
                break
            db.executemany("DELETE FROM study_card_holds WHERE card=?", page)
            released += len(page)
            db.execute("UPDATE daily_clock SET coverage=coverage+1,personal_tactics=personal_tactics+1 WHERE singleton=1")
            db.execute("""UPDATE study_order_state SET revision=revision+1,basis=NULL,captured_revision=NULL,
                       required_stage=NULL,forecast_stage=NULL WHERE singleton=1 AND (head IS NOT NULL OR
                       captured_revision IS NOT NULL OR required_stage IS NOT NULL OR forecast_stage IS NOT NULL)""")
    if not interrupted:
        for suffix in ("found", "motif_found", "piece_found", "motif_piece_found"):
            db.execute("DROP INDEX game_puzzle_collection_" + suffix)
        db.execute("ALTER TABLE game_puzzle_collection DROP COLUMN found")
        db.execute("CREATE UNIQUE INDEX game_puzzle_single_mate ON game_puzzle_collection(game) WHERE mate=1")
        db.execute("CREATE INDEX game_mate_first_miss ON game_mate_findings(game_id,ply) WHERE outcome!='played'")
    remaining, distinct = db.execute("SELECT count(*),count(DISTINCT puzzle) FROM game_puzzle_collection").fetchone()
    return {"game_puzzle_occurrences": remaining, "game_puzzles": distinct,
            "excluded_game_occurrences": len(rows) - remaining, "released_bulk_holds": released}


def verify_game_puzzle_transition(before, after, interrupted=False):
    schema = MISSED_GAME_PUZZLES_INCOMPLETE if interrupted else MISSED_GAME_PUZZLES_SCHEMA
    # The interrupted checkpoint is not a release target. Its only permitted
    # identity change is the same as the schema 113 transition plus its marker.
    expected = migration_identity(before, MISSED_GAME_PUZZLES_SCHEMA)
    require(identity(before)["schema"] == 112 and identity(after) == {**expected, "schema": schema},
            "Game puzzle migration changed dataset, Study identity or schema")
    with TemporaryDirectory(prefix="tl-game-puzzles-", dir="/tmp") as directory:
        reference = Path(directory).resolve() / "expected.sqlite3"
        wal = before.with_suffix(before.suffix + "-wal")
        require((not wal.exists() or not wal.stat().st_size)
                and CDLL(None).clonefile(os.fsencode(before), os.fsencode(reference), 0) == 0,
                "Expected a sealed cloneable predecessor for game puzzle verification")
        with closing(sqlite3.connect(reference, uri=True)) as db:
            tables = [name for (name,) in db.execute(
                "SELECT name FROM main.sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'")]
            total = sum(db.execute('SELECT count(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0]
                        for name in tables)
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("ATTACH DATABASE ? AS observed", (after.as_uri() + "?mode=ro",))
            with db:
                evidence = project_game_puzzles(db, interrupted)
                db.execute(f"PRAGMA main.user_version={schema}")
            equal_rows(db, "SELECT type,name,tbl_name,sql FROM main.sqlite_schema",
                       "SELECT type,name,tbl_name,sql FROM observed.sqlite_schema", "game puzzle schema")
            grouped = "archived_game_puzzle_membership GROUP BY game,ply,puzzle,version,played_day,found,motif,mate,first_piece,verified_motif"
            equal_rows(db, "SELECT *,count(*) FROM main." + grouped, "SELECT *,count(*) FROM observed." + grouped,
                       "archived puzzle membership multiplicities")
        return {**compare_database_rows(reference, after, schema), **evidence,
                "predecessor_rows": total, "predecessor_tables": len(tables)}


def compare_database(before, after, schema, *, capture_fens=None, fork_payoffs=None,
                     material_withdrawals=None, reconciliation_binary=None):
    options = {"capture_fens": capture_fens, "fork_payoffs": fork_payoffs}
    prior_schema = identity(before)["schema"]
    require_migration_predecessor(prior_schema, schema)
    if game_puzzle_upgrade(prior_schema, schema):
        return verify_game_puzzle_transition(before, after)
    if game_tactic_reconciliation_upgrade(prior_schema, schema):
        require(reconciliation_binary is not None, "Missing sealed game reconciliation executable")
        with TemporaryDirectory(prefix="tl-game-reconcile-", dir="/tmp") as directory:
            reference = Path(directory).resolve() / "expected.sqlite3"
            disposable_database_copy(before, reference)
            enable_wal(reference)
            migrate(reconciliation_binary.verified_path(), reference)
            require(identity(reference) == migration_identity(before, schema),
                    "Reference reconciliation changed dataset or active Study identity")
            return compare_database_rows(before, after, schema, game_reconciliation=reference, **options)
    if not material_mate_safety_upgrade(prior_schema, schema):
        return compare_database_rows(before, after, schema, **options)

    with closing(read_db(after)) as db:
        db.execute("ATTACH DATABASE ? AS predecessor", (before.as_uri() + "?mode=ro",))
        require(db.execute("""
            SELECT 1 FROM main.game_material_mate_withdrawals w
            LEFT JOIN predecessor.tactics t ON t.id=w.card
            LEFT JOIN predecessor.game_mate_cards m ON m.card=w.card
            WHERE t.game_id IS NULL OR t.retired<>0 OR m.card IS NOT NULL
            LIMIT 1
        """).fetchone() is None, "Invalid retained game material withdrawal scope")
        withdrawn = tuple(db.execute("SELECT card FROM game_material_mate_withdrawals ORDER BY card"))
    require(material_withdrawals is not None
            and tuple(card for card, in withdrawn) == material_withdrawals,
            "Retained material withdrawals differ from the predecessor audit")
    if not withdrawn:
        return compare_database_rows(before, after, schema, **options)

    # Replay only the authorized retirement flags through the predecessor's
    # triggers. Every unrelated row and the accepted Study state must match.
    with TemporaryDirectory(prefix="tl-mate-safety-", dir="/tmp") as directory:
        projected = Path(directory).resolve() / "expected.sqlite3"
        disposable_database_copy(before, projected)
        with closing(sqlite3.connect(projected)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.executemany("UPDATE tactics SET retired=1 WHERE id=?", withdrawn)
            db.commit()
        return compare_database_rows(projected, after, schema, **options)


def stage_capture_recall_upgrade(db):
    # Derive the exact new marker and reservation sets from the stopped predecessor.
    db.execute("""CREATE TEMP TABLE expected_capture_recall AS
        SELECT c.id AS card_id, NULL AS after_completion
        FROM predecessor.cards c JOIN predecessor.learning l ON l.card_id=c.id
        WHERE c.kind='tactic' AND c.tactic_captured=1 AND c.retired=0""")
    equal_rows(db, "SELECT * FROM temp.expected_capture_recall",
               "SELECT card_id,after_completion FROM main.capture_recall", "captured recall confirmations")
    db.execute("""CREATE TEMP TABLE expected_capture_pending AS
        SELECT p.card_id,p.kind,p.availability_version AS availability,0 AS available_after,
               0 AS accepted_at,NULL AS obligation,NULL AS opening_focus,0 AS immediate
        FROM predecessor.prepared_queue p
        JOIN temp.expected_capture_recall r ON r.card_id=p.card_id
        WHERE p.active=1
          AND NOT EXISTS(SELECT 1 FROM predecessor.queue_issued q WHERE q.card_id=p.card_id)
          AND NOT EXISTS(SELECT 1 FROM predecessor.queue_pending q WHERE q.card_id=p.card_id)""")
    pending, = db.execute("SELECT count(*) FROM temp.expected_capture_pending").fetchone()
    revision, basis, captured = db.execute(
        "SELECT revision,basis,captured_revision FROM predecessor.study_order_state WHERE singleton=1"
    ).fetchone()
    # Each reservation fences the order only when its exact revision is valid.
    delta = 0
    for _ in range(min(pending, 2)):
        if revision + delta in (basis, captured):
            delta += 1
        else:
            break
    return delta


def verify_capture_recall_candidates(db):
    """Derive the finite missing reservation repair and indexed candidates."""
    require(db.execute(
        "SELECT 1 FROM main.sqlite_schema WHERE type='table' AND name='capture_recall_candidates'"
    ).fetchone() is not None, "Queue projection capture_recall_candidates is missing")
    # Waiting eligibility derives only from the predecessor marker and distinct
    # other accepted completions. A formerly held or recaptured marker may owe
    # a reservation although neither pending nor issued work currently exists.
    db.execute("""CREATE TEMP TABLE expected_waiting_capture AS
        SELECT p.card_id,p.kind,p.availability_version,p.reserved
        FROM predecessor.capture_recall r
        JOIN predecessor.prepared_queue p ON p.card_id=r.card_id
        WHERE r.after_completion IS NOT NULL
          AND (SELECT count(*) FROM predecessor.study_recent_completion c
               WHERE c.card<>r.card_id AND c.completed>r.after_completion)<3
          AND p.active=1 AND p.tactic_source='captured'
          AND p.tactic_hold_until IS NULL""")
    db.execute("CREATE UNIQUE INDEX temp.expected_waiting_card ON expected_waiting_capture(card_id)")
    db.execute("""CREATE TEMP TABLE expected_restored_capture_pending AS
        SELECT w.card_id,w.kind,w.availability_version AS availability,
               0 AS available_after,0 AS accepted_at,NULL AS obligation,
               NULL AS opening_focus,0 AS immediate
        FROM temp.expected_waiting_capture w
        WHERE NOT EXISTS(SELECT 1 FROM predecessor.queue_pending q WHERE q.card_id=w.card_id)
          AND NOT EXISTS(SELECT 1 FROM predecessor.queue_issued q WHERE q.card_id=w.card_id)""")
    db.execute("CREATE UNIQUE INDEX temp.expected_restored_capture_card ON expected_restored_capture_pending(card_id)")
    # Existing work may be retained only when its addressed reservation is
    # coherent. The finite repair never replaces an existing conflicting row.
    require(db.execute("""
        SELECT 1 FROM temp.expected_waiting_capture w
        WHERE NOT EXISTS(SELECT 1 FROM temp.expected_restored_capture_pending e WHERE e.card_id=w.card_id)
          AND (w.reserved=0 OR
              EXISTS(SELECT 1 FROM predecessor.queue_pending q
                     WHERE q.card_id=w.card_id AND q.availability IS NOT w.availability_version)
              OR EXISTS(SELECT 1 FROM predecessor.queue_issued q
                        WHERE q.card_id=w.card_id AND q.availability IS NOT w.availability_version))
        LIMIT 1
    """).fetchone() is None, "Retained waiting capture confirmation lacks its reservation")
    # The indexed candidate relation uses the proven pending state after the
    # finite restoration. A waiting marker also retains a candidate row:
    # Learning, independently, determines readiness at selection.
    expected = """WITH pending AS (
        SELECT card_id,availability FROM predecessor.queue_pending
        UNION ALL SELECT card_id,availability FROM temp.expected_restored_capture_pending
    )
    SELECT r.card_id,r.after_completion
    FROM predecessor.capture_recall r
    JOIN pending q ON q.card_id=r.card_id
    JOIN predecessor.prepared_queue p ON p.card_id=q.card_id
    WHERE p.active=1 AND p.tactic_source='captured'
      AND p.tactic_hold_until IS NULL AND q.availability=p.availability_version"""
    equal_rows(db, expected,
               "SELECT card_id,started_at_completion FROM main.capture_recall_candidates",
               "capture_recall_candidates")


# Schema 108 selects FSRS 6.6.2's default decay and fixed initial target.
# Compute independently of the candidate binary, including f32 intermediates
# and the scheduler's positive rounded-day floor.
def retention_97_due(stability, last_at):
    f32 = lambda value: c_float(value).value
    libm = CDLL(None)
    for name, arity in (("logf", 1), ("expf", 1), ("powf", 2)):
        function = getattr(libm, name)
        function.argtypes = [c_float] * arity
        function.restype = c_float
    stability = f32(stability)
    require(math.isfinite(stability) and stability > 0, "Invalid predecessor Learning stability")
    decay = f32(-0.1542)
    factor = f32(libm.expf(f32(libm.logf(f32(0.9)) / decay)) - 1)
    target = f32(97 / 100)
    interval = f32(f32(stability / factor) * f32(libm.powf(target, f32(1 / decay)) - 1))
    require(math.isfinite(interval), "Invalid predecessor Learning interval")
    days = min(2**32 - 1, max(1, math.floor(interval + 0.5)))
    due = last_at + days * 86400
    require(-(2**63) <= due < 2**63, "Predecessor Learning due date overflow")
    return due


def stage_review_schedule_upgrade(db):
    """Verify and derive the exact date-only reschedule and its queue projection."""
    db.create_function("retention_97_due", 2, retention_97_due, deterministic=True)
    db.execute("""CREATE TEMP TABLE expected_review_dates AS
        SELECT card_id,retention_97_due(stability,last_at) AS due_at
        FROM predecessor.learning""")
    db.execute("CREATE UNIQUE INDEX temp.expected_review_card ON expected_review_dates(card_id)")
    db.execute("""CREATE TEMP TABLE changed_review_dates AS
        SELECT e.card_id,e.due_at,
               (SELECT sequence FROM predecessor.daily_clock) +
                  row_number() OVER (ORDER BY e.card_id) AS schedule_version
        FROM temp.expected_review_dates e JOIN predecessor.learning l USING(card_id)
        WHERE e.due_at<>l.due_at""")
    db.execute("CREATE UNIQUE INDEX temp.changed_review_card ON changed_review_dates(card_id)")
    db.execute("""CREATE TEMP TABLE removed_review_due AS
        SELECT d.* FROM predecessor.daily_due d JOIN temp.changed_review_dates c USING(card_id)
        JOIN predecessor.daily_clock k ON d.day=k.current_day
        JOIN predecessor.daily_day y ON y.day=d.day
        WHERE d.generation IN (k.due_generation,y.due_head)""")
    db.execute("""CREATE TEMP TABLE removed_review_due_size AS
        SELECT day,generation,count(*) AS removed FROM temp.removed_review_due GROUP BY day,generation""")
    count, = db.execute("SELECT count(*) FROM temp.changed_review_dates").fetchone()
    equal_rows(db, "SELECT 1,97,0", "SELECT singleton,retention_percent,revision FROM main.learning_settings",
               "global review retention")
    equal_rows(db, f"SELECT current_day,sequence+{count} FROM predecessor.daily_clock WHERE current_day IS NOT NULL",
               "SELECT day,sequence FROM main.review_schedule_rebase", "review schedule rebase")
    # Schedule updates, deletion of published due rows, and withdrawal of
    # the current due head each fence a still-current prepared order. A
    # fence increments revision only when one of its two prior tokens equals it.
    events, = db.execute("""SELECT
        (SELECT count(*) FROM temp.expected_restored_capture_pending) +
        (SELECT count(*) FROM temp.changed_review_dates c JOIN predecessor.prepared_queue p USING(card_id)
         WHERE EXISTS(SELECT 1 FROM predecessor.queue_pending q WHERE q.card_id=c.card_id)
            OR EXISTS(SELECT 1 FROM temp.expected_restored_capture_pending q WHERE q.card_id=c.card_id)) +
        (SELECT count(*) FROM temp.changed_review_dates c JOIN predecessor.prepared_queue p USING(card_id)
         WHERE p.due_at IS NULL AND EXISTS(SELECT 1 FROM predecessor.daily_day y
             JOIN predecessor.daily_clock k ON k.current_day=y.day
             JOIN predecessor.daily_new n ON n.day=y.day AND n.card_id=p.card_id
                AND n.generation=CASE p.kind WHEN 'opening' THEN y.opening_new_head ELSE y.tactic_new_head END
             WHERE n.kind=p.kind AND n.committed=0)) +
        (SELECT count(*) FROM temp.changed_review_dates c JOIN predecessor.prepared_queue p USING(card_id)
         WHERE p.due_at IS NULL AND p.kind='tactic' AND p.active=1 AND p.reserved=0
         AND NOT EXISTS(SELECT 1 FROM temp.expected_restored_capture_pending q WHERE q.card_id=p.card_id)
         AND NOT EXISTS(SELECT 1 FROM predecessor.queue_issued q WHERE q.card_id=p.card_id
                AND q.availability=p.availability_version AND q.schedule=p.schedule_version)) +
        (SELECT count(*) FROM temp.removed_review_due r JOIN predecessor.daily_day y ON y.day=r.day
         WHERE y.due_head=r.generation) +
        (SELECT count(*) FROM predecessor.daily_day y JOIN predecessor.daily_clock k ON k.current_day=y.day
         WHERE y.due_head IS NOT NULL)""").fetchone()
    revision, basis, captured = db.execute(
        "SELECT revision,basis,captured_revision FROM predecessor.study_order_state WHERE singleton=1"
    ).fetchone()
    delta = 0
    for _ in range(min(events, 2)):
        if revision + delta in (basis, captured):
            delta += 1
        else:
            break
    return count, delta


def verify_game_tactic_cutoff(db):
    """Derive the scope independently from the predecessor's archived chronology."""
    cutoff = (2026, 9, 1)
    excluded = []
    for game, played_on, utc, day in db.execute("""
        SELECT id,substr(played_on,1,64),
            CASE WHEN json_valid(occurrence) THEN json_extract(occurrence,'$[0]') END,
            CASE WHEN json_valid(occurrence) THEN json_extract(occurrence,'$[2]') END
        FROM predecessor.games
    """):
        normalized = archived_game_day(played_on, utc, day)
        parsed = tuple(map(int, normalized.rsplit("-", 2))) if normalized is not None else None
        if parsed is None or parsed < cutoff:
            excluded.append((game,))
    db.execute("CREATE TEMP TABLE expected_cutoff_exclusions(game_id TEXT PRIMARY KEY)")
    db.executemany("INSERT INTO temp.expected_cutoff_exclusions VALUES (?)", excluded)
    equal_rows(db, "SELECT game_id FROM temp.expected_cutoff_exclusions",
               "SELECT game_id FROM main.game_tactic_cutoff_exclusions", "game tactic cutoff scope")

    require(db.execute("SELECT singleton,revision FROM main.game_tactic_cutoff_revision").fetchall() == [(1, 0)],
            "Stopped game tactic cutoff migration has an unexpected revision")
    require(db.execute("SELECT 1 FROM main.game_tactic_cutoff_repair LIMIT 1").fetchone() is None,
            "Stopped game tactic cutoff migration left unfinished scope repair")
    require(db.execute("SELECT 1 FROM main.game_tactic_cutoff_retired_seals LIMIT 1").fetchone() is None,
            "Stopped game tactic cutoff migration fabricated retired seal observations")
    counts = {}
    for table in ("simple_game_tactic_work", "capture_qualification", "capture_answer_recheck",
                  "fork_findings", "fork_payoff_recheck", "line_tactic_findings"):
        require(db.execute(f"""
            SELECT 1 FROM main.{table} w
            WHERE w.cutoff_excluded <> EXISTS(
                SELECT 1 FROM temp.expected_cutoff_exclusions e WHERE e.game_id=w.game_id)
            LIMIT 1
        """).fetchone() is None, f"Incorrect game tactic cutoff flags in {table}")
        counts[table], = db.execute(
            f"SELECT count(*) FROM main.{table} WHERE cutoff_excluded=1 AND outcome IS NULL"
        ).fetchone()
    require(db.execute("""
        SELECT 1 FROM main.game_puzzle_reuse_pending p
        JOIN main.simple_game_tactic_work w ON w.id=p.work
        WHERE p.cutoff_excluded<>w.cutoff_excluded LIMIT 1
    """).fetchone() is None, "Incorrect game tactic cutoff flags in pending collection reuse")
    require(db.execute("""
        SELECT 1 FROM main.job_games w JOIN main.jobs j ON j.id=w.job_id
        WHERE w.cutoff_excluded<>(j.tactic_detector IS NOT NULL AND EXISTS(
            SELECT 1 FROM temp.expected_cutoff_exclusions e WHERE e.game_id=w.game_id))
        LIMIT 1
    """).fetchone() is None, "Incorrect game tactic cutoff flags in job assignments")
    return {"excluded_games": len(excluded), "excluded_unfinished_work": counts}


def verify_material_retirement(db):
    """Only the authenticated cutoff set may lose pending work, regardless of stale flags."""
    equal_rows(db, "SELECT game_id FROM predecessor.game_tactic_cutoff_exclusions",
               "SELECT game_id FROM main.retired_material_game", "permanent material retirement")
    # Qualification takes over its own cursors once. The complete Runner record,
    # including after_job, remains independently subject to unchanged-row checks.
    fields = ("game_id", "target_excluded", "core_done", "reuse_done", "after_work")
    require(tuple(row[1] for row in db.execute("PRAGMA main.table_info(qualification_repair)")) == fields,
            "Unexpected qualification repair fields")
    equal_rows(db, f"SELECT {','.join(fields)} FROM predecessor.game_tactic_cutoff_repair",
               "SELECT * FROM main.qualification_repair", "qualification_repair")
    excluded = "EXISTS(SELECT 1 FROM predecessor.game_tactic_cutoff_exclusions e WHERE e.game_id=o.game_id)"
    equal_rows(db, f"""SELECT p.* FROM predecessor.game_puzzle_reuse_pending p
        JOIN predecessor.simple_game_tactic_work o ON p.work=o.id
        WHERE NOT {excluded}""", "SELECT * FROM main.game_puzzle_reuse_pending", "game_puzzle_reuse_pending")
    return {"retired_material_games": db.execute("SELECT count(*) FROM main.retired_material_game").fetchone()[0]}


def verify_material_work(db, name, columns, upgrade):
    """Use two PK probes per record instead of writing GiB of evidence to temporary EXCEPT trees."""
    require(name in MATERIAL_WORK_TABLES, "Invalid material table")
    for schema in ("main", "predecessor"):
        info = db.execute(f"PRAGMA {schema}.table_info({name})").fetchall()
        require([row[1] for row in info if row[5]] == ["id"]
                and [row[1] for row in info] == columns,
                f"Unexpected {name} projection")
    retired = "0"
    changes = {}
    if upgrade:
        excluded = "EXISTS(SELECT 1 FROM predecessor.game_tactic_cutoff_exclusions e WHERE e.game_id=o.game_id)"
        retired = f"(o.outcome IS NULL AND {excluded})"
        maximum, = db.execute(f"SELECT coalesce(max(id),0) FROM predecessor.{name}").fetchone()
        ddl, = db.execute("SELECT sql FROM main.sqlite_schema WHERE name=? AND type='table'", (name,)).fetchone()
        require("AUTOINCREMENT" in ddl.upper() and db.execute(
            "SELECT seq FROM main.sqlite_sequence WHERE name=?", (name,)).fetchall() == [(maximum,)],
            f"Retired work identities can collide in {name}")
        if name == "line_tactic_findings":
            changes["evidence"] = "CASE WHEN o.outcome IS NULL THEN o.evidence END"
        else:
            has_progress = """(o.cursor>0 OR o.exchange_step>0 OR o.generation>0 OR EXISTS(
                SELECT 1 FROM predecessor.simple_tactic_previous_generation g WHERE g.work=o.id))"""
            changes["outcome"] = f"CASE WHEN {retired} THEN 'retired' ELSE o.outcome END"
            retired = f"({retired} AND NOT {has_progress})"
            terminal = f"""({excluded} OR (o.outcome IS NOT NULL AND NOT EXISTS(
                SELECT 1 FROM predecessor.game_puzzle_reuse_pending p WHERE p.work=o.id)))"""
            compact = "json_remove(o.candidates,'$.position','$.fen','$.played','$.ply','$.legal')"
            for column, empty in (("candidates", "'{}'"), ("legal", "'[]'"), ("scores", "'[]'"),
                                  ("engine", "NULL"), ("followups", "NULL"), ("exchange_progress", "NULL"),
                                  ("exchange_variations", "NULL")):
                surviving = compact if column == "candidates" else f"o.{column}"
                changes[column] = f"CASE WHEN {terminal} THEN {empty} ELSE {surviving} END"
    differences = []
    for column in columns:
        quoted = '"' + column.replace('"', '""') + '"'
        prior = changes.get(column, f"o.{quoted}")
        differences.append(f"n.{quoted} IS NOT ({prior})")
    mismatch = " OR ".join(differences)
    require(db.execute(f"""SELECT 1 FROM predecessor.{name} o LEFT JOIN main.{name} n ON n.id=o.id
        WHERE CASE WHEN {retired} THEN n.id IS NOT NULL
                   ELSE n.id IS NULL OR {mismatch} END LIMIT 1""").fetchone() is None
        and db.execute(f"""SELECT 1 FROM main.{name} n
            WHERE NOT EXISTS (SELECT 1 FROM predecessor.{name} o WHERE o.id=n.id) LIMIT 1""").fetchone() is None,
        f"Retained rows differ in {name}")


def material_storage(path):
    """Physical SQLite b-tree pages including indexes. Main file bytes are reported separately."""
    with closing(read_db(path)) as db:
        result = {}
        for table in MATERIAL_WORK_TABLES:
            size, = db.execute("""SELECT sum(pgsize) FROM dbstat WHERE aggregate=1
                AND name IN (SELECT name FROM sqlite_schema WHERE tbl_name=?)""", (table,)).fetchone()
            require(size and size > 0, f"Missing page inventory for {table}")
            result[table] = size
        result["combined_bytes"] = sum(result.values())
        result["database_bytes"] = db.execute("PRAGMA page_size").fetchone()[0] * db.execute(
            "PRAGMA page_count").fetchone()[0]
        return result


def require_material_reduction(evidence, stage):
    source = evidence["material_storage_before"]["combined_bytes"]
    target = evidence["material_storage_after"]["combined_bytes"]
    require(0 < target * 10 <= source * 3,
            f"Tactical storage {stage} missed the 70% reduction target ({source} to {target} bytes)")


def require_material_space(directory, additional_bytes):
    require(shutil.disk_usage(directory).free >= additional_bytes + 1024**3,
            f"Insufficient space for tactical migration in {directory} ({additional_bytes} bytes plus reserve)")


def material_counts(path):
    with closing(read_db(path)) as db:
        return material_connection_counts(db)


def material_connection_counts(db):
    return {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            for name in (*MATERIAL_WORK_TABLES, "game_puzzle_reuse_pending", "simple_tactic_previous_generation")}


MATERIAL_SCRATCH = (".tactic-compress.gz", ".tactic-restore.sqlite3")


def cleanup_material_work(directory, fingerprint):
    """Only unlink the two private inodes journaled for this stopped backup."""
    journal = directory / ".tactic-work.json"
    if not journal.exists() and not journal.is_symlink():
        return
    record = json.loads(regular_file(directory, journal.name).read_bytes())
    require(record["backup_sha256"] == fingerprint and set(record["files"]) == set(MATERIAL_SCRATCH),
            "Material scratch inventory differs from this backup")
    pending = []
    for name in MATERIAL_SCRATCH:
        path = directory / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        require(S_ISREG(info.st_mode) and [info.st_dev, info.st_ino] == record["files"][name],
                "Material scratch file was replaced")
        pending.append(path)
    for path in pending:
        path.unlink()
    sync_directory(directory)
    journal.unlink()
    sync_directory(directory)


def archive_material_backup(before, directory, revision, fingerprint):
    """Journal empty files before writing. No production reader resolves this archive."""
    journal = directory / ".tactic-work.json"
    require(not journal.exists() and not journal.is_symlink(), "Unexpected existing material scratch journal")
    with ExitStack() as stack:
        files = {}
        streams = []
        for name in MATERIAL_SCRATCH:
            fd = os.open(directory / name, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            streams.append(stack.enter_context(os.fdopen(fd, "w+b")))
            info = os.fstat(fd)
            files[name] = [info.st_dev, info.st_ino]
        write_json(journal, {"backup_sha256": fingerprint, "files": files})
        try:
            return verify_material_archive(before, directory, revision, fingerprint, *streams)
        finally:
            cleanup_material_work(directory, fingerprint)


def verify_material_archive(before, directory, revision, fingerprint, output, destination):
    require(re.fullmatch(r"[0-9a-f]{40}", revision), "Missing predecessor source revision")
    require_no_backup_overlay(before)
    previous = identity(before)
    require(previous["schema"] == MATERIAL_STORAGE_SCHEMA - 1, "Wrong material archive predecessor")
    counts = material_counts(before)
    archive, restored = (directory / name for name in MATERIAL_SCRATCH)
    published = directory / "tactic-predecessor.sqlite3.gz"
    manifest = directory / "tactic-predecessor.json"
    require(not manifest.exists() and not manifest.is_symlink(), "Material archive manifest already exists")
    size = before.stat().st_size
    require_material_space(directory, size)
    with before.open("rb") as source:
        with gzip.GzipFile(filename="", mode="wb", compresslevel=1, fileobj=output, mtime=0) as encoder:
            while chunk := source.read(4 * 1024**2):
                require_material_space(directory, len(chunk))
                encoder.write(chunk)
        output.flush()
        os.fsync(output.fileno())
    sync_directory(directory)
    compressed_hash = sha256(archive)
    require_material_space(directory, size)
    with gzip.open(archive, "rb") as reader:
        while chunk := reader.read(4 * 1024**2):
            require(destination.tell() + len(chunk) <= size, "Archive expands past the sealed predecessor size")
            destination.write(chunk)
    destination.flush()
    # The restored copy is private and complete. Never create transient WAL sidecars.
    require(sha256(restored) == fingerprint, "Tactical archive failed independent restoration")
    with closing(sqlite3.connect(restored.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        require(connection_identity(db) == previous and material_connection_counts(db) == counts,
                "Tactical archive failed independent restoration")
    require(sha256(archive) == compressed_hash, "Tactical archive changed during restoration")
    # No replacement. Recovery may remove the working link, never the verified one.
    os.link(archive, published)
    sync_directory(directory)
    evidence = {"archive": published.name, "sha256": compressed_hash, "bytes": archive.stat().st_size,
                "source_commit": revision, "source": previous, "sqlite_sha256": fingerprint,
                "sqlite_bytes": size, "counts": counts,
                "restore": "Verify the gzip SHA-256, decompress to a new offline file, verify sqlite_sha256 "
                           "and inspect with read-only SQLite. Use managed recovery for a live rollback."}
    write_json(manifest, evidence)
    require(json.loads(regular_file(directory, manifest.name).read_bytes()) == evidence,
            "Tactical archive manifest changed during verification")
    return evidence


def migrate_material_storage(binary, database, before, archive_dir, revision, fingerprint, *, prior_size=0):
    archive = archive_material_backup(before, archive_dir, revision, fingerprint)
    source_usage = material_storage(before)
    require_material_space(database.parent, max(before.stat().st_size, prior_size * 3))
    require_no_backup_overlay(before)
    require(sha256(before) == fingerprint, "Tactical migration predecessor changed after archival")
    command(binary, "migrate-tactic-storage", database, before, timeout=1800)
    require_no_backup_overlay(before)
    require(sha256(before) == fingerprint, "Tactical migration modified the sealed predecessor")
    result_usage = material_storage(database)
    after_counts = material_counts(database)
    retired = {table: count - after_counts[table] for table, count in archive["counts"].items()}
    return {"material_archive": archive, "retired_material_rows": retired, "material_storage_before": source_usage,
            "material_storage_after": result_usage}


def compare_database_rows(before, after, schema, *, capture_fens=None, fork_payoffs=None,
                          game_reconciliation=None):
    predecessor = identity(before)
    expected = migration_identity(before, schema)
    require(identity(after) == expected, "Migration changed dataset or active Study identity")
    with closing(read_db(after)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                and db.execute("PRAGMA foreign_key_check").fetchone() is None,
                "Retained database failed its integrity or foreign-key check")
        db.execute("ATTACH DATABASE ? AS predecessor", (before.as_uri() + "?mode=ro",))
        if game_reconciliation is not None:
            db.execute("ATTACH DATABASE ? AS reconciled", (game_reconciliation.as_uri() + "?mode=ro",))
            verify_game_tactic_reconciliation(db)
        authority_upgrade = predecessor["schema"] < OPENING_MISS_AUTHORITY_SCHEMA <= schema
        if authority_upgrade:
            priority_epoch = verify_opening_miss_authority(db)
        if predecessor["schema"] < QUEUE_SETTINGS_REVISION_SCHEMA <= schema:
            require(db.execute("SELECT 1 FROM main.new_opening_settings WHERE revision IS NOT 0 LIMIT 1").fetchone()
                    is None, "Migrated queue settings revision differs")
        payload_upgrade = predecessor["schema"] < GAME_PAYLOAD_SCHEMA <= schema
        payload_evidence = retained_game_payloads(db, before) if payload_upgrade else {}
        if payload_upgrade:
            require(db.execute("""SELECT 1 FROM main.repertoire_feedback
                                  WHERE checkpoint_damaged IS NOT 0 LIMIT 1""").fetchone() is None,
                    "Migrated repertoire feedback damage status differs")
        if predecessor["schema"] < GAME_UPLOAD_RECEIPT_SCHEMA <= schema:
            require(db.execute("SELECT count(*) FROM main.game_upload_receipt").fetchone() == (0,),
                    "Migration fabricated a Games upload receipt")
        prepared_opening_upgrade = predecessor["schema"] < PREPARED_OPENING_CONTENT_SCHEMA <= schema
        if prepared_opening_upgrade:
            for table, predicate in (
                ("study_order_entry", "opening_prepared IS NOT NULL OR opening_singleton IS NOT NULL"),
                ("queue_opening_pass", "opening_prepared IS NOT NULL"),
            ):
                require(db.execute(f"SELECT 1 FROM main.{table} WHERE {predicate} LIMIT 1").fetchone() is None,
                        f"Schema 89 migration populated opening content in {table}")
        tables = db.execute(
            "SELECT name FROM predecessor.sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'"
        ).fetchall()
        material_upgrade = predecessor["schema"] < MATERIAL_STORAGE_SCHEMA <= schema
        material_evidence = verify_material_retirement(db) if material_upgrade else {}
        if material_upgrade:
            # The missed-only transition has already settled. Preserve its exact
            # tables and indexes in addition to the ordinary full row check.
            puzzle_schema = """SELECT type,name,tbl_name,sql FROM {}.sqlite_schema
                WHERE tbl_name IN ('game_puzzle_collection','game_mate_findings',
                    'archived_game_puzzle_membership','game_puzzle_study','game_puzzle_study_occurrences',
                    'game_puzzle_study_intake','game_review_exercise','study_card_holds')"""
            equal_rows(db, puzzle_schema.format("predecessor"), puzzle_schema.format("main"),
                       "missed-only game puzzle schema")
            equal_rows(db, "SELECT rowid,name,seq FROM predecessor.sqlite_sequence",
                       """SELECT rowid,name,seq FROM main.sqlite_sequence
                          WHERE name NOT IN ('simple_game_tactic_work','line_tactic_findings')""",
                       "retained autoincrement sequences")
            require({name for name, in tables} | {"retired_material_game", "qualification_repair"} == {
                name for name, in db.execute(
                    "SELECT name FROM main.sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'")},
                "Unexpected schema 114 table additions or retirements")
        cutoff_upgrade = predecessor["schema"] < GAME_TACTIC_CUTOFF_SCHEMA <= schema
        cutoff_evidence = verify_game_tactic_cutoff(db) if cutoff_upgrade else {}
        cache_evidence = {}
        if schema >= STOCKFISH_SEPARATE_CACHE_SCHEMA:
            require(db.execute("SELECT 1 FROM main.sqlite_schema WHERE name='stockfish_cache'").fetchone()
                    is None, "The retired Stockfish cache remains in the dataset")
            if predecessor["schema"] == STOCKFISH_DATASET_CACHE_SCHEMA:
                require(("stockfish_cache",) in tables, "The predecessor Stockfish cache is missing")
                retired, = db.execute(
                    "SELECT count(*) FROM (SELECT sequence FROM predecessor.stockfish_cache LIMIT 4097)"
                ).fetchone()
                require(retired <= 4096, "The predecessor Stockfish cache exceeds its bound")
                cache_evidence["retired_stockfish_cache_rows"] = retired
                tables.remove(("stockfish_cache",))
        game_fork_evidence = {}
        if predecessor["schema"] < GAME_FORK_REVIEW_SCHEMA <= schema:
            game_fork_evidence["retained_game_fork_reviews"] = verify_game_fork_review(
                db, predecessor["schema"], {name for name, in tables})
        coverage_receipt_evidence = {}
        if predecessor["schema"] < COVERAGE_APPLY_RECEIPT_SCHEMA <= schema:
            coverage_receipt_evidence["retained_coverage_apply_receipts"] = verify_coverage_apply_receipts(
                db, {name for name, in tables}
            )
        transformed = (study_37_preservation(db, {name for name, in tables})
                       if predecessor["schema"] < 37 <= schema else set())
        if predecessor["schema"] == 37 and schema >= 38:
            for table in ("tactic_import_provenance", "captured_tactic_repairs"):
                require(not db.execute(f"SELECT 1 FROM main.{table} LIMIT 1").fetchone(),
                        f"Schema 38 migration unexpectedly populated {table}")
        if predecessor["schema"] < 42 <= schema:
            equal_rows(db, "SELECT a.id,c.played_move FROM predecessor.attempts a "
                       "JOIN predecessor.cards c ON c.id=a.card_id "
                       "WHERE c.kind='tactic' AND c.played_move IS NOT NULL "
                       "AND json_type(CASE WHEN json_valid(a.result) THEN a.result END,'$.v1')='object'",
                       "SELECT attempt,played_in_game FROM main.study_answer_archive", "study_answer_archive")
        if predecessor["schema"] < 44 <= schema:
            check_initial_line_membership(db)
        fork_rows = {}
        feedback_upgrade = predecessor["schema"] < GAME_TACTIC_FEEDBACK_SCHEMA <= schema
        if feedback_upgrade:
            stage_game_tactic_feedback(db, fork_payoffs)
        mate_upgrade = predecessor["schema"] < GAME_MATE_SCHEMA <= schema
        mate_audit = stage_game_mate_audit(db, feedback_upgrade) if mate_upgrade else ()
        mate_queue = {}
        if mate_audit:
            already_retired = fork_payoffs.retired if feedback_upgrade else ()
            db.execute("CREATE TEMP TABLE mate_projection_cards(card TEXT PRIMARY KEY)")
            db.executemany("INSERT INTO temp.mate_projection_cards VALUES (?)",
                           ((card,) for card in (*already_retired, *mate_audit)))
            mate_queue = expected_tactic_retirement_queue(before, already_retired, held=mate_audit)
        fork_upgrade = predecessor["schema"] < FORK_PAYOFF_SCHEMA <= schema
        fork_retirement = fork_upgrade and predecessor["schema"] >= 46 and not feedback_upgrade
        if fork_upgrade:
            if fork_retirement:
                fork_rows = fork_solution_rows(db, fork_payoffs)
            if "lichess_plays" in {name for (name,) in tables}:
                require(db.execute("""SELECT 1 FROM predecessor.lichess_plays old
                                      JOIN main.lichess_plays new USING(id)
                                      WHERE new.branch IS NOT NULL LIMIT 1""").fetchone() is None,
                        "Migration changed an issued puzzle branch")
                require(db.execute("""SELECT 1 FROM predecessor.lichess_versions old
                                      JOIN main.lichess_versions new USING(puzzle,version)
                                      WHERE new.branches IS NOT NULL LIMIT 1""").fetchone() is None,
                        "Migration changed an issued puzzle version")
        if predecessor["schema"] < 56 <= schema:
            for table in ("position_notes", "position_note_receipts"):
                require(db.execute(f"SELECT 1 FROM main.{table} LIMIT 1").fetchone() is None,
                        f"Migration unexpectedly populated {table}")
        fork_followup_upgrade = predecessor["schema"] < FORK_FOLLOWUP_SCHEMA <= schema
        precedence_upgrade = predecessor["schema"] < FORK_CAPTURE_PRECEDENCE_SCHEMA <= schema
        if precedence_upgrade:
            require(db.execute("SELECT 1 FROM main.fork_findings WHERE learner_mate IS NOT 0 LIMIT 1").fetchone() is None,
                    "Migration fabricated a learner mate verdict")
        if fork_followup_upgrade:
            held = stage_fork_followup_hold(db, feedback_upgrade, mate_upgrade)
            if precedence_upgrade:
                require(db.execute("SELECT 1 FROM main.retained_fork_precedence_verdicts LIMIT 1").fetchone() is None,
                        "Migration fabricated pre-precedence fork verdicts")
        elif precedence_upgrade:
            held = stage_fork_capture_precedence(db)
        if fork_followup_upgrade or precedence_upgrade:
            retired = fork_payoffs.retired if feedback_upgrade else ()
            affected = (*retired, *mate_audit, *held)
            db.execute("CREATE TEMP TABLE fork_combined_retired(card PRIMARY KEY)")
            db.executemany("INSERT INTO temp.fork_combined_retired VALUES (?)", ((card,) for card in affected))
            hold_queue = ForkPayoffExpectation(
                affected, (), expected_tactic_retirement_queue(before, retired, held=mate_audit, followup=held))
        personal_tactic_upgrade = predecessor["schema"] < PERSONAL_TACTIC_ORDER_SCHEMA <= schema
        if personal_tactic_upgrade:
            stage_personal_tactic_order(db, predecessor["schema"], {name for name, in tables})
        recency_projection = {}
        # Schema 69 leaves the recency witness's prepared membership and due head intact.
        if 68 <= predecessor["schema"] < GAME_PUZZLE_RECENCY_SCHEMA <= schema:
            recency_projection = stage_game_puzzle_recency(db)
        recovery = capture_recovery_kind(predecessor["schema"], schema)
        capture_recall_upgrade = predecessor["schema"] == 106 and schema == 107
        recall_revision_delta = stage_capture_recall_upgrade(db) if capture_recall_upgrade else 0
        review_schedule_upgrade = predecessor["schema"] == REVIEW_RETENTION_SCHEMA - 1 and schema == REVIEW_RETENTION_SCHEMA
        if review_schedule_upgrade:
            verify_capture_recall_candidates(db)
            review_date_count, review_fence_delta = stage_review_schedule_upgrade(db)
        count = 0
        canonical_route_upgrade = predecessor["schema"] < CANONICAL_OPENING_ROUTE_SCHEMA <= schema
        unavailable_repertoires = "SELECT NULL AS repertoire_id WHERE 0"
        if canonical_route_upgrade:
            published = """
                SELECT o.id,o.canonical_route FROM main.openings o
                WHERE o.alias_of IS NULL AND (
                    o.draft_payload=0
                    OR EXISTS(SELECT 1 FROM main.opening_line_label WHERE line=o.id)
                    OR EXISTS(SELECT 1 FROM main.opening_catalog_route_label l
                        JOIN main.opening_catalog_publication p USING(generation) WHERE l.line=o.id)
                )"""
            active = """
                SELECT o.id,o.canonical_route FROM main.opening_catalog_head h
                JOIN main.opening_catalog_line m USING(repertoire,color,generation)
                JOIN main.openings o ON o.id=m.line"""
            authored = f"SELECT a.id,a.canonical_route FROM ({active}) a JOIN ({published}) p USING(id)"
            for view, route, expected_rows in (
                ("active_opening_routes", "route", active),
                ("authored_openings", "route", authored),
                ("saved_opening_versions", "route", published),
                ("published_opening_payloads", "canonical_route", published),
            ):
                equal_rows(db, expected_rows, f"SELECT id,{route} FROM main.{view}", view)
            if predecessor["schema"] >= 73:
                for view, fields in (
                    ("active_opening_routes", "id,repertoire_id,color,start_at"),
                    ("authored_openings", "id,repertoire_id,name,color,start_at"),
                    ("saved_opening_versions", "id,repertoire_id,name,color,start_at,archived"),
                    ("published_opening_payloads", "id,repertoire_id,name,color,start_at"),
                ):
                    equal_rows(db, f"SELECT {fields} FROM predecessor.{view}",
                               f"SELECT {fields} FROM main.{view}", view)
            if predecessor["schema"] >= 18:
                membership = "active_opening_routes" if predecessor["schema"] >= 50 else "authored_openings"
                unavailable_repertoires = (
                    f"SELECT DISTINCT a.repertoire_id FROM predecessor.{membership} a "
                    "JOIN predecessor.openings o ON o.id=a.id "
                    "WHERE o.canonical_route IS NULL OR length(CAST(o.canonical_route AS BLOB))>32768"
                )
        unavailable_count = f"(SELECT count(*) FROM ({unavailable_repertoires}))"
        for (name,) in tables:
            table = '"' + name.replace('"', '""') + '"'
            column_names = [col[1] for col in db.execute(f"PRAGMA predecessor.table_info({table})")]
            quoted = ['"' + name.replace('"', '""') + '"' for name in column_names]
            columns = ", ".join(quoted)
            # The compact image must preserve implicit receipt watermarks too.
            if material_upgrade and db.execute(
                    "SELECT wr FROM pragma_table_list WHERE schema='predecessor' AND name=?", (name,)
            ).fetchone() == (0,):
                columns = "rowid, " + columns
            old = f"SELECT {columns} FROM predecessor.{table}"
            if name in MATERIAL_WORK_TABLES and predecessor["schema"] >= MATERIAL_STORAGE_SCHEMA - 1:
                verify_material_work(db, name, column_names, material_upgrade)
                count += db.execute(f"SELECT count(*) FROM ({old})").fetchone()[0]
                continue
            if material_upgrade and name == "game_puzzle_reuse_pending":
                # Compared against their exact predecessor work in verify_material_retirement.
                count += db.execute(f"SELECT count(*) FROM ({old})").fetchone()[0]
                continue
            if name in transformed:
                count += db.execute(f"SELECT count(*) FROM ({old})").fetchone()[0]
                continue
            new = f"SELECT {columns} FROM main.{table}"
            retained = old
            if game_reconciliation is not None and name in GAME_RECONCILIATION_PROJECTIONS:
                retained = f"SELECT {columns} FROM reconciled.{table}"
            if (name == "study_order_game_scan"
                    and predecessor["schema"] < RESPONSIVE_STUDY_ORDER_SCHEMA <= schema):
                # This cursor belonged to the replaced planner. Accepted goals,
                # their leases and their receipts are compared independently.
                scan_fields = ", ".join(field for field in quoted if field != '"revision"')
                retained = f"SELECT {scan_fields} FROM predecessor.{table} WHERE 0"
                new = f"SELECT {scan_fields} FROM main.{table}"
            if authority_upgrade and name == "opening_priority":
                epoch_columns = ["reply_epoch" if column == "availability" else quoted_column
                                 for column, quoted_column in zip(column_names, quoted)]
                new = f"SELECT {', '.join(epoch_columns)},legacy_availability FROM main.opening_priority"
                selectors = [priority_epoch if column == "availability" else f"o.{quoted_column}"
                             for column, quoted_column in zip(column_names, quoted)]
                retained = (f"SELECT {', '.join(selectors)},o.availability "
                            "FROM predecessor.opening_priority o")
            if name == "attempts" and predecessor["schema"] < 42 <= schema and "issued_answers" in column_names:
                selectors = [f"a.{column}" for column in quoted]
                review_only = "AND a.assessment_kind='review' " if "assessment_kind" in column_names else ""
                selectors[column_names.index("issued_answers")] = (
                    "CASE WHEN a.id=(SELECT active FROM predecessor.study WHERE singleton=1) "
                    "AND a.result IS NULL AND a.issued_answers IS NULL "
                    f"{review_only}"
                    "AND NOT EXISTS(SELECT 1 FROM predecessor.lichess_plays WHERE review=a.id) "
                    "THEN (SELECT c.answers FROM predecessor.cards c WHERE c.id=a.card_id AND c.kind='tactic') "
                    "ELSE a.issued_answers END"
                )
                retained = f"SELECT {', '.join(selectors)} FROM predecessor.attempts a"
            if name == "prepared_queue" and predecessor["schema"] in (50, 51) and schema >= 52:
                retained = retained_queue_after_reply_cleanup(quoted)
            if name == "opening_playback" and predecessor["schema"] < 39 <= schema:
                retained = ("SELECT singleton, CASE speed WHEN 'normal' THEN 100 WHEN 'slow' THEN 500 "
                            "WHEN 'very_slow' THEN 750 END FROM predecessor.opening_playback")
                new = "SELECT singleton, delay_ms FROM main.opening_playback"
            captures_recovered = name == "missed_captures" and recovery == "inline"
            if captures_recovered:
                new = preserved_capture_rows(quoted)
            if 23 <= predecessor["schema"] < 30 <= schema:
                # Schema 30 adds only the exact full-line bindings and routes
                # addressable by accepted Capture receipts.
                capture_rows = {
                    "lichess_cards": (
                        "SELECT 'capture:' || r.card_id, '1', r.card_id "
                        "FROM predecessor.tactic_capture_receipts r"
                    ),
                    "lichess_versions": (
                        "SELECT 'capture:' || r.card_id, '1', c.fen, json_extract(t.route, '$.moves') "
                        "FROM predecessor.tactic_capture_receipts r "
                        "JOIN predecessor.cards c ON c.id=r.card_id "
                        "JOIN predecessor.tactics t ON t.id=r.card_id"
                    ),
                }
                if name in capture_rows:
                    retained = f"{old} UNION {capture_rows[name]}"
            if name in fork_rows:
                retained = f"{retained} UNION ALL {fork_rows[name]}"
            if fork_retirement:
                retained = fork_retirement_projection(db, name, quoted, retained, fork_payoffs)
            if feedback_upgrade and not (fork_followup_upgrade and name in FORK_QUEUE_SCOPE):
                retained = game_tactic_preserved_rows(db, name, quoted, retained, fork_payoffs)
            if mate_upgrade and not (fork_followup_upgrade and name in FORK_QUEUE_SCOPE):
                retained = game_mate_preserved_rows(db, name, quoted, retained, mate_queue)
            if name == "fork_payoff_recheck" and precedence_upgrade and not fork_followup_upgrade:
                retained = f"SELECT {columns} FROM temp.expected_precedence_rechecks"
            if fork_followup_upgrade or precedence_upgrade:
                retained = fork_followup_hold_projection(db, name, quoted, retained, hold_queue)
            if personal_tactic_upgrade:
                retained = personal_tactic_order_projection(name, quoted, retained)
            changes = recency_projection.get(name, {})
            if capture_recall_upgrade:
                if name == "queue_pending":
                    retained = f"{retained} UNION ALL SELECT {columns} FROM temp.expected_capture_pending"
                elif name == "prepared_queue":
                    changes = {**changes, "reserved": """CASE WHEN EXISTS(
                        SELECT 1 FROM temp.expected_capture_pending q WHERE q.card_id=o.card_id
                        ) THEN 1 ELSE o.reserved END"""}
                elif name == "study_order_state":
                    changes = {**changes, "revision": f"o.revision+{recall_revision_delta}"}
            if review_schedule_upgrade:
                if name == "queue_pending":
                    retained = f"{retained} UNION ALL SELECT {columns} FROM temp.expected_restored_capture_pending"
                elif name == "learning":
                    changes = {"due_at": "(SELECT e.due_at FROM temp.expected_review_dates e WHERE e.card_id=o.card_id)"}
                elif name == "prepared_queue":
                    changed = "EXISTS(SELECT 1 FROM temp.changed_review_dates c WHERE c.card_id=o.card_id)"
                    due = "(SELECT c.due_at FROM temp.changed_review_dates c WHERE c.card_id=o.card_id)"
                    changes = {
                        "due_at": f"CASE WHEN {changed} THEN min({due},coalesce(o.opening_due_at,{due})) ELSE o.due_at END",
                        "schedule_version": f"CASE WHEN {changed} THEN (SELECT c.schedule_version FROM temp.changed_review_dates c WHERE c.card_id=o.card_id) ELSE o.schedule_version END",
                        "reserved": """CASE WHEN EXISTS(SELECT 1 FROM temp.expected_restored_capture_pending q
                                      WHERE q.card_id=o.card_id) THEN 1 ELSE o.reserved END""",
                    }
                elif name == "daily_clock":
                    changes = {"sequence": f"o.sequence+{review_date_count}", "coverage": "o.coverage+1"}
                elif name == "daily_day":
                    fence = "o.day=(SELECT current_day FROM predecessor.daily_clock) AND o.due_head IS NOT NULL"
                    changes = {column: f"CASE WHEN {fence} THEN NULL ELSE o.{column} END"
                               for column in ("due_head", "due_coverage")}
                elif name == "daily_due":
                    retained = f"{old} EXCEPT SELECT {columns} FROM temp.removed_review_due"
                elif name == "daily_due_size":
                    remaining = "o.remaining-coalesce(r.removed,0)"
                    retained = f"SELECT o.day,o.generation,{remaining} FROM ({old}) o LEFT JOIN temp.removed_review_due_size r USING(day,generation) WHERE {remaining}>0"
                elif name == "study_order_state":
                    fence = "o.head IS NOT NULL OR o.captured_revision IS NOT NULL OR o.required_stage IS NOT NULL OR o.forecast_stage IS NOT NULL"
                    changes = {"revision": f"o.revision+{review_fence_delta}+CASE WHEN {fence} THEN 1 ELSE 0 END",
                               **{column: f"CASE WHEN {fence} THEN NULL ELSE o.{column} END"
                                  for column in ("basis", "captured_revision", "required_stage", "forecast_stage")}}
            # Older predecessors acquire authored_prefix_ready with a zero default.
            if (name == "study_order_state"
                    and 60 <= predecessor["schema"] < STUDY_ORDER_FENCE_SCHEMA <= schema):
                fence = ("o.singleton=1 AND o.authored_prefix_ready=1 "
                         "AND (o.basis IS NOT NULL OR o.captured_revision IS NOT NULL)")
                revision = changes.get("revision", "o.revision")
                changes = {
                    "revision": f"({revision}) + CASE WHEN {fence} THEN 1 ELSE 0 END",
                    **{column: f"CASE WHEN {fence} THEN NULL ELSE o.{column} END"
                       for column in ("basis", "captured_revision")},
                }
            if canonical_route_upgrade:
                if name == "daily_clock":
                    changes = {**changes, **{column: f"o.{column}+1+{unavailable_count}"
                                             for column in ("openings", "authoring")}}
                elif name == "study_order_state":
                    revision = changes.get("revision", "o.revision")
                    basis = changes.get("basis", "o.basis")
                    captured = changes.get("captured_revision", "o.captured_revision")
                    changes = {
                        **changes,
                        "basis": "NULL",
                        "captured_revision": "NULL",
                        "revision": f"({revision}) + "
                                    f"CASE WHEN ({basis}) IS NOT NULL OR ({captured}) IS NOT NULL "
                                    "THEN 1 ELSE 0 END",
                    }
                elif name == "opening_line_revision":
                    retained = (
                        f"SELECT o.repertoire, o.revision + "
                        f"(o.repertoire IN ({unavailable_repertoires})) FROM ({retained}) o "
                        f"UNION ALL SELECT repertoire_id, 1 FROM ({unavailable_repertoires}) missing "
                        "WHERE NOT EXISTS (SELECT 1 FROM predecessor.opening_line_revision prior "
                        "WHERE prior.repertoire=missing.repertoire_id)"
                    )
                elif name == "opening_catalog_line":
                    unavailable_path = (
                        "EXISTS(SELECT 1 FROM predecessor.openings p WHERE p.id=o.line "
                        "AND (p.canonical_route IS NULL OR length(CAST(p.canonical_route AS BLOB))>32768))"
                    )
                    changes = {
                        **changes,
                        **{column: f"CASE WHEN {unavailable_path} THEN NULL ELSE o.{column} END"
                           for column in ("drill_root", "drill_path")},
                    }
                elif name == "opening_study_branch_basis":
                    changes = {**changes, "source": f"o.source+{unavailable_count}"}
            if authority_upgrade and name == "daily_clock":
                bump = ("EXISTS(SELECT 1 FROM predecessor.opening_priority o "
                        "WHERE o.state IN ('preparing','pending','blocked') AND " + priority_epoch + "<0)")
                changes = {**changes, **{column: f"({changes.get(column, f'o.{column}')}) + ({bump})"
                                        for column in ("priority", "openings")}}
            if name == "study_order_state" and (
                predecessor["schema"] < OPENING_WITNESS_FENCE_SCHEMA <= schema
                or (not prepared_opening_upgrade
                    and predecessor["schema"] < STUDY_ORDER_ROUTE_DEFER_SCHEMA <= schema)
            ):
                changes = fence_unvalidated_order(changes)
            if (name == "study_order_state"
                    and predecessor["schema"] < RESPONSIVE_STUDY_ORDER_SCHEMA <= schema):
                changes = {**changes, "basis": "NULL"}
            if name == "study_order_state" and prepared_opening_upgrade:
                # The new columns begin null. Only an unissued opening on the
                # predecessor's head requires fencing its publication tokens.
                fence = """o.singleton=1 AND EXISTS(
                    SELECT 1 FROM predecessor.study_order_entry e
                    WHERE e.generation=o.head AND e.kind='opening'
                      AND (e.ordinal=-1 OR (e.ordinal>=o.cursor AND e.ordinal<o.size)))"""
                changes = {
                    **changes,
                    **{column: f"CASE WHEN {fence} THEN NULL ELSE ({changes.get(column, f'o.{column}')}) END"
                       for column in ("basis", "captured_revision", "required_stage", "forecast_stage")},
                }
                # The cumulative migration from schema 81–83 performs its
                # final unvalidated-order fence after the new content fence.
                if OPENING_WITNESS_FENCE_SCHEMA <= predecessor["schema"] < STUDY_ORDER_ROUTE_DEFER_SCHEMA:
                    changes = fence_unvalidated_order(changes)
            if payload_upgrade and name == "jobs":
                changes = {**changes, "upload_file": "NULL", "payload": "NULL"}
            if cutoff_upgrade and name in ("capture_status", "fork_status", "capture_answer_recheck_status"):
                source = {"capture_status": "capture_qualification",
                          "fork_status": "fork_findings",
                          "capture_answer_recheck_status": "capture_answer_recheck"}[name]
                criteria = f"FROM predecessor.{source} w WHERE NOT EXISTS(SELECT 1 FROM temp.expected_cutoff_exclusions e WHERE e.game_id=w.game_id)"
                changes["unresolved"] = f"(SELECT count(*) {criteria} AND w.outcome IS NULL)"
                if name == "capture_status":
                    changes["retrying"] = f"(SELECT count(*) {criteria} AND w.last_error IS NOT NULL AND w.outcome IS NULL)"
            if changes:
                selectors = [f"{changes.get(column, f'o.{quoted_column}')} AS {quoted_column}"
                             for column, quoted_column in zip(column_names, quoted)]
                retained = f"SELECT {', '.join(selectors)} FROM ({retained}) o"
            equal_rows(db, retained, new, name)
            if captures_recovered:
                require(capture_fens is not None and recovered_capture_fens(db) == capture_fens
                        and all(isinstance(fen, str) and fen for fen in capture_fens.values()),
                        "Canonical capture FENs differ from the disposable migration")
            rows, = db.execute(f"SELECT count(*) FROM ({old})").fetchone()
            require(db.execute(f"SELECT count(*) FROM ({new})").fetchone()
                    == db.execute(f"SELECT count(*) FROM ({retained})").fetchone(),
                    f"Unexpected row count in {name}")
            count += rows
        if predecessor["schema"] < 54 <= schema:
            verify_issued_repertoire_labels(db)
        if schema >= 61:
            verify_opening_due_projection(db)
        if predecessor["schema"] < STUDY_ORDER_ROUTE_DEFER_SCHEMA <= schema:
            for table in ("study_order_route_defer", "study_order_witness_progress"):
                require(db.execute("SELECT 1 FROM main.sqlite_schema WHERE type='table' AND name=?",
                                   (table,)).fetchone() is not None,
                        f"Queue projection {table} is missing")
                require(db.execute(f"SELECT 1 FROM main.{table} LIMIT 1").fetchone() is None,
                        f"Queue projection {table} has rows before startup")
        if recovery == "archive":
            source_keys = set(db.execute(
                "SELECT game_id,ply,detector_version FROM predecessor.missed_captures WHERE fen IS NULL"
            ))
            actual = archived_capture_fens(db)
            require(actual == capture_fens and actual.keys() == source_keys
                    and all(isinstance(fen, str) and fen for fen in actual.values()),
                    "Archived capture FENs differ from the addressed disposable migration")
    result = {**material_evidence, **payload_evidence, **coverage_receipt_evidence, **game_fork_evidence, **cache_evidence, **cutoff_evidence,
              "predecessor_tables": len(tables), "predecessor_rows": count,
              "retained_study_attempt": expected["active"]}
    if "opening_line" in expected:
        result["retained_opening_line"] = expected["opening_line"]
    if mate_upgrade:
        result["pending_game_mate_audits"] = len(mate_audit)
    if feedback_upgrade:
        result["game_tactic_feedback_cards"] = len(fork_payoffs.feedback)
        result["withdrawn_game_tactics"] = len(fork_payoffs.retired)
    if fork_retirement:
        result["retired_fork_cards"] = len(fork_payoffs.retired)
        result["published_fork_solutions"] = len(fork_payoffs.solutions)
    if precedence_upgrade:
        result["held_for_fork_capture_precedence"] = len(held) if not fork_followup_upgrade else 0
    return result


def sqlite_backup(source, destination):
    with closing(read_db(source)) as old:
        backup_connection(old, destination)


def require_no_backup_overlay(path):
    for suffix in ("-wal", "-journal"):
        overlay = Path(str(path) + suffix)
        try:
            metadata = overlay.lstat()
        except FileNotFoundError:
            continue
        require(S_ISREG(metadata.st_mode) and metadata.st_size == 0,
                f"Stopped backup has an unsealed SQLite overlay: {overlay.name}")


@contextmanager
def sealed_stopped_backup(source, expected_sha256=None):
    """Open SQLite only on a private physical copy of the verified main file."""
    regular_file(source.parent, source.name)
    require_no_backup_overlay(source)
    with TemporaryDirectory(prefix=".sealed-backup-", dir=source.parent) as directory:
        sealed = Path(directory) / source.name
        # Prefer a CoW clone on the managed backup volume. Never use
        # sqlite3.backup on the source path, which could attach a new WAL.
        if command("cp", "-c", source, sealed, check=False).returncode != 0:
            sealed.unlink(missing_ok=True)
            fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as original, sealed.open("xb") as copy:
                require(S_ISREG(os.fstat(original.fileno()).st_mode), "Stopped backup is not a regular file")
                shutil.copyfileobj(original, copy)
        fingerprint = sha256(sealed)
        require(expected_sha256 is None or fingerprint == expected_sha256,
                "Stopped backup differs from the verified cutover snapshot")
        require_no_backup_overlay(source)
        yield sealed, fingerprint


def backup_connection(old, destination):
    require(not destination.exists(), "Backup destination already exists")
    with closing(sqlite3.connect(destination)) as copy:
        old.backup(copy)
    with destination.open("rb") as file:
        os.fsync(file.fileno())
    sync_directory(destination.parent)


def enable_wal(database):
    with closing(sqlite3.connect(database)) as db:
        require(db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",),
                "Could not enable WAL for the Lean database copy")


def upload_inventory(directory):
    require(not directory.is_symlink(), "Staged upload directory must not be a symlink")
    if not directory.exists():
        return None
    require(directory.is_dir(), "Staged upload root is not a directory")
    return {entry.name: sha256(regular_file(directory, entry.name)) for entry in directory.iterdir()}


def referenced_uploads(db):
    return {row[0] for row in db.execute(
        "SELECT DISTINCT upload_file FROM jobs WHERE upload_file IS NOT NULL"
    )}


def backup_uploads(source, database_copy, *, sealed_database=None):
    uploads = source.with_suffix(".uploads")
    destination = database_copy.with_suffix(".uploads")
    names = upload_inventory(uploads)
    if names is not None:
        require(not uploads.is_symlink(), "Staged upload directory must not be a symlink")
        destination.mkdir(mode=0o700)
        for name in names:
            target = shutil.copy2(uploads / name, destination / name)
            with open(target, "rb") as file:
                os.fsync(file.fileno())
        sync_directory(destination)
        sync_directory(destination.parent)
        require(upload_inventory(destination) == names, "The staged upload backup differs")
    with closing(read_db(sealed_database or database_copy)) as db:
        require(referenced_uploads(db) <= (names or {}).keys(),
                "A retained job points to a missing staged upload")
    return names


def rehearsal_backup(source, database_copy, upload_copy):
    """Pin referenced staged files under the same read snapshot as the online backup."""
    for _ in range(8):
        with closing(read_db(source)) as old, ExitStack() as pinned:
            old.execute("BEGIN")
            names = referenced_uploads(old)
            require(all(re.fullmatch(r"[0-9a-fA-F]{32}", name) for name in names),
                    "A job has an invalid staged upload identity")
            opened = {}
            try:
                if names:
                    directory = os.open(source.with_suffix(".uploads"),
                                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                    pinned.callback(os.close, directory)
                    for name in names:
                        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                     dir_fd=directory)
                        file = pinned.enter_context(os.fdopen(fd, "rb"))
                        require(S_ISREG(os.fstat(fd).st_mode), "Invalid staged upload file")
                        os.set_blocking(fd, True)
                        opened[name] = file
            except FileNotFoundError:
                # A completed live turn may have reclaimed a file before it was opened.
                continue

            backup_connection(old, database_copy)
            old.rollback()
            if opened:
                upload_copy.mkdir(mode=0o700)
                hashes = {}
                for name, file in opened.items():
                    hashes[name] = hashlib.file_digest(file, "sha256").hexdigest()
                    file.seek(0)
                    with (upload_copy / name).open("xb") as target:
                        shutil.copyfileobj(file, target)
                        target.flush()
                        os.fsync(target.fileno())
                sync_directory(upload_copy)
                sync_directory(upload_copy.parent)
                require(upload_inventory(upload_copy) == hashes, "The staged rehearsal files differ")
            return
    raise ValueError("Could not capture all staged files in a live rehearsal snapshot")


def migrate(binary, database):
    with closing(read_db(database)) as db:
        predecessor, = db.execute("PRAGMA user_version").fetchone()
    # Schema 110 classifies existing game work and builds its indexes offline.
    timeout = 900 if predecessor == GAME_TACTIC_CUTOFF_SCHEMA - 1 else 120
    command(binary, "migrate-games", database, timeout=timeout)


def seed_stockfish_cache(binary, database, before, predecessor, schema):
    if predecessor != STOCKFISH_DATASET_CACHE_SCHEMA or schema < STOCKFISH_SEPARATE_CACHE_SCHEMA:
        return
    try:
        command(binary, "seed-stockfish-cache", database, before, timeout=10)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Stockfish cache seed unavailable: {error}", file=sys.stderr)


def expected_capture_fens(binary, before, schema):
    expected = migration_identity(before, schema)
    with TemporaryDirectory(prefix="tl-", dir="/tmp") as directory:
        reference = Path(directory).resolve() / "reference.sqlite3"
        disposable_migration_copy(before, reference)
        enable_wal(reference)
        migrate(binary, reference)
        require(identity(reference) == expected, "Capture verification migration changed dataset or Study identity")
        with closing(read_db(reference)) as db:
            db.execute("ATTACH DATABASE ? AS predecessor", (before.as_uri() + "?mode=ro",))
            return archived_capture_fens(db) if schema >= 47 else recovered_capture_fens(db)


def capture_expectation(binary, before, predecessor, schema):
    if capture_recovery_kind(predecessor, schema) is not None:
        return expected_capture_fens(binary, before, schema)
    return None


def disposable_database_copy(source, destination):
    # Only clone a sealed SQLite backup with no pending WAL frames.
    wal = source.with_suffix(source.suffix + "-wal")
    if not wal.exists() or wal.stat().st_size == 0:
        cloned = command("cp", "-c", source, destination, check=False)
        if cloned.returncode == 0:
            return
        destination.unlink(missing_ok=True)
    sqlite_backup(source, destination)


def disposable_migration_copy(source, destination):
    disposable_database_copy(source, destination)
    uploads = source.with_suffix(".uploads")
    if uploads.exists() or uploads.is_symlink():
        backup_uploads(source, destination)


def verify_interrupted_game_reconciliation(before, stopped, binary):
    require(binary is not None, "Missing sealed game reconciliation executable for recovery")
    schema = GAME_TACTIC_RECONCILIATION_SCHEMA
    require(identity(stopped) == migration_identity(before, schema),
            "Interrupted reconciliation changed dataset or active Study identity")
    with closing(read_db(stopped)) as db:
        pending = db.execute("SELECT 1 FROM game_tactic_reconciliation LIMIT 1").fetchone()
    if not pending:
        compare_database(before, stopped, schema, reconciliation_binary=binary)
        return
    # Only the disposable copy resumes. The original remains the evidence
    # archived by restore() before it promotes the verified stopped backup.
    with TemporaryDirectory(prefix="tl-resume-reconciliation-", dir="/tmp") as directory:
        resumed = Path(directory).resolve() / "resumed.sqlite3"
        disposable_database_copy(stopped, resumed)
        enable_wal(resumed)
        migrate(binary.verified_path(), resumed)
        compare_database(before, resumed, schema, reconciliation_binary=binary)


def tactic_feedback_expectation(binary, before, schema=62):
    with TemporaryDirectory(prefix="tl-tactic-feedback-", dir="/tmp") as directory:
        reference = Path(directory).resolve() / "reference.sqlite3"
        disposable_migration_copy(before, reference)
        enable_wal(reference)
        migrate(binary, reference)
        with closing(read_db(reference)) as db:
            db.execute("ATTACH DATABASE ? AS predecessor", (before.as_uri() + "?mode=ro",))
            mate_holds = db.execute(
                "SELECT 1 FROM main.sqlite_schema WHERE name='game_mate_audit'"
            ).fetchone()
            unaudited = ("AND NOT EXISTS(SELECT 1 FROM game_mate_audit a "
                         "WHERE a.card=current.id)" if mate_holds else "")
            followup = ("""AND NOT EXISTS(SELECT 1 FROM main.fork_payoff_recheck r
                                     WHERE r.card=current.id)""" if schema >= FORK_FOLLOWUP_SCHEMA else "")
            retired = tuple(card for card, in db.execute(f"""
                SELECT e.card FROM ({game_tactic_scope(db)}) e
                JOIN main.tactics current ON current.id=e.card
                WHERE current.retired=1 {unaudited} {followup} ORDER BY e.card
            """))
            feedback = tuple(db.execute("SELECT * FROM game_tactic_feedback ORDER BY card"))
            pending = tuple(db.execute("SELECT * FROM game_tactic_feedback_pending ORDER BY card"))
            content = tuple(db.execute("""
                SELECT f.card,t.route,t.name,c.title,c.answers,c.title_after_answer
                FROM game_tactic_feedback f JOIN tactics t ON t.id=f.card JOIN cards c ON c.id=f.card
                ORDER BY f.card
            """))
            bindings = tuple(db.execute("""
                SELECT c.puzzle,c.version,c.card FROM game_tactic_feedback f
                JOIN lichess_cards c ON c.card=f.card AND c.version=f.version WHERE f.version<>''
                ORDER BY c.card
            """))
            solutions = tuple(db.execute("""
                SELECT v.puzzle,v.version,v.fen,v.moves,v.branches FROM game_tactic_feedback f
                JOIN lichess_cards c ON c.card=f.card AND c.version=f.version
                JOIN lichess_versions v USING(puzzle,version) ORDER BY v.puzzle
            """))
    queue = expected_tactic_retirement_queue(before, retired)
    return GameTacticExpectation(retired, solutions, queue, feedback, pending, content, bindings)


def fork_payoff_expectation(binary, before, predecessor, schema):
    if predecessor < GAME_TACTIC_FEEDBACK_SCHEMA <= schema:
        return tactic_feedback_expectation(binary, before, schema)
    if not 46 <= predecessor < FORK_PAYOFF_SCHEMA <= schema:
        return None
    with TemporaryDirectory(prefix="tl-fork-", dir="/tmp") as directory:
        reference = Path(directory).resolve() / "reference.sqlite3"
        disposable_migration_copy(before, reference)
        enable_wal(reference)
        migrate(binary, reference)
        with closing(read_db(reference)) as db:
            db.execute("ATTACH DATABASE ? AS predecessor", (before.as_uri() + "?mode=ro",))
            retired = fork_retired_ids(db)
            solutions = tuple(db.execute(
                "SELECT puzzle,version,fen,moves,branches FROM main.lichess_versions "
                "WHERE puzzle GLOB 'exercise:*' ORDER BY puzzle,version"))
    return ForkPayoffExpectation(retired, solutions, expected_tactic_retirement_queue(before, retired))


def expected_tactic_retirement_queue(before, retired, *, held=(), followup=()):
    queue = {}
    if retired or held or followup:
        # Reapply just the authorized flag changes to the unchanged predecessor
        # schema. This independently checks availability and its trigger fanout.
        with TemporaryDirectory(prefix="tl-projection-", dir="/tmp") as directory:
            projection = Path(directory).resolve() / "projection.sqlite3"
            disposable_database_copy(before, projection)
            with closing(sqlite3.connect(projection)) as db:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("CREATE TEMP TABLE fork_retired(card TEXT PRIMARY KEY)")
                db.executemany("INSERT INTO temp.fork_retired VALUES (?)", ((card,) for card in (*retired, *held, *followup)))
                for card in retired:
                    db.execute("UPDATE tactics SET retired=1 WHERE id=?", (card,))
                    db.execute("DELETE FROM queue_pending WHERE card_id=?", (card,))
                    db.execute("DELETE FROM queue_issued WHERE card_id=?", (card,))
                if held:
                    db.execute("CREATE TEMP TABLE held_for_mate(card TEXT PRIMARY KEY) WITHOUT ROWID")
                    db.executemany("INSERT INTO temp.held_for_mate VALUES (?)", ((card,) for card in held))
                    db.execute("UPDATE tactics SET retired=1 WHERE id IN (SELECT card FROM temp.held_for_mate)")
                for card in followup:
                    db.execute("UPDATE tactics SET retired=1 WHERE id=?", (card,))
                tables = {name for name, in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
                queue = {name: tuple(db.execute(f"SELECT * FROM main.{name} WHERE {scope}"))
                         for name, scope in FORK_QUEUE_SCOPE.items() if name in tables}
    return queue


def stop_rehearsal_server(server, output, diagnostics):
    running = server.poll() is None
    forced = False
    if running:
        try:
            os.kill(server.pid, signal.SIGTERM)
        except ProcessLookupError:
            running = False
        try:
            server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            forced = True
            server.kill()
            server.wait(timeout=5)

    status = server.returncode
    require(not forced, f"Disposable server failed to stop within eight seconds (exit status {status})")
    diagnostics.seek(0)
    panic = re.compile(rb"^thread '.*'(?: \([0-9]+\))? panicked at ")
    for line in diagnostics:
        if panic.match(line):
            location = line.decode(errors="replace").rstrip()
            raise ValueError(f"Disposable server thread panicked (exit status {status}): {location}")
    require(running, f"Disposable server exited before the rehearsal stop (exit status {status})")
    require(status == 0, f"Disposable server stopped with exit status {status}")
    output.seek(0)
    require(any(line.rstrip(b"\r\n") == b"Tempo stopped cleanly" for line in output),
            "Disposable server exited without acknowledging a clean stop")


def rehearse(installation, binary, schema, directory, *, reconciliation_binary=None):
    before = directory / "before.sqlite3"
    trial = directory / "trial.sqlite3"
    if schema == MATERIAL_STORAGE_SCHEMA:
        require_material_space(directory, installation.database.stat().st_size)
    rehearsal_backup(installation.database, before, before.with_suffix(".uploads"))
    predecessor = identity(before)["schema"]
    require_migration_predecessor(predecessor, schema)
    capture_fens = capture_expectation(binary, before, predecessor, schema)
    fork_payoffs = fork_payoff_expectation(binary, before, predecessor, schema)
    material_withdrawals = material_withdrawal_expectation(binary, before, predecessor, schema)
    reconciles_games = game_tactic_reconciliation_upgrade(predecessor, schema)
    require(not reconciles_games or (reconciliation_binary is not None and reconciliation_binary.path == binary),
            "Missing sealed game reconciliation executable for rehearsal")
    reconciliation = {"reconciliation_binary": reconciliation_binary} if reconciles_games else {}
    disposable_migration_copy(before, trial)
    enable_wal(trial)
    material_evidence = {}
    if predecessor < MATERIAL_STORAGE_SCHEMA <= schema:
        revision = json.loads(installation.receipt.read_bytes())["commit"]
        material_evidence = migrate_material_storage(binary, trial, before, directory, revision, sha256(before))
    else:
        migrate(reconciliation_binary.verified_path() if reconciles_games else binary, trial)
    result = compare_database(before, trial, schema, capture_fens=capture_fens, fork_payoffs=fork_payoffs,
                              material_withdrawals=material_withdrawals, **reconciliation)
    migrate(reconciliation_binary.verified_path() if reconciles_games else binary, trial)
    require(compare_database(before, trial, schema, capture_fens=capture_fens, fork_payoffs=fork_payoffs,
                             material_withdrawals=material_withdrawals, **reconciliation) == result,
            "Repeated migration did not preserve the snapshot")
    if predecessor < MATERIAL_STORAGE_SCHEMA <= schema:
        require_material_reduction(material_evidence, "rehearsal")
        result.update(material_evidence)
    seed_stockfish_cache(binary, trial, before, predecessor, schema)
    expected = identity(trial)
    local_env = {key: value for key, value in os.environ.items()
                 if key not in ("TEMPO_LEAN_WEB_ORIGIN", "TEMPO_LEAN_WEB_TAILSCALE_LOGIN")}
    with TemporaryFile() as output, TemporaryFile() as diagnostics:
        if reconciles_games:
            reconciliation_binary.verified_path()
        with subprocess.Popen([binary, "serve", trial, "0", "--no-worker"],
                              env=local_env, stdout=output, stderr=diagnostics) as server:
            try:
                def serving():
                    if (status := server.poll()) is not None:
                        raise RuntimeError(f"Candidate exited before readiness (exit status {status})")
                    startup = os.pread(output.fileno(), 4096, 0)
                    listener = re.search(rb"^Tempo at http://127\.0\.0\.1:(\d+)$", startup, re.MULTILINE)
                    if listener is None:
                        return None
                    port = int(listener[1])
                    if get_json("/api/health", port) == HEALTH and context_matches(expected, port):
                        return observed_study(trial, expected, port)
                    return None

                wait_for(serving, "Disposable startup did not verify health and retained Study", seconds=15)
            except BaseException as error:
                try:
                    stop_rehearsal_server(server, output, diagnostics)
                except (OSError, ValueError, subprocess.SubprocessError) as cleanup:
                    error.add_note(str(cleanup))
                raise
            stop_rehearsal_server(server, output, diagnostics)
    return result


def registered_database_file(installation, *, allow_missing=False):
    require(installation.state.resolve(strict=True) == installation.state, "Registered database directory is redirected")
    try:
        selected = installation.database.lstat()
    except FileNotFoundError:
        if allow_missing:
            return None
        raise ValueError("Registered database file is missing") from None
    require(S_ISREG(selected.st_mode), "Registered database file is not regular")
    return selected.st_dev, selected.st_ino


def verify_database_file(installation, expected):
    require(registered_database_file(installation, allow_missing=expected is None) == expected,
            "Registered database file was replaced")


def restore(installation, saved, evidence, expected_uploads, upgraded_schema, *,
            capture_fens=None, fork_payoffs=None, material_withdrawals=None,
            reconciliation_binary=None,
            expected_sha256=None, expected_identity=None,
            database_file=..., cutover_database_file=None):
    database = installation.database
    fd = os.open(database.with_suffix(".worker.lock"), os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another writer owns the stopped Lean database") from error
        if database_file is ...:
            database_file = registered_database_file(installation, allow_missing=True)
        verify_database_file(installation, database_file)
        with sealed_stopped_backup(saved, expected_sha256) as (sealed, fingerprint):
            original = identity(sealed)
            require(expected_identity is None or original == expected_identity,
                    "Stopped backup differs from the verified cutover identity")
            material_upgrade = (original["schema"] == MATERIAL_STORAGE_SCHEMA - 1
                                and upgraded_schema == MATERIAL_STORAGE_SCHEMA)
            if material_upgrade:
                # Only a stopped, journal-bound attempt may quarantine a failed
                # schema 114 image. The activation comparison is deliberately not
                # a condition of recovering the independently sealed predecessor.
                entry = json.loads(regular_file(installation.state, installation.journal.name).read_bytes())
                bound_file = entry.get("database_file")
                require(entry.get("phase") == "backup_verified"
                        and entry.get("backup") == str(saved) and entry.get("backup_sha256") == expected_sha256 == fingerprint
                        and entry.get("retained") == expected_identity == original
                        and entry.get("predecessor_dataset") == original["dataset"]
                        and entry.get("upgraded_schema") == upgraded_schema
                        and "uploads" in entry and entry["uploads"] == expected_uploads
                        and isinstance(bound_file, list) and len(bound_file) == 2
                        and all(type(v) is int and v >= 0 for v in bound_file)
                        and (cutover_database_file is None or bound_file == cutover_database_file)
                        and evidence == saved.parent / "failed-migration",
                        "Material restore lacks a verified preactivation journal")
                cutover_database_file = bound_file
                cleanup_material_work(saved.parent, fingerprint)
            saved_uploads = saved.with_suffix(".uploads")
            require(upload_inventory(saved_uploads) == expected_uploads, "Backup upload inventory differs")
            uploads = database.with_suffix(".uploads")
            provenance = {"backup": str(saved), "backup_sha256": fingerprint, "identity": original,
                          "uploads": expected_uploads, "upgraded_schema": upgraded_schema}
            journal = evidence / "restore.json"
            if evidence.exists() or evidence.is_symlink():
                require(evidence.resolve(strict=True) == evidence and evidence.is_dir(), "Restore evidence is redirected")
                state = json.loads(regular_file(evidence, journal.name).read_bytes())
                require(state["provenance"] == provenance and state["phase"] in ("archiving", "promoting", "verified")
                        and type(state["archive_uploads"]) is bool, "Restore evidence differs from the stopped backup")
            else:
                verify_database_file(installation, database_file)
                current = identity(regular_file(installation.state, database.name))
                require(current["dataset"] == original["dataset"], "The stopped Lean dataset changed")
                chunked = original["schema"] < GAME_PAYLOAD_SCHEMA <= upgraded_schema
                if current["schema"] == original["schema"]:
                    if chunked:
                        compare_database(sealed, database, original["schema"])
                        require(upload_inventory(uploads) == expected_uploads,
                                "Staged uploads differ after a failed migration")
                    verify_database_file(installation, database_file)
                    return database_file
                incomplete = (chunked and upgraded_schema in (GAME_PAYLOAD_SCHEMA, STUDY_ORDER_ROUTE_DEFER_SCHEMA)
                              and current["schema"] == GAME_PAYLOAD_INCOMPLETE_SCHEMA)
                if incomplete:
                    with closing(read_db(database)) as db:
                        require(db.execute("SELECT singleton,ready FROM game_payload_migration").fetchall() == [(1, 0)],
                                "Incomplete Games migration marker differs")
                material_staging = (
                    material_mate_safety_upgrade(original["schema"], upgraded_schema)
                    and original["schema"] < current["schema"] == GAME_MATERIAL_MATE_SAFETY_SCHEMA - 1
                )
                puzzle_staging = (game_puzzle_upgrade(original["schema"], upgraded_schema)
                                  and current["schema"] == MISSED_GAME_PUZZLES_INCOMPLETE)
                require(current["schema"] == upgraded_schema or incomplete or material_staging or puzzle_staging,
                        "The stopped Lean database has an unexpected schema")
                if material_upgrade:
                    require(current == {**original, "schema": upgraded_schema},
                            "Stopped material candidate has an unrelated identity")
                elif puzzle_staging:
                    verify_game_puzzle_transition(sealed, database, interrupted=True)
                elif not chunked:
                    if game_tactic_reconciliation_upgrade(original["schema"], current["schema"]):
                        verify_interrupted_game_reconciliation(sealed, database, reconciliation_binary)
                    else:
                        compare_database(sealed, database, current["schema"], capture_fens=capture_fens,
                                         fork_payoffs=fork_payoffs, material_withdrawals=material_withdrawals)
                # Before possible activation, a partial candidate is evidence only.
                archive_file = list(database_file)
                require(cutover_database_file is None or cutover_database_file == archive_file,
                        "Registered database file differs from the cutover journal")
                state = {"provenance": provenance, "phase": "archiving", "file_identity_version": 1,
                         "archive_file": archive_file,
                         "archive_uploads": upload_inventory(uploads) != expected_uploads}
                with TemporaryDirectory(prefix=".restore-record-", dir=evidence.parent) as work:
                    Path(work).chmod(0o700)
                    write_json(Path(work) / journal.name, state)
                    os.replace(work, evidence)
                    sync_directory(evidence.parent)

            versioned = "file_identity_version" in state
            if versioned:
                require(type(state["file_identity_version"]) is int and state["file_identity_version"] == 1
                        and "archive_file" in state, "Unsupported restore file identity")
            # Older journals may lack the archive inode. A cutover marker can still bind it.
            archive_file = state.get("archive_file", cutover_database_file)
            if versioned:
                require(isinstance(archive_file, list) and len(archive_file) == 2
                        and all(type(value) is int and value >= 0 for value in archive_file),
                        "Invalid restore archive file identity")
            require(cutover_database_file is None or archive_file == cutover_database_file,
                    "Restore archive differs from the cutover journal")
            def verify_archive_file():
                archived = regular_file(evidence, database.name).lstat()
                require(archive_file is None or archive_file == [archived.st_dev, archived.st_ino],
                        "Registered database file differs from restore archive")

            if state["phase"] == "archiving":
                verify_database_file(installation, database_file)
                if database_file is None:
                    verify_archive_file()
                else:
                    require(archive_file is None or archive_file == list(database_file),
                            "Registered database file differs from restore archive")
                paths = [Path(str(database) + suffix) for suffix in ("", "-wal", "-shm", "-journal")]
                if state["archive_uploads"]:
                    paths.append(uploads)
                for live in paths:
                    if live.exists():
                        archived = evidence / live.name
                        require(not archived.exists() and not archived.is_symlink(),
                                f"Restore would overwrite archived evidence: {live.name}")
                        if live == database:
                            verify_database_file(installation, database_file)
                        os.replace(live, archived)
                        if live == database:
                            moved = archived.lstat()
                            require((moved.st_dev, moved.st_ino) == database_file,
                                    "Registered database file changed during archive")
                            database_file = None
                verify_archive_file()
                sync_directory(evidence)
                sync_directory(installation.state)
                state["phase"] = "promoting"
                write_json(journal, state)

            if state["phase"] in ("promoting", "verified"):
                verify_archive_file()
                if database_file is not None and (versioned or "promoted_file" in state):
                    require(list(database_file) == state.get("promoted_file"),
                            "Registered database file differs from restore promotion")
            if state["phase"] == "promoting":
                with TemporaryDirectory(prefix=".restore-copy-", dir=installation.state) as work:
                    temporary = Path(work) / database.name
                    sqlite_backup(sealed, temporary)
                    enable_wal(temporary)
                    compare_database(sealed, temporary, original["schema"])
                    if upload_inventory(uploads) != expected_uploads:
                        require(not uploads.exists() and not uploads.is_symlink() and expected_uploads is not None,
                                "Cannot promote the stopped upload backup over unexpected files")
                        require(backup_uploads(saved, temporary) == expected_uploads,
                                "Copied upload inventory differs from the verified stopped backup")
                        os.replace(temporary.with_suffix(".uploads"), uploads)
                    verify_database_file(installation, database_file)
                    if database_file is None:
                        promoted = temporary.lstat()
                        database_file = promoted.st_dev, promoted.st_ino
                        state["promoted_file"] = list(database_file)
                        write_json(journal, state)
                        verify_database_file(installation, None)
                        os.replace(temporary, database)
                    sync_directory(installation.state)

            verify_database_file(installation, database_file)
            compare_database(sealed, regular_file(installation.state, database.name), original["schema"])
            require(upload_inventory(uploads) == expected_uploads, "Restored upload inventory differs")
            if state["phase"] != "verified":
                write_json(journal, {**state, "phase": "verified"})
            verify_database_file(installation, database_file)
            return database_file


def registrations(installation, release):
    records = {}
    for label, (position, executable) in EXECUTABLES.items():
        raw = regular_file(installation.agents, f"{label}.plist").read_bytes()
        spec = plistlib.loads(raw)
        args = spec["ProgramArguments"]
        path = str(release / executable)
        database = str(installation.database)
        if label == SERVER:
            expected = [path, "serve", database, str(PORT)]
        elif label == TACTICS:
            require(len(args) == 7 and Path(args[6]).is_absolute()
                    and Path(args[6]).is_file() and os.access(args[6], os.X_OK),
                    "The registered Stockfish executable is unavailable")
            expected = ["/usr/bin/nice", "-n", "10", path, "watch", database, args[6]]
        else:
            expected = [path, "daily-queue-worker", str(installation.database.with_suffix(".dq"))]
        require(args[position:position + 1] == [path] and args == expected
                and spec["Label"] == label and spec["WorkingDirectory"] == str(release)
                and "Program" not in spec and not spec.get("Sockets"),
                f"Unexpected Lean registration for {label}")
        require(spec.get("RunAtLoad") is True and spec.get("KeepAlive") is True
                and spec.get("Disabled", False) is False, f"Lean registration cannot boot {label}")
        records[label] = raw
    overrides = command("/bin/launchctl", "print-disabled", domain()).stdout
    disabled = set(re.findall(r'^\s*"([^"]+)" => disabled\s*$', overrides, re.MULTILINE))
    require(not disabled.intersection(records), "Launchd has disabled a registered Lean service")
    return records


def replacement_registrations(records, release):
    replacements = {}
    for label, raw in records.items():
        spec = plistlib.loads(raw)
        position, executable = EXECUTABLES[label]
        spec["ProgramArguments"][position] = str(release / executable)
        spec["WorkingDirectory"] = str(release)
        replacements[label] = plistlib.dumps(spec)
    return replacements


def domain():
    return f"gui/{os.getuid()}"


def launch_state(label):
    result = command("/bin/launchctl", "print", f"{domain()}/{label}", check=False)
    if result.returncode != 0:
        require("Could not find service" in result.stderr, f"Cannot inspect LaunchAgent {label}")
        return None
    return result.stdout


def listener_pids(port):
    result = command("/usr/sbin/lsof", "-nP", "-a", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fpn", check=False)
    require(result.returncode in (0, 1) and not result.stderr.strip(), f"Cannot identify port {port} owner")
    lines = result.stdout.splitlines()
    require(all(line[1:] == f"127.0.0.1:{port}" for line in lines if line.startswith("n")),
            f"Port {port} has a listener outside IPv4 loopback")
    pids = {int(line[1:]) for line in lines if line.startswith("p")}
    if not pids:
        with closing(socket.socket()) as endpoint:
            endpoint.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            endpoint.bind(("127.0.0.1", port))
    return pids


def registrations_match_live(installation, records, release):
    return registered_processes(installation, {label: (raw, release) for label, raw in records.items()})


def registered_processes(installation, entries):
    running = {}
    for label, (raw, release) in entries.items():
        state = launch_state(label)
        if state is None:
            continue
        spec = plistlib.loads(raw)
        args = re.search(r"^\targuments = \{\n(.*?)^\t\}", state, re.MULTILINE | re.DOTALL)
        properties = re.search(r"^\tproperties = (.*)$", state, re.MULTILINE)
        environment = re.search(r"^\tenvironment = \{\n(.*?)^\t\}", state, re.MULTILINE | re.DOTALL)
        loaded_env = dict(line.lstrip().split(" => ", 1) for line in environment[1].splitlines()
                          if " => " in line) if environment else {}
        saved_env = spec.get("EnvironmentVariables", {})
        # launchd supplies these keys even when the plist leaves them out.
        for key in ("OSLogRateLimit", "XPC_SERVICE_NAME"):
            if key not in saved_env:
                loaded_env.pop(key, None)
        require(args and [arg.strip() for arg in args[1].splitlines()] == spec["ProgramArguments"]
                and f"\tpath = {installation.registration(label)}\n" in state
                and f"\tworking directory = {release}\n" in state and loaded_env == saved_env
                and properties and {"runatload", "keepalive"} <= set(properties[1].split(" | ")),
                f"Loaded Lean registration differs for {label}")
        pid = re.search(r"^\s+pid = (\d+)$", state, re.MULTILINE)
        if pid:
            executable = release / EXECUTABLES[label][1]
            listing = command("/usr/sbin/lsof", "-nP", "-a", "-p", pid[1], "-d", "txt", "-Fn", check=False)
            require(f"n{executable}" in listing.stdout.splitlines(), f"Unexpected process for {label}")
            running[label] = int(pid[1])
    for port in (PORT, PRIVATE_PORT):
        require(listener_pids(port) <= {running.get(SERVER)}, f"Port {port} has a conflicting listener")
    return running


def verify_lock_owner(path, pid, role):
    require(path.resolve() == path, f"The {role} lock path is redirected")
    wrong_owner = f"The registered {role} does not own its lock"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        require(pid is None, wrong_owner)
        return
    try:
        saved = os.fstat(fd)
        require(S_ISREG(saved.st_mode), f"The {role} lock must be a regular file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            if pid is None:
                raise ValueError(f"Another process owns the {role} lock") from error
            listing = command("/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-Fpin", path, check=False)
            fields = set(listing.stdout.splitlines())
            # The supported processes hold these flocks for their lifetimes. Darwin lsof exposes
            # the opened inode even when it leaves the flock mode field blank.
            require(listing.returncode == 0 and not listing.stderr.strip()
                    and {f"p{pid}", f"i{saved.st_ino}", f"n{path}"} <= fields, wrong_owner)
        else:
            require(pid is None, wrong_owner)
    finally:
        os.close(fd)


def verify_runtime_locks(database, running):
    verify_lock_owner(database.with_suffix(".worker.lock"), running.get(SERVER), "Lean database writer")
    verify_lock_owner(database.with_suffix(".tq") / "worker.lock", running.get(TACTICS), "Lean tactic worker")
    verify_lock_owner(database.with_suffix(".dq") / "worker.lock", running.get(QUEUE), "Lean daily queue worker")


def wait_for(probe, message, seconds=35):
    end = time.monotonic() + seconds
    last = None
    while time.monotonic() < end:
        try:
            if observed := probe():
                return observed
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            last = error
        time.sleep(.15)
    raise RuntimeError(message) from last


def stop(installation, records, release):
    stop_verified_processes(registrations_match_live(installation, records, release))


def stop_mixed(installation, entries):
    """Stop a journaled mixed old/new set after verifying every registration."""
    require(entries.keys() == EXECUTABLES.keys(), "Mixed Lean registration inventory differs")
    running = registered_processes(installation, entries)
    verify_runtime_locks(installation.database, running)
    stop_verified_processes(running)


def stop_verified_processes(running):
    for label in reversed(EXECUTABLES):
        if launch_state(label) is not None:
            command("/bin/launchctl", "bootout", f"{domain()}/{label}")

    def stopped():
        if any(launch_state(label) is not None for label in EXECUTABLES):
            return False
        for pid in running.values():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            return False
        return not listener_pids(PORT) and not listener_pids(PRIVATE_PORT)

    wait_for(stopped, "Registered Lean processes did not stop")


def boot(installation):
    for label in EXECUTABLES:
        command("/bin/launchctl", "bootstrap", domain(), installation.registration(label))


def get(route, port=PORT, headers=None):
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=4)) as connection:
        connection.request("GET", route, headers=headers or {})
        response = connection.getresponse()
        return response.status, response.read()


def get_json(route, port=PORT):
    status, body = get(route, port)
    return json.loads(body) if status == 200 else None


def context_matches(expected, port=PORT):
    context = get_json("/api/context", port)
    if context is None:
        return None
    require(isinstance(context, dict) and context.get("dataset") == expected["dataset"],
            "The application context has a different dataset")
    return True


def private_environment(records):
    env = plistlib.loads(records[SERVER]).get("EnvironmentVariables", {})
    origin, login = env.get("TEMPO_LEAN_WEB_ORIGIN"), env.get("TEMPO_LEAN_WEB_TAILSCALE_LOGIN")
    require(isinstance(origin, str) and origin.startswith("https://")
            and isinstance(login, str) and login.strip(), "The registered private Lean profile is incomplete")
    return origin, login


def verify_registered_profile(records, receipt):
    origin, _ = private_environment(records)
    require(origin == receipt["private_web"]["origin"], "The registered private Lean origin differs from its receipt")


def verify_private(records, hashes, surface):
    statuses = {
        PREDECESSOR_PRIVATE_BROWSER_SURFACE: 404,
        SHARED_PRIVATE_BROWSER_SURFACE: 200,
    }
    require(surface in statuses, "Unsupported private browser surface")
    origin, login = private_environment(records)
    host = origin.removeprefix("https://")
    headers = {"Host": host, "X-Forwarded-Host": host, "X-Forwarded-Proto": "https",
               "Tailscale-User-Login": login}
    status, page = get("/", PRIVATE_PORT, headers)
    digest = hashes["ui/dist/private.html"]
    require(status == 200 and hashlib.sha256(page).hexdigest() == digest
            and get("/", PRIVATE_PORT)[0] == 403, "Private browser entry did not verify")
    require(get("/api/openings/book-backfill", PRIVATE_PORT, headers)[0] == 404,
            "Host-only opening-miss backfill exposed privately")
    expected = statuses[surface]
    shared = surface == SHARED_PRIVATE_BROWSER_SURFACE
    for route in ("/api/games/jobs", "/api/settings/book-misses"):
        actual, body = get(route, PRIVATE_PORT, headers)
        admitted = actual == expected
        if shared and actual == 503:
            try:
                failure = json.loads(body)
            except ValueError:
                failure = None
            admitted = isinstance(failure, dict) and failure.get("code") == "view_unavailable"
        accepted = "200 or typed view_unavailable" if shared else str(expected)
        require(admitted, f"Private browser surface {surface}: {route} returned {actual}, expected {accepted}")
        require(get(route, PRIVATE_PORT)[0] == 403,
                f"Private route admitted an unauthenticated request: {route}")
    return {"origin": origin, "listener": f"127.0.0.1:{PRIVATE_PORT}", "html_sha256": digest}


def opening_line_advanced(db, retained, current, schema):
    run = retained["run"]
    if schema >= OPENING_SESSION_SCHEMA:
        row = db.execute(
            "SELECT json_extract(r.state,'$.revision'),json_extract(r.state,'$.phase'),"
            "EXISTS(SELECT 1 FROM opening_session_receipt WHERE run=r.id AND revision=?),"
            "(SELECT action FROM opening_session_receipt WHERE run=r.id "
            "AND revision=json_extract(r.state,'$.revision')-1) FROM opening_session_run r WHERE r.id=?",
            (retained["revision"], run),
        ).fetchone()
    else:
        row = db.execute(
            "SELECT r.revision,r.phase,"
            "EXISTS(SELECT 1 FROM opening_line_receipt WHERE run=r.id AND revision=?),"
            "(SELECT action FROM opening_line_receipt WHERE run=r.id AND revision=r.revision-1) "
            "FROM opening_line_run r WHERE r.id=?",
            (retained["revision"], run),
        ).fetchone()
    if row is None:
        return False
    revision, phase, accepted, last_action = row
    if not accepted or revision <= retained["revision"]:
        return False
    if current is not None and current["run"] == run:
        return True
    if last_action is None or (current is not None and current["run"] < run):
        return False
    # Leaving closes the previous run. Repeating replaces a complete run.
    action = json.loads(last_action)
    return (action == {"kind": "leave"} and phase == "closed"
            or schema < OPENING_SESSION_SCHEMA and action == {"kind": "repeat"} and phase == "complete")


def observed_study(database, expected, port=PORT):
    status, body = get("/api/study", port)
    if status != 200:
        return None
    view = json.loads(body)
    require(view is None or isinstance(view, dict) and view.get("dataset") == expected["dataset"],
            "The Study view has a different dataset")
    mode = view.get("activity_mode") if view is not None else None
    attempt = view.get("attempt") if view is not None else None
    schema = expected["schema"]
    retained = expected["active"]
    retained_opening = expected.get("opening_line")

    with closing(read_db(database)) as db:
        db.execute("BEGIN")
        saved, found, settled = db.execute(
            "SELECT s.active,a.id,a.result IS NOT NULL FROM study s "
            "LEFT JOIN attempts a ON a.id=? WHERE s.singleton=1", (retained,)
        ).fetchone()
        opening = current_opening_line(db, schema)
        if opening is not None:
            if mode != "opening_line" or view.get("kind") != "opening":
                return None
            line = view.get("opening")
            # Schema 37 can project expired content/day as Changed without a
            # mutation. It must keep the exact run/revision and offer no answer.
            expired = (schema >= OPENING_SESSION_SCHEMA and isinstance(line, dict)
                       and line.get("phase") == "changed" and opening["phase"] in ("prompt", "accepted", "correction")
                       and view.get("legal") == [] and line.get("role") is None
                       and line.get("feedback") is None and line.get("assessment") is None
                       and line.get("guide") is None and line.get("arrival") is None)
            if not (type(attempt) is int and attempt == opening["run"]
                    and isinstance(line, dict) and type(line.get("run")) is int
                    and type(line.get("revision")) is int
                    and all(line.get(key) == value or key == "phase" and expired
                            for key, value in opening.items())):
                return None
        elif view is not None:
            ordinary = mode in ("single_answer", "full_line") or (mode is None and schema < OPENING_LINE_SCHEMA)
            if not ordinary or type(attempt) is not int or attempt != saved:
                return None
        elif saved is not None:
            return None

        require(retained is None or (found == retained and (saved == retained or settled)),
                "Study lost its retained attempt or advanced it without a durable result")
        require(retained_opening is None or opening == retained_opening
                or opening_line_advanced(db, retained_opening, opening, schema),
                "Study lost its retained opening line or advanced it without a durable command")

    result = {"retained_attempt": retained, "observed_active_attempt": saved}
    if retained_opening is not None or opening is not None:
        result.update(retained_opening_line=retained_opening, observed_opening_line=opening)
    return result


def readiness(installation, release, records, hashes, expected, *, private_browser_surface):
    def ready():
        running = registrations_match_live(installation, records, release)
        if (running.keys() != EXECUTABLES.keys()
                or any(listener_pids(port) != {running[SERVER]} for port in (PORT, PRIVATE_PORT))
                or get_json("/api/health") != HEALTH):
            return None
        verify_runtime_locks(installation.database, running)
        return running

    running = wait_for(ready, "Registered Lean processes and health did not settle")
    for path, digest in hashes.items():
        if not path.startswith("ui/dist/") or path.endswith("/private.html"):
            continue
        route = "/" if path.endswith("/index.html") else "/" + path.removeprefix("ui/dist/")
        status, body = get(route)
        require(status == 200 and hashlib.sha256(body).hexdigest() == digest, f"Served asset differs: {route}")
    private = verify_private(records, hashes, private_browser_surface)
    running_identity = identity(installation.database)
    require(all(running_identity[key] == expected[key] for key in ("schema", "dataset")),
            "Running Study dataset or schema differs")
    require(wait_for(lambda: context_matches(expected), "Application context did not verify the dataset"),
            "Application context did not verify the dataset")
    study = wait_for(lambda: observed_study(installation.database, expected),
                     "Study read-back did not verify the retained activity")
    require(study is not None, "Study read-back did not verify the retained activity")
    require(registrations_match_live(installation, records, release) == running,
            "Lean processes changed during verification")
    return running, private, study
