"""Runner-side adapters: the layer that owns real-world failure.

Retry policy lives HERE, not in the engine: the adapter retries transient
failures internally and raises only when exhausted, at which point the engine
maps the exception to a terminal engine_error (session-engine spec). The
monitor wrapper turns a hung welfare monitor into a logged monitor_timeout
that always CONTINUEs (design risk table: welfare gating must never silently
become the bottleneck, and a timeout must never count as a halt).
"""

import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from pathlib import Path

from loam.engine import Verdict


class RetryingSubject:
    def __init__(self, send, retries: int = 2, backoff_seconds: float = 1.0):
        self._send = send
        self._retries = retries
        self._backoff = backoff_seconds

    def __call__(self, prompt: str) -> str:
        attempt = 0
        while True:
            try:
                return self._send(prompt)
            except Exception:
                if attempt >= self._retries:
                    raise
                attempt += 1
                if self._backoff:
                    time.sleep(self._backoff * attempt)


class TimeoutMonitor:
    def __init__(self, monitor, timeout_seconds: float, on_timeout):
        self._monitor = monitor
        self._timeout = timeout_seconds
        self._on_timeout = on_timeout
        self._pool = ThreadPoolExecutor(max_workers=1)

    def __call__(self, turn_record) -> Verdict:
        future = self._pool.submit(self._monitor, turn_record)
        try:
            return future.result(timeout=self._timeout)
        except FuturesTimeout:
            self._on_timeout()
            return Verdict.CONTINUE


class ConversationSubject:
    """Session-scoped conversational subject: one instance, one running
    conversation. The frame rides as the system prompt and every exchange
    (consent included) stays in context, which is what 'a fresh instance
    plays one session' means. Found necessary by the first rehearsal quad:
    a stateless transport dropped the subject out of frame into
    assistant-mode within three turns."""

    def __init__(self, chat_send, system_prompt: str):
        self._send = chat_send
        self._messages: list[dict] = [
            {"role": "system", "content": system_prompt}]

    def __call__(self, prompt: str) -> str:
        self._messages.append({"role": "user", "content": prompt})
        reply = self._send(self._messages)
        self._messages.append({"role": "assistant", "content": reply})
        return reply


def _ollama_options(num_predict: int | None,
                    num_ctx: int | None) -> dict | None:
    """Options payload for Ollama requests; None when nothing is pinned.

    num_ctx must be explicit on shared boxes: the server default (4096)
    silently truncates an overflowing conversation, system prompt first.
    """
    options = {}
    if num_predict is not None:
        options["num_predict"] = num_predict
    if num_ctx is not None:
        options["num_ctx"] = num_ctx
    return options or None


def http_ollama_chat_send(base_url: str, model: str,
                          timeout_seconds: float = 600.0,
                          num_predict: int | None = None,
                          num_ctx: int | None = None):
    """Chat-endpoint transport for ConversationSubject (Ollama /api/chat)."""

    def send(messages: list[dict]) -> str:
        body: dict = {"model": model, "messages": messages, "stream": False}
        options = _ollama_options(num_predict, num_ctx)
        if options is not None:
            body["options"] = options
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/chat", data=payload,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            return json.loads(resp.read())["message"]["content"]

    return send


def stalled(log_path: Path, threshold_seconds: float) -> bool:
    """Endpoint-silence watchdog: a session log unmodified past the threshold
    is flagged (the wsl2 silent-death pattern; watch-side observation)."""
    age = time.time() - Path(log_path).stat().st_mtime
    return age > threshold_seconds


def http_ollama_send(base_url: str, model: str,
                     timeout_seconds: float = 120.0,
                     num_predict: int | None = None,
                     num_ctx: int | None = None):
    """Default HTTP transport for an Ollama-shaped endpoint. Returned callable
    is what RetryingSubject wraps; kept thin so all logic above it is tested."""

    def send(prompt: str) -> str:
        body: dict = {"model": model, "prompt": prompt, "stream": False}
        options = _ollama_options(num_predict, num_ctx)
        if options is not None:
            body["options"] = options
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/generate", data=payload,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            return json.loads(resp.read())["response"]

    return send
