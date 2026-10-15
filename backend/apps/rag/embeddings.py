import threading

from django.conf import settings

_lock = threading.Lock()
_model = None


def _get_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                from fastembed import TextEmbedding  # heavy import: only when first needed

                kwargs = {"cache_dir": settings.FASTEMBED_CACHE} if settings.FASTEMBED_CACHE else {}
                _model = TextEmbedding(model_name=settings.EMBEDDING_MODEL, **kwargs)
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    """CPU embeddings. Blocking: call it from a thread when you're in async code."""
    model = _get_model()
    return [vector.tolist() for vector in model.embed(texts, batch_size=32)]