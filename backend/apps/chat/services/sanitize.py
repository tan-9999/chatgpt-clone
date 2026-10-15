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

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

def neutralize_special_tokens(text: str) -> str:
    """Insert an invisible zero-width space after the first character of each control string,
    so the tokenizer no longer recognizes it. Visually identical to the user."""
    for pattern in _SPECIAL_TOKEN_PATTERNS:
        text = pattern.sub(lambda m: m.group(0)[0] + "\u200b" + m.group(0)[1:], text)
    return text


def looks_like_injection(text: str) -> bool:
    """Telemetry only. Heuristics have false positives, so we log and never block on this."""
    return bool(_INJECTION_HINTS.search(text))

def clean_text(text: str) -> str:
    """Normalize uploaded/extracted text: no control characters (Postgres rejects NUL),
    neutralized chat markers, tidy newlines."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS.sub("", text)
    text = neutralize_special_tokens(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()