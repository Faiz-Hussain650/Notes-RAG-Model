import logging

from app.rag.chunker import split_text

logger = logging.getLogger(__name__)


def index_document(text, session_id, store):
    """Split a document into chunks and store them under the user's session."""
    if not text or not text.strip():
        raise ValueError("No text found in the PDF. Is it a scan?")

    chunks = split_text(text)
    store.add(session_id, chunks)
    logger.info("Indexed %s chunks for session %s", len(chunks), session_id)
