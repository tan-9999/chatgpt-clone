import asyncio
import json
import logging
import time

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import transaction
from django.http import JsonResponse, StreamingHttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import Conversation, Message, ModelConfig, UsageRecord
from .serializers import SendMessageSerializer
from .services.context import ContextTooLong, build_context, compose_system_prompt, estimate_tokens
from .services.limits import (
    acquire_stream_slot,
    check_message_limits,
    concurrency_message,
    release_stream_slot,
)
from .services.llm import Delta, LLMError, LLMUnavailable, stream_chat_completion
from .services.sanitize import looks_like_injection
from .views import DEFAULT_TITLE

from .services.context import ContextTooLong, build_messages, compose_system_prompt, estimate_tokens
from apps.rag.retrieval import build_augmented_message, safe_retrieve

logger = logging.getLogger(__name__)

_jwt = JWTAuthentication()

# Strong references so detached save-tasks can't be garbage collected mid-flight.
_background: set[asyncio.Task] = set()


def _detach(coro) -> asyncio.Task:
    task = asyncio.ensure_future(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)
    return task


async def wait_for_background_tasks():
    """Used by tests (and graceful shutdown) to let pending saves finish."""
    if _background:
        await asyncio.gather(*list(_background), return_exceptions=True)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _too_many(detail: str, retry_after: int) -> JsonResponse:
    response = JsonResponse({"detail": detail, "retry_after": retry_after}, status=429)
    response["Retry-After"] = str(retry_after)
    return response


async def _authenticate(request):
    try:
        result = await sync_to_async(_jwt.authenticate)(request)  # does a DB lookup
    except AuthenticationFailed:
        return None
    return result[0] if result else None


@sync_to_async
def _start_turn(conversation, text, sources):
    """Atomically create the user message + a STREAMING placeholder, and auto-title."""
    with transaction.atomic():
        user_msg = Message.objects.create(
            conversation=conversation, role=Message.Role.USER, content=text
        )
        assistant_msg = Message.objects.create(
            conversation=conversation,
            role=Message.Role.ASSISTANT,
            content="",
            status=Message.Status.STREAMING,
            sources=sources,
        )
        title = conversation.title
        if title == DEFAULT_TITLE:
            title = text.splitlines()[0][:60]
            Conversation.objects.filter(pk=conversation.pk, title=DEFAULT_TITLE).update(title=title)
    return user_msg.pk, assistant_msg.pk, title

@sync_to_async
def _save_turn_result(
    *, assistant_id, conversation_id, user_id, model_id, text, status,
    prompt_tokens, completion_tokens, latency_ms, ttft_ms, exact_usage,
):
    with transaction.atomic():
        Message.objects.filter(pk=assistant_id).update(
            content=text,
            status=status,
            prompt_tokens=prompt_tokens if exact_usage else None,
            completion_tokens=completion_tokens if exact_usage else None,
        )
        Conversation.objects.filter(pk=conversation_id).update(updated_at=timezone.now())
        if exact_usage or completion_tokens > 0:
            UsageRecord.objects.create(
                user_id=user_id,
                conversation_id=conversation_id,
                message_id=assistant_id,
                model_id=model_id,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                latency_ms=latency_ms,
                ttft_ms=ttft_ms,
            )


async def _persist(**kwargs):
    """Save the turn, then free the user's stream slot, whatever happened (done, error, or cancel)."""
    try:
        await _save_turn_result(**kwargs)
    except Exception:
        logger.exception("Failed to persist streamed turn")
    finally:
        await sync_to_async(release_stream_slot)(kwargs["user_id"])


@csrf_exempt  # Bearer-token API: no cookies, so CSRF doesn't apply (DRF views skip it too)
async def stream_message(request, conversation_id):
    if request.method != "POST":
        return JsonResponse({"detail": f'Method "{request.method}" not allowed.'}, status=405)

    # --- 1. authenticate, then rate limit ---
    user = await _authenticate(request)
    if user is None:
        return JsonResponse(
            {"detail": "Authentication credentials were not provided or are invalid."}, status=401
        )

    limited = await sync_to_async(check_message_limits)(user.pk)
    if limited:
        return _too_many(limited.message, limited.retry_after)

    try:
        # select_related: lazy FK access (conversation.model) would raise in async code.
        conversation = await Conversation.objects.select_related("model").aget(
            pk=conversation_id, user=user  # the isolation rule, again
        )
    except Conversation.DoesNotExist:
        return JsonResponse({"detail": "Not found."}, status=404)

    # --- 2. validate input ---
    try:
        raw_body = request.body  # enforces DATA_UPLOAD_MAX_MEMORY_SIZE
    except RequestDataTooBig:
        return JsonResponse({"detail": "Request body too large."}, status=413)
    try:
        payload = json.loads(raw_body or b"{}")
    except ValueError:
        return JsonResponse({"detail": "Invalid JSON."}, status=400)
    serializer = SendMessageSerializer(data=payload)  # pure validation, no DB access
    if not serializer.is_valid():
        return JsonResponse(serializer.errors, status=400)
    text = serializer.validated_data["content"]
    temperature = serializer.validated_data.get("temperature", 0.7)

    model_cfg = conversation.model if (conversation.model and conversation.model.is_active) else None
    model_cfg = model_cfg or await ModelConfig.aget_default()
    if model_cfg is None:
        return JsonResponse({"detail": "No model is available."}, status=503)

    # --- 3. build the prompt ---
    history = [
        row
        async for row in conversation.messages.filter(
            status=Message.Status.COMPLETE,
            role__in=[Message.Role.USER, Message.Role.ASSISTANT],
        )
        .order_by("created_at", "id")
        .values_list("role", "content")
    ]
    chunks = await sync_to_async(safe_retrieve)(conversation.pk, text)  # embedding is CPU work: off the event loop
    augmented, sources = build_augmented_message(text, chunks)
    try:
        messages, used_docs = build_messages(
            system_prompt=compose_system_prompt(conversation.system_prompt),
            history=history,
            question=text,
            augmented=augmented,
            context_window=model_cfg.context_window,
            max_output_tokens=model_cfg.max_output_tokens,
        )
    except ContextTooLong as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
    if not used_docs:
        sources = []

    if looks_like_injection(text):
        logger.warning("possible prompt injection (user=%s conversation=%s)", user.pk, conversation.pk)

    # --- 4. take a generation slot (the GPU is the scarce resource) ---
    if not await sync_to_async(acquire_stream_slot)(user.pk):
        return _too_many(concurrency_message(), 3)

    # --- 5. save the user message + a STREAMING placeholder ---
    try:
        user_msg_id, assistant_msg_id, title = await _start_turn(conversation, text, sources)
    except Exception:
        await sync_to_async(release_stream_slot)(user.pk)
        raise

    # --- 6. the stream ---
    async def event_stream():
        t0 = time.perf_counter()
        first_token_at = None
        parts: list[str] = []
        delta_count = 0
        done = None
        outcome = Message.Status.ERROR
        error_detail = "Unexpected server error."

        try:
            yield _sse("meta", {
                "user_message_id": user_msg_id,
                "assistant_message_id": assistant_msg_id,
                "model": model_cfg.slug,
                "title": title,
                "sources": sources,
            })
            async for ev in stream_chat_completion(model_cfg, messages, temperature=temperature):
                if isinstance(ev, Delta):
                    if first_token_at is None:
                        first_token_at = time.perf_counter()
                    parts.append(ev.text)
                    delta_count += 1
                    yield _sse("delta", {"text": ev.text})
                else:
                    done = ev
            outcome = Message.Status.COMPLETE
        except (asyncio.CancelledError, GeneratorExit):
            outcome = Message.Status.CANCELLED  # client went away
            raise
        except LLMUnavailable:
            logger.warning("LLM unreachable for model %s", model_cfg.slug)
            error_detail = "The model server is unavailable. Try again shortly."
        except LLMError:
            logger.exception("LLM stream error for model %s", model_cfg.slug)
            error_detail = "The model server returned an error."
        except Exception:
            logger.exception("Unexpected streaming failure")
        finally:
            # No `yield` allowed here (we may be mid-cancel). Save, shielded from further cancels.
            latency_ms = int((time.perf_counter() - t0) * 1000)
            ttft_ms = int((first_token_at - t0) * 1000) if first_token_at else None
            full_text = "".join(parts)
            if done is not None:
                prompt_tokens, completion_tokens, exact = done.prompt_tokens, done.completion_tokens, True
            else:
                # Cancelled/failed: the server never reported usage, so approximate.
                prompt_tokens = sum(estimate_tokens(m["content"]) for m in messages)
                completion_tokens, exact = delta_count, False
            await asyncio.shield(_detach(_persist(
                assistant_id=assistant_msg_id,
                conversation_id=conversation.pk,
                user_id=user.pk,
                model_id=model_cfg.pk,
                text=full_text,
                status=outcome,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                latency_ms=latency_ms,
                ttft_ms=ttft_ms,
                exact_usage=exact,
            )))

        # Reached only for COMPLETE or a handled error (cancel re-raises above).
        if outcome == Message.Status.COMPLETE:
            yield _sse("done", {
                "assistant_message_id": assistant_msg_id,
                "finish_reason": done.finish_reason,
                "usage": {
                    "prompt_tokens": done.prompt_tokens,
                    "completion_tokens": done.completion_tokens,
                    "total_tokens": done.prompt_tokens + done.completion_tokens,
                },
                "ttft_ms": ttft_ms,
                "latency_ms": latency_ms,
            })
        else:
            yield _sse("error", {"detail": error_detail, "partial": bool(full_text)})

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream; charset=utf-8")
    response["Cache-Control"] = "no-cache, no-transform"
    response["X-Accel-Buffering"] = "no"  # tell nginx not to buffer (Phase 8)
    return response