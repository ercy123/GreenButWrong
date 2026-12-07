import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest
from unittest.mock import patch

from rescue.sie import SIEClient, SIEError


class SIEContractTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.accept_headers = []
        self.response = {}
        self.status = 200
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append((self.path, body, self.headers.get("Authorization")))
                accept = self.headers.get("Accept")
                owner.accept_headers.append(accept)
                json_requested = accept == "application/json"
                payload = json.dumps(owner.response).encode() if json_requested else b"\x81\xa6scores\x90"
                self.send_response(owner.status)
                self.send_header("Content-Type", "application/json" if json_requested else "application/msgpack")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = SIEClient(api_key="private-test-token",
                                base_url=f"http://127.0.0.1:{self.server.server_port}")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_reranker_uses_document_ids_and_restores_original_content(self):
        self.response = {"scores": [{"item_id": "b", "score": 0.9, "rank": 1},
                                     {"item_id": "a", "score": 0.2, "rank": 2}],
                         "usage": {"total_tokens": 11}}
        result = self.client.rerank("boundary mismatch", [{"id": "a", "text": "money"},
                                                           {"id": "b", "text": "timezone"}])
        self.assertEqual([item["id"] for item in result], ["b", "a"])
        self.assertEqual(result[0]["text"], "timezone")
        path, body, auth = self.requests[0]
        self.assertEqual(path, "/v1/score/Qwen/Qwen3-Reranker-4B")
        self.assertEqual(body, {"query": {"text": "boundary mismatch"}, "items": [
            {"id": "a", "text": "money"}, {"id": "b", "text": "timezone"}]})
        self.assertEqual(auth, "Bearer private-test-token")
        self.assertEqual(self.accept_headers, ["application/json"])
        self.assertNotIn("private-test-token", json.dumps(self.client.telemetry))

    def test_reranker_rejects_missing_duplicate_and_untrusted_ids(self):
        for identifiers in (["a"], ["a", "a"], ["a", "evil"]):
            with self.subTest(identifiers=identifiers):
                self.response = {"scores": [{"item_id": item, "score": 1, "rank": n + 1}
                                             for n, item in enumerate(identifiers)]}
                with self.assertRaises(SIEError):
                    self.client.rerank("q", [{"id": "a", "text": "a"}, {"id": "b", "text": "b"}])

    def test_http_error_does_not_echo_secret_or_provider_body(self):
        self.status = 401
        self.response = {"error": "private-test-token accidental echo"}
        with self.assertRaises(SIEError) as ctx:
            self.client.rerank("q", [{"id": "a", "text": "a"}])
        self.assertEqual(ctx.exception.code, "sie_http")
        self.assertNotIn("private-test-token", str(ctx.exception))

    def test_chat_decodes_typed_function_calls(self):
        self.response = {"choices": [{"message": {"role": "assistant", "content": None,
                         "tool_calls": [{"id": "call_1", "type": "function", "function": {
                             "name": "inspect_source", "arguments": "{}"}}]}}],
                         "usage": {"total_tokens": 10}}
        result = self.client.chat([{"role": "user", "content": "Inspect actual evidence"}], [])
        self.assertEqual(result["tool_calls"][0]["arguments"], {})
        self.assertEqual(result["tool_calls"][0]["name"], "inspect_source")
        path, body, _ = self.requests[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(self.accept_headers, ["application/json"])
        self.assertEqual(body["model"], "Qwen/Qwen3.8-27B-FP8")
        self.assertEqual(body["tool_choice"], "auto")
        self.assertEqual(body["temperature"], 0)
        self.assertIn("max_completion_tokens", body)

    def test_chat_rejects_malformed_arguments_and_missing_choices(self):
        for response in ({}, {"choices": [{"message": {"tool_calls": [
                {"id": "x", "type": "function", "function": {"name": "inspect_source", "arguments": "[]"}}]}}]}):
            with self.subTest(response=response):
                self.response = response
                with self.assertRaises(SIEError):
                    self.client.chat([], [])

    def test_invalid_service_origins_fail_before_network_access(self):
        for origin in ("https://", "http://remote.invalid", "https://user:pass@example.com", "https://example.com/path"):
            with self.subTest(origin=origin):
                with self.assertRaises(SIEError) as error:
                    SIEClient(api_key="test", base_url=origin)
                self.assertEqual(error.exception.code, "sie_configuration")

    def test_timeout_can_allow_cold_starts_but_is_bounded(self):
        with patch.dict(os.environ, {"SIE_TIMEOUT_SECONDS": "120"}):
            self.assertEqual(SIEClient(api_key="test", base_url=self.client.base_url).timeout, 120)
        for value in ("nonsense", "0", "181", "nan", "inf"):
            with self.subTest(value=value), patch.dict(os.environ, {"SIE_TIMEOUT_SECONDS": value}):
                with self.assertRaises(SIEError) as error:
                    SIEClient(api_key="test", base_url=self.client.base_url)
                self.assertEqual(error.exception.code, "sie_configuration")


if __name__ == "__main__":
    unittest.main()
