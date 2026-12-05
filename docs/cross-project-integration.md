# Cross-project integration

Use the same private development-memory store across agents and projects. The [onboarding template](templates/project-onboarding.md) covers registration. Copy the [agent instructions](templates/AGENTS.project.md) into a consuming project's existing `AGENTS.md` and fill in its placeholders. The examples below run from the library root.

## Capture Git evidence and draft a review

```sh
python scripts/dsl.py memory capture design-skills-library --repo . --base main --agent codex
python scripts/dsl.py memory review-draft design-skills-library EVIDENCE_ID --agent codex --file /private/path/review-notes.json
python scripts/dsl.py memory load design-skills-library EVIDENCE_ID
```

Capture reads the selected working tree without staging, committing or changing branches. It records the full HEAD commit ID, branch and number of working tree status entries. The count includes staged, unstaged and non-ignored untracked entries, can count an untracked directory as one entry and excludes submodule dirt. A detached HEAD has a null branch. `--base` adds the resolved base and merge base, ahead and behind counts, and a count of committed paths changed since the merge base. With a base, `--detail-limit 5` also includes at most five changed committed paths and five commit IDs. By default, capture stores no paths, commit messages or file contents. Capture verifies Git facts about the checkout supplied by the caller. The project ID is the caller's registry label.

The draft stores the evidence ID and optional notes. The JSON file can contain `agent_summary` as a string and `human_feedback` as a list of attributed quotes or notes supplied by a person. Omit feedback until it is available. Only the evidence record contains Git-derived facts. Human attribution comes from the supplied notes. The CLI does not authenticate that identity. Creating a review draft writes to the private store. Publishing or editing a PR is a separate action.

## Find and load relevant context

```sh
python scripts/dsl.py memory search-projects "checkpoint" \
  --project design-skills-library --project muscletalk-aac --limit 3
python scripts/dsl.py memory context \
  --record design-skills-library/REVIEW_ID --record muscletalk-aac/EVIDENCE_ID --max-bytes 3000
```

Use explicit `--project` selections for shared work. Use `--all-projects` only when searching the entire store is appropriate. Search returns compact previews with project IDs. `context` loads only the IDs you choose. Include a draft's linked evidence ID explicitly when you need both. Context uses compact JSON with a hard byte ceiling, including its output envelope and newline. It considers records in the order selected, skips records that would exceed the budget and reports the omitted count. The ceiling defaults to 4096 bytes and accepts 128 through 65536. Bytes provide a deterministic output limit across agents and tokenizers.

## Assign and hand off branch work

```sh
python scripts/dsl.py memory task claim design-skills-library feat/example \
  --agent agent-a --summary "Review the capture workflow" --context-bytes 4096 --resource "review slot"
python scripts/dsl.py memory task list design-skills-library --limit 5
python scripts/dsl.py memory task checkpoint design-skills-library feat/example \
  --agent agent-a --evidence EVIDENCE_ID --summary "Git snapshot captured" --next-step "Review results"
python scripts/dsl.py memory task transfer design-skills-library feat/example --agent agent-a --to agent-b
python scripts/dsl.py memory task resume design-skills-library feat/example --repo .
python scripts/dsl.py memory task release design-skills-library feat/example --agent agent-b
```

Capture evidence from the task branch before checkpointing. The registry allows one active claim per project and branch and keeps checkpoint and assignment revisions in the private store. A claim can reserve a branch before it exists in Git. Transfer keeps the checkpoint and resource allocation. Resume reports any branch or HEAD drift when `--repo` is supplied and leaves the checkout as it found it. Release frees the branch for a new task.

Use `task allocate PROJECT BRANCH --agent OWNER --context-bytes BYTES --resource LABEL` to replace the allocation. Repeat `--resource` to assign multiple labels. Omit the label options to clear them. Labels are manual coordination notes and have no execution or scheduling effect. `memory context --task PROJECT BRANCH` applies the task's byte ceiling. A lower `--max-bytes` takes precedence. Branch ownership is enforced within the task registry using agent labels. Git authorization and filesystem permissions remain with the teams that manage those systems.

## Validation and privacy

Keep `DSL_MEMORY_ROOT` private and accessible to the intended agents. The default `.dsl-memory/` is Git-ignored. Task revisions, review drafts and evidence use the same owner-only storage on POSIX as earlier development records. Use a private Windows directory with suitable inherited ACLs. All data stays local to the shared filesystem.

Run `python -m unittest discover -s tests -v` for the local suite. It creates disposable Git repositories and tests evidence, provenance, project scope, budget enforcement, checkpoint transfer, checkout drift and competing claims. The initial integration exercise also used the actual Design-Skills-Library, MuscleTalk-AAC and EMG-MCI-AAC-RMMS checkouts.
