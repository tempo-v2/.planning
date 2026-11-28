"""macOS registration, backup and verification for the managed Lean installation."""

from contextlib import closing
from dataclasses import dataclass
import hashlib
import http.client
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import socket
import sqlite3
import subprocess
from tempfile import NamedTemporaryFile, TemporaryFile
import time

from check_lean_release import regular_file, require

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


def identity(path):
    with closing(read_db(path)) as db:
        require(db.execute("PRAGMA application_id").fetchone() == (0x544D5032,),
                "The registered database is not Tempo Lean")
        schema, = db.execute("PRAGMA user_version").fetchone()
        dataset, = db.execute("SELECT dataset FROM metadata").fetchone()
        active, = db.execute("SELECT active FROM study").fetchone()
    return {"schema": schema, "dataset": dataset, "active": active}


def compare_database(before, after, schema):
    expected = {**identity(before), "schema": schema}
    require(identity(after) == expected, "Migration changed dataset or active Study identity")
    with closing(read_db(after)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                and db.execute("PRAGMA foreign_key_check").fetchone() is None,
                "Retained database failed its integrity or foreign-key check")
        db.execute("ATTACH DATABASE ? AS predecessor", (before.as_uri() + "?mode=ro",))
        tables = db.execute(
            "SELECT name FROM predecessor.sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'"
        ).fetchall()
        count = 0
        for (name,) in tables:
            table = '"' + name.replace('"', '""') + '"'
            columns = ", ".join('"' + col[1].replace('"', '""') + '"'
                                for col in db.execute(f"PRAGMA predecessor.table_info({table})"))
            old = f"SELECT {columns} FROM predecessor.{table}"
            new = f"SELECT {columns} FROM main.{table}"
            for left, right in ((old, new), (new, old)):
                require(db.execute(f"SELECT 1 FROM ({left} EXCEPT {right}) LIMIT 1").fetchone() is None,
                        f"Retained rows differ in {name}")
            rows, = db.execute(f"SELECT count(*) FROM ({old})").fetchone()
            require(db.execute(f"SELECT count(*) FROM ({new})").fetchone() == (rows,),
                    f"Retained row count differs in {name}")
            count += rows
    return {"predecessor_tables": len(tables), "predecessor_rows": count,
            "retained_study_attempt": expected["active"]}


def sqlite_backup(source, destination):
    require(not destination.exists(), "Backup destination already exists")
    with closing(read_db(source)) as old, closing(sqlite3.connect(destination)) as copy:
        old.backup(copy)
    with destination.open("rb") as file:
        os.fsync(file.fileno())
    sync_directory(destination.parent)


def upload_inventory(directory):
    require(not directory.is_symlink(), "Staged upload directory must not be a symlink")
    if not directory.exists():
        return None
    require(directory.is_dir(), "Staged upload root is not a directory")
    return {entry.name: sha256(regular_file(directory, entry.name)) for entry in directory.iterdir()}


def backup_uploads(source, database_copy, *, stopped):
    uploads = source.with_suffix(".uploads")
    destination = database_copy.with_suffix(".uploads")
    if stopped:
        names = upload_inventory(uploads)
    else:
        with closing(read_db(database_copy)) as db:
            referenced = {row[0] for row in db.execute(
                "SELECT DISTINCT upload_file FROM jobs WHERE upload_file IS NOT NULL"
            )}
        require(all(re.fullmatch(r"[0-9a-f]{32}", name) for name in referenced),
                "A job has an invalid staged upload identity")
        names = {name: sha256(regular_file(uploads, name)) for name in referenced} or None
    if names is not None:
        require(not uploads.is_symlink(), "Staged upload directory must not be a symlink")
        destination.mkdir(mode=0o700)
        for name in names:
            target = shutil.copy2(uploads / name, destination / name)
            with open(target, "rb") as file:
                os.fsync(file.fileno())
        sync_directory(destination)
        require(upload_inventory(destination) == names, "The staged upload backup differs")
    with closing(read_db(database_copy)) as db:
        require(all(row[0] in (names or {}) for row in db.execute(
            "SELECT DISTINCT upload_file FROM jobs WHERE upload_file IS NOT NULL"
        )), "A retained job points to a missing staged upload")
    return names


def migrate(binary, database):
    command(binary, "migrate-games", database, timeout=120)


def rehearse(installation, binary, schema, directory):
    before = directory / "before.sqlite3"
    trial = directory / "trial.sqlite3"
    sqlite_backup(installation.database, before)
    sqlite_backup(before, trial)
    backup_uploads(installation.database, trial, stopped=False)
    migrate(binary, trial)
    result = compare_database(before, trial, schema)
    migrate(binary, trial)
    require(compare_database(before, trial, schema) == result, "Repeated migration did not preserve the snapshot")
    local_env = {key: value for key, value in os.environ.items()
                 if key not in ("TEMPO_LEAN_WEB_ORIGIN", "TEMPO_LEAN_WEB_TAILSCALE_LOGIN")}
    with TemporaryFile(mode="w+") as output:
        with subprocess.Popen([binary, "serve", trial, "0", "--no-worker"],
                              env=local_env, stdout=output, stderr=output) as server:
            try:
                def serving():
                    require(server.poll() is None, "Candidate failed to start on the disposable database")
                    output.seek(0)
                    port = re.search(r"Tempo at http://127\.0\.0\.1:(\d+)", output.read())
                    if port and get_json("/api/health", int(port[1])) == HEALTH:
                        counts = get_json("/api/study/counts", int(port[1]))
                        return counts and counts["preparing"] is False
                    return False

                wait_for(serving, "Disposable startup did not become healthy", seconds=15)
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)
    return result


def restore(installation, saved, evidence, expected_uploads):
    uploads = installation.database.with_suffix(".uploads")
    saved_uploads = saved.with_suffix(".uploads")
    require(upload_inventory(saved_uploads) == expected_uploads, "Backup upload inventory differs")
    temporary = installation.database.with_suffix(".restore")
    sqlite_backup(saved, temporary)
    compare_database(saved, temporary, identity(saved)["schema"])
    evidence.mkdir(mode=0o700)
    for suffix in ("", "-wal", "-shm", "-journal"):
        live = Path(str(installation.database) + suffix)
        if live.exists():
            os.replace(live, evidence / live.name)
    os.replace(temporary, installation.database)
    if upload_inventory(uploads) != expected_uploads:
        if uploads.exists():
            os.replace(uploads, evidence / uploads.name)
        if expected_uploads is not None:
            backup_uploads(saved, installation.database, stopped=True)
    sync_directory(installation.state)
    compare_database(saved, installation.database, identity(saved)["schema"])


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
            require(len(args) == 7 and Path(args[6]).is_file() and Path(args[6]).is_absolute(),
                    "The registered Stockfish executable is unavailable")
            expected = ["/usr/bin/nice", "-n", "10", path, "watch", database, args[6]]
        else:
            expected = [path, "daily-queue-worker", str(installation.database.with_suffix(".dq"))]
        require(args[position:position + 1] == [path] and args == expected
                and spec["Label"] == label and spec["WorkingDirectory"] == str(release)
                and "Program" not in spec and not spec.get("Sockets"),
                f"Unexpected Lean registration for {label}")
        records[label] = raw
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


def registrations_match_live(records, release):
    running = {}
    for label, raw in records.items():
        state = launch_state(label)
        if state is None:
            continue
        spec = plistlib.loads(raw)
        args = re.search(r"^\targuments = \{\n(.*?)^\t\}", state, re.MULTILINE | re.DOTALL)
        require(args and [arg.strip() for arg in args[1].splitlines()] == spec["ProgramArguments"]
                and f"\tworking directory = {release}\n" in state,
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


def stop(records, release):
    running = registrations_match_live(records, release)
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


def verify_private(records, hashes):
    env = plistlib.loads(records[SERVER])["EnvironmentVariables"]
    origin, login = env["TEMPO_LEAN_WEB_ORIGIN"], env["TEMPO_LEAN_WEB_TAILSCALE_LOGIN"]
    host = origin.removeprefix("https://")
    headers = {"Host": host, "X-Forwarded-Host": host, "X-Forwarded-Proto": "https",
               "Tailscale-User-Login": login}
    status, page = get("/", PRIVATE_PORT, headers)
    digest = hashes["ui/dist/private.html"]
    require(status == 200 and hashlib.sha256(page).hexdigest() == digest
            and get("/", PRIVATE_PORT)[0] == 403, "Private Study did not verify")
    for route in ("/api/games/jobs", "/api/settings/book-misses", "/api/openings/book-backfill"):
        require(get(route, PRIVATE_PORT, headers)[0] == 404, f"Desktop route exposed privately: {route}")
    return {"origin": origin, "listener": f"127.0.0.1:{PRIVATE_PORT}", "html_sha256": digest}


def readiness(installation, release, records, hashes, expected):
    def ready():
        running = registrations_match_live(records, release)
        if running.keys() != EXECUTABLES.keys():
            return None
        return (running if all(listener_pids(port) == {running[SERVER]} for port in (PORT, PRIVATE_PORT))
                and get_json("/api/health") == HEALTH else None)

    running = wait_for(ready, "Registered Lean processes and health did not settle")
    for path, digest in hashes.items():
        if not path.startswith("ui/dist/") or path.endswith("/private.html"):
            continue
        route = "/" if path.endswith("/index.html") else "/" + path.removeprefix("ui/dist/")
        status, body = get(route)
        require(status == 200 and hashlib.sha256(body).hexdigest() == digest, f"Served asset differs: {route}")
    private = verify_private(records, hashes)
    counts = wait_for(lambda: (c if (c := get_json("/api/study/counts"))
                               and c["preparing"] is False else None), "Study queue did not become ready")
    require(counts["dataset"] == expected["dataset"]
            and all(identity(installation.database)[key] == expected[key] for key in ("schema", "dataset")),
            "Running Study dataset or schema differs")
    workers = json.loads(command(release / EXECUTABLES[TACTICS][1], "status", installation.database).stdout)
    require(all(type(workers.get(key)) is int and workers[key] >= 0 for key in
                ("kept", "narrowed", "published", "removed", "rejected_unpublished", "unresolved", "retrying")),
            "Tactic worker status is incomplete")
    require(registrations_match_live(records, release) == running, "Lean processes changed during verification")
    return running, workers, private
