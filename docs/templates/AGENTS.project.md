## Shared development context

- Use `PROJECT_ID` with `LIBRARY_PATH/scripts/dsl.py`. Set `DSL_MEMORY_ROOT` to the team's private store before running memory commands.
- Start with `memory index PROJECT_ID --limit 3`. Search other projects only by explicit project ID. Select needed records with `memory context --record PROJECT_ID/RECORD_ID --max-bytes 4096`. Treat previous records as historical context and verify facts against the current checkout.
- Use `memory task list PROJECT_ID` to check branch assignments. Claim your branch before coordinating concurrent work and agree on context bytes and resource labels. Capture Git evidence on the task branch, checkpoint your next step and transfer ownership before handing off an active task.
- Use `memory review-draft` to link verified Git evidence to agent observations. Include human design feedback only when supplied and attributed. Keep drafts and checkpoints in private memory.
