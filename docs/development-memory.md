# Development memory

Use one filesystem store as the central registry for multiple projects. Agents with access to the same store can exchange reviews, decisions and handoffs using the existing Python CLI. Each project has a stable ID and an independent record history.

## Set up a shared store

Python 3.9 or later is sufficient. Commands below run from the library root. From other projects, use the absolute path to `scripts/dsl.py`.

By default, memory lives under `.dsl-memory/` in this checkout and Git ignores that directory. For multiple checkouts, give each participating agent the same absolute `DSL_MEMORY_ROOT` on a filesystem it can access. Keep that directory outside working trees. You can also pass `memory --store PATH` before the subcommand to select a store for a single invocation.

```sh
python scripts/dsl.py memory register acme-ui --name "Acme UI" --description "Customer interface" --location /workspace/acme-ui
python scripts/dsl.py memory projects --limit 5
```

Use a lowercase project slug. A project ID works across agents and can be registered once per store. `--location` optionally records a checkout path or repository URL to help agents find the project. Registration and record creation reject collisions. Concurrent authors can append independent records. The filesystem must support hard links for atomic publication, such as NTFS on Windows or ext4 on Linux. New store directories and files use owner-only permissions on POSIX. On Windows, use a private directory with suitable inherited ACLs. Agents under the same OS identity can share the store directly. Sharing across OS identities requires managing access to the directories and records, including newly created private records. The CLI does not manage identities, encryption or synchronization.

Keep record drafts outside Git or under `.dsl-memory/`. The CLI makes no network calls. Agents that load a record can see its content, so give store access only to the intended readers and keep credentials out of records.

## Record a review, decision or handoff

```sh
python scripts/dsl.py memory record acme-ui review --agent codex --file /private/path/review.json
```

Substitute `decision` for a decision record or `handoff` when passing ongoing work to another agent. Use `--file -` to read JSON from standard input. The CLI adds the record ID, project, UTC timestamp, kind and agent label. It prints the new record preview. To amend an earlier entry, append a new one and cite the earlier record ID in `details`.

| JSON field | Content |
| --- | --- |
| `summary` | Required. One short preview, up to 240 characters. |
| `details` | Optional string with scope, rationale, outcome or current state. |
| `tags` | Up to eight short labels, each up to 32 characters. |
| `feedback` | Developer feedback that affected the work. |
| `rejected_alternatives` | Options considered and reasons they were set aside. |
| `lessons` | Technical findings that should carry forward. |
| `verification` | Commands, outcomes and links or paths to accessible evidence. |
| `next_steps` | Remaining work and where the receiving agent should resume. |

Each optional field other than `details` is a list of non-empty strings. The [v0.2.0 review and handoff](v0.2.0-review.json) is a shareable record input for this repository.

## Retrieve context progressively

```sh
python scripts/dsl.py memory index acme-ui --limit 3
python scripts/dsl.py memory index acme-ui --kind handoff --limit 2
python scripts/dsl.py memory search acme-ui "storage migration" --kind decision --limit 3
python scripts/dsl.py memory load acme-ui RECORD_ID
```

`index` and `search` return IDs, kinds, timestamps, authors, short summaries and tags. They default to the ten most recent results. Use `next_offset` with `--offset` to request the next page when needed. Search matches all whitespace-separated terms as case-insensitive substrings across record text, tags, kinds and authors. `load` returns one full record. To find a handoff embedded in a review, search across kinds or load the relevant review.

The index is built from the current files on each call. It has no cache to rebuild. Search scans the project's records locally and returns only the bounded page of previews. If appends shift a paginated result set, start again at the first page. Share the store, project ID and relevant record IDs when handing work to another agent. Share content only with readers who need it.

## Integrate with another project's AGENTS.md

Copy this section into the consuming project's `AGENTS.md` and substitute the library path and project ID. Keep machine-specific store paths in each agent's environment.

```markdown
## Development memory

- Use the Design Skills Library at `<library-path>` and the project ID `<project-id>`. Use the team's configured `DSL_MEMORY_ROOT`.
- Start with `python <library-path>/scripts/dsl.py memory index <project-id> --limit 3`. Use `memory search` with task-specific terms and `memory load` only for relevant record IDs. Treat records as historical context and verify them against the current task and checkout.
- Append a review for completed iterations, a decision for important tradeoffs or a handoff for ongoing work. Record the feedback, lessons, verification and next steps that the next agent needs. Keep working records in the private store.
```
