import os
from dotenv import load_dotenv
from pathlib import Path 
import requests

BASE_DIR = Path(__file__).resolve().parents[2]
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH)

class Reeranker:

    def __init__(self, query, retrieved_points, final_k):
        self.JINA_API_KEY = os.getenv("JINA_API_KEY")
        self.rerank_chunks(query,retrieved_points,final_k,self.JINA_API_KEY)

    # ReRanker Function
    def rerank_chunks(query: str,retrieved_points: list,final_k: int = 5, JINA_API_KEY: str = ""):
        if not JINA_API_KEY:
            raise ValueError("JINA_API_KEY is missing")

        JINA_RERANK_URL = "https://api.jina.ai/v1/rerank"
        JINA_MODEL = "jina-reranker-v3.5"

        text_documents = [
            doc.page_content for doc in retrieved_points
        ]
        if not text_documents:
            return []

        payload = {
            "model": "jina-reranker-v3.5",
            "query": query,
            "documents": text_documents,
            "top_n": min(final_k, len(text_documents)),
            "return_documents": False
        }

        headers = {
            "Authorization": f"Bearer {JINA_API_KEY}",
            "Content-Type": "application/json"
        }

        response = requests.post(
            JINA_RERANK_URL,
            headers=headers,
            json=payload,
            timeout=60
        )

        response.raise_for_status()

        results = response.json()["results"] or 0

        ranked_chunks = []
        for result in results:
            if result["relevance_score"] <= 0 :
                continue

            original_index = result["index"]
            original_point = retrieved_points[original_index]

            ranked_chunks.append({
                "point": original_point,
                "relevance_score": result["relevance_score"],
                "original_index": original_index
            })

        return ranked_chunks