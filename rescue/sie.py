"""Bounded SIE HTTP adapter. Test stubs validate contracts, not live service access."""

import json
import math
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


class SIEError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class SIEClient:
    def __init__(self, api_key=None, base_url=None, rerank_model=None, chat_model=None, timeout=None):
        self._api_key = api_key if api_key is not None else os.environ.get("SIE_API_KEY", "")
        if not self._api_key or not self._api_key.strip():
            raise SIEError("sie_configuration", "Live inference requires SIE_API_KEY. No offline fallback was used.")
        self.base_url = (base_url or os.environ.get("SIE_BASE_URL", "https://api.superlinked.com")).rstrip("/")
        parsed = urlparse(self.base_url)
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
            raise SIEError("sie_configuration", "SIE_BASE_URL must be a service origin without credentials, path, or query")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")):
            raise SIEError("sie_configuration", "SIE uses HTTPS; HTTP is allowed only for local contract tests")
        self.endpoint_kind = "local_http_fixture" if parsed.hostname in ("127.0.0.1", "localhost", "::1") else "remote_https"
        self.rerank_model = rerank_model or os.environ.get("SIE_RERANK_MODEL", "Qwen/Qwen3-Reranker-4B")
        self.chat_model = chat_model or os.environ.get("SIE_CHAT_MODEL", "Qwen/Qwen3.8-27B-FP8")
        for model in (self.rerank_model, self.chat_model):
            if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9_./-]{1,160}", model) or ".." in model:
                raise SIEError("sie_configuration", "Invalid SIE model identifier")
        try:
            configured_timeout = float(timeout if timeout is not None else os.environ.get("SIE_TIMEOUT_SECONDS", "90"))
        except (TypeError, ValueError):
            raise SIEError("sie_configuration", "SIE_TIMEOUT_SECONDS must be a number from 1 to 180") from None
        if not math.isfinite(configured_timeout) or not 1 <= configured_timeout <= 180:
            raise SIEError("sie_configuration", "SIE_TIMEOUT_SECONDS must be a number from 1 to 180")
        self.timeout = configured_timeout
        self.telemetry = []
        self._opener = build_opener(_NoRedirect())

    def _post(self, endpoint, body, model):
        start = time.monotonic()
        meta = {"endpoint": endpoint, "model": model, "status": "error"}
        try:
            request = Request(self.base_url + endpoint, data=json.dumps(body).encode("utf-8"), method="POST",
                              headers={"Authorization": "Bearer " + self._api_key, "Content-Type": "application/json",
                                       "Accept": "application/json"})
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(1_048_577)
                meta["http_status"] = response.status
                if len(raw) > 1_048_576:
                    raise SIEError("sie_response", "SIE response exceeded the size limit")
            try:
                result = json.loads(raw)
            except (ValueError, UnicodeDecodeError):
                raise SIEError("sie_response", "SIE returned invalid JSON") from None
            if not isinstance(result, dict):
                raise SIEError("sie_response", "SIE response must be an object")
            usage = result.get("usage", {})
            if isinstance(usage, dict):
                meta["usage"] = {key: value for key, value in usage.items()
                                 if key in ("prompt_tokens", "completion_tokens", "total_tokens")
                                 and type(value) is int and value >= 0}
            meta["status"] = "ok"
            return result
        except HTTPError as exc:
            meta["http_status"] = exc.code
            code = exc.code
            exc.close()
            raise SIEError("sie_http", f"SIE request failed with HTTP {code}; response body was not retained") from None
        except (URLError, TimeoutError, OSError):
            raise SIEError("sie_transport", "SIE request failed or timed out; no offline fallback was used") from None
        finally:
            meta["elapsed_ms"] = round((time.monotonic() - start) * 1000, 2)
            self.telemetry.append(meta)

    def rerank(self, query, items):
        if not isinstance(query, str) or not 1 <= len(query) <= 2000:
            raise SIEError("sie_input", "Rerank query must contain 1 to 2000 characters")
        if not isinstance(items, list) or not 1 <= len(items) <= 30:
            raise SIEError("sie_input", "Rerank candidates must contain 1 to 30 documents")
        trusted = {}
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("text"), str):
                raise SIEError("sie_input", "Each candidate requires a stable ID and text")
            if item["id"] in trusted:
                raise SIEError("sie_input", "Rerank candidate IDs must be unique")
            trusted[item["id"]] = item["text"]
        payload = {"query": {"text": query}, "items": [{"id": key, "text": value} for key, value in trusted.items()]}
        result = self._post("/v1/score/" + quote(self.rerank_model, safe="/"), payload, self.rerank_model)
        scores = result.get("scores")
        if not isinstance(scores, list) or len(scores) != len(trusted):
            raise SIEError("sie_response", "SIE scores must include each trusted candidate exactly once")
        ranked = []
        seen = set()
        ranks = set()
        for item in scores:
            if not isinstance(item, dict):
                raise SIEError("sie_response", "Malformed SIE score item")
            identifier, score, rank = item.get("item_id"), item.get("score"), item.get("rank")
            if not isinstance(identifier, str) or identifier not in trusted or identifier in seen:
                raise SIEError("sie_response", "SIE returned a missing, duplicate, or untrusted document ID")
            if type(score) not in (int, float) or not math.isfinite(score) or type(rank) is not int or rank < 0 or rank in ranks:
                raise SIEError("sie_response", "SIE returned invalid scores or ranks")
            seen.add(identifier)
            ranks.add(rank)
            ranked.append({"id": identifier, "text": trusted[identifier], "score": score, "rank": rank})
        return sorted(ranked, key=lambda item: item["rank"])

    def chat(self, messages, tools):
        body = {"model": self.chat_model, "messages": messages, "tools": tools, "tool_choice": "auto",
                "temperature": 0, "max_completion_tokens": 1600}
        result = self._post("/v1/chat/completions", body, self.chat_model)
        choices = result.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise SIEError("sie_response", "SIE chat response has no valid choices")
        message = choices[0].get("message")
        if not isinstance(message, dict) or message.get("content") is not None and not isinstance(message.get("content"), str):
            raise SIEError("sie_response", "SIE chat response has no valid assistant message")
        calls = message.get("tool_calls", [])
        if not isinstance(calls, list) or len(calls) > 8:
            raise SIEError("sie_response", "SIE tool call count exceeded the bounded limit")
        decoded, normalized, seen = [], [], set()
        for call in calls:
            if not isinstance(call, dict) or call.get("type") != "function" or not isinstance(call.get("function"), dict):
                raise SIEError("sie_response", "SIE emitted a malformed function call")
            function = call["function"]
            call_id, name, arguments = call.get("id"), function.get("name"), function.get("arguments")
            if not isinstance(call_id, str) or not 1 <= len(call_id) <= 128 or call_id in seen:
                raise SIEError("sie_response", "SIE tool call IDs must be unique")
            if not isinstance(name, str) or not re.fullmatch(r"[a-z_]{1,64}", name):
                raise SIEError("sie_response", "SIE emitted an invalid function name")
            if not isinstance(arguments, str) or len(arguments) > 16000:
                raise SIEError("sie_response", "SIE tool arguments exceeded the size limit")
            try:
                parsed = json.loads(arguments)
            except ValueError:
                raise SIEError("sie_response", "SIE tool arguments were not valid JSON") from None
            if not isinstance(parsed, dict):
                raise SIEError("sie_response", "SIE tool arguments must be a JSON object")
            seen.add(call_id)
            decoded.append({"id": call_id, "name": name, "arguments": parsed})
            normalized.append({"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}})
        return {"content": message.get("content"), "tool_calls": decoded,
                "message": {"role": "assistant", "content": message.get("content"), "tool_calls": normalized}}
