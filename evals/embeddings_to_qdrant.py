"""Build the golden_dataset collection from the PDFs in evals/pdfs.

    python -m evals.embeddings_to_qdrant
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.utils.pdf_to_markdown import create_pdf_converter, pdf_to_markdown

EVALS_DIR = Path(__file__).resolve().parent
load_dotenv(EVALS_DIR.parent / ".env")


def main():
    converter = create_pdf_converter()
    splitter = RecursiveCharacterTextSplitter(chunk_size=768, chunk_overlap=75)
    documents = []

    for pdf in sorted((EVALS_DIR / "pdfs").glob("*.pdf")):
        chunks = splitter.split_text(pdf_to_markdown(converter, pdf))
        print(f"{pdf.name}: {len(chunks)} chunks")

        # ids look like Unit_5_ADT_0, that is what the questions file refers to
        documents += [
            Document(
                page_content=chunk,
                metadata={"chunk_id": f"{pdf.stem}_{i}", "source_file": pdf.name},
            )
            for i, chunk in enumerate(chunks)
        ]

    if not documents:
        raise SystemExit("No PDFs found in evals/pdfs")

    QdrantVectorStore.from_documents(
        documents,
        embedding=HuggingFaceEmbeddings(model_name="BAAI/bge-small-en-v1.5"),
        url=os.getenv("QDRANT_URL") or "http://localhost:6333",
        api_key=os.getenv("QDRANT_API_KEY") or None,
        collection_name="golden_dataset",
        force_recreate=True,  # running it twice should not store everything twice
    )
    print(f"Stored {len(documents)} chunks")


if __name__ == "__main__":
    main()
