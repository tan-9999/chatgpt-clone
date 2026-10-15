import io
import logging
import os
import re
import threading

from django.conf import settings
from django.db import connections, transaction
from pypdf import PdfReader

from apps.chat.services.sanitize import clean_text

from . import embeddings
from .models import Document, DocumentChunk

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf"}


class ExtractionError(Exception):
    """A user-facing reason why a file can't be used."""


def extract_text(filename: str, data: bytes) -> str:
    ext = os.path.splitext(filename.lower())[1]
    if ext in (".txt", ".md"):
        text = data.decode("utf-8-sig", errors="replace")
    elif ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ExtractionError("This file is not a valid PDF.")
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ExtractionError("Encrypted PDFs are not supported.")
            if len(reader.pages) > settings.RAG_MAX_PDF_PAGES:
                raise ExtractionError(f"PDF has too many pages (max {settings.RAG_MAX_PDF_PAGES}).")
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except ExtractionError:
            raise
        except Exception as exc:
            raise ExtractionError("Could not read this PDF.") from exc
    else:
        raise ExtractionError("Only .txt, .md and .pdf files are supported.")

    text = clean_text(text)[: settings.RAG_MAX_TEXT_CHARS]
    if not text:
        raise ExtractionError("No readable text found (scanned PDFs would need OCR).")
    return text


def _slice(text: str, size: int, overlap: int) -> list[str]:
    """Cut one long paragraph into <= size pieces on word boundaries, with overlap."""
    pieces, start, n = [], 0, len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            cut = text.rfind(" ", start + size // 2, end)
            if cut != -1:
                end = cut
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= n:
            break
        nxt = max(end - overlap, start + 1)
        space = text.find(" ", nxt, end)  # begin the next piece at a word boundary
        start = space + 1 if space != -1 else end
    return pieces


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Paragraph-aware chunking: pack paragraphs up to ~size chars, carrying a little overlap forward."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(para) > size:
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.extend(_slice(para, size, overlap))
        elif buf and len(buf) + 2 + len(para) > size:
            chunks.append(buf)
            tail = buf[-overlap:] if overlap else ""
            tail = tail[tail.find(" ") + 1:] if " " in tail else tail  # start at a word boundary
            buf = f"{tail}\n\n{para}" if tail else para
        else:
            buf = f"{buf}\n\n{para}" if buf else para
    if buf:
        chunks.append(buf)
    return chunks


def process_document(document_id, data: bytes) -> None:
    """Extract, chunk, embed and store. Never raises: failures are recorded on the document."""
    try:
        doc = Document.objects.get(pk=document_id)
    except Document.DoesNotExist:
        return  # deleted while queued

    try:
        text = extract_text(doc.filename, data)
        chunks = chunk_text(text, settings.RAG_CHUNK_CHARS, settings.RAG_CHUNK_OVERLAP)
        chunks = chunks[: settings.RAG_MAX_CHUNKS_PER_DOC]
        vectors = embeddings.embed_texts(chunks)
        with transaction.atomic():
            DocumentChunk.objects.bulk_create(
                [
                    DocumentChunk(
                        document=doc,
                        conversation_id=doc.conversation_id,
                        chunk_index=i,
                        content=content,
                        embedding=vector,
                    )
                    for i, (content, vector) in enumerate(zip(chunks, vectors))
                ],
                batch_size=100,
            )
            Document.objects.filter(pk=doc.pk).update(
                status=Document.Status.READY, chunk_count=len(chunks), error=""
            )
    except ExtractionError as exc:
        Document.objects.filter(pk=doc.pk).update(status=Document.Status.FAILED, error=str(exc)[:255])
    except Exception:
        logger.exception("Processing failed for document %s", document_id)
        Document.objects.filter(pk=doc.pk).update(
            status=Document.Status.FAILED, error="Processing failed. Please try again."
        )


def _run_in_thread(document_id, data: bytes) -> None:
    try:
        process_document(document_id, data)
    finally:
        connections.close_all()  # this thread's own DB connections


def start_processing(document_id, data: bytes) -> None:
    if settings.RAG_INLINE_PROCESSING:
        process_document(document_id, data)
    else:
        threading.Thread(target=_run_in_thread, args=(document_id, data), daemon=True).start()