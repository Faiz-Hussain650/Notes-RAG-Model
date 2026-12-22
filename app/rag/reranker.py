import logging

import requests

from app.core.config import JINA_API_KEY

JINA_RERANK_URL = "https://api.jina.ai/v1/rerank"
JINA_MODEL = "jina-reranker-v3.5"

logger = logging.getLogger(__name__)


def rerank(query, docs, top_k):
    """Reorder the documents Qdrant returned and keep the best top_k."""
    if not docs:
        return []

    if not JINA_API_KEY:
        logger.warning("JINA_API_KEY is not set, keeping the vector search order")
        return docs[:top_k]

    response = requests.post(
        JINA_RERANK_URL,
        headers={"Authorization": f"Bearer {JINA_API_KEY}"},
        json={
            "model": JINA_MODEL,
            "query": query,
            "documents": [doc.page_content for doc in docs],
            "top_n": min(top_k, len(docs)),
            "return_documents": False,
        },
        timeout=60,
    )
    response.raise_for_status()

    # results come back sorted, best match first
    return [
        docs[result["index"]]
        for result in response.json()["results"]
        if result["relevance_score"] > 0
    ]
