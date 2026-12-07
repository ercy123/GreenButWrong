# Submission readiness

The package has **actual live SIE, Airflow and PostgreSQL evidence for all three controlled cases**. Each passes nine final checks. The primary report records twelve successful provider requests: three score and nine chat calls. Source, video, PDF and measured evidence are included in the public repository. The project has not been submitted to the organizer.

| Requirement / deliverable | Evidence / current status |
| --- | --- |
| Running engineering system | Airflow 3.4.0 + PostgreSQL 17; `compose.yaml`, actual DAG run IDs in JSON |
| Three end-to-end cases | 3/3 verified through actual live SIE, Airflow and PostgreSQL; nine final checks per case in `evidence/live-airflow.json` |
| Real tool actions | Fixed Airflow REST trigger, actual ETL worker, persisted database writes |
| Independent proof | `rescue/verify.py`; exact rows and values, source and non-target preservation, replay |
| Human approval and audit | Bound proposal/state, single-use approval, explicit reject; JSONL audit locally |
| Destructive-action refusal | Saved refusal and matching before/after hashes |
| SIE required | Actual provider proof: 3 score + 9 chat requests, all HTTP 200; models, durations and available usage retained without credentials |
| SIE ablation | Completed 6/6 live investigations; catalog 3/3 and SIE 3/3, with no observed accuracy gain; `evidence/ablation.json` |
| Measured number | Actual controlled-case count, check count, rows, timings and task states |
| Public repository | [ercy123/GreenButWrong](https://github.com/ercy123/GreenButWrong), including source and measured evidence |
| License | MIT, `LICENSE` |
| README opening format | Workflow / Input / Action / Proof are the first four lines |
| Republish permission | Exact required sentence in README and submission copy |
| Demo material | Script, evidence PDF and labelled [replay of recorded live-SIE results](https://github.com/ercy123/GreenButWrong/blob/main/submission/GreenButWrong_Evidence_Walkthrough.mp4); no browser screen recording claimed |
| Registered participant | User confirmed already registered and participating solo |
| Submission deadline / form | Official sources conflict; **current acceptance and final fields unconfirmed** |
| Submitted receipt | **Not submitted** |

## Boundaries of the proof

The completed paired experiment used the same fixtures, seven runbooks, top-three document budget, model, tools and limits. Catalog order and SIE reranking each verified 3/3 cases. Mean diagnosis times were 18.81 s and 21.23 s; chat prompt-token totals were 29,951 and 30,077. The sample shows no accuracy gain or prompt-token saving. The catalog already places all three relevant runbooks in its first three positions. One run per case and variant is exploratory, and absent score-token usage prevents a total inference-cost comparison.

The incident injector knows which synthetic fault it creates. The live planner does not receive that label or the verifier's oracle results. Local deterministic mode is a reproducibility and engineering check, not AI.

The three incidents share the same fixed contract and target date. An isolated schema protects other experiments; the verifier also hashes non-target partitions within the same schema. There is no claim that the system can discover arbitrary production blast radius, repair every failure, prevent a local administrator from changing files, or roll back committed writes automatically.

The dashboard's HTTP flow is tested. Visual browser inspection was not completed after the user stopped computer control. The evidence report and video explain recorded live measurements; they are not a browser screen recording or a fresh inference session.

## Publication checklist

1. Confirm the organizer's current deadline, acceptance window and final submission page.
2. Put the public repository and recorded-evidence video URLs in the form. If that form requires a particular video host or a new screen recording, adapt to that confirmed requirement.
3. Use `SUBMISSION_EN.md` for the matching form fields and the existing registration for participant details.
4. Save the actual receipt after submission. No receipt exists yet.
