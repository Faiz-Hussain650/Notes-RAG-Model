"""Dump the golden_dataset collection to evals/golden_dataset.json."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient

EVALS_DIR = Path(__file__).resolve().parent
load_dotenv(EVALS_DIR.parent / ".env")

OUTPUT_FILE = EVALS_DIR / "golden_dataset.json"


def main():
    client = QdrantClient(
        url=os.getenv("QDRANT_URL") or "http://localhost:6333",
        api_key=os.getenv("QDRANT_API_KEY") or None,
    )

    points = []
    offset = None
    while True:
        batch, offset = client.scroll("golden_dataset", limit=100, offset=offset)
        points += [{"id": str(point.id), "payload": point.payload} for point in batch]
        if offset is None:
            break

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(points, f, indent=4, ensure_ascii=False)
    print(f"Saved {len(points)} points to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
