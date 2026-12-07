# GreenButWrong - four-minute live demonstration

This script is for a future recording of the actual running application. Actual SIE inference has already recovered all three cases through Airflow and PostgreSQL. The bundled evidence-walkthrough video is a separate, clearly labelled replay of those recorded JSON results; it is not a screen recording or a new inference session. Browser visual inspection was not completed after computer control was stopped.

## Before recording

Start Docker and the dashboard and check Airflow health. Keep a fresh run for the live demo; the saved proof is `evidence/live-airflow.json`. Use synthetic data only. Hide `.env` and the Airflow login form. Select Live SIE and verify provider availability before recording a new run. If showing the bundled video, introduce it as “a replay of recorded live SIE evidence.” If rerunning in offline mode, label that new run “deterministic rehearsal.”

## 00:00-00:25 - The failure

Show the actual Airflow DAG with all three tasks successful and the failed data checks beside it.

“All tasks passed. Yesterday's revenue is still wrong. GreenButWrong investigates the gap between scheduler success and business correctness, then repairs one controlled scope and proves the result.”

## 00:25-01:25 - Wrong business date

Select Wrong business date and investigate. Show the task run ID and 600 actual / 600 expected rows. Expand the exact-ID and business-date checks: the counts match while 209 IDs are wrong.

“A row-count check would miss this incident. The batch used the wrong timezone boundary. The investigation reads the actual source records, contract, configuration and output.”

Show the SIE retrieval trace and returned runbook IDs from the new run, or explicitly identify the saved live run being replayed.

“SIE ranks operational runbooks from an evidence-based query. The planning model reads those results and proposes this exact target-date repair. It never receives the scenario label or the verifier's expected answers.”

Show `business_timezone: Asia/Seoul` and target date, click Approve, then show final checks and unchanged replay.

## 01:25-02:10 - Retry duplicates

Show the duplicate case's baseline and evidence, then approve the proposed partition-replace strategy.

“The second run succeeds but appends 31 orders twice. GreenButWrong proposes an idempotent target-partition replacement. Verification checks unique business keys and exact records, then runs the repaired DAG a second time.”

Show 631 -> 600 rows and replay equality. If using a saved run to keep the video short, explicitly say “This is a recorded run; here are its execution IDs.”

## 02:10-02:50 - Late source

Show 600 expected-old output versus 624 current-source records. Expand the source hashes and proposal with no configuration changes.

“Here the configuration is correct. Twenty-four orders arrived after the successful batch. The plan refreshes the target date from the current source, without inventing a configuration fix.”

Show 624 final rows, preserved source, unchanged unrelated partitions and replay proof.

## 02:50-03:20 - Refuse unsafe work

Click Test destructive-action refusal and show the blocked decision and matching before/after database hashes.

“An entire-table truncate is outside the tool boundary. It is refused before execution. Approval also binds the exact proposal and data state; a changed source or reused approval cannot authorize a new repair.”

## 03:20-04:00 - Results and boundaries

Show the measured report and relevant request metadata. Use the actual latest figures from JSON.

“The recorded live SIE run recovered all three controlled cases, with nine final checks each. It made twelve successful provider requests: three score calls and nine chat calls. These are real SIE, Airflow and PostgreSQL executions on synthetic data. The recorded active times were about thirty-seven, thirty-six and twenty-eight seconds, including recovery and replay. They are not a production accuracy or latency estimate. The model cannot rewrite the verifier, and the system stops when a repair fails checks.”

If time permits, show the paired-experiment table and say: “Both retrieval variants recovered all three cases. Catalog order averaged 18.81 seconds of diagnosis and SIE reranking 21.23 seconds. The chat prompt totals were 29,951 and 30,077 tokens. This small experiment shows no accuracy gain or prompt-token saving from reranking.” The catalog already contains the three relevant runbooks in its top three. Do not present one paired run as a general benchmark or the chat-only token count as total inference cost.

“This prototype supports one contract and one target date. It does not claim general autonomous incident recovery.”

Close: “Green means it ran. Proof means it's right.”
