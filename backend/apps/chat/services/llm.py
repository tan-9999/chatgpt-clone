import json
from collections.abc import AsyncIterator

import time
from dataclasses import dataclass

import httpx
from django.conf import settings


class LLMError(Exception):
    """The model server answered with an error or an unusable response."""


class LLMUnavailable(LLMError):
    """The model server could not be reached (down, refused, timed out)."""


@dataclass
class ChatResult:
    content: str
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str | None
    latency_ms: int


def _headers() -> dict:
    key = settings.LLM_API_KEY
    return {"Authorization": f"Bearer {key}"} if key else {}


async def chat_completion(
    model_cfg,
    messages: list[dict],
    *,
    temperature: float = 0.7,
    max_tokens: int | None = None,
    transport: httpx.AsyncBaseTransport | None = None,  # lets tests inject a fake server
) -> ChatResult:
    url = f"{model_cfg.base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model_cfg.served_model_name,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": min(max_tokens or model_cfg.max_output_tokens, model_cfg.max_output_tokens),
        "stream": False,
    }
    timeout = httpx.Timeout(connect=5.0, read=settings.LLM_REQUEST_TIMEOUT, write=10.0, pool=5.0)

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            resp = await client.post(url, json=payload, headers=_headers())
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        raise LLMUnavailable(f"model server unreachable ({exc.__class__.__name__})") from exc
    except httpx.HTTPError as exc:
        raise LLMError(f"transport error ({exc.__class__.__name__})") from exc
    latency_ms = int((time.perf_counter() - started) * 1000)

    if resp.status_code != 200:
        raise LLMError(f"model server returned HTTP {resp.status_code}: {resp.text[:300]}")

    try:
        data = resp.json()
        choice = data["choices"][0]
        content = choice["message"]["content"] or ""
        usage = data.get("usage") or {}
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("malformed response from model server") from exc

    return ChatResult(
        content=content,
        prompt_tokens=int(usage.get("prompt_tokens", 0)),
        completion_tokens=int(usage.get("completion_tokens", 0)),
        finish_reason=choice.get("finish_reason"),
        latency_ms=latency_ms,
    )

@dataclass
class Delta:
    text: str


@dataclass
class Done:
    finish_reason: str | None
    prompt_tokens: int
    completion_tokens: int


async def stream_chat_completion(
    model_cfg,
    messages: list[dict],
    *,
    temperature: float = 0.7,
    max_tokens: int | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AsyncIterator[Delta | Done]:
    """Yield Delta(text) for each token piece, then one Done(...) with usage.

    vLLM streams Server-Sent Events:
        data: {"choices":[{"delta":{"content":"Hel"}, ...}]}
        data: {"choices":[],"usage":{...}}     <- because of include_usage
        data: [DONE]
    """
    url = f"{model_cfg.base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model_cfg.served_model_name,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": min(max_tokens or model_cfg.max_output_tokens, model_cfg.max_output_tokens),
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    # For streams, `read` is the max silence BETWEEN chunks, not the total duration.
    timeout = httpx.Timeout(connect=5.0, read=settings.LLM_REQUEST_TIMEOUT, write=10.0, pool=5.0)

    finish_reason: str | None = None
    usage: dict = {}
    saw_done = False

    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            # Leaving these `async with` blocks (normally OR via cancel/close) closes the
            # connection, which is what makes vLLM abort the request.
            async with client.stream("POST", url, json=payload, headers=_headers()) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", "replace")[:300]
                    raise LLMError(f"model server returned HTTP {resp.status_code}: {body}")

                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue  # blank separators and ": keep-alive" comments
                    data = line[5:].strip()
                    if data == "[DONE]":
                        saw_done = True
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError as exc:
                        raise LLMError("malformed chunk from model server") from exc

                    if "error" in chunk:
                        raise LLMError(f"model server error mid-stream: {str(chunk['error'])[:300]}")
                    if chunk.get("usage"):
                        usage = chunk["usage"]
                    for choice in chunk.get("choices") or []:
                        text = (choice.get("delta") or {}).get("content")
                        if text:
                            yield Delta(text)
                        if choice.get("finish_reason"):
                            finish_reason = choice["finish_reason"]
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        raise LLMUnavailable(f"model server unreachable ({exc.__class__.__name__})") from exc
    except httpx.HTTPError as exc:
        raise LLMError(f"stream transport error ({exc.__class__.__name__})") from exc

    if not saw_done:
        raise LLMError("stream ended before [DONE]")

    yield Done(
        finish_reason=finish_reason,
        prompt_tokens=int(usage.get("prompt_tokens", 0)),
        completion_tokens=int(usage.get("completion_tokens", 0)),
    )