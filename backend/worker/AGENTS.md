# backend/worker (`gameplay-worker`)

A long-running process that claims queued jobs from Postgres and runs the job graph from `gameplay-pipeline` with
the Postgres checkpointer.

## Commands
```bash
uv run --package gameplay-worker pytest backend/worker
uv run --package gameplay-worker pytest backend/worker -m integration   # GA_TEST_DATABASE_URL; stub plugins
uv run --package gameplay-worker python -m gameplay_worker            # local run
```

## Claiming and running
- **Claim:** `SELECT ... FROM jobs WHERE status = 'queued' ... FOR UPDATE SKIP LOCKED LIMIT 1`, then set `running`
  and the worker id in the same transaction.
- **Advisory lock:** while a job runs, hold a session-level advisory lock on its id. If the worker dies, its
  connection closes and the lock is released. A sweep puts `running` jobs that have no lock holder back to `queued`,
  and they resume from their last checkpoint.
- **Graph run:** the job graph runs with `thread_id` = job id. Retry and rerun requests from the API are picked up the
  same way as new jobs (see `backend/pipeline/AGENTS.md` for how each resumes).
- **One job per worker process.** Video decoding is CPU-heavy, so scale with more replicas.
- **Large files:** download the video to a local working folder once per job and delete it when the job ends.
  Recordings reach 1.46 GB, and the 10/s change maps are about 349 MB per hour of video.

## Rules
- **Status lives in the database.** The pipeline's step wrapper writes `step_runs`, and the worker only sets the
  job's final status (`succeeded`, `failed`, `budget`).
- **Shutdown:** on SIGTERM, stop claiming; the running job carries on until compose kills the worker (30 s grace).
  A hard kill loses at most the node that was running, because a checkpoint follows every node, and the next
  worker's sweep queues the job again.
- **Plugins:** the worker's dependencies list every plugin package it can run. At start it writes them to the
  `plugins` table, which is how the API knows them.
- **Idle polling:** an idle worker looks for a queued job every `GA_WORKER_POLL_SECONDS` (default 1 s).
- **No API calls.** Never call the API; the worker and the API meet only in Postgres and S3.
