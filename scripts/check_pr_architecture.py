#!/usr/bin/env python3
"""Validate declared PR architecture evidence; never execute candidate content.

This checks identities, inventory, declarations and graph topology. It does not
extract a complete dependency graph or independently verify reported tests.
"""

import argparse
import heapq
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request


EVIDENCE_START = "<!-- tempo-architecture-evidence -->"
EVIDENCE_END = "<!-- /tempo-architecture-evidence -->"
DIAGRAM_START = "<!-- tempo-architecture-diagrams -->"
DIAGRAM_END = "<!-- /tempo-architecture-diagrams -->"
KINDS = {"import", "call", "read", "write", "policy", "freshness", "recovery"}
STATUSES = {"added", "removed", "modified", "renamed", "copied", "changed", "unchanged"}
MAX_BYTES = 4 * 1024 * 1024
MAX_FILES = 3000  # GitHub's pull-request-files endpoint has this ceiling.


class Invalid(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Invalid(message)


def words(value, name):
    require(isinstance(value, str) and 0 < len(value.strip()) <= 4000,
            f"{name} must be a nonempty string of at most 4000 characters")
    require(value.strip().casefold() not in {"todo", "tbd", "...", "n/a"},
            f"{name} is an unresolved placeholder")
    return value.strip()


def owner(value):
    value = words(value, "owner").casefold()
    require(re.fullmatch(r"[a-z][a-z0-9_-]*", value), "owner must be a stable identifier")
    return value


def path(value):
    value = words(value, "path")
    require(not value.startswith("/") and "\\" not in value
            and all(part not in {"", ".", ".."} for part in value.split("/")),
            "paths must be repository-relative without traversal")
    return value


def source(value):
    value = words(value, "source")
    filename, separator, symbol = value.partition("::")
    require(separator and symbol.strip(), "source must be path::symbol")
    path(filename)
    return value


def fields(value, required, optional=()):
    require(isinstance(value, dict), "expected an object")
    require(set(required) <= value.keys(), "missing fields: " + ", ".join(sorted(set(required) - value.keys())))
    require(value.keys() <= set(required) | set(optional),
            "unknown fields: " + ", ".join(sorted(value.keys() - set(required) - set(optional))))


def items(value, name, minimum=0, maximum=MAX_FILES):
    require(isinstance(value, list) and minimum <= len(value) <= maximum,
            f"{name} must be a list with {minimum}..{maximum} items")
    return value


def unique(values, name):
    require(len(values) == len(set(values)), f"duplicate {name}")


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value),
            "base_sha/head_sha must be complete lowercase 40-character commit IDs")


def load_json(text):
    def pairs(entries):
        result = {}
        for key, value in entries:
            require(key not in result, f"duplicate JSON key: {key}")
            result[key] = value
        return result
    require(len(text.encode("utf-8")) <= MAX_BYTES, "JSON exceeds the byte limit")
    try:
        return json.loads(text, object_pairs_hook=pairs)
    except json.JSONDecodeError as error:
        raise Invalid(f"invalid JSON: {error.msg}") from error


def marked(body, start, end):
    require(body.count(start) == body.count(end) == 1,
            f"require exactly one {start} / {end} pair")
    first, last = body.index(start), body.index(end)
    require(first < last, "reversed evidence markers")
    return body[first + len(start):last].strip()


def extract(body):
    require(isinstance(body, str) and len(body.encode()) <= MAX_BYTES, "PR body missing or too large")
    content = marked(body, EVIDENCE_START, EVIDENCE_END)
    match = re.fullmatch(r"```json\s*\n([\s\S]*?)\n```", content)
    require(match is not None, "evidence marker must contain exactly one fenced JSON object")
    return load_json(match.group(1))


def file_identity(value, live=False):
    require(isinstance(value, dict), "changed-file entry must be an object")
    filename = path(value.get("filename" if live else "path"))
    status = value.get("status")
    require(status in STATUSES, f"invalid changed-file status for {filename}")
    previous = value.get("previous_filename" if live else "previous_path")
    if status in {"renamed", "copied"}:
        path(previous)
    else:
        require(previous is None, f"unexpected previous path for {filename}")
    return filename, status, previous


def guard_path(filename):
    lower = filename.casefold()
    base = lower.rsplit("/", 1)[-1]
    return (lower.startswith((".github/", "agent-guidance/", "contracts/"))
            or base == "agents.md" or base.startswith(("check_", "test_check_"))
            or any(word in base for word in ("architecture", "policy", "contract", "template")))


def structure(record):
    fields(record, {"schema_version", "base_sha", "head_sha", "mode", "scope", "files", "nodes",
                    "dependencies", "flows", "forbidden_edges", "guard_changes", "checks",
                    "source_review", "unknowns"}, {"no_dependency_change_reason"})
    require(type(record["schema_version"]) is int and record["schema_version"] == 1, "unsupported schema_version")
    sha(record["base_sha"])
    sha(record["head_sha"])
    require(record["mode"] in {"changed", "no_dependency_change"}, "invalid mode")
    if record["mode"] == "no_dependency_change":
        words(record.get("no_dependency_change_reason"), "no_dependency_change_reason")
    scope = record["scope"]
    fields(scope, {"operations", "coverage", "exclusions"})
    for value in items(scope["operations"], "operations", 1, 100):
        words(value, "operation")
    words(scope["coverage"], "scope.coverage")
    for value in items(scope["exclusions"], "exclusions", maximum=100):
        words(value, "exclusion")

    fields(record["nodes"], {"before", "after"})
    nodes = {"before": {}, "after": {}}
    for side in nodes:
        for node in items(record["nodes"][side], "nodes." + side, maximum=200):
            fields(node, {"id", "label", "owner", "sources"})
            identity = node["id"]
            require(isinstance(identity, str) and re.fullmatch(r"[a-z][a-z0-9_]*", identity)
                    and identity not in {"end", "subgraph", "graph", "flowchart"}, "invalid Mermaid node ID")
            require(identity not in nodes[side], "duplicate node ID: " + identity)
            words(node["label"], "node label")
            owner(node["owner"])
            for value in items(node["sources"], "node sources", 1, 100):
                source(value)
            unique(node["sources"], "node sources")
            nodes[side][identity] = node

    for family in ("dependencies", "flows"):
        fields(record[family], {"before", "after"})
        for side in ("before", "after"):
            seen = []
            for edge in items(record[family][side], family + "." + side, maximum=2000):
                required = {"from", "to", "kind", "source", "contract"} if family == "dependencies" else {"from", "to", "payload"}
                fields(edge, required)
                require(edge["from"] in nodes[side] and edge["to"] in nodes[side], "edge names an unknown node")
                if family == "dependencies":
                    require(edge["kind"] in KINDS, "invalid dependency kind")
                    source(edge["source"])
                    words(edge["contract"], "edge contract")
                    seen.append((edge["from"], edge["to"], edge["kind"]))
                else:
                    words(edge["payload"], "flow payload")
                    seen.append((edge["from"], edge["to"], edge["payload"]))
            unique(seen, family + " edges")

    owners = {owner(node["owner"]) for side in nodes.values() for node in side.values()}
    files = []
    for value in items(record["files"], "files"):
        fields(value, {"path", "status", "owner", "impact"}, {"previous_path"})
        files.append(file_identity(value))
        require(owner(value["owner"]) in owners, "file owner missing from graph owners")
        words(value["impact"], "file impact")
    unique([item[0] for item in files], "file paths")
    for value in items(record["forbidden_edges"], "forbidden_edges", maximum=2000):
        fields(value, {"from", "to", "reason"})
        all_nodes = nodes["before"].keys() | nodes["after"].keys()
        require(value["from"] in all_nodes and value["to"] in all_nodes, "forbidden edge names an unknown node")
        words(value["reason"], "forbidden edge reason")
    guards = []
    for value in items(record["guard_changes"], "guard_changes"):
        fields(value, {"path", "reason"})
        guards.append(path(value["path"]))
        words(value["reason"], "guard-change reason")
    unique(guards, "guard-change paths")
    require(set(guards) <= {item[0] for item in files}, "guard_changes includes an unchanged file")
    required_guards = {filename for filename, _, previous in files if guard_path(filename) or (previous and guard_path(previous))}
    require(required_guards <= set(guards), "missing guard_changes: " + ", ".join(sorted(required_guards - set(guards))))
    for check in items(record["checks"], "checks", 1, 100):
        fields(check, {"name", "command", "result", "evidence"})
        for name in ("name", "command", "evidence"):
            words(check[name], "check " + name)
        require(check["result"] == "passed", "every named check must report passed")
    fields(record["source_review"], {"reviewer", "evidence"})
    for key, value in record["source_review"].items():
        words(value, "source_review." + key)
    for unknown in items(record["unknowns"], "unknowns", maximum=100):
        fields(unknown, {"material", "description"})
        require(type(unknown["material"]) is bool, "unknown.material must be boolean")
        words(unknown["description"], "unknown description")
    return nodes, files


def graph(nodes, pairs):
    adjacency = {node: set() for node in nodes}
    for first, second in pairs:
        adjacency[first].add(second)
    return adjacency


def dependency_path(adjacency, start, end):
    pending, seen = [(start, [start])], {start}
    for node, route in pending:
        for target in sorted(adjacency.get(node, set())):
            if target == end:
                return route + [target]
            if target not in seen:
                seen.add(target)
                pending.append((target, route + [target]))
    return []


def topology(adjacency):
    degree = {node: 0 for node in adjacency}
    for targets in adjacency.values():
        for target in targets:
            degree[target] += 1
    ready = [node for node in degree if degree[node] == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        node = heapq.heappop(ready)
        order.append(node)
        for target in sorted(adjacency[node]):
            degree[target] -= 1
            if degree[target] == 0:
                heapq.heappush(ready, target)
    if len(order) == len(adjacency):
        return order, []
    active, finished = [], set()
    def visit(node):
        if node in active:
            return active[active.index(node):] + [node]
        if node in finished:
            return []
        active.append(node)
        for target in sorted(adjacency[node]):
            cycle = visit(target)
            if cycle:
                return cycle
        active.pop()
        finished.add(node)
        return []
    for node in sorted(adjacency):
        cycle = visit(node)
        if cycle:
            return order, cycle
    raise Invalid("cycle detection failed")


def delta(before, after, key):
    old = {key(value): value for value in before}
    new = {key(value): value for value in after}
    return {"added": [new[item] for item in sorted(new.keys() - old.keys())],
            "removed": [old[item] for item in sorted(old.keys() - new.keys())],
            "modified": [{"before": old[item], "after": new[item]}
                         for item in sorted(old.keys() & new.keys()) if old[item] != new[item]]}


def diagram_text(record):
    structure(record)
    def label(value):
        return (value.replace("&", "#amp;").replace('"', "#quot;").replace("<", "#lt;")
                .replace(">", "#gt;").replace("|", "#124;").replace("\n", " ").replace("\r", " "))
    parts = []
    for family, heading in (("dependencies", "Dependency direction"), ("flows", "Data flow")):
        for side, revision in (("before", record["base_sha"]), ("after", record["head_sha"])):
            lines = [f"### {heading}: {side} ({revision[:12]})", "", "```mermaid", "flowchart TD"]
            for node in sorted(record["nodes"][side], key=lambda value: value["id"]):
                lines.append(f'  {node["id"]}["{label(node["label"])} / {label(owner(node["owner"]))}"]')
            if not record["nodes"][side]:
                lines.append('  empty_scope["No nodes declared in this scope"]')
            for edge in sorted(record[family][side], key=lambda value: json.dumps(value, sort_keys=True)):
                name = edge["kind"] if family == "dependencies" else edge["payload"]
                lines.append(f'  {edge["from"]} -->|"{label(name)}"| {edge["to"]}')
            lines.append("```")
            parts.append("\n".join(lines))
    return DIAGRAM_START + "\n\n" + "\n\n".join(parts) + "\n\n" + DIAGRAM_END


def validate(snapshot, body):
    require(isinstance(snapshot, dict), "snapshot must be an object")
    record = extract(body)
    nodes, declared_files = structure(record)
    require(record["base_sha"] == snapshot.get("base_sha") and record["head_sha"] == snapshot.get("head_sha"),
            "stale evidence: base/head do not match the live PR")
    actual_files = [file_identity(value, True) for value in items(snapshot.get("files"), "snapshot files")]
    unique([item[0] for item in actual_files], "snapshot file paths")
    require(type(snapshot.get("changed_files")) is int and len(actual_files) == snapshot["changed_files"],
            "changed-file inventory is incomplete or truncated")
    require(set(declared_files) == set(actual_files), "declared changed-file inventory differs from the PR")
    expected_diagrams = marked(diagram_text(record), DIAGRAM_START, DIAGRAM_END)
    require(marked(body, DIAGRAM_START, DIAGRAM_END).replace("\r\n", "\n") == expected_diagrams,
            "diagrams differ from the record; regenerate with --render")
    for unknown in record["unknowns"]:
        require(not unknown["material"], "unresolved material unknown: " + unknown["description"])
    dependencies = delta(record["dependencies"]["before"], record["dependencies"]["after"],
                         lambda value: (value["from"], value["to"], value["kind"]))
    normalized_nodes = lambda side: [{**node, "owner": owner(node["owner"]), "sources": sorted(node["sources"])}
                                    for node in record["nodes"][side]]
    node_changes = delta(normalized_nodes("before"), normalized_nodes("after"), lambda value: value["id"])
    label_changes = [value for value in node_changes["modified"]
                     if value["before"]["label"] != value["after"]["label"]]
    node_changes["modified"] = [value for value in node_changes["modified"]
                                if value["before"]["owner"] != value["after"]["owner"]
                                or value["before"]["sources"] != value["after"]["sources"]]
    if record["mode"] == "no_dependency_change":
        require(not any(dependencies.values()) and not any(node_changes.values()),
                "no_dependency_change contradicts the computed dependency/owner/source delta")
    edges = record["dependencies"]["after"]
    adjacency = graph(nodes["after"], [(edge["from"], edge["to"]) for edge in edges])
    order, cycle = topology(adjacency)
    require(not cycle, "dependency cycle: " + " -> ".join(cycle))
    owners = {identity: owner(node["owner"]) for identity, node in nodes["after"].items()}
    pairs = {(owners[edge["from"]], owners[edge["to"]]) for edge in edges}
    owner_graph = graph(set(owners.values()), [(a, b) for a, b in pairs if a != b])
    owner_order, owner_cycle = topology(owner_graph)
    require(not owner_cycle, "owner dependency cycle: " + " -> ".join(owner_cycle))
    for start, end in (("study", "queue"), ("queue", "study")):
        route = dependency_path(owner_graph, start, end)
        require(not route, "core policy forbids Study/Queue dependency path: " + " -> ".join(route))
    for forbidden in record["forbidden_edges"]:
        require(forbidden["to"] not in adjacency.get(forbidden["from"], set()),
                "declared forbidden edge: " + forbidden["from"] + " -> " + forbidden["to"])
    before_edges = record["dependencies"]["before"]
    before_nodes = nodes["before"]
    _, before_cycle = topology(graph(before_nodes, [(edge["from"], edge["to"]) for edge in before_edges]))
    before_owners = {identity: owner(node["owner"]) for identity, node in before_nodes.items()}
    before_pairs = {(before_owners[edge["from"]], before_owners[edge["to"]]) for edge in before_edges}
    _, before_owner_cycle = topology(graph(set(before_owners.values()), [(a, b) for a, b in before_pairs if a != b]))
    return {"base_sha": record["base_sha"], "head_sha": record["head_sha"],
            "scope": record["scope"], "dependencies": dependencies, "nodes": node_changes,
            "label_changes": label_changes,
            "flows": delta(record["flows"]["before"], record["flows"]["after"],
                           lambda value: (value["from"], value["to"], value["payload"])),
            "before_cycle": before_cycle, "before_owner_cycle": before_owner_cycle,
            "node_topological_order": order, "owner_topological_order": owner_order,
            "limits": "Declared topology and evidence structure only; source completeness, test execution and review authority are not independently proven."}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHub:
    def __init__(self, token):
        require(bool(token), "GITHUB_TOKEN is required")
        self.token = token
        self.deadline = time.monotonic() + 45
        self.opener = urllib.request.build_opener(NoRedirect)

    def get(self, endpoint):
        remaining = self.deadline - time.monotonic()
        require(remaining > 0, "GitHub read deadline exceeded")
        request = urllib.request.Request("https://api.github.com" + endpoint, headers={
            "Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "tempo-architecture-evidence"})
        with self.opener.open(request, timeout=min(10, remaining)) as response:
            raw = response.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, "GitHub response exceeds the byte limit")
        return load_json(raw.decode("utf-8"))


def from_github(event, client):
    repository = event.get("repository", {}).get("full_name", "")
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository), "invalid event repository")
    request = event.get("pull_request", {})
    number = request.get("number", event.get("number"))
    require(type(number) is int and number > 0, "event must identify a pull request")
    endpoint = f"/repos/{repository}/pulls/{number}"
    first = client.get(endpoint)
    require(first.get("state") == "open", "PR must be open")
    require(first["head"]["sha"] == request.get("head", {}).get("sha")
            and first["base"]["sha"] == request.get("base", {}).get("sha"), "event base/head are stale")
    count = first.get("changed_files")
    require(type(count) is int and 0 <= count <= MAX_FILES, "PR file count exceeds the API's complete-inventory limit")
    changed = []
    for page in range(1, 31):
        batch = client.get(endpoint + f"/files?per_page=100&page={page}")
        require(isinstance(batch, list) and len(batch) <= 100, "invalid GitHub file page")
        changed.extend(batch)
        if len(batch) < 100 or len(changed) >= count:
            break
    require(len(changed) == count, "GitHub changed-file listing is incomplete or truncated")
    last = client.get(endpoint)
    signature = lambda value: (value.get("state"), value["base"]["sha"], value["head"]["sha"], value.get("body"), value.get("changed_files"))
    require(signature(first) == signature(last), "PR moved during validation; rerun against current base/head/body")
    return {"base_sha": first["base"]["sha"], "head_sha": first["head"]["sha"],
            "changed_files": count, "files": changed, "body": first.get("body")}


def read(filename):
    with Path(filename).open("rb") as handle:
        value = handle.read(MAX_BYTES + 1)
    require(len(value) <= MAX_BYTES, "input exceeds the byte limit")
    return value.decode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--render", metavar="RECORD.json", help="render diagrams from a standalone evidence record")
    mode.add_argument("--snapshot", metavar="SNAPSHOT.json", help="validate a complete offline PR snapshot")
    mode.add_argument("--github-event", metavar="EVENT.json", help="read and validate the live PR using GITHUB_TOKEN")
    parser.add_argument("--evidence", metavar="BODY.md", help="PR body override for --snapshot only")
    args = parser.parse_args(argv)
    try:
        require(not args.evidence or args.snapshot, "--evidence is only valid with --snapshot")
        if args.render:
            print(diagram_text(load_json(read(args.render))))
            return 0
        snapshot = (load_json(read(args.snapshot)) if args.snapshot else
                    from_github(load_json(read(args.github_event)), GitHub(os.environ.get("GITHUB_TOKEN"))))
        result = validate(snapshot, read(args.evidence) if args.evidence else snapshot.get("body"))
        print("PASS: declared PR architecture evidence\n" + json.dumps(result, indent=2))
        return 0
    except (Invalid, OSError, UnicodeError, KeyError, TypeError, urllib.error.URLError) as error:
        print("FAIL: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
