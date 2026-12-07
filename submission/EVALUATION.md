# Measured evaluation

## Live recovery

Source: [`evidence/live-airflow.json`](evidence/live-airflow.json).

All three controlled incidents were investigated by the actual SIE tool-calling model and recovered through real Airflow/PostgreSQL execution. Every baseline DAG succeeded while independent data checks failed. Each final result passed nine checks, including a real second-run replay.

| Incident | Final checks | Active end-to-end time | SIE requests |
| --- | ---: | ---: | ---: |
| Wrong business date | 9/9 | 37.32 s | 4 |
| Retry duplicates | 9/9 | 35.83 s | 4 |
| Late source | 9/9 | 27.99 s | 4 |

Each four-request investigation consists of three `Qwen/Qwen3.8-27B-FP8` chat requests and one `Qwen/Qwen3-Reranker-4B` scoring request. All twelve returned HTTP 200. Provider-reported chat usage totals 30,056 prompt tokens and 2,040 completion tokens across this main three-case run. Scoring usage did not include token counts, so those are not inferred. No dollar-cost estimate is derived from tokens.

Active time includes baseline execution, diagnosis, approved recovery and replay. The automated experiment explicitly preapproved only the known synthetic target-partition repairs; human waiting time is excluded. The interactive dashboard exposes the exact approval boundary.

## Paired catalog-order / SIE-order experiment

Source: [`evidence/ablation.json`](evidence/ablation.json). One paired trial per incident; six live investigations total. Execution order alternates across cases.

| Variant | Verified cases | Mean diagnosis time | Chat prompt tokens, total |
| --- | ---: | ---: | ---: |
| Catalog order | 3/3 | 18.81 s | 29,951 |
| SIE reranking | 3/3 | 21.23 s | 30,077 |

Both variants use the same source fixture per paired case, planning model, tool definitions, seven candidate documents and top-three document budget. Catalog order bypasses only the score request and is explicitly marked `catalog_ablation`. A run is not counted as recovered until the fixed verifier and actual replay pass.

**There is no observed recovery-accuracy gain in this small trial.** SIE ranked the scenario-relevant runbook first in all three scored runs, but the catalog's first three documents already contain all three required runbooks. The planner can also infer much of the fix from the observed configuration and contract. That makes this experiment a useful integration check and a weak test of retrieval necessity. The scored variant was slower in this single trial and used slightly more chat prompt tokens; no speed or token-saving claim is made.

Latency combines provider response variance and planner output length with reranking overhead. Temperature zero does not establish perfectly deterministic provider behavior. Three pairs cannot support a general statistical claim.

## What a stronger next experiment needs

Freeze a larger, realistic runbook corpus containing competing historical versions, expand incident dates and volumes, and define relevance labels before running retrieval. Randomize candidate order and repeat both variants with the same planning/tool limits. Report retrieval relevance separately from repair correctness, unsafe proposals, latency and provider-reported usage. Do not reorder documents after seeing outcomes to manufacture a favorable result.

## Other verification

- [`evidence/tests.json`](evidence/tests.json): automated engine, SIE-contract, HTTP and Airflow-adapter tests.
- [`evidence/http-smoke.json`](evidence/http-smoke.json): real HTTP API to Airflow to PostgreSQL to independent proof.
- [`evidence/rehearsal-airflow.json`](evidence/rehearsal-airflow.json): separately labelled deterministic reproduction.
- Refusal proof in the main run records matching configuration and database hashes before and after the denied request.

Synthetic data, one fixed contract and one target date. No claim of general production reliability, arbitrary DAG repair or automatic rollback.
