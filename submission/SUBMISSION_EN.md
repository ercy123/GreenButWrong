# GreenButWrong - copy-ready submission content

Use the blocks matching the actual form. The live results below are supported by `evidence/live-airflow.json`. Source, video, report and measured evidence are provided at https://github.com/ercy123/GreenButWrong. No organizer submission receipt exists yet.

## Project name

GreenButWrong

## Team / track

GreenButWrong / Solo participant / Track 2: Agentic Engineering

## Tagline

All tasks passed. Yesterday's revenue is still wrong.

## One-sentence description

An engineering agent that investigates incorrect data behind successful Airflow tasks, proposes a precise repair, executes it after approval, and proves the result with independent checks.

## Short description

GreenButWrong targets silent data failures: a batch is green while the business result is wrong. It inspects a running Airflow and PostgreSQL laboratory, reads source data and operational evidence, and proposes a repair restricted to one business date. SIE ranks relevant runbooks and uses tool-calling inference to plan the recovery. An operator approves the exact scope before execution. A fixed verifier checks exact records, revenue, untouched dates and repeatability. Actual live SIE inference recovered all three controlled cases through Airflow and PostgreSQL, with nine passing checks per case and twelve successful score/chat requests.

## Problem and user

Data engineers cannot treat a successful task state as proof of correct business data. A timezone boundary can select the wrong orders, a retry can duplicate revenue, and late-arriving source records can make a published report stale. Investigating these problems requires connecting task execution, configuration, source timing, data contracts and actual output. GreenButWrong brings that investigation into a controlled recovery workflow with a visible approval boundary and independent evidence of correctness.

## What the project does

The operator selects a reproducible incident in a synthetic order pipeline. A real three-task Airflow DAG writes to an isolated PostgreSQL schema and reports success. Independent checks expose the incorrect result. The investigation loop reads observed source records and watermarks, the ETL configuration, the contract and output data. In live mode, the model selects tools, submits an evidence-based retrieval query, reads SIE-ranked runbooks, and proposes the smallest supported repair. The approved change runs through the same Airflow DAG. Fixed checks verify the target partition, preserved source and unrelated dates, followed by a second execution proving idempotence. Unsafe actions are refused and recorded with unchanged hashes.

## Use of SIE

The implementation uses the real SIE score and chat APIs. `Qwen/Qwen3-Reranker-4B` ranks competing runbooks after evidence inspection. The top three results feed a bounded tool-calling planner configured as `Qwen/Qwen3.8-27B-FP8`. Evidence IDs connect retrieval to the final proposal. The planner receives observations, not scenario labels or the independent verifier's expected answers. Authentication failures, unknown tools and incomplete plans stop explicitly. The primary live report records three score and nine chat requests, all successful, with endpoint, model, duration, HTTP status and available provider token usage. Credentials are excluded from the saved evidence. Local HTTP fixtures remain separate contract tests.

## Actual measured result

Three controlled cases recover successfully using actual live SIE inference, Airflow and PostgreSQL. Each case has nine passing final checks and includes a separate idempotence replay. Before recovery, every DAG task reports success while exact-data verification fails. The wrong-date example has the expected row count but 209 incorrect IDs, showing why row counts alone are insufficient. The retry example repairs 631 rows to 600; the late-source example updates 600 rows to 624. Recorded active execution times, including diagnosis, recovery and replay, are 37.32, 35.83 and 27.99 seconds respectively. The unsafe-action demonstration leaves database and configuration hashes unchanged. These are synthetic controlled-case results, not a production accuracy or latency estimate.

A separate paired live experiment completed six investigations using the same fixtures, seven runbooks, three-document context budget, model, tools and limits. Both catalog-order and SIE-reranked retrieval recovered 3/3 cases. Mean diagnosis time was 18.81 seconds for catalog order and 21.23 seconds for SIE reranking. Chat prompt-token totals were 29,951 and 30,077 respectively. This sample shows no accuracy gain or prompt-token saving from reranking. The catalog's first three runbooks already cover these cases, and one run per case and variant is not a general benchmark. Score-token usage was not returned, so these token figures do not measure total inference cost. Full measurements are in `evidence/ablation.json`.

## Safety and limitations

The project allows only a fixed target-partition refresh and contract-supported configuration changes. Approval is tied to the exact proposal, observed state and database connection; it is single-use across service processes. The model cannot execute arbitrary SQL, shell commands, edit the source, or modify the verifier. Failed verification stops further execution and requires review. The prototype has no automatic rollback, arbitrary-DAG onboarding or multi-date impact discovery. All incidents and orders are synthetic. The bundled report and video replay recorded live measurements; they are not a browser screen recording or a new inference session. Browser visual inspection was not completed after computer control was stopped.

## Technical stack

Python 3.12+, Apache Airflow 3.4.0, PostgreSQL 17, SIE score/chat APIs, HTML/CSS/JavaScript, Docker Compose, unittest. A Python/SQLite mode supports a quick reproduction without Docker.

## Why this project

The project reflects practical batch-operations experience: whether code ran and whether the data is right are different questions. The focus is completing the loop from investigation to an approved, bounded action and independently verified data, rather than producing a plausible explanation alone.

## Publication and submission links

- Repository: https://github.com/ercy123/GreenButWrong
- Demo: https://github.com/ercy123/GreenButWrong/blob/main/submission/GreenButWrong_Evidence_Walkthrough.mp4 — replay of recorded live evidence.
- Live app: optional; the current app is local and uses an isolated Docker laboratory.
- Participant identity/contact: use the information from the existing registration.

The project has not been submitted to the organizer. Confirm the current form and acceptance window before claiming completion.

## Republish permission

Superlinked has permission to republish this project as an example.
