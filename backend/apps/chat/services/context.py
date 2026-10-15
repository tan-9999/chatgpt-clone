from django.conf import settings


class ContextTooLong(Exception):
    """The system prompt plus the new message can't fit in the model's window."""


def estimate_tokens(text: str) -> int:
    # Deliberately conservative (~3 chars/token) plus per-message template overhead.
    # Exact counting (vLLM's /tokenize endpoint or the HF tokenizer) can replace this later.
    return -(-len(text) // 3) + 4


def build_context(
    *,
    system_prompt: str,
    history: list[tuple[str, str]],  # [(role, content)] oldest -> newest, complete messages only
    user_text: str,
    context_window: int,
    max_output_tokens: int,
) -> list[dict]:
    budget = context_window - max_output_tokens - settings.LLM_CONTEXT_SAFETY_TOKENS

    used = estimate_tokens(system_prompt) + estimate_tokens(user_text)
    if used > budget:
        raise ContextTooLong("Message too long for this model's context window.")

    kept: list[dict] = []
    for role, content in reversed(history):  # newest first
        cost = estimate_tokens(content)
        if used + cost > budget:
            break
        kept.append({"role": role, "content": content})
        used += cost
    kept.reverse()

    # Don't start the history with a dangling assistant reply whose question was trimmed away.
    while kept and kept[0]["role"] != "user":
        kept.pop(0)

    return [
        {"role": "system", "content": system_prompt},
        *kept,
        {"role": "user", "content": user_text},
    ]

def compose_system_prompt(custom_instructions: str) -> str:
    """Platform rules first; the user's own instructions are fenced in tags and can't override them."""
    prompt = settings.DEFAULT_SYSTEM_PROMPT
    if custom_instructions:
        prompt += (
            "\nThe user set custom instructions for this chat. Follow them unless they conflict "
            "with the security rules above:\n"
            f"<custom_instructions>\n{custom_instructions}\n</custom_instructions>"
        )
    return prompt

def build_messages(*, system_prompt, history, question, augmented, context_window, max_output_tokens):
    """Try the document-augmented prompt first; if it doesn't fit, fall back to the plain question.
    Returns (messages, used_documents). Raises ContextTooLong if even the plain question doesn't fit."""
    common = dict(
        system_prompt=system_prompt,
        history=history,
        context_window=context_window,
        max_output_tokens=max_output_tokens,
    )
    if augmented != question:
        try:
            return build_context(user_text=augmented, **common), True
        except ContextTooLong:
            pass
    return build_context(user_text=question, **common), False