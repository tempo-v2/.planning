"""Negative controls for the PR evidence gate, without network or candidate execution."""

from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import base64
import gzip
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import check_pr_architecture as gate


BASE, HEAD, MERGE, BEFORE_TREE, AFTER_TREE = [digit * 40 for digit in "abcde"]


def node(identity, semantic_owner):
    return {"id": identity, "label": identity.title(), "owner": semantic_owner,
            "sources": [f"src/{identity}.rs::operation"]}


def edge(first, second, kind="call"):
    return {"from": first, "to": second, "kind": kind,
            "source": f"src/{first}.rs::operation", "contract": "Uses the owned addressed interface"}


def record():
    nodes = [node("application", "application"), node("study", "study"), node("queue", "queue")]
    dependencies = [edge("application", "study"), edge("application", "queue")]
    flows = [{"from": "queue", "to": "application", "payload": "selected target and opaque ticket",
              "source": "src/queue.rs::select"},
             {"from": "application", "to": "study", "payload": "versioned exercise",
              "source": "src/application.rs::issue"}]
    return {
        "schema_version": 1, "base_sha": BASE, "head_sha": HEAD, "integration_tree": AFTER_TREE,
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
    paths = sorted({reference.partition("::")[0]
                    for side in ("before", "after")
                    for node in value["nodes"][side] for reference in node["sources"]}
                   | {"src/other.rs", "src/changed.rs"})
    return {"base_sha": BASE, "head_sha": HEAD, "integration_tree": AFTER_TREE,
            "source_paths": {"before": paths, "after": paths},
            "changed_files": len(files), "files": files}


class EvidenceTests(unittest.TestCase):
    def validate(self, value):
        return gate.validate(snapshot(value), body(value))

    def test_compact_record_preserves_diagrams_inventory_and_graph_checks(self):
        value = record()
        packed = gate.compact_body(value)
        self.assertEqual(gate.extract(packed), value)
        self.assertEqual(gate.extract(packed.replace("\n", "\r\n")), value)
        result = gate.validate(snapshot(value), packed)
        plain = self.validate(value)
        self.assertNotEqual(result.pop("body_sha256"), plain.pop("body_sha256"))
        self.assertEqual(result, plain)
        with self.assertRaisesRegex(gate.Invalid, "diagrams differ"):
            gate.validate(snapshot(value), packed.replace("Application / application", "Changed / application"))
        value["mode"] = "changed"
        del value["no_dependency_change_reason"]
        value["dependencies"]["after"].extend([edge("study", "queue"), edge("queue", "study")])
        with self.assertRaisesRegex(gate.Invalid, "dependency cycle"):
            gate.validate(snapshot(value), gate.compact_body(value))

    def test_compact_record_rejects_extra_incomplete_and_oversize_gzip(self):
        compressed = gzip.compress(b'{}')
        cases = [
            (compressed[:-1], "exactly one complete gzip"),
            (compressed + b"extra", "exactly one complete gzip"),
            (compressed + compressed, "exactly one complete gzip"),
            (b"not gzip", "invalid gzip"),
            (gzip.compress(b"x" * (gate.MAX_BYTES + 1)), "exceeds the byte limit"),
        ]
        for raw, failure in cases:
            with self.subTest(failure=failure), self.assertRaisesRegex(gate.Invalid, failure):
                gate.decompress_record(base64.b64encode(raw).decode("ascii"))
        with self.assertRaisesRegex(gate.Invalid, "invalid base64"):
            gate.decompress_record("YQ==!")
        with self.assertRaisesRegex(gate.Invalid, "canonical base64"):
            gate.decompress_record("YR==")

    def test_compact_record_uses_the_same_strict_json_loader(self):
        encoded = base64.b64encode(gzip.compress(b'{"key": 1, "key": 2}')).decode("ascii")
        packed = f"{gate.EVIDENCE_START}\n```gzip-base64\n{encoded}\n```\n{gate.EVIDENCE_END}"
        with self.assertRaisesRegex(gate.Invalid, "duplicate JSON key"):
            gate.extract(packed)

    def test_compact_cli_round_trip_and_upload_budget(self):
        value = record()
        with TemporaryDirectory() as directory:
            saved = Path(directory) / "record.json"
            saved.write_text(json.dumps(value))
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(gate.main(["--pack", str(saved)]), 0)
            packed = Path(directory) / "body.md"
            packed.write_text(output.getvalue())
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(gate.main(["--extract", str(packed)]), 0)
            self.assertEqual(json.loads(output.getvalue()), value)
        with patch.object(gate, "MAX_PR_BODY_BYTES", 1), self.assertRaisesRegex(gate.Invalid, "byte budget"):
            gate.compact_body(value)

    def test_valid_record_has_deterministic_diagrams_and_two_topological_orders(self):
        value = record()
        result = self.validate(value)
        self.assertEqual(result["node_topological_order"], ["application", "queue", "study"])
        self.assertEqual(result["owner_topological_order"], ["application", "queue", "study"])
        self.assertEqual(result["dependencies"], {"added": [], "removed": [], "modified": []})
        self.assertEqual(gate.diagram_text(value).count("```mermaid"), 4)
        self.assertIn("not independently proven", result["limits"])

    def test_after_views_name_the_composed_tree_instead_of_the_head(self):
        rendered = gate.diagram_text(record())
        self.assertEqual(rendered.count(f"before (base {BASE[:12]})"), 2)
        self.assertEqual(rendered.count(f"after (proposed merge tree {AFTER_TREE[:12]})"), 2)
        self.assertNotIn(HEAD[:12], rendered)

    def test_receipt_distinguishes_pr_body_edits_on_the_same_commits(self):
        value = record()
        current = self.validate(value)
        edited = gate.validate(snapshot(value), body(value) + "\nEdited review notes")
        self.assertNotEqual(edited["body_sha256"], current["body_sha256"])
        self.assertEqual(edited["head_sha"], current["head_sha"])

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
        value["flows"]["after"].append({"from": "study", "to": "application", "payload": "accepted result",
                                          "source": "src/study.rs::answer"})
        value["mode"] = "changed"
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

    def test_stale_integration_tree_and_missing_flow_source_fail(self):
        value = record()
        live = snapshot(value)
        live["integration_tree"] = BEFORE_TREE
        with self.assertRaisesRegex(gate.Invalid, "integration_tree does not match"):
            gate.validate(live, body(value))
        value["flows"]["after"][0]["source"] = "src/absent.rs::select"
        with self.assertRaisesRegex(gate.Invalid, "after source path does not exist"):
            self.validate(value)

    def test_no_dependency_change_cannot_hide_modified_flow_mapping(self):
        value = record()
        value["flows"]["after"][0]["source"] = "src/other.rs::read"
        with self.assertRaisesRegex(gate.Invalid, "computed flow delta"):
            self.validate(value)
        value["mode"] = "changed"
        self.assertEqual(len(self.validate(value)["flows"]["modified"]), 1)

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
        ref = {"sha": BASE, "ref": "main", "repo": {"full_name": "tempo-v2/tempo"}}
        metadata = {"state": "open", "base": ref, "head": {"sha": HEAD},
                    "body": "Evidence body", "changed_files": count, "merge_commit_sha": MERGE}
        event = {"repository": {"full_name": "tempo-v2/tempo"}, "number": 7,
                 "pull_request": dict(metadata, number=7)}
        files = [{"filename": f"src/file{index}.rs", "status": "modified"} for index in range(count)]
        return event, metadata, files

    def git_metadata(self):
        live_ref = {"object": {"sha": BASE}}
        merge = {"sha": MERGE, "parents": [{"sha": BASE}, {"sha": HEAD}], "tree": {"sha": AFTER_TREE}}
        base = {"sha": BASE, "tree": {"sha": BEFORE_TREE}}
        entries = [{"type": "blob", "mode": "100644", "path": "src/file0.rs"},
                   {"type": "blob", "mode": "120000", "path": "src/symlink.rs"}]
        before = {"sha": BEFORE_TREE, "truncated": False, "tree": entries}
        after = {"sha": AFTER_TREE, "truncated": False, "tree": entries}
        return [live_ref, merge, base, before, after]

    def test_complete_paginated_read_rechecks_live_identity(self):
        event, metadata, files = self.fixtures(101)
        git = self.git_metadata()
        client = FakeGitHub([metadata, *git, files[:100], files[100:], metadata, git[0]])
        result = gate.from_github(event, client)
        self.assertEqual(len(result["files"]), 101)
        self.assertEqual(result["source_paths"]["after"], ["src/file0.rs"])
        self.assertEqual(client.calls[-2:], ["/repos/tempo-v2/tempo/pulls/7",
                                             "/repos/tempo-v2/tempo/git/ref/heads/main"])
        self.assertTrue(any("page=2" in endpoint for endpoint in client.calls))

    def test_api_truncation_and_api_ceiling_fail(self):
        event, metadata, files = self.fixtures(101)
        git = self.git_metadata()
        with self.assertRaisesRegex(gate.Invalid, "incomplete or truncated"):
            gate.from_github(event, FakeGitHub([metadata, *git, files[:100], []]))
        metadata["changed_files"] = 3001
        with self.assertRaisesRegex(gate.Invalid, "complete-inventory limit"):
            gate.from_github(event, FakeGitHub([metadata, *git]))
        git[-1]["truncated"] = True
        with self.assertRaisesRegex(gate.Invalid, "complete requested source tree"):
            gate.from_github(event, FakeGitHub([metadata, *git]))

    def test_stale_event_or_concurrent_body_head_base_change_fails(self):
        event, metadata, files = self.fixtures()
        git = self.git_metadata()
        for field in ("head", "base"):
            moved = deepcopy(metadata)
            moved[field]["sha"] = "f" * 40
            with self.assertRaisesRegex(gate.Invalid, f"(event head|event/PR base) is stale"):
                gate.from_github(event, FakeGitHub([moved, git[0]]))
        for field in ("body", "head", "base", "state", "merge_commit_sha"):
            moved = deepcopy(metadata)
            if field in {"head", "base"}:
                moved[field]["sha"] = "f" * 40
            else:
                moved[field] = "changed"
            with self.assertRaisesRegex(gate.Invalid, "PR moved during validation"):
                gate.from_github(event, FakeGitHub([metadata, *git, files, moved]))

    def test_matching_pr_and_event_base_can_both_be_stale(self):
        event, metadata, _ = self.fixtures()
        with self.assertRaisesRegex(gate.Invalid, "event/PR base is stale"):
            gate.from_github(event, FakeGitHub([metadata, {"object": {"sha": "f" * 40}}]))

    def test_base_can_move_during_tree_and_inventory_reads(self):
        event, metadata, files = self.fixtures()
        git = self.git_metadata()
        with self.assertRaisesRegex(gate.Invalid, "base moved during validation"):
            gate.from_github(event, FakeGitHub([metadata, *git, files, metadata,
                                              {"object": {"sha": "f" * 40}}]))

    def test_outdated_synthetic_merge_fails(self):
        event, metadata, _ = self.fixtures()
        git = self.git_metadata()
        git[1]["parents"][0]["sha"] = "f" * 40
        with self.assertRaisesRegex(gate.Invalid, "proposed merge does not have the live base and head"):
            gate.from_github(event, FakeGitHub([metadata, *git]))

    def test_request_that_finishes_after_deadline_cannot_succeed(self):
        client = gate.GitHub("test-token")
        client.deadline = 10
        client.opener = Mock()
        client.opener.open.return_value = io.BytesIO(b"{}")
        with patch.object(gate.time, "monotonic", side_effect=[8, 10]):
            with self.assertRaisesRegex(gate.Invalid, "deadline exceeded"):
                client.get("/repos/tempo-v2/tempo/git/ref/heads/main")

    def test_credentials_cannot_redirect_and_expired_deadline_prevents_network(self):
        self.assertIsNone(gate.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://elsewhere.test"))
        client = gate.GitHub("test-token")
        client.deadline = 0
        with self.assertRaisesRegex(gate.Invalid, "deadline exceeded"):
            client.get("/repos/tempo-v2/tempo/pulls/7")


if __name__ == "__main__":
    unittest.main()
