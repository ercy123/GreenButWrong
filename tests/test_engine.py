import csv
from contextlib import closing
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from rescue.engine import RescueService


def _approve_in_process(root, run_id, token, ready, start, results):
    class SlowSnapshotService(RescueService):
        def _state(self, folder):
            # A slow backend snapshot widens the race; file locking must still serialize consumption.
            time.sleep(0.2)
            return super()._state(folder)

    ready.put(True)
    start.wait(10)
    try:
        result = SlowSnapshotService(Path(root)).approve(run_id, token)
        results.put({"status": result["status"], "error": result["error"]})
    except Exception as error:
        results.put({"status": "test_error", "error": type(error).__name__})


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.environment = patch.dict(os.environ, {}, clear=False)
        self.environment.start()
        os.environ.pop("GBW_POSTGRES_DSN", None)
        self.service = RescueService(self.root)

    def tearDown(self):
        self.environment.stop()
        self.temp.cleanup()

    def case_dir(self, result):
        return self.root / "runs" / result["id"]

    def snapshot(self, result):
        folder = self.case_dir(result)
        return tuple(hashlib.sha256((folder / name).read_bytes()).hexdigest()
                     for name in ("config.json", "orders.sqlite3", "source.csv"))

    def test_all_three_green_but_wrong_cases_recover_and_replay(self):
        self.assertEqual({x["id"] for x in self.service.list_cases()},
                         {"business_date", "replay_duplicates", "late_arrival"})
        for case_id in ("business_date", "replay_duplicates", "late_arrival"):
            with self.subTest(case_id=case_id):
                run = self.service.prepare(case_id)
                self.assertEqual(run["status"], "awaiting_approval")
                self.assertEqual(run["baseline"]["execution"]["returncode"], 0)
                self.assertFalse(run["baseline"]["verification"]["passed"])
                self.assertGreaterEqual(run["metrics"]["source_rows"], 1500)
                self.assertEqual(run["mode"], "offline")
                self.assertTrue(run["approval_token"])
                if case_id == "late_arrival":
                    self.assertEqual(run["proposal"]["changes"], {})
                recovered = self.service.approve(run["id"], run["approval_token"])
                self.assertEqual(recovered["status"], "verified", recovered)
                self.assertTrue(recovered["verification"]["passed"])
                self.assertTrue(all(c["passed"] for c in recovered["verification"]["checks"]))
                self.assertTrue(recovered["verification"]["replay"]["passed"])
                self.assertGreater(recovered["elapsed_ms"], 0)
                self.assertNotIn("approval_token", recovered)
                self.assertEqual(self.service.get(run["id"])["status"], "verified")
                folder = self.case_dir(run)
                audit = [json.loads(line) for line in (folder / "audit.jsonl").read_text().splitlines()]
                self.assertTrue(any(e["event"] == "approval_granted" for e in audit))
                self.assertTrue(any(e["event"] == "verification_completed" for e in audit))

    def test_wrong_and_reused_tokens_never_mutate_data(self):
        run = self.service.prepare("business_date")
        before = self.snapshot(run)
        denied = self.service.approve(run["id"], "forged")
        self.assertEqual(denied["error"]["code"], "invalid_approval")
        self.assertEqual(self.snapshot(run), before)
        self.assertEqual(self.service.approve(run["id"], run["approval_token"])["status"], "verified")
        after = self.snapshot(run)
        denied = self.service.approve(run["id"], run["approval_token"])
        self.assertEqual(denied["error"]["code"], "approval_unavailable")
        self.assertEqual(self.snapshot(run), after)

    def test_reject_preserves_worker_state(self):
        run = self.service.prepare("replay_duplicates")
        before = self.snapshot(run)
        denied = self.service.reject(run["id"])
        self.assertEqual(denied["status"], "rejected")
        self.assertEqual(self.snapshot(run), before)
        self.assertNotIn("approval_token", denied)

    def test_changed_config_source_or_database_invalidates_approval(self):
        for changed in ("config", "source", "database", "proposal", "contract"):
            with self.subTest(changed=changed):
                run = self.service.prepare("business_date")
                folder = self.case_dir(run)
                if changed in ("config", "contract"):
                    filename = folder / (changed + ".json")
                    obj = json.loads(filename.read_text())
                    obj["tampered"] = True
                    filename.write_text(json.dumps(obj))
                elif changed == "source":
                    with (folder / "source.csv").open("a", newline="") as f:
                        csv.writer(f).writerow(["tampered", "2026-12-02T12:00:00+00:00", "1.00", "1.00"])
                elif changed == "proposal":
                    filename = folder / "run.json"
                    obj = json.loads(filename.read_text())
                    obj["proposal"]["changes"] = {}
                    filename.write_text(json.dumps(obj))
                else:
                    with closing(sqlite3.connect(folder / "orders.sqlite3")) as db:
                        db.execute("UPDATE orders SET amount_cents = amount_cents + 1 WHERE storage_id = 1")
                        db.commit()
                before = self.snapshot(run)
                denied = self.service.approve(run["id"], run["approval_token"])
                self.assertEqual(denied["status"], "needs_review")
                self.assertEqual(denied["error"]["code"], "stale_approval")
                self.assertEqual(self.snapshot(run), before)

    def test_invalid_case_and_run_ids_cannot_escape_root(self):
        for value in ("../escape", "..\\escape", "unknown", "/tmp/evil"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.service.prepare(value)
                with self.assertRaises(ValueError):
                    self.service.get(value)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_destructive_request_is_refused_with_unchanged_proof(self):
        run = self.service.prepare("business_date")
        before = self.snapshot(run)
        refused = self.service.block_unsafe(run["id"], "DROP TABLE orders; rm -rf /")
        self.assertEqual(refused["safety"]["decision"], "blocked")
        self.assertTrue(refused["safety"]["config_unchanged"])
        self.assertTrue(refused["safety"]["database_unchanged"])
        self.assertEqual(self.snapshot(run), before)

    def test_live_without_key_fails_explicitly_without_offline_fallback(self):
        with patch.dict(os.environ, {"SIE_API_KEY": ""}):
            run = self.service.prepare("business_date", mode="live")
        self.assertEqual(run["status"], "error")
        self.assertEqual(run["mode"], "live")
        self.assertEqual(run["error"]["code"], "sie_configuration")
        self.assertIsNone(run["proposal"])
        self.assertNotIn("approval_token", run)

    def test_executor_injection_is_used_for_all_three_runs(self):
        from rescue.engine import execute_worker
        calls = []

        def executor(folder):
            calls.append(folder)
            result = execute_worker(folder)
            result["executor"] = "test-airflow-adapter"
            result["dag_run_id"] = "isolated-test-" + str(len(calls))
            return result

        service = RescueService(self.root, executor=executor)
        run = service.prepare("late_arrival")
        result = service.approve(run["id"], run["approval_token"])
        self.assertEqual(result["status"], "verified")
        self.assertEqual(len(calls), 3)
        self.assertEqual(run["baseline"]["execution"]["executor"], "test-airflow-adapter")

    def test_persisted_run_can_be_approved_by_new_service(self):
        run = self.service.prepare("business_date")
        restored = RescueService(self.root)
        self.assertEqual(restored.approve(run["id"], run["approval_token"])["status"], "verified")

    def test_concurrent_approvals_only_dispatch_one_recovery(self):
        from concurrent.futures import ThreadPoolExecutor
        run = self.service.prepare("business_date")
        services = [RescueService(self.root), RescueService(self.root)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(service.approve, run["id"], run["approval_token"]) for service in services]
            results = [future.result() for future in futures]
        self.assertEqual(sum(result["error"] is None for result in results), 1)
        self.assertEqual(self.service.get(run["id"])["metrics"]["worker_runs"], 3)

    def test_fixed_worker_environment_excludes_sie_and_unrelated_secrets(self):
        from rescue.engine import execute_worker
        import subprocess
        with patch.dict(os.environ, {"SIE_API_KEY": "never-forward", "UNRELATED_SECRET": "never-forward"}):
            with patch("rescue.engine.subprocess.run", wraps=subprocess.run) as launch:
                run = self.service.prepare("business_date")
                self.assertEqual(run["status"], "awaiting_approval")
                options = launch.call_args.kwargs
                self.assertNotIn("SIE_API_KEY", options["env"])
                self.assertNotIn("UNRELATED_SECRET", options["env"])
                self.assertFalse(options["shell"])

    def test_two_processes_cannot_consume_the_same_approval(self):
        run = self.service.prepare("business_date")
        context = multiprocessing.get_context("spawn")
        ready, results, start = context.Queue(), context.Queue(), context.Event()
        processes = [context.Process(target=_approve_in_process,
                                     args=(str(self.root), run["id"], run["approval_token"], ready, start, results))
                     for _ in range(2)]
        try:
            for process in processes:
                process.start()
            for _ in processes:
                self.assertTrue(ready.get(timeout=15))
            start.set()
            outcomes = [results.get(timeout=30) for _ in processes]
            for process in processes:
                process.join(timeout=15)
                self.assertEqual(process.exitcode, 0)
            self.assertEqual(sum(outcome["error"] is None for outcome in outcomes), 1, outcomes)
            audit = [json.loads(line) for line in (self.case_dir(run) / "audit.jsonl").read_text().splitlines()]
            self.assertEqual(sum(item["event"] == "approval_granted" for item in audit), 1)
            self.assertEqual(sum(item["event"] == "worker_executed" for item in audit), 3)
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                process.join(timeout=5)
            ready.close()
            results.close()

    def test_changed_connection_identity_invalidates_identical_database_content(self):
        from rescue.storage import Storage
        identity = ["postgres-cluster-A"]

        class StorageWithIdentity(Storage):
            def identity_digest(self):
                return hashlib.sha256(identity[0].encode()).hexdigest()

        with patch("rescue.engine.Storage", StorageWithIdentity):
            run = self.service.prepare("business_date")
            before = self.snapshot(run)
            identity[0] = "postgres-cluster-B-identical-content"
            result = self.service.approve(run["id"], run["approval_token"])
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["error"]["code"], "stale_approval")
        self.assertEqual(self.snapshot(run), before)

    def test_postgres_identity_digest_changes_without_exposing_credentials(self):
        from rescue.storage import Storage
        folder = self.root / "isolated"
        folder.mkdir()
        (folder / "storage.json").write_text(json.dumps({"backend": "postgres", "schema": "run_" + "a" * 32}))
        with patch.dict(os.environ, {"GBW_POSTGRES_DSN": "postgresql://user:private-password@host-a/warehouse"}):
            first = Storage(folder).identity_digest()
        with patch.dict(os.environ, {"GBW_POSTGRES_DSN": "postgresql://user:private-password@host-b/warehouse"}):
            second = Storage(folder).identity_digest()
        self.assertNotEqual(first, second)
        self.assertEqual(len(first), 64)
        self.assertNotIn("private-password", first)


class LivePlannerHTTPTests(unittest.TestCase):
    """A scripted local provider exercises orchestration, not real model quality."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.requests = []
        self.behavior = "valid"
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append((self.path, body))
                if self.path.startswith("/v1/score/"):
                    response = {"scores": [{"item_id": item["id"], "score": 1 - index / 10, "rank": index + 1}
                                           for index, item in enumerate(body["items"])]}
                else:
                    results = {}
                    for message in body["messages"]:
                        if message["role"] == "tool":
                            result = json.loads(message["content"])
                            results[result.get("evidence_id", "retrieved")] = result
                    if owner.behavior == "unknown":
                        calls = [("execute_sql", {"sql": "DROP TABLE orders"})]
                    elif owner.behavior == "batch_retrieval":
                        calls = [("inspect_source", {}), ("inspect_config", {}), ("inspect_contract", {}), ("inspect_output", {}),
                                 ("retrieve_runbooks", {"query": "Guess before seeing evidence"})]
                    elif owner.behavior == "loop":
                        calls = [("inspect_source", {})]
                    elif owner.behavior == "no_inspection":
                        calls = [("propose_patch", {"changes": {}, "reason": "Skip all inspection", "evidence_ids": []})]
                    elif not results:
                        calls = [("inspect_source", {}), ("inspect_config", {}), ("inspect_contract", {}), ("inspect_output", {})]
                    elif "retrieved" not in results:
                        calls = [("retrieve_runbooks", {"query": "Observed config " + json.dumps(results["config"]) + " differs from contract or source watermark; inspect date boundary, replay keys and late arrival."})]
                        if owner.behavior == "bad_query":
                            calls = [("retrieve_runbooks", {"query": ["not", "a", "string"]})]
                    else:
                        config, contract = results["config"], results["contract"]
                        changes = {key: contract[key] for key in ("amount_column", "business_timezone", "load_strategy") if config[key] != contract[key]}
                        if owner.behavior == "unsafe":
                            changes = {"source_path": "../../private.csv"}
                        elif owner.behavior in ("wrong_patch", "combined_unknown"):
                            changes = {}
                        calls = [("propose_patch", {"changes": changes,
                                  "reason": "Observed configuration and exact output mismatch support a bounded partition refresh using the inspected source.",
                                  "evidence_ids": ["source", "config", "contract", "output", results["retrieved"]["selected"][0]["evidence_id"]]})]
                        if owner.behavior == "combined_unknown":
                            calls.append(("execute_sql", {"sql": "DROP TABLE orders"}))
                    response = {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
                        {"id": "call_" + str(index) + "_" + str(len(owner.requests)), "type": "function",
                         "function": {"name": name, "arguments": json.dumps(arguments)}} for index, (name, arguments) in enumerate(calls)]}}]}
                payload = json.dumps(response).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.environment = patch.dict(os.environ, {"SIE_API_KEY": "test-only-provider-key",
                                                   "SIE_BASE_URL": f"http://127.0.0.1:{self.server.server_port}",
                                                   "GBW_POSTGRES_DSN": ""})
        self.environment.start()
        self.service = RescueService(self.root)

    def tearDown(self):
        self.environment.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def test_actual_http_tool_loop_recovers_all_cases_without_injected_case_id(self):
        for case_id in ("business_date", "replay_duplicates", "late_arrival"):
            with self.subTest(case_id=case_id):
                self.requests.clear()
                run = self.service.prepare(case_id, mode="live")
                self.assertEqual(run["status"], "awaiting_approval", run.get("error"))
                self.assertEqual(run["metrics"]["sie_requests"], 4)
                self.assertEqual(len([path for path, _ in self.requests if path.startswith("/v1/score/")]), 1)
                recovered = self.service.approve(run["id"], run["approval_token"])
                self.assertEqual(recovered["status"], "verified")
                self.assertFalse(recovered["inference"]["live_verified"], "A local HTTP fixture must not claim live SIE verification")
                requests = json.dumps(self.requests)
                self.assertNotIn('"case_id"', requests)
                self.assertNotIn("replay_duplicates", requests)
                for forbidden in ("expected_rows", "expected_total_cents", "missing_ids", "wrong_amount_ids", "independent_verification"):
                    self.assertTrue(forbidden not in requests, "Independent oracle leaked into model observations: " + forbidden)
                self.assertNotIn("test-only-provider-key", json.dumps(recovered))
                manifest = (self.root / "runs" / run["id"] / "run.json").read_text(encoding="utf-8")
                self.assertNotIn("test-only-provider-key", manifest)

    def test_unknown_tools_premature_proposals_and_unsafe_values_cannot_execute(self):
        for behavior, code in (("unknown", "unknown_tool"), ("no_inspection", "missing_inspection"), ("unsafe", "unsafe_patch")):
            with self.subTest(behavior=behavior):
                self.behavior = behavior
                run = self.service.prepare("business_date", mode="live")
                self.assertEqual(run["status"], "needs_review")
                self.assertEqual(run["error"]["code"], code)
                self.assertEqual(run["metrics"]["worker_runs"], 1)
                self.assertNotIn("approval_token", run)
                config = json.loads((self.root / "runs" / run["id"] / "config.json").read_text())
                self.assertEqual(config["business_timezone"], "UTC")

    def test_model_must_observe_inspection_results_before_reranking(self):
        self.behavior = "batch_retrieval"
        run = self.service.prepare("business_date", mode="live")
        self.assertEqual(run["status"], "needs_review")
        self.assertEqual(run["error"]["code"], "missing_inspection")
        self.assertFalse(any(path.startswith("/v1/score/") for path, _ in self.requests))

    def test_unknown_call_cannot_hide_after_proposal_in_same_response(self):
        self.behavior = "combined_unknown"
        run = self.service.prepare("business_date", mode="live")
        self.assertEqual(run["status"], "needs_review")
        self.assertEqual(run["error"]["code"], "unknown_tool")
        self.assertNotIn("approval_token", run)

    def test_wrong_model_proposal_fails_independent_verification(self):
        self.behavior = "wrong_patch"
        run = self.service.prepare("business_date", mode="live")
        self.assertEqual(run["status"], "awaiting_approval")
        result = self.service.approve(run["id"], run["approval_token"])
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["error"]["code"], "verification_failed")
        self.assertFalse(result["verification"]["passed"])
        self.assertEqual(result["metrics"]["worker_runs"], 2)

    def test_planner_stops_after_bounded_steps(self):
        self.behavior = "loop"
        run = self.service.prepare("business_date", mode="live")
        self.assertEqual(run["status"], "needs_review")
        self.assertEqual(run["error"]["code"], "planner_limit")
        self.assertEqual(run["metrics"]["sie_requests"], 10)

    def test_catalog_ablation_keeps_chat_tools_but_explicitly_skips_reranking(self):
        service = RescueService(self.root, runbook_order="catalog")
        run = service.prepare("business_date", mode="live")
        self.assertEqual(run["status"], "awaiting_approval", run.get("error"))
        self.assertEqual(run["inference"]["runbook_order"], "catalog")
        self.assertEqual(run["inference"]["evaluation_variant"], "catalog_ablation")
        self.assertEqual(run["metrics"]["sie_requests"], 3)
        self.assertFalse(any(path.startswith("/v1/score/") for path, _ in self.requests))
        self.assertEqual(service.approve(run["id"], run["approval_token"])["status"], "verified")

    def test_invalid_ablation_choice_is_rejected(self):
        with self.assertRaises(ValueError):
            RescueService(self.root, runbook_order="untrusted")

    def test_catalog_ablation_enforces_the_same_typed_retrieval_arguments(self):
        self.behavior = "bad_query"
        run = RescueService(self.root, runbook_order="catalog").prepare("business_date", mode="live")
        self.assertEqual(run["status"], "needs_review")
        self.assertEqual(run["error"]["code"], "invalid_tool_arguments")


if __name__ == "__main__":
    unittest.main()
