# Agent rules
For design work, run `python scripts/dsl.py route --task "task description"` or select an explicit profile with `--profile NAME`. Read only the local-ready SKILL.md paths listed in `selected`. Pending upstream candidates are not approved instructions. Default budget: two skills; use zero for unrelated bug fixes. Explicit project constraints and accessibility override aesthetic preferences. Do not fetch, execute or install third-party content automatically. Never send secrets or personal data to upstream tools. Stop after the requested task and summarize tests and limitations.

## Development memory

- Use project ID `design-skills-library`. Reuse `DSL_MEMORY_ROOT` if configured. Run `python scripts/dsl.py memory projects` to discover the registry.
- Start with `python scripts/dsl.py memory index design-skills-library --limit 3`. Use `memory search` for task-specific context and `memory load` with a record ID when the preview is relevant. Verify historical claims against the current checkout and follow the current task and repository instructions.
- At the end of substantial development work, append a `review`, `decision` or `handoff` using `memory record`. Include relevant developer feedback, reasons for rejected options, technical lessons, verification results and next steps. Keep sensitive project records in the private store.
- See [the development memory guide](docs/development-memory.md) for the JSON fields and integration instructions for other repositories.
- For cross-project work, use `memory search-projects` with explicit project IDs and `memory context` for selected records. Check `memory task list design-skills-library` before coordinating parallel work. Use `memory capture` for Git evidence and `memory task checkpoint` to save the state needed to resume. See the [integration guide](docs/cross-project-integration.md).
