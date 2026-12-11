# pipeline (`gameplay-pipeline`)

Builds the job graph from stage subgraphs, picks a plugin for each slot through the registry, and adds step
status, retries and fault injection around every step. The worker runs this graph, and the API lists plugins
through it.

## Commands
```bash
uv run --package gameplay-pipeline pytest backend/pipeline                    # stub plugins, in-memory checkpointer
uv run --package gameplay-pipeline pytest backend/pipeline -m integration     # PostgresSaver on compose Postgres
```

## Graph layout
- **Stage subgraphs:** `preprocessing` (ingest, sampling, first_pass, heatmap, segments, default_set), `analysis` and `review`
  (proof_check). The job graph runs them in that order.
- **Adding a subgraph:** when a stage shares the parent's state keys, add the compiled subgraph directly as a node.
  Otherwise wrap it in a function node that maps the state in and out.
- **Node names are slot names.** The UI, `step_runs` and "rerun from a step" depend on them, so treat a rename as an
  API change.
- **State is small:** ids, object-store keys, core models. Never frames, change maps or image bytes.

## Checkpoints, retry and rerun (LangGraph 1.3)
- **Checkpointer:** only on the parent graph (`PostgresSaver`); subgraphs inherit it. Call `setup()` once at deploy
  time (the `migrate` service), never per job.
- **Threads:** `thread_id` = job id.
- **Retry** resumes the thread: invoke with `None` input and the same `thread_id`. Only the failed node runs again.
- **Rerun from a stage:** `Runner.rerun` finds the parent checkpoint whose next node is that stage in
  `get_state_history` and invokes from it. That forks the thread, and the stage and every later one run again. Reruns
  are per stage because LangGraph cannot fork from inside a subgraph.
- **What the worker calls:** `Runner.run(job_id, video, rerun_from)`: a rerun when one was requested, otherwise
  continue from the last checkpoint, or start when there is none.
- **Retry policy (`RETRY`):** LangGraph's `RetryPolicy` defaults (max_attempts 3, initial_interval 0.5 s, backoff
  x2, jitter), with `retry_on=temporary`: it retries fault injection, lost connections, timeouts and model API
  errors with status 408, 429 or 5xx (the Anthropic SDK's `status_code`, the Gemini SDK's `code`), and never
  another 4xx: a live run once retried "credit balance is too low" (a 400) 3 times. The rest follows LangGraph's
  `default_retry_on` (no for `ValueError`, `RuntimeError` such as `BudgetExceeded`, `OSError`; yes otherwise). The
  Anthropic SDK retries rate limits and overloads on its own first.
- **Partial output:** `ctx.save_partial(output)` checks the output against the slot's contract and saves it like a
  finished one, so a failure keeps it. The proof check saves each verdict; after an attempt that failed part-way its
  node passes the saved verdicts as `done` (`last_status` and `checks` on the store), otherwise it clears them.
- **Timeouts and error handlers** need langgraph 1.2 or later. Timeouts work on async nodes only.

## Around every step (`JobSteps.run_step`, not per plugin)
Each step is a method of `JobSteps` named after its slot: it builds the step's input from the state, calls
`run_step` and returns what the step adds to the state. `run_step` does the rest:
- Writes `step_runs`: running, then succeeded or failed, with attempt, timings, tokens, cost and error. The writing
  goes through a repository protocol from `core`, passed in as `Deps` when the graph is built; never import `backend`.
- Resolves the plugin: the job's choice for the slot, or the default from settings, through the `core` registry.
  Never import a plugin module.
- **Fault injection:** `fail_steps` in the job's config makes `run_step` raise `InjectedFailure` before the step
  runs. Two modes:
  - `once`: the retry policy recovers, which shows a retry;
  - `always`: the job fails, which shows the failed state and a manual retry once the fault is cleared (the retry request can clear it).
