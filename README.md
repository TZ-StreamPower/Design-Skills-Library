# Design Skills Library · v0.3.0
Central, task-based skill selection for AI-assisted design. Windows-first, Python 3.9+ (standard library only). No API keys or paid model calls.

## Quick start
From the repository root:
```powershell
python scripts/dsl.py list
python scripts/dsl.py profiles
python scripts/dsl.py route --task "Refine a CoreS3 AAC interface"
python scripts/dsl.py route --profile academic-dashboard --budget 1
python -m unittest discover -s tests -v
```
The router prints absolute paths to local-ready skills. Tell your coding agent to read only those paths; ensure the agent can access the library folder. No automatic cross-agent discovery is implied.

## Optional installation
Use an explicit destination corresponding to your agent's configured skill directory. Example for a Claude Code user directory (confirm your configuration first):
```powershell
python scripts/dsl.py install personal-design-language --destination "$HOME/.claude/skills"
python scripts/dsl.py install personal-design-language --destination "$HOME/.claude/skills" --apply
```
Dry-run by default. Existing different files are never overwritten. The scaffold installs only the three self-contained local skills, not upstream candidates. To use the PowerShell wrapper: `./scripts/dsl.ps1 profiles`.

For other agents, use their documented skill directory or explicitly provide the route's SKILL.md paths. Native discovery and Windows PowerShell integration need testing on the target machine. For project integration, add the relevant routing instruction from AGENTS.md to the existing project's agent instructions without replacing its rules.

## Development memory

Register projects in one local store. Agents can record reviews, design decisions and handoffs, search for relevant entries and read individual records when needed.

```sh
python scripts/dsl.py memory register my-project --name "My project"
python scripts/dsl.py memory index my-project --limit 3
python scripts/dsl.py memory search my-project "storage migration" --limit 3
python scripts/dsl.py memory load my-project RECORD_ID
```

The default store is `.dsl-memory/` beside this README and is ignored by Git. Set `DSL_MEMORY_ROOT` to the same private directory for agents that use separate checkouts. See the [development memory guide](docs/development-memory.md) for record fields, storage details and a reusable `AGENTS.md` section.

For work across repositories, use [cross-project integration](docs/cross-project-integration.md) to capture Git evidence, assign branches, resume checkpoints and load selected records within a context budget. Git is required for Git capture and branch validation. The library still uses only Python standard-library modules.

## Upstream policy
Ten candidate repositories are recorded from the initial shortlist. Their availability, licenses, actual skill names, content, pinned commits and compatibility are not verified by this scaffold. They remain pending-review and cannot be installed by the CLI. Before enabling any external skill, confirm the URL, inspect the exact commit and all referenced files, check licensing and redistribution, audit commands and network access, and test in isolation. Do not treat repository popularity as a safety signal. Upstream update/sync automation is deferred until a reviewed manifest exists.

## Version scope
The library runs locally with the Python standard library. It has no API service, database, dashboard, automatic install, model usage tracking or upstream content redistribution. Keyword routing is intentionally conservative. Use explicit profiles for ambiguous requests. The default skill budget is two.
