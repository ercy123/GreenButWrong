# GreenButWrong implementation specification

Implement the BatchRescue design supplied in the user's Markdown files, as updated by the user's explicit GreenButWrong specification. Track 2, solo participant. The product is GreenButWrong, investigating outputs that are incorrect although Airflow tasks succeeded. Preserve approval and truthful distinction between deterministic checks and live SIE inference.

## Product

A local operator dashboard for a real Airflow and PostgreSQL system, with SQLite and Python subprocess fallback for a quick local reproduction. Three silent failure classes are wrong business date, retry-created duplicates and stale output after late-arriving source records. Every initial task succeeds while independent data verification fails. An independent verifier checks exact records, totals, business dates, unique keys, unchanged source and unrelated partition, and idempotence after a second run. The agent may inspect, retrieve, propose a bounded patch or scoped refresh, run and verify. It may not run arbitrary commands or SQL. A person approves the exact plan before application. Approval binds run, configuration, source, database and patch; state changes invalidate it.

## Components

- `rescue/scenarios.py`: creates isolated, persisted case fixtures with at least 1,500 orders across three dates, including boundary times.
- `rescue/worker.py`: actual executable ETL worker; supports only the declared mapping, timezone and loading strategies.
- `rescue/storage.py`: SQLite quickstart and PostgreSQL per-run schema storage, selected by GBW_POSTGRES_DSN.
- `rescue/airflow.py`: actual DAG trigger and task status polling through Airflow REST API; separate execution backend from inference mode.
- `rescue/verify.py`: independent expected-result and invariants checks.
- `rescue/sie.py`: HTTP score and OpenAI-compatible chat adapter; no key logging, no silent offline fallback, bounded timeouts/retries and request metadata.
- `rescue/engine.py`: RescueService, approvals, bounded tool loop, offline diagnostic controller and audit records.
- `rescue/server.py`: localhost-only HTTP API, static files, background jobs and origin validation.
- `app.py`: CLI demo, serve, live, doctor and evidence export.
- `web/`: plain HTML/CSS/JS polished English operator dashboard with Korean quickstart documentation.
- `tests/`: behavior tests for real data, approval and SIE HTTP contract.
- `submission/`: copy-ready English form content, Korean steps, demo script, evidence and final bundle.

## Public Python interface

`RescueService(root: Path, executor=None)` owns only its supplied runtime root. All worker invocations use executor(case_dir) when supplied; default is a real subprocess.
`list_cases() -> list[dict]` returns id, title, description and failure_label.
`prepare(case_id: str, mode: str = 'offline') -> dict` creates a unique run and diagnoses it. It returns status `awaiting_approval`, `needs_review` or `error` with baseline, evidence, proposed_patch and approval_token when applicable.
`approve(run_id: str, approval_token: str) -> dict` validates the exact approval and live state, applies the patch, runs the worker twice and independently verifies results. Reusing a consumed token cannot mutate again.
`reject(run_id: str) -> dict` records rejection without changing the faulty config or database.
`get(run_id: str) -> dict` reads a run's current state.
`block_unsafe(run_id: str, action: str) -> dict` demonstrates rejection and unchanged data.

Run JSON includes `id`, `case_id`, `mode`, `status`, `created_at`, `elapsed_ms`, `baseline`, `proposal` (`changes`, `reason`, `evidence_ids`), `approval_token` (local only), `evidence`, `trace`, `verification`, `metrics`, `error`. Persist exportable run.json and audit.jsonl. Public export excludes approval tokens and secrets. Measurements are actual monotonic timings and observed case/check counts; do not infer model accuracy or cost savings.

## Acceptance

1. Three cases initially fail at least one correct-data check; process success alone is insufficient.
2. All three pass exact-data and preservation checks after approved correction and remain correct on replay.
3. Rejection, wrong/stale token, path escape, unknown tool and destructive action do not mutate the target.
4. Live mode requires a configured SIE key. Requests use `/v1/score/{model}` with stable item IDs and `/v1/chat/completions` with typed bounded tools. SIE failures are explicit; offline cannot be labelled live.
5. Each recovery needs evidence inspection and a meaningful SIE reranking call in live mode. Model chooses tools from returned observations; no case-name-to-answer shortcut in live mode.
6. Dashboard exposes scenario choice, inspect/diagnose, evidence, exact proposed change, approve/reject, checks, audit and JSON export. User sees offline/live mode and limits.
7. README begins Workflow / Input / Action / Proof, MIT licence and required republishing sentence are present.
8. Evidence is regenerated by actual execution. Supplied claims of 3/3 and nine tests are not treated as current verification.
9. One command launches the app on Windows; Docker configuration supports the same persistent local system. Deployment and live service credentials remain explicit completion dependencies.
10. Run real Airflow DAGs against isolated PostgreSQL tables; retain task state and DAG run ID for baseline and repaired executions. The dashboard visibly compares scheduler success and independent correctness. The live model must not receive case labels or injected fault IDs.

## Submission status

Official detailed brief states December 7 submission and December 20 final judging. Landing page conflicts. Do not claim an extension or final acceptance. Exact form fields and current acceptance require checking the registered user's submission page. User confirmed registration complete. No final form submission or communication to organizers has been requested.
