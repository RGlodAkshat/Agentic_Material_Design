"""Loopback-only Ollama adapter; canonical tool messages stay provider independent.

No ADC, cloud fallback, generated-code execution or model-driven endpoint changes.
"""
from __future__ import annotations

import json
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from .agent_llm import LOCAL_MODEL, GeminiProvider, config_value, model_options, resolve_model_selection, safe_error


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Ollama must reply directly on localhost; redirects are disabled")


def compact(value, *, depth=0):
    """Keep structured evidence, endpoints and extrema; label every omitted tail."""
    if isinstance(value, dict):
        return {key: compact(item, depth=depth+1) for key, item in value.items()}
    if isinstance(value, list):
        # Statistics already describe all recorded rows. Never pretend a sampled
        # array is a complete solver history or recompute an integral from it.
        if len(value) > 16 and all(isinstance(v, (float, int, type(None))) for v in value):
            return {"first": value[:4], "last": value[-4:], "original_length": len(value),
                    "omitted": True, "note": "Use returned full-row statistics or plot tools; this is not a complete history"}
        if len(value) > 30:
            return [*[compact(item, depth=depth+1) for item in value[:30]],
                    {"omitted_items": len(value)-30, "note": "Request a narrower result"}]
        return [compact(item, depth=depth+1) for item in value]
    if isinstance(value, str) and len(value) > 10000:
        return value[:4500]+"\n[Middle omitted for local context; do not infer missing data]\n"+value[-4500:]
    return value


def tool_schemas(declarations):
    return [{"type": "function", "function": {"name": d["name"], "description": d["description"],
        "parameters": d.get("parameters_json_schema", {"type": "object", "properties": {}, "additionalProperties": False})}}
        for d in declarations]


def local_messages(messages, system):
    result = [{"role": "system", "content": system}]
    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("Invalid canonical model message")
        text, calls = [], []
        for part in message.get("parts", []):
            if part.get("text"):
                text.append(part["text"])
            if "function_call" in part:
                call = part["function_call"]
                calls.append({"function": {"name": call["name"], "arguments": call.get("args", {})}})
            if "function_response" in part:
                response = part["function_response"]
                result.append({"role": "tool", "tool_name": response["name"],
                               "content": json.dumps(compact(response["response"]), allow_nan=False)})
        if text or calls:
            item = {"role": "assistant" if message.get("role") == "model" else "user", "content": "\n".join(text)}
            if calls:
                item["tool_calls"] = calls
            result.append(item)
    return result


class OllamaProvider:
    def __init__(self, root):
        self.root = root
        self._status = None
        self._checked = 0
        self._status_lock = threading.Lock()
        self._inference_lock = threading.Lock()

    def settings(self):
        base = config_value(self.root, "OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        url = urlsplit(base)
        if (url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1", "::1") or
                url.username or url.password or url.path or url.query or url.fragment):
            raise RuntimeError("OLLAMA_BASE_URL must be a loopback HTTP address without credentials or a path")
        model = config_value(self.root, "OLLAMA_MODEL", LOCAL_MODEL)
        if model != LOCAL_MODEL:
            raise RuntimeError("This adapter supports the pinned qwen3.5:4b-q4_K_M model")
        try:
            context = int(config_value(self.root, "OLLAMA_CONTEXT_LENGTH", "16384"))
            timeout = float(config_value(self.root, "OLLAMA_TIMEOUT_SECONDS", "180"))
        except ValueError:
            raise RuntimeError("Ollama context and timeout must be numeric") from None
        if not 8192 <= context <= 32768 or not 10 <= timeout <= 300:
            raise RuntimeError("Use 8192–32768 local context tokens and a 10–300 second timeout")
        return {"base_url": base, "model": model, "context": context, "timeout": timeout}

    def _request(self, route, body=None, *, timeout=2):
        settings = self.settings()
        payload = None if body is None else json.dumps(body, allow_nan=False).encode()
        request = Request(settings["base_url"]+route, data=payload, headers={"Content-Type": "application/json"})
        try:
            # Never send local prompts through HTTP_PROXY or follow a cloud redirect.
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout) as response:
                content = response.read(16*1024*1024+1)
            if len(content) > 16*1024*1024:
                raise RuntimeError("Ollama response exceeded the 16 MiB limit")
            return json.loads(content)
        except HTTPError as error:
            detail = error.read(2000).decode("utf-8", errors="replace")
            raise RuntimeError(f"Local Ollama HTTP {error.code}: {safe_error(detail)}") from None
        except (URLError, TimeoutError, OSError) as error:
            raise RuntimeError("Local Ollama is unavailable or timed out. Start Ollama, then retry. " + safe_error(error)) from None

    def status(self):
        with self._status_lock:
            if self._status and time.monotonic()-self._checked < 5:
                return dict(self._status)
            result = {"configured": False, "model": LOCAL_MODEL, "effort": "auto", "authentication": "Local Ollama",
                      "web_search_available": False}
            try:
                settings = self.settings()
                models = self._request("/api/tags").get("models", [])
                entry = next((item for item in models if item.get("name") == settings["model"]), None)
                if not entry:
                    raise RuntimeError("Download the local model first: ollama pull " + LOCAL_MODEL)
                result.update(configured=True, message="Downloaded local model; inference is checked when sending a message",
                              digest=entry.get("digest"), model_bytes=entry.get("size"))
            except (RuntimeError, ValueError) as error:
                result["message"] = safe_error(error)
            self._status, self._checked = result, time.monotonic()
            return dict(result)

    def _stream_request(self, body, *, timeout, on_text, cancelled):
        """Consume real Ollama NDJSON deltas, retaining only public answer text.

        Tool calls remain buffered until the terminal chunk has arrived. Never
        execute a partial call or expose the model's private thinking field.
        """
        request = Request(self.settings()["base_url"] + "/api/chat", data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
        content, calls, total, terminal = [], [], 0, None
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout) as response:
                while True:
                    if cancelled and cancelled():
                        raise RuntimeError("Generation cancelled")
                    line = response.readline(1024*1024 + 1)
                    if not line:
                        break
                    total += len(line)
                    if len(line) > 1024*1024 or total > 16*1024*1024:
                        raise RuntimeError("Ollama stream exceeded its response-size limit")
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise RuntimeError("Local Ollama: " + safe_error(chunk["error"]))
                    if cancelled and cancelled():
                        raise RuntimeError("Generation cancelled")
                    message = chunk.get("message") or {}
                    text = message.get("content") or ""
                    if text:
                        content.append(text)
                        on_text(text)
                    calls.extend(message.get("tool_calls") or [])
                    if chunk.get("done"):
                        terminal = chunk
                        break
        except HTTPError as error:
            detail = error.read(2000).decode("utf-8", errors="replace")
            raise RuntimeError(f"Local Ollama HTTP {error.code}: {safe_error(detail)}") from None
        except (URLError, TimeoutError, OSError) as error:
            raise RuntimeError("Local Ollama stream interrupted: " + safe_error(error)) from None
        if terminal is None:
            raise RuntimeError("Local Ollama stream ended before completion; no tool calls were executed")
        return {**terminal, "message": {"content": "".join(content), "tool_calls": calls}}

    def generate(self, messages, system, declarations, *, final=False, selection=None, on_text=None, cancelled=None):
        settings = self.settings()
        chosen = resolve_model_selection(LOCAL_MODEL, selection=selection)
        if chosen["model"] != LOCAL_MODEL:
            raise ValueError("Ollama only handles the selected local model")
        body = {"model": settings["model"], "messages": local_messages(messages, system), "stream": on_text is not None,
                "think": chosen["effort"] == "high", "keep_alive": "15m",
                "options": {"num_ctx": settings["context"], "num_predict": {"auto": 2048, "low": 1024, "high": 4096}[chosen["effort"]],
                            "temperature": .2}}
        if declarations and not final:
            body["tools"] = tool_schemas(declarations)
        # Reject oversized context instead of silently losing the oldest system
        # rules/approvals. More focused tools and evidence keep this within 16K.
        if len(json.dumps(body["messages"], ensure_ascii=False))+len(json.dumps(body.get("tools", []))) > settings["context"]*3:
            raise RuntimeError("Local context is full. Start a new chat or attach fewer runs/files; no automatic cloud fallback was used")
        # A queued local request can be cancelled while another chat uses the GPU.
        while not self._inference_lock.acquire(timeout=.1):
            if cancelled and cancelled():
                raise RuntimeError("Generation cancelled")
        try:
            if cancelled and cancelled():
                raise RuntimeError("Generation cancelled")
            response = (self._stream_request(body, timeout=settings["timeout"], on_text=on_text, cancelled=cancelled)
                        if on_text is not None else self._request("/api/chat", body, timeout=settings["timeout"]))
        finally:
            self._inference_lock.release()
        if response.get("error"):
            raise RuntimeError("Local Ollama: " + safe_error(response["error"]))
        message = response.get("message", {})
        calls = []
        allowed = {d["name"] for d in declarations} if not final else set()
        for index, item in enumerate(message.get("tool_calls") or []):
            function = item.get("function", {})
            args = function.get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args)
            if function.get("name") not in allowed or not isinstance(args, dict):
                raise RuntimeError("Local model returned an unavailable tool or invalid tool arguments; no action executed")
            # Small models may emit empty placeholders for unselected optional
            # sources. Empty strings do not designate a file/example/request.
            args = {key: value for key, value in args.items()
                    if key not in ("import_id", "example_id", "requests_json") or value != ""}
            calls.append({"name": function["name"], "args": args, "id": f"local-{index}"})
        if response.get("done_reason") == "length":
            raise RuntimeError("Local response reached its output limit. Use Auto effort or ask a narrower question; no truncated tool call was executed")
        text = message.get("content", "").strip()
        parts = ([{"text": text}] if text else []) + [{"function_call": {"name": c["name"], "args": c["args"], "id": c["id"]}} for c in calls]
        return {"text": text, "calls": calls, "content": {"role": "model", "parts": parts}, "grounding": {},
                "tokens": response.get("prompt_eval_count", 0)+response.get("eval_count", 0),
                "finish_reason": response.get("done_reason", "stop"), "llm": chosen,
                "performance": {"generated_tokens": response.get("eval_count"), "generation_ns": response.get("eval_duration"),
                                "prompt_tokens": response.get("prompt_eval_count"), "context_tokens": settings["context"]}}

    def research(self, query, *, selection=None):
        raise RuntimeError("Web research is unavailable for the local model. Attach documents or use saved evidence; no cloud request was made")


class AgentProvider:
    """Route explicit selections only. A failed local request never spends cloud credits."""
    def __init__(self, root):
        self.root = root
        self.local = OllamaProvider(root)
        self.cloud = GeminiProvider(root)

    def status(self):
        local, cloud = self.local.status(), self.cloud.status()
        provider_name = config_value(self.root, "LLM_PROVIDER", "gemini").lower()
        if provider_name not in ("ollama", "gemini"):
            return {"configured": False, "model_options": [], "project": "local", "web_search_available": False,
                    "message": "LLM_PROVIDER must be ollama or gemini; no provider was selected"}
        local_default = provider_name == "ollama"
        default = LOCAL_MODEL if local_default else cloud.get("model", "gemini-3.6-flash")
        selected = local if local_default else cloud
        options = model_options(default)
        if cloud.get("model") and cloud["model"] not in {option["id"] for option in options}:
            option = model_options(cloud["model"])[0]
            options.append({**option, "default": False})
        for option in options:
            status = local if option.get("provider") == "ollama" else cloud
            option.update(available=status["configured"], availability_message=status["message"],
                          web_search_available=option.get("provider") != "ollama" and cloud["configured"])
        return {**selected, "configured": local["configured"] or cloud["configured"], "model": default,
                "effort": "auto" if local_default else cloud.get("effort", "auto"),
                "project": cloud.get("project", "local"), "model_options": options,
                "web_search_available": not local_default and cloud["configured"],
                "local": local, "cloud": cloud, "message": selected["message"]}

    def selection_status(self, selection):
        return self.local.status() if selection["model"] == LOCAL_MODEL else self.cloud.status()

    def generate(self, messages, system, declarations, **kwargs):
        selection = kwargs.get("selection") or {"model": self.status()["model"]}
        provider = self.local if selection["model"] == LOCAL_MODEL else self.cloud
        return provider.generate(messages, system, declarations, **kwargs)

    def research(self, query, *, selection=None):
        chosen = selection or {"model": self.status()["model"]}
        provider = self.local if chosen["model"] == LOCAL_MODEL else self.cloud
        return provider.research(query, selection=chosen)
