from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Iterator


class APIError(Exception):
    pass


class Client:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float | None = 0.2,
        max_tokens: int = 0,
        timeout: int = 300,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

    def _payload(self, messages, tools, stream: bool) -> dict:
        payload = {"model": self.model, "messages": messages, "stream": stream}
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        if self.max_tokens:
            payload["max_tokens"] = self.max_tokens
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return payload

    def _request(self, payload: dict, stream: bool):
        url = f"{self.base_url}/chat/completions"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "text/event-stream" if stream else "application/json")
        if self.api_key:
            req.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            return urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:2000]
            raise APIError(f"HTTP {exc.code}: {body}") from None
        except urllib.error.URLError as exc:
            raise APIError(f"connection failed: {exc.reason}") from None

    def chat(self, messages, tools) -> tuple[dict, str | None]:
        resp = self._request(self._payload(messages, tools, False), False)
        with resp:
            raw = resp.read()
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            raise APIError(f"invalid JSON response: {raw[:500]!r}") from None
        if not isinstance(obj, dict):
            raise APIError("response was not a JSON object")
        if obj.get("error"):
            raise APIError(str(obj["error"]))
        choices = obj.get("choices") or []
        if not choices:
            raise APIError("response contained no choices")
        return choices[0].get("message", {}), choices[0].get("finish_reason")

    def list_models(self) -> list[str]:
        url = f"{self.base_url}/models"
        request = urllib.request.Request(url, method="GET")
        request.add_header("Accept", "application/json")
        if self.api_key:
            request.add_header("Authorization", f"Bearer {self.api_key}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:1000]
            detail = body.strip() or str(exc.reason)
            if exc.code in (401, 403):
                raise APIError(
                    f"HTTP {exc.code} — key rejected or model not enabled ({detail})"
                ) from None
            raise APIError(f"HTTP {exc.code}: {detail}") from None
        except urllib.error.URLError as exc:
            raise APIError(f"connection failed: {exc.reason}") from None
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            raise APIError(f"invalid JSON response: {raw[:300]!r}") from None
        if isinstance(obj, dict) and obj.get("error"):
            raise APIError(str(obj["error"]))
        items = obj.get("data") if isinstance(obj, dict) else obj
        models = []
        for item in items or []:
            if isinstance(item, dict):
                model_id = item.get("id") or item.get("name")
                if model_id:
                    models.append(str(model_id))
            elif isinstance(item, str):
                models.append(item)
        return sorted(set(models))

    def chat_stream(self, messages, tools) -> Iterator[dict]:
        resp = self._request(self._payload(messages, tools, True), True)
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_calls: dict[int, dict] = {}
        finish = None

        with resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if isinstance(obj, dict) and obj.get("error"):
                    raise APIError(str(obj["error"]))
                if not isinstance(obj, dict):
                    continue
                choices = obj.get("choices") or []
                if not choices:
                    continue
                choice = choices[0]
                finish = choice.get("finish_reason") or finish
                delta = choice.get("delta") or {}

                reasoning = delta.get("reasoning_content") or delta.get("reasoning")
                if isinstance(reasoning, str) and reasoning:
                    reasoning_parts.append(reasoning)
                    yield {"type": "reasoning", "text": reasoning}

                text = delta.get("content")
                if text:
                    content_parts.append(text)
                    yield {"type": "text", "text": text}

                for tc in delta.get("tool_calls") or []:
                    idx = tc.get("index", 0)
                    slot = tool_calls.setdefault(
                        idx,
                        {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                    )
                    if tc.get("id"):
                        slot["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        slot["function"]["name"] = fn["name"]
                    if fn.get("arguments"):
                        slot["function"]["arguments"] += fn["arguments"]

        message: dict = {"role": "assistant", "content": "".join(content_parts) or None}
        if reasoning_parts:
            message["reasoning_content"] = "".join(reasoning_parts)
        if tool_calls:
            message["tool_calls"] = [tool_calls[i] for i in sorted(tool_calls)]
        yield {"type": "done", "message": message, "finish_reason": finish}
