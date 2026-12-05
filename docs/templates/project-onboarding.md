# Onboard a project

1. Choose a stable `PROJECT_ID` and set `DSL_MEMORY_ROOT` to the shared private store used by authorized agents.
2. Register the project with `python LIBRARY_PATH/scripts/dsl.py memory register PROJECT_ID --name "PROJECT_NAME" --location REPOSITORY_URL`. Quote paths with spaces. Keep secrets out of the repository URL and project description.
3. Adapt [the agent template](AGENTS.project.md) to the project's existing agent instructions. Keep machine-specific checkout and store paths in agent configuration.
4. Run `python LIBRARY_PATH/scripts/dsl.py memory capture PROJECT_ID --repo CHECKOUT --agent AGENT`. Use the returned ID to load and verify the initial snapshot. Supply `--base BASE_REF` if the work needs a comparison.
5. For the first handoff, agree on the branch, agent label, context bytes and manual resources. Claim the branch, capture evidence on it and record a checkpoint. Have the receiving agent resume it from their checkout after transfer.
