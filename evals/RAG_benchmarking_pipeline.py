"""Run the golden questions through retrieval and generation and score both.

Needs the AI service on localhost:8000 and the golden_dataset collection in
Qdrant (see embeddings_to_qdrant.py). Run it from the project root:

    python -m evals.RAG_benchmarking_pipeline
"""
import json
import os
from collections import defaultdict
from pathlib import Path

import requests
from deepeval.models import LiteLLMModel
from dotenv import load_dotenv
from langchain_huggingface import HuggingFaceEmbeddings
from qdrant_client import QdrantClient

from evals.judge import evaluate_rag_answer
from evals.metrics import retrieval_metrics

EVALS_DIR = Path(__file__).resolve().parent
load_dotenv(EVALS_DIR.parent / ".env")

COLLECTION = "golden_dataset"
CANDIDATES = 7
MIN_SCORE = 0.67

# Same numbers as app/rag/vectorstore.py. "defination" is how the dataset spells it.
CHUNKS_PER_TYPE = {"defination": 2, "list": 2, "difference": 2, "code": 4, "explain": 5}
DEFAULT_CHUNKS = 3

embeddings = HuggingFaceEmbeddings(model_name="BAAI/bge-small-en-v1.5")
qdrant = QdrantClient(
    url=os.getenv("QDRANT_URL") or "http://localhost:6333",
    api_key=os.getenv("QDRANT_API_KEY") or None,
)


def load_judges():
    # Groq counts limits per account, so a second key only helps if it belongs to another one
    key = os.getenv("GROQ_API_KEY")
    second_key = os.getenv("GROQ_API_KEY_1") or key
    options = {
        "temperature": 0,
        "generation_kwargs": {"response_format": {"type": "json_object"}},
    }
    return [
        LiteLLMModel(model=f"groq/openai/{model}", api_key=api_key, **options)
        for api_key in (second_key, key)
        for model in ("gpt-oss-120b", "gpt-oss-20b")
    ]


def rerank(query, points, top_k):
    if not points:
        return []

    response = requests.post(
        "https://api.jina.ai/v1/rerank",
        headers={"Authorization": f"Bearer {os.environ['JINA_API_KEY']}"},
        json={
            "model": "jina-reranker-v3.5",
            "query": query,
            "documents": [point.payload["page_content"] for point in points],
            "top_n": min(top_k, len(points)),
            "return_documents": False,
        },
        timeout=60,
    )
    response.raise_for_status()
    return [
        points[result["index"]]
        for result in response.json()["results"]
        if result["relevance_score"] > 0
    ]


def retrieve(query, top_k):
    points = qdrant.query_points(
        collection_name=COLLECTION,
        query=embeddings.embed_query(query),
        limit=CANDIDATES,
        score_threshold=MIN_SCORE,
        with_payload=True,
    ).points
    return rerank(query, points, top_k)


def generate_answer(question, context):
    response = requests.post(
        "http://localhost:8000/api/eval",
        json={"question": question, "context": context},
        timeout=120,
    )
    response.raise_for_status()
    body = response.json()
    if not body["answer"]:
        raise RuntimeError(body.get("error", "AI service returned no answer"))
    return body["answer"]


def run(dataset, judges, k=None):
    """With k=None the number of chunks depends on the type of question."""
    scores = defaultdict(list)

    for item in dataset:
        question = item["question"]
        top_k = k or CHUNKS_PER_TYPE.get(item["type"], DEFAULT_CHUNKS)

        points = retrieve(question, top_k)
        retrieved = [point.payload["metadata"]["chunk_id"] for point in points]
        context = [point.payload["page_content"] for point in points]

        print(f"\n{question}")
        print(f"  expected  {[c['chunk_id'] for c in item['required_chunks']]}")
        print(f"  retrieved {retrieved} (k={top_k})")

        results = retrieval_metrics(retrieved, item["required_chunks"], item["type"])
        answer = generate_answer(question, context)
        results |= evaluate_rag_answer(question, answer, item["answer"], context, judges)

        for name, score in results.items():
            if score is not None:
                scores[name].append(score)

    return scores


def main():
    with open(EVALS_DIR / "questions_with_chunks_and_relevance.json", encoding="utf-8") as f:
        dataset = json.load(f)

    # to compare fixed values of k instead: for k in (1, 3, 5): run(dataset, judges, k)
    scores = run(dataset, load_judges())

    print(f"\nAverages over {len(dataset)} questions")
    for name, values in scores.items():
        print(f"  {name:<20} {sum(values) / len(values):.3f}  ({len(values)} scored)")


if __name__ == "__main__":
    main()
