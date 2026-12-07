# GreenButWrong implementation and verification record

The user authorized the GreenButWrong Airflow project using their supplied BatchRescue reference documents. The written plan was implemented with an engine subagent, independent spec review and code-quality review.

- [x] Three real silent-data incidents, a fixed ETL worker and independent verifier.
- [x] SIE reranking and tool-calling planning without injected fault labels or oracle results.
- [x] Bound, single-use approval, cross-process locks and private connection-identity binding.
- [x] Actual Airflow 3.4.0 and PostgreSQL 17 execution, plus SQLite reproduction.
- [x] Local dashboard HTTP API, approval/rejection, audit and sanitized export.
- [x] Thirty-nine automated tests passing, including SIE HTTP contracts and approval boundaries.
- [x] Actual live SIE recovery: 3/3 controlled cases, 27 final checks, 12 successful provider requests.
- [x] Paired retrieval trial: catalog 3/3 and SIE 3/3; no demonstrated accuracy or token-saving gain.
- [x] English submission copy, Korean guide, PDF, narration and recorded-evidence video.
- [x] Rendered and visually inspected every PDF page and video scene.
- [x] Explicit archive allowlist, configured-key exclusion check, SHA-256 manifest and clean-directory Python 3.12 reproduction.
- [x] Public source and artifacts prepared for ercy123/GreenButWrong.
- [ ] Confirm the actual submission form, current acceptance window and any video-host restrictions.
- [ ] Complete the organizer form and retain an actual submission receipt.

Browser control was stopped by the user, so visual dashboard inspection and form interaction were not performed. HTTP flow was verified through actual Airflow and PostgreSQL. The video is a replay of recorded measurements, not a browser screen recording.

The live evaluation uses synthetic orders, one fixed contract and one target date. It does not claim general production reliability, arbitrary DAG onboarding, multi-date impact discovery or automatic rollback. Detailed measurements and limitations are in submission/EVALUATION.md and submission/READINESS.md.
