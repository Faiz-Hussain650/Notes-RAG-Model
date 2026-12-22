import logging
import time
from typing import Literal

from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel
from qdrant_client import QdrantClient, models

from app.core.config import QDRANT_API_KEY, QDRANT_COLLECTION, QDRANT_URL, VECTOR_TTL
from app.rag.reranker import rerank

logger = logging.getLogger(__name__)

# How many chunks to fetch, and how similar they have to be.
# Keep these in step with the benchmark in evals/.
CANDIDATES = 7
MIN_SCORE = 0.67

# An explanation needs more context than a definition does
CHUNKS_PER_TYPE = {
    "definition": 2,
    "list": 2,
    "difference": 2,
    "code": 4,
    "explain": 5,
}
DEFAULT_CHUNKS = 3


class QuestionType(BaseModel):
    """The kind of answer a student's question is asking for."""

    category: Literal["definition", "list", "explain", "difference", "code"]


class VectorStore:
    def __init__(self, embeddings, llm):
        self.classifier = llm.with_structured_output(QuestionType)
        self.client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
        self._create_collection(embeddings)
        self.store = QdrantVectorStore(
            client=self.client,
            collection_name=QDRANT_COLLECTION,
            embedding=embeddings,
        )

    def _create_collection(self, embeddings):
        if not self.client.collection_exists(QDRANT_COLLECTION):
            # embed something once just to learn the vector size of the model
            size = len(embeddings.embed_query("hello"))
            self.client.create_collection(
                collection_name=QDRANT_COLLECTION,
                vectors_config=models.VectorParams(
                    size=size, distance=models.Distance.COSINE
                ),
            )

        # Qdrant Cloud refuses to filter on a field that has no index
        self.client.create_payload_index(
            QDRANT_COLLECTION,
            "metadata.session_id",
            models.PayloadSchemaType.KEYWORD,
        )
        self.client.create_payload_index(
            QDRANT_COLLECTION,
            "metadata.expires_at",
            models.PayloadSchemaType.INTEGER,
        )

    def add(self, session_id, chunks):
        expires_at = int(time.time()) + VECTOR_TTL
        self.store.add_documents(
            [
                Document(
                    page_content=chunk,
                    metadata={"session_id": session_id, "expires_at": expires_at},
                )
                for chunk in chunks
            ]
        )

    def search(self, session_id, query):
        only_this_session = models.Filter(
            must=[
                models.FieldCondition(
                    key="metadata.session_id",
                    match=models.MatchValue(value=session_id),
                ),
                models.FieldCondition(
                    key="metadata.expires_at",
                    range=models.Range(gt=int(time.time())),
                ),
            ]
        )
        hits = self.store.similarity_search_with_score(
            query, k=CANDIDATES, filter=only_this_session
        )
        docs = [doc for doc, score in hits if score >= MIN_SCORE]
        if not docs:
            logger.info("Nothing scored above %s for: %s", MIN_SCORE, query)
            return []

        best = rerank(query, docs, self._chunks_needed(query))
        return [doc.page_content for doc in best]

    def _chunks_needed(self, query):
        try:
            result = self.classifier.invoke(query)
            return CHUNKS_PER_TYPE[result.category]
        except Exception:
            # this only tunes how much context we send, so don't fail the chat
            logger.warning("Could not classify the question", exc_info=True)
            return DEFAULT_CHUNKS

    def delete_expired(self):
        self.client.delete(
            collection_name=QDRANT_COLLECTION,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="metadata.expires_at",
                            range=models.Range(lt=int(time.time())),
                        )
                    ]
                )
            ),
        )
