from langchain_huggingface import HuggingFaceEmbeddings

from app.core.config import EMBEDDING_MODEL_NAME


def load_embeddings():
    """Downloads the model on first use, after that it comes from the HF cache."""
    return HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)
