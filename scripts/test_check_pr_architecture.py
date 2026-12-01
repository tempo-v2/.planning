"""Negative controls for the PR evidence gate, without network or candidate execution."""

from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import check_pr_architecture as gate


BASE, HEAD = "a" * 40, "b" * 40


def node(identity, semantic_owner):
    return {"id": identity, "label": identity.title(), "owner": semantic_owner,
            "sources": [f"src/{identity}.rs::operation"]}


def edge(first, second, kind="call"):
    return {"from": first, "to": second, "kind": kind,
            "source": f"src/{first}.rs::operation", "contract": "Uses the owned addressed interface"}


def record():
    nodes = [node("application", "application"), node("study", "study"), node("queue", "queue")]
    dependencies = [edge("application", "study"), edge("application", "queue")]
    flows = [{"from": "queue", "to": "application", "payload": "selected target and opaque ticket"},
             {"from": "application", "to": "study", "payload": "versioned exercise"}]
    return {
        "schema_version": 1, "base_sha": BASE, "head_sha": HEAD,
        "mode": "no_dependency_change", "no_dependency_change_reason": "Only explanatory wording changes",
        "scope": {"operations": ["select and issue"], "coverage": "Complete declared operation boundary", "exclusions": []},
        "files": [{"path": "src/application.rs", "status": "modified", "owner": "application",
                   "impact": "Explain the already owned target handoff"}],
        "nodes": {"before": deepcopy(nodes), "after": deepcopy(nodes)},
        "dependencies": {"before": deepcopy(dependencies), "after": deepcopy(dependencies)},
        "flows": {"before": deepcopy(flows), "after": deepcopy(flows)},
        "forbidden_edges": [{"from": "study", "to": "queue", "reason": "Selection remains private"}],
        "guard_changes": [],
        "checks": [{"name": "boundary", "command": "cargo test --locked boundary", "result": "passed",
                    "evidence": "Recorded result attached to this head"}],
        "source_review": {"reviewer": "independent reviewer", "evidence": "Traced dispatch and exact storage consumers"},
        "unknowns": [],
    }


def body(value):
    return (gate.EVIDENCE_START + "\n```json\n" + json.dumps(value, indent=2)
            + "\n```\n" + gate.EVIDENCE_END + "\n\n" + gate.diagram_text(value))


def snapshot(value):
    files = []
    for entry in value["files"]:
        item = {"filename": entry["path"], "status": entry["status"]}
        if "previous_path" in entry:
            item["previous_filename"] = entry["previous_path"]
        files.append(item)
    return {"base_sha": BASE, "head_sha": HEAD, "changed_files": len(files), "files": files}


class EvidenceTests(unittest.TestCase):
    def validate(self, value):
        return gate.validate(snapshot(value), body(value))

    def test_valid_record_has_deterministic_diagrams_and_two_topological_orders(self):
        value = record()
        result = self.validate(value)
        self.assertEqual(result["node_topological_order"], ["application", "queue", "study"])
        self.assertEqual(result["owner_topological_order"], ["application", "queue", "study"])
        self.assertEqual(result["dependencies"], {"added": [], "removed": [], "modified": []})
        self.assertEqual(gate.diagram_text(value).count("```mermaid"), 4)
        self.assertIn("not independently proven", result["limits"])

    def test_cycles_fail_with_a_concrete_witness(self):
        value = record()
        value["mode"] = "changed"
        value["dependencies"]["after"].append(edge("study", "application"))
        with self.assertRaisesRegex(gate.Invalid, "dependency cycle: application -> study -> application"):
            self.validate(value)

    def test_owner_cycle_cannot_hide_by_splitting_a_component(self):
        value = record()
        value["mode"] = "changed"
        value["nodes"]["after"].extend([node("study_output", "study"), node("cache", "cache")])
        value["dependencies"]["after"] = [edge("study", "cache"), edge("cache", "study_output")]
        with self.assertRaisesRegex(gate.Invalid, "owner dependency cycle: cache -> study -> cache"):
            self.validate(value)

    def test_core_boundary_rejects_direct_and_indirect_acyclic_dependencies(self):
        for reverse in (False, True):
            for indirect in (False, True):
                with self.subTest(reverse=reverse, indirect=indirect):
                    value = record()
                    value["mode"] = "changed"
                    first, last = ("queue", "study") if reverse else ("study", "queue")
                    if indirect:
                        value["nodes"]["after"].append(node("bridge", "bridge"))
                        value["dependencies"]["after"] = [edge(first, "bridge"), edge("bridge", last)]
                    else:
                        value["dependencies"]["after"] = [edge(first, last)]
                    with self.assertRaisesRegex(gate.Invalid, "core policy forbids Study/Queue dependency path"):
                        self.validate(value)

    def test_invalid_before_graph_can_be_repaired(self):
        value = record()
        value["mode"] = "changed"
        value["dependencies"]["before"].extend([edge("study", "queue"), edge("queue", "study")])
        result = self.validate(value)
        self.assertTrue(result["before_cycle"])
        self.assertTrue(result["before_owner_cycle"])
        self.assertEqual(len(result["dependencies"]["removed"]), 2)

    def test_same_owner_internal_direction_is_not_an_owner_self_cycle(self):
        value = record()
        value["mode"] = "changed"
        value["nodes"]["after"].append(node("study_output", "study"))
        value["dependencies"]["after"].append(edge("study", "study_output"))
        self.validate(value)
        value["dependencies"]["after"].append(edge("study_output", "study_output"))
        with self.assertRaisesRegex(gate.Invalid, "dependency cycle"):
            self.validate(value)

    def test_data_return_cycles_are_not_dependency_cycles(self):
        value = record()
        value["flows"]["after"].append({"from": "study", "to": "application", "payload": "accepted result"})
        self.assertEqual(len(self.validate(value)["flows"]["added"]), 1)

    def test_semantic_edge_changes_are_reported_and_no_change_cannot_hide_them(self):
        for field, replacement in (("contract", "Different authority for the decision"),
                                   ("source", "src/other.rs::new_consumer")):
            value = record()
            value["dependencies"]["after"][0][field] = replacement
            with self.assertRaisesRegex(gate.Invalid, "computed dependency/owner/source delta"):
                self.validate(value)
            value["mode"] = "changed"
            self.assertEqual(len(self.validate(value)["dependencies"]["modified"]), 1)

    def test_owner_and_source_mapping_changes_require_changed_mode(self):
        for field, replacement in (("owner", "new_owner"), ("sources", ["src/changed.rs::entry"])):
            value = record()
            value["nodes"]["after"][1][field] = replacement
            with self.assertRaisesRegex(gate.Invalid, "computed dependency/owner/source delta"):
                self.validate(value)
            value["mode"] = "changed"
            self.assertEqual(len(self.validate(value)["nodes"]["modified"]), 1)
        value = record()
        value["nodes"]["after"][1]["label"] = "Study presentation"
        self.assertEqual(len(self.validate(value)["label_changes"]), 1)

    def test_declared_forbidden_edge_fails_even_without_a_cycle(self):
        value = record()
        value["forbidden_edges"] = [{"from": "application", "to": "queue", "reason": "Scoped prohibition"}]
        with self.assertRaisesRegex(gate.Invalid, "declared forbidden edge"):
            self.validate(value)

    def test_missing_changed_files_status_or_rename_evidence_fails(self):
        value = record()
        live = snapshot(value)
        live["changed_files"] = 2
        with self.assertRaisesRegex(gate.Invalid, "incomplete or truncated"):
            gate.validate(live, body(value))
        live["files"].append({"filename": "src/other.rs", "status": "added"})
        with self.assertRaisesRegex(gate.Invalid, "inventory differs"):
            gate.validate(live, body(value))
        value["files"][0].update(status="renamed", previous_path="src/old.rs")
        live = snapshot(value)
        self.validate(value)
        live["files"][0]["previous_filename"] = "src/another.rs"
        with self.assertRaisesRegex(gate.Invalid, "inventory differs"):
            gate.validate(live, body(value))

    def test_guard_paths_are_a_floor_and_embedded_guards_can_be_declared(self):
        value = record()
        value["files"][0]["path"] = "agent-guidance/AGENTS.md"
        with self.assertRaisesRegex(gate.Invalid, "missing guard_changes"):
            body(value)
        value["guard_changes"] = [{"path": "agent-guidance/AGENTS.md", "reason": "Strengthens the current rule"}]
        self.validate(value)
        value = record()
        value["guard_changes"] = [{"path": "src/application.rs", "reason": "Contains an embedded boundary test"}]
        self.validate(value)
        value["guard_changes"][0]["path"] = "not-changed.py"
        with self.assertRaisesRegex(gate.Invalid, "unchanged file"):
            body(value)

    def test_renaming_a_guard_out_of_known_paths_still_requires_reason(self):
        value = record()
        value["files"][0].update(status="renamed", previous_path="scripts/check_boundary.py")
        with self.assertRaisesRegex(gate.Invalid, "missing guard_changes"):
            body(value)

    def test_stale_sha_diagram_drift_and_duplicate_markers_fail(self):
        value = record()
        live = snapshot(value)
        live["head_sha"] = "c" * 40
        with self.assertRaisesRegex(gate.Invalid, "stale evidence"):
            gate.validate(live, body(value))
        with self.assertRaisesRegex(gate.Invalid, "diagrams differ"):
            gate.validate(snapshot(value), body(value).replace("flowchart TD", "flowchart LR", 1))
        with self.assertRaisesRegex(gate.Invalid, "exactly one"):
            gate.validate(snapshot(value), body(value) + gate.EVIDENCE_START)

    def test_missing_evidence_material_unknown_and_failed_checks_fail(self):
        value = record()
        value["unknowns"] = [{"material": True, "description": "Recovery edge has not been traced"}]
        with self.assertRaisesRegex(gate.Invalid, "material unknown"):
            self.validate(value)
        value["unknowns"][0]["material"] = False
        self.validate(value)
        value["checks"][0]["result"] = "pending"
        with self.assertRaisesRegex(gate.Invalid, "must report passed"):
            body(value)
        value = record()
        value["source_review"]["evidence"] = ""
        with self.assertRaisesRegex(gate.Invalid, "nonempty string"):
            body(value)

    def test_duplicate_json_keys_and_unsafe_node_labels(self):
        with self.assertRaisesRegex(gate.Invalid, "duplicate JSON key"):
            gate.load_json('{"schema_version":1,"schema_version":2}')
        value = record()
        value["nodes"]["after"][0]["label"] = '"<tag>|\nnew line'
        output = gate.diagram_text(value)
        self.assertIn("#quot;#lt;tag#gt;#124; new line", output)
        self.assertNotIn("<tag>", output)

    def test_offline_cli_renders_and_validates_the_same_record(self):
        value = record()
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            record_path = folder / "record.json"
            body_path = folder / "body.md"
            snapshot_path = folder / "snapshot.json"
            record_path.write_text(json.dumps(value))
            body_path.write_text(body(value))
            snapshot_path.write_text(json.dumps(snapshot(value)))
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(gate.main(["--render", str(record_path)]), 0)
            self.assertEqual(output.getvalue().strip(), gate.diagram_text(value))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(["--snapshot", str(snapshot_path), "--evidence", str(body_path)]), 0)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(gate.main(["--render", str(record_path), "--evidence", str(body_path)]), 1)


class FakeGitHub:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def get(self, endpoint):
        self.calls.append(endpoint)
        return deepcopy(next(self.responses))


class GitHubReadTests(unittest.TestCase):
    def fixtures(self, count=1):
        metadata = {"state": "open", "base": {"sha": BASE}, "head": {"sha": HEAD},
                    "body": "Evidence body", "changed_files": count}
        event = {"repository": {"full_name": "tempo-v2/tempo"}, "number": 7,
                 "pull_request": {"number": 7, "base": {"sha": BASE}, "head": {"sha": HEAD}}}
        files = [{"filename": f"src/file{index}.rs", "status": "modified"} for index in range(count)]
        return event, metadata, files

    def test_complete_paginated_read_rechecks_live_identity(self):
        event, metadata, files = self.fixtures(101)
        client = FakeGitHub([metadata, files[:100], files[100:], metadata])
        result = gate.from_github(event, client)
        self.assertEqual(len(result["files"]), 101)
        self.assertEqual(client.calls[-1], "/repos/tempo-v2/tempo/pulls/7")
        self.assertTrue(any("page=2" in endpoint for endpoint in client.calls))

    def test_api_truncation_and_api_ceiling_fail(self):
        event, metadata, files = self.fixtures(101)
        with self.assertRaisesRegex(gate.Invalid, "incomplete or truncated"):
            gate.from_github(event, FakeGitHub([metadata, files[:100], []]))
        metadata["changed_files"] = 3001
        with self.assertRaisesRegex(gate.Invalid, "complete-inventory limit"):
            gate.from_github(event, FakeGitHub([metadata]))

    def test_stale_event_or_concurrent_body_head_base_change_fails(self):
        event, metadata, files = self.fixtures()
        for field in ("head", "base"):
            moved = deepcopy(metadata)
            moved[field]["sha"] = "c" * 40
            with self.assertRaisesRegex(gate.Invalid, "event base/head are stale"):
                gate.from_github(event, FakeGitHub([moved]))
        for field in ("body", "head", "base", "state"):
            moved = deepcopy(metadata)
            moved[field] = {"sha": "c" * 40} if field in {"head", "base"} else "changed"
            with self.assertRaisesRegex(gate.Invalid, "PR moved during validation"):
                gate.from_github(event, FakeGitHub([metadata, files, moved]))

    def test_credentials_cannot_redirect_and_expired_deadline_prevents_network(self):
        self.assertIsNone(gate.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://elsewhere.test"))
        client = gate.GitHub("test-token")
        client.deadline = 0
        with self.assertRaisesRegex(gate.Invalid, "deadline exceeded"):
            client.get("/repos/tempo-v2/tempo/pulls/7")


if __name__ == "__main__":
    unittest.main()
