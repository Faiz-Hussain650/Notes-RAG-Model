import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

# "local" on a laptop. "gpu" is what the AWS tasks use: it pulls secrets from
# Infisical (see server.py) and allows the slower OCR pipeline.
MACHINE = os.getenv("MACHINE", "local")

# PDFs are downloaded here while they are being processed
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))

# Chunk sizes are in characters. The overlap stops a sentence that falls on a
# boundary from losing its context.
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME") or "BAAI/bge-small-en-v1.5"
LLM_MODEL_NAME = os.getenv("LLM_MODEL_NAME") or "openai/gpt-oss-120b"
JINA_API_KEY = os.getenv("JINA_API_KEY")

REDIS_URL = os.getenv("REDIS_URL") or "redis://localhost:6379"

QDRANT_URL = os.getenv("QDRANT_URL") or "http://localhost:6333"
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION") or "notes"
VECTOR_TTL = int(os.getenv("VECTOR_TTL", "86400"))  # seconds

# Leave the keys empty on AWS and boto3 picks up the ECS task role
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME")
S3_REGION = os.getenv("S3_REGION") or os.getenv("AWS_REGION")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY") or None
S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY") or None
