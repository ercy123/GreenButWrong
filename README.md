Workflow: Data engineers investigate and repair batch output that is wrong despite successful Airflow tasks.<br>
Input: Actual task states, source records and watermarks, ETL configuration, a data contract, and operational runbooks.<br>
Action: The agent proposes a bounded target-date repair; an operator approves the exact plan before execution.<br>
Proof: Independent checks verify exact records, revenue, preserved source and other dates, and identical output on replay.

# GreenButWrong

**All tasks passed. Yesterday's revenue is still wrong.**

GreenButWrong is an engineering-agent laboratory for silent data failures. It runs a real three-task Airflow DAG against PostgreSQL, investigates the observed data, and repairs one business-date partition after approval. A separate verifier decides whether the result is correct.

Built for **Infer-a-Thon / Track 2: Agentic Engineering**, as a solo project. All orders and incidents are synthetic. The task executions and database changes are real.

## What is already measured

The primary [live execution evidence](submission/evidence/live-airflow.json) records **3/3 controlled cases recovered through actual SIE inference, Airflow and PostgreSQL**, with **9 independent checks per case**. The three investigations made **12 successful provider requests: 3 score requests and 9 chat requests**, all recorded with HTTP 200 metadata. Each case includes actual baseline, recovery and idempotence-replay DAG run IDs, task states and timings. The destructive-action demonstration records unchanged configuration and database hashes.

The three recorded live runs took **37.32 s, 35.83 s and 27.99 s** of active execution respectively, including diagnosis, repair and replay. These are synthetic laboratory cases, not a production accuracy or latency estimate. [Deterministic rehearsal evidence](submission/evidence/rehearsal-airflow.json) and local HTTP fixtures remain separate reproducibility checks.

The bundled report and video replay the recorded evidence; they are not a browser screen recording or a fresh inference session. Browser visual inspection was not completed after computer control was stopped.

| Case | Green task, wrong output | Approved recovery | Independent proof |
| --- | --- | --- | --- |
| Business-date boundary | UTC selection produces 600 rows, but 209 IDs belong to the wrong business window | Use the contract's Asia/Seoul boundary; refresh the target date | Exact IDs, amounts and date window |
| Retry duplicates | 31 pre-existing rows are appended again; 631 rows instead of 600 | Replace only the target partition | No duplicate business keys; unchanged replay |
| Late source | 24 orders arrive after publication; output remains at 600 instead of 624 rows | Refresh the target date from the current source | Source-to-output equality and preserved unrelated dates |

## Run it on Windows

Prerequisites: Python 3.12+ and Docker Desktop with Linux containers running. The laboratory uses localhost ports **8765**, **18080**, and **55439**.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env  # only if .env does not exist
docker compose up -d --build
.\.venv\Scripts\python.exe app.py --doctor --airflow
.\start.cmd
```

Open **http://127.0.0.1:8765**. The first Docker build downloads Airflow and PostgreSQL; wait for the doctor to show a healthy scheduler and DAG processor. Open Airflow at **http://127.0.0.1:18080** with lab credentials `admin` / `greenbutwrong-demo`.

Select a case, investigate, inspect the proposal and approve it. The dashboard shows actual scheduler success alongside independent correctness before and after repair. Rejection leaves the data unchanged. Evidence can be exported as JSON.

For a quick Python + SQLite run without Docker:

```powershell
.\start-local.cmd
# Or run all three controlled cases from the terminal:
.\.venv\Scripts\python.exe app.py --demo
```

For Linux/macOS, use `.venv/bin/python` and run `python app.py --serve --airflow`. Ensure the container's Airflow user can write `runs/` and `infra/simple-auth.json`. Windows Docker Desktop is the integration environment verified for this package.

## Live SIE mode

Put your inference key in the local, git-ignored `.env`. Never put it in the browser or repository.

```dotenv
SIE_API_KEY=your_local_key
SIE_BASE_URL=https://api.superlinked.com
SIE_RERANK_MODEL=Qwen/Qwen3-Reranker-4B
SIE_CHAT_MODEL=Qwen/Qwen3.8-27B-FP8
```

Restart the application, then select **Live SIE agent**. Or:

```powershell
.\.venv\Scripts\python.exe app.py --live --airflow --case business_date
# It prints the precise plan and waits for your approval.
```

The same tool loop handles all cases. The planner sees observed source/output records, configuration, the contract and task execution evidence. It does not receive the injected case label or the verifier's expected results. After inspections, it writes an evidence-based query. SIE reranks competing runbooks, and only the top three reach the next planning step. The model proposes a bounded change with evidence citations; it cannot execute arbitrary SQL, shell commands or source edits.

Requests use `POST /v1/score/{model}` and `POST /v1/chat/completions`. Request metadata records model, endpoint, duration, HTTP status and provider-reported token usage, without the API key. Missing credentials, provider errors, unknown tools and insufficient evidence stop the run explicitly. There is no silent fallback to rehearsal.

See the [SIE API reference](https://superlinked.com/docs/reference/api), [scoring reference](https://superlinked.com/docs/score), and [serverless quickstart](https://superlinked.com/serverless/quickstart) for account setup and current model availability.

## Architecture

```mermaid
flowchart LR
  O[Operator] --> UI[Local dashboard / CLI]
  UI --> A[Evidence-driven tool loop]
  A --> R[SIE runbook reranking]
  R --> P[SIE planning model]
  P --> G[Exact-plan approval gate]
  G --> D[Fixed Airflow DAG]
  D --> DB[(Isolated PostgreSQL schema)]
  DB --> V[Independent fixed verifier]
  V --> E[Checks, replay proof and audit]
  E --> UI
```

`dags/greenbutwrong_orders.py` runs `snapshot_source -> load_partition -> publish_report`. Scheduler success is deliberately independent of semantic verification. The worker uses a fixed command and a fixed table schema. Every investigation gets an isolated `run_<uuid>` schema and local `runs/<uuid>/` directory.

The verifier independently derives expected records from source data and the contract using UTC interval selection and string-to-integer-cent parsing. The worker instead uses timezone conversion and `Decimal`. Verification checks exact IDs, integer cents, business dates, unique keys, daily revenue, exact row-set equality, source preservation, unrelated-partition preservation, and second-run idempotence. The planner has no tool for modifying verification code.

## Approval and limits

- Approval binds the run, exact proposal, source, contract, configuration, database state and private connection identity. A changed state invalidates it. Cross-process locking prevents a consumed approval from authorizing another recovery.
- Only contract-listed mapping/timezone/load-strategy changes and a refresh of the contract's target date are allowed. There is no general SQL or command tool.
- A failed repair check stops replay and marks the run for review. The project does **not** implement automatic rollback of an already committed, semantically incorrect partition.
- This is a single-machine laboratory, not a production security boundary against a local administrator or arbitrary concurrent database writers. The bundled credentials are for the isolated localhost demo only.
- Input is synthetic CSV into one fixed relational schema. It does not discover arbitrary DAGs, production data contracts or unknown failure classes. The chosen date is supplied by the laboratory contract; multi-date impact discovery is future work.
- Local runs persist for inspection. Stop the lab with `docker compose down`; this retains volumes. The project never automatically deletes unrelated Docker resources.

## Reproduce the evidence

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py --live --airflow
.\.venv\Scripts\python.exe app.py --demo --airflow
.\.venv\Scripts\python.exe app.py --export RUN_ID
```

`--demo` explicitly preapproves the known synthetic laboratory scope. In the dashboard and normal `--live` CLI, approval is interactive. `--approve-lab` is available only when you intentionally want an unattended synthetic live-inference experiment.

The JSON report is the source of measured claims. It distinguishes executor (`airflow` or Python), storage (PostgreSQL or SQLite), inference mode, and actual provider verification. Do not relabel an offline report as live.

For a paired live-SIE reranking experiment, run:

```powershell
.\.venv\Scripts\python.exe scripts/ablate.py --airflow --approve-lab --repeats 1
```

This makes six live investigations (three cases in each variant), consumes provider credits, and preapproves only the synthetic laboratory repairs. The catalog and SIE-order variants use the same source fixture, seven candidate runbooks, top-three document budget, planner model, tools and limits. Execution order alternates. Results, failures and provider-reported tokens are saved to [ablation.json](submission/evidence/ablation.json); absent usage remains null. One paired run is exploratory, not a statistically reliable performance claim.

The completed paired live experiment recorded:

| Variant | Verified cases | Mean diagnosis time | Chat prompt tokens across three cases | Provider requests |
| --- | --- | --- | --- | --- |
| Catalog-order top three | 3/3 | 18.81 s | 29,951 | 9 |
| SIE-reranked top three | 3/3 | 21.23 s | 30,077 | 12 |

This sample shows **no accuracy gain or prompt-token saving from reranking**. The catalog's first three runbooks already cover the three controlled cases. The score endpoint did not report token usage, so the token column measures chat prompts only, not total inference cost. There was one run per case and variant; these results do not establish a general performance difference.

To regenerate the report and optional narrated evidence video on Windows, install `requirements-materials.txt`, then run `python scripts/build_materials.py`, `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/narrate.ps1`, and `python scripts/render_video.py` (requires ffmpeg and an English Windows speech voice). The PowerShell policy applies only to that child process. Use the live JSON as the primary measured source; keep the output labelled as a replay of recorded evidence.

## Submission materials

- [English form copy](submission/SUBMISSION_EN.md)
- [Korean launch and submission guide](submission/START_HERE_KO.md)
- [Live demonstration script](submission/DEMO_SCRIPT.md)
- [Readiness and evidence map](submission/READINESS.md)
- [Measured live SIE / Airflow / PostgreSQL evidence](submission/evidence/live-airflow.json)
- [Paired live retrieval experiment](submission/evidence/ablation.json)
- [Separate deterministic rehearsal evidence](submission/evidence/rehearsal-airflow.json)
- [Evidence report](submission/GreenButWrong_Evidence.pdf)
- [Recorded-evidence walkthrough video](submission/GreenButWrong_Evidence_Walkthrough.mp4)

Public source: [ercy123/GreenButWrong](https://github.com/ercy123/GreenButWrong). The [video file](https://github.com/ercy123/GreenButWrong/blob/main/submission/GreenButWrong_Evidence_Walkthrough.mp4), report and evidence are included in this repository. The video is a replay of recorded live-provider evidence. No organizer submission receipt exists yet.

The official [detailed brief](https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8/edit) and [event landing page](https://spaces.geekroom.co.in/hackathons/infer-a-thon-superlinked) contain conflicting dates. The brief says December 7; current acceptance and the exact submission form must be confirmed in the participant's organizer notice. This package does not claim a deadline extension or successful submission.

## License

MIT; see [LICENSE](LICENSE).

Superlinked has permission to republish this project as an example.
