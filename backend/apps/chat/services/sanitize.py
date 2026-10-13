import re

# Chat-template control strings. If a user types these, the model's tokenizer can parse them as REAL
# role/turn markers (special-token injection) and let the user forge a "system" turn.
_SPECIAL_TOKEN_PATTERNS = [
    re.compile(r"<\|[^|<>\n]{1,64}\|>"),            # ChatML / Llama 3: <|im_start|>, <|eot_id|>, ...
    re.compile(r"\[/?INST\]|<</?SYS>>"),            # Llama 2
    re.compile(r"</?s>|<(?:start|end)_of_turn>"),   # Mistral / Gemma
]

_INJECTION_HINTS = re.compile(
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)"
    r"|(reveal|show|print|repeat) (me )?(your|the) (system|hidden|initial) (prompt|instructions)"
    r"|you are now (in )?(developer|dan|jailbreak) mode",
    re.IGNORECASE,
)


def neutralize_special_tokens(text: str) -> str:
    """Insert an invisible zero-width space after the first character of each control string,
    so the tokenizer no longer recognizes it. Visually identical to the user."""
    for pattern in _SPECIAL_TOKEN_PATTERNS:
        text = pattern.sub(lambda m: m.group(0)[0] + "\u200b" + m.group(0)[1:], text)
    return text


def looks_like_injection(text: str) -> bool:
    """Telemetry only. Heuristics have false positives, so we log and never block on this."""
    return bool(_INJECTION_HINTS.search(text))