# Architecture evidence for every PR

Every Tempo PR must account for the direction of its data and dependencies.
The author provides the evidence below; an independent reviewer checks it against
the actual source and proposed integration. Missing, stale or contradictory
evidence blocks approval and merge. A discovered violation follows the immediate
repair rule in [AGENTS.md](AGENTS.md), including when it predates the PR.

## Two views with different arrow meanings

| View | An arrow from A to B means | What it establishes |
| --- | --- | --- |
| Data and control flow | A delivers the labeled value, command or event to B. | What moves, who produces and consumes it, and which state may change. |
| Ownership and dependency | A depends on B's contract, implementation, policy, state, readiness or recovery. | Which owner must be understood or available for A to work correctly. |

Show both views before and after the change. A return value is a data-flow arrow;
it does not automatically create a reverse dependency. Callbacks, private-state
reads, shared mutable state and readiness gates can create that dependency.
Legitimate request/response or later-day feedback can form a data-flow loop.
Cycle detection applies to the dependency graph, not to the data-flow picture.

Use stable semantic owners such as `application`, `queue`, `study`, `learning`
and `content`. Nodes represent boundary units or contract surfaces, not every
function call or internal algorithm step. Give each node its owner and actual
source locations. An application transaction may coordinate calls to Queue,
Study and Learning; this does not grant those owners each other's private state.
Queue returning an opaque selected ticket does not authorize Study to interpret
its selection history.

Do not hide a dependency by merging Queue and Study into one Application box,
putting every table in Database, splitting Study into artificial input/output
owners, renaming a policy-bearing DTO, or omitting a helper. Map SQL views,
triggers, callbacks and recovery reads to the authoritative owner of their state.
The checker examines both concrete nodes and collapsed semantic owners. New
owner identities require source justification and independent review.

## What the PR must demonstrate

1. **Cover the actual diff.** Account for every changed file, including renames,
   deletions, migrations, generated interfaces, tests, contracts and enforcement
   files. Identify the operation, owner and effect. Trace modified helpers to
   their real consumers instead of stopping at an edited file's boundary.
2. **Show the dependency delta.** Identify added, removed and changed imports,
   calls, reads, writes, policy, freshness and recovery dependencies. Map each
   edge to a source path/symbol or query and the contract authorizing it. Explain
   which facts cross the boundary and why the consumer may act on them. Show
   owner and source-mapping changes even when the edge endpoints stay the same;
   renaming a label does not remove a dependency.
3. **Include the paths that could close a cycle.** Cover the complete reachable
   dependency closure of the affected owners in the composed application,
   including unchanged edges, adapters and important failure/retry paths. A
   diagram of only newly added edges cannot establish acyclicity. State scope
   and exclusions; never turn a scoped result into a project-wide claim. An
   exclusion cannot remove a reachable dependency or possible return path from
   this proof; missing that coverage is a material unknown.
4. **Check permitted directions as well as cycles.** A one-way private-state
   dependency can be forbidden even when the graph is acyclic. Study and Queue
   cannot depend on each other's internals. The checker reserves their stable
   owner identities and rejects a dependency path in either direction, including
   one hidden through a helper or application callback. Application composition
   can deliver authoritative values and opaque identities through stable types.
   Represent that handoff with the actual application dependencies and data-flow
   edges. It creates no Study dependency on Queue or Queue dependency on Study.
   Other forbidden direct relationships belong in the record and owning contract.
5. **Prove behavior through the real consumer.** For changed boundaries, vary an
   authoritative input that must matter and an irrelevant input that must not.
   Deny forbidden calls, reads and writes; cover retained work, retry, recovery,
   unavailable dependencies and migration paths where affected. Execute the
   negative probe required by AGENTS, then restore and verify the passing source.
   A test count or a diagram is not a substitute for this evidence.
6. **Reconcile the drawings with source.** The independent reviewer inspects
   actual control flow, payload interpretation, state ownership, read/write sets
   and failure gates. An author's declaration of independence is not independent
   review. Unresolved material unknowns remain blocking.

`no_dependency_change` is an evidence claim, not an exemption. Keep all four
before/after views, give an empty dependency delta, and explain why the actual
diff leaves the boundary unchanged. Documentation and asset changes can reuse
the unchanged relevant graph. A contract, workflow, schema or test edit can
change what is permitted or enforced even without changing runtime imports.
Declare those effects explicitly. Do not invent a runtime flow for a prose-only
change or claim a runtime test ran when only documentation checks were needed.

## What the graph check proves

A finite directed graph is acyclic exactly when it has a topological ordering.
Adding A → B closes a cycle if B already reaches A. These are exact properties
of the submitted graph. The checker rejects remaining cycles in the proposed
after graph at both node and semantic-owner levels; edges inside one owner do
not create an inter-owner cycle. It also checks declared forbidden direct edges
and any dependency path crossing the fixed Study/Queue boundary. The before
graph may show the violation a repair removes. An edge that remains acyclic
still needs authority in its contract.

The checker validates declared paths against the exact source trees. It does
**not** resolve symbols, extract every runtime dependency, or establish that an
existing file implements the declared relationship. File accounting, nonempty source references and a named
reviewer validate the evidence's structure. The reviewer verifies the symbols,
traces and test receipts.
Use reliable import/capability checks and actual-consumer tests to supplement
source review. A blacklist of former table names is insufficient when new
private state can be added. A matching diagram is not evidence that SQL joins,
callbacks or fallback paths were inspected.

## Current integration, not an old branch

The evidence record names the live base-branch tip, PR head and proposed
merge tree. Update it after the base, head or tested tree changes. The checker
reads the branch ref separately because the PR API and event can agree on an
older base. It checks both parents of GitHub's proposed merge, obtains the
source trees and complete changed-file inventory, then rechecks the PR and base
ref. An unavailable merge or inconsistent metadata blocks validation until
GitHub can provide a coherent snapshot.

Analyze the graph after composing the PR with its current target. Record the
integration tests that ran against the verified tree. Two PRs can separately
add A → B and B → A without either showing a cycle against an older baseline.
The checker verifies the tree identity; the independent reviewer checks the
tested tree and evidence against that identity.

Record commit identities in the PR body or local verification evidence. Do not require a tracked
file to contain its own final commit SHA. Regenerate the record's diagrams after
changing any node, edge or payload; the rendered views and JSON must agree.

## Record and commands

Put one evidence record between `<!-- tempo-architecture-evidence -->` and
`<!-- /tempo-architecture-evidence -->` in the PR body. Use a fenced `json`
record for ordinary bodies. If the complete body would exceed GitHub's limit,
use `--pack` to generate a fenced `gzip-base64` record alongside the same four
human-readable diagrams. The compact fence contains canonical base64 on one
line and one complete gzip member. The checker bounds the decoded JSON to
4 MiB and applies the same validation to either encoding. Put the four generated
Mermaid views between `<!-- tempo-architecture-diagrams -->` and
`<!-- /tempo-architecture-diagrams -->`. Use the generator rather than drawing a
second independently maintained graph.

The v1 record contains:

| Field | Content |
| --- | --- |
| `schema_version`, `base_sha`, `head_sha` | Version 1 and the exact current GitHub commit identities. |
| `integration_tree` | Exact tree SHA from GitHub’s proposed merge of the live tip and PR head. |
| `mode` | `changed` or `no_dependency_change`; the latter also requires `no_dependency_change_reason` and unchanged declared dependencies, source mappings and flows. |
| `scope` | Operations, coverage explanation and explicit exclusions. |
| `files` | Every changed path, GitHub status, owner and impact; `previous_path` for a rename. |
| `nodes.before`, `nodes.after` | Stable node ID, label, semantic owner ID and source references in `path::symbol` form. Preserve node identity across sides; record changed ownership and source mappings. |
| `dependencies.before`, `dependencies.after` | Edges with `from`, `to`, `kind`, `source` and `contract`. Kinds: `import`, `call`, `read`, `write`, `policy`, `freshness`, `recovery`. |
| `flows.before`, `flows.after` | Data/control edges with `from`, `to` the actual `payload`, and the producer or binding site in `source` as `path::symbol`. |
| `forbidden_edges` | Forbidden direct node pairs and reasons. The fixed Study/Queue rule additionally rejects indirect dependency paths between those owners. |
| `checks` | Name, exact command, passed result and inspectable evidence, including integration identity and applicable negative probes. |
| `source_review` | Actual independent reviewer and evidence of their source review. |
| `guard_changes` | Each changed workflow, checker, policy, template, boundary test or permitted-edge/capability map and its reason; include embedded tests. An empty list means none changed. |
| `unknowns` | Description and materiality of unresolved questions; material unknowns block. |

From the Planning checkout, render a saved record and validate a saved PR body:

```sh
python3 scripts/check_pr_architecture.py --render architecture-evidence.json
python3 scripts/check_pr_architecture.py --pack architecture-evidence.json > pr-body.md
python3 scripts/check_pr_architecture.py --extract pr-body.md > readable-evidence.json
python3 scripts/check_pr_architecture.py --snapshot pr-snapshot.json --evidence pr-body.md
```

Rendering emits the complete diagram marker section. Validation emits dependency,
owner/source-mapping and flow deltas, baseline cycle diagnostics and the after
graph's topological orders and the SHA-256 of the exact accepted PR body.
Retain that report with the local verification evidence linked from the PR. A source, owner or edge-authority change invalidates `no_dependency_change`
even when the topology is unchanged; cosmetic label changes are reported
separately.

The offline snapshot contains `base_sha`, `head_sha`, `integration_tree`,
`source_paths.before` and `source_paths.after` listing regular files in the
respective trees, `changed_files` as a count, and `files` with GitHub's
`filename`, `status` and, for renames, `previous_filename`. The validator can also use `--github-event` and a read-only token to collect
live PR metadata locally. Re-read the current remote base and head and confirm
both parents and the tree of the proposed merge immediately before merging.


### Minimal illustrative record

This small synthetic application illustrates record syntax and different arrow
directions. It is not an inventory of Tempo or evidence of an executed review.
Replace its source locations, identities and check/review claims with observed
facts before using it for a real PR. The data-flow return from Study to the
application creates no reverse dependency in this example.

```json
{
  "schema_version": 1,
  "base_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "head_sha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "integration_tree": "cccccccccccccccccccccccccccccccccccccccc",
  "mode": "no_dependency_change",
  "no_dependency_change_reason": "The example changes only the dispatch comment; calls, payloads, ownership and effects are unchanged.",
  "scope": {
    "operations": ["Select and present one exercise in the synthetic example"],
    "coverage": "All three boundary owners and all dependencies of this synthetic operation are included.",
    "exclusions": []
  },
  "files": [
    {"path": "example/application.rs", "status": "modified", "owner": "application", "impact": "Comment wording only; dispatch and authority unchanged."}
  ],
  "nodes": {
    "before": [
      {"id": "app", "label": "Application", "owner": "application", "sources": ["example/application.rs::next"]},
      {"id": "queue", "label": "Queue", "owner": "queue", "sources": ["example/queue.rs::select"]},
      {"id": "study", "label": "Study", "owner": "study", "sources": ["example/study.rs::build"]}
    ],
    "after": [
      {"id": "app", "label": "Application", "owner": "application", "sources": ["example/application.rs::next"]},
      {"id": "queue", "label": "Queue", "owner": "queue", "sources": ["example/queue.rs::select"]},
      {"id": "study", "label": "Study", "owner": "study", "sources": ["example/study.rs::build"]}
    ]
  },
  "dependencies": {
    "before": [
      {"from": "app", "to": "queue", "kind": "call", "source": "example/application.rs::next", "contract": "Application obtains one opaque selected target."},
      {"from": "app", "to": "study", "kind": "call", "source": "example/application.rs::next", "contract": "Application delivers the selected semantic target to the exercise builder."}
    ],
    "after": [
      {"from": "app", "to": "queue", "kind": "call", "source": "example/application.rs::next", "contract": "Application obtains one opaque selected target."},
      {"from": "app", "to": "study", "kind": "call", "source": "example/application.rs::next", "contract": "Application delivers the selected semantic target to the exercise builder."}
    ]
  },
  "flows": {
    "before": [
      {"from": "queue", "to": "app", "payload": "Selected target and opaque ticket", "source": "example/queue.rs::select"},
      {"from": "app", "to": "study", "payload": "Versioned target and authorized exercise facts", "source": "example/application.rs::next"},
      {"from": "study", "to": "app", "payload": "Constructed exercise", "source": "example/study.rs::build"}
    ],
    "after": [
      {"from": "queue", "to": "app", "payload": "Selected target and opaque ticket", "source": "example/queue.rs::select"},
      {"from": "app", "to": "study", "payload": "Versioned target and authorized exercise facts", "source": "example/application.rs::next"},
      {"from": "study", "to": "app", "payload": "Constructed exercise", "source": "example/study.rs::build"}
    ]
  },
  "forbidden_edges": [
    {"from": "study", "to": "queue", "reason": "Study cannot inspect selection policy or Queue state."},
    {"from": "queue", "to": "study", "reason": "Queue cannot inspect Study execution state."}
  ],
  "checks": [
    {"name": "Synthetic comment-only diff review", "command": "git diff aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb -- example/application.rs", "result": "passed", "evidence": "Illustrative claim only: the synthetic diff changes one comment and leaves the dependency graph unchanged."}
  ],
  "source_review": {"reviewer": "example-independent-reviewer", "evidence": "Illustrative claim only: all synthetic source locations and the comment-only diff were compared with both views."},
  "guard_changes": [],
  "unknowns": []
}
```

## Local verification and guard changes

Run the validator from an independently reviewed immutable Git revision.
Check the exact current PR evidence against GitHub merge metadata or an offline
snapshot verified against that metadata. Store the accepted report and actual
local test results in the PR or release ledger. Re-run verification when the
base, head or merged tree changes.

Changes to a validator, policy, template, boundary test or capability map are
guard changes, including tests embedded in production source. List each path
and reason in `guard_changes` and obtain independent review.
