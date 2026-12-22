import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import boto3
from docling.document_converter import DocumentConverter
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from langchain.agents import create_agent
from langchain_groq import ChatGroq
from pydantic import BaseModel

from app.core import config
from app.core.prompts import AGENT_PROMPT, RAG_PROMPT_TEMPLATE
from app.core.redis import redis_server
from app.rag.embeddings import load_embeddings
from app.rag.engine import index_document
from app.rag.vectorstore import VectorStore
from app.utils.pdf_to_markdown import create_pdf_converter, pdf_to_markdown

Path("logs").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[logging.FileHandler("logs/latency.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

CHAT_HISTORY_TTL = 3600  # seconds


class PdfFile(BaseModel):
    filename: str
    s3key: str


class UploadRequest(BaseModel):
    job_id: str
    session_id: str
    question: str
    enable_advance_text_detection: str  # arrives as "true"/"false" from the form
    files_data: PdfFile


class ChatRequest(BaseModel):
    session_id: str
    question: str


class EvalRequest(BaseModel):
    question: str
    context: list[str]


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Loading models, the first start takes a few minutes...")

    llm = ChatGroq(model=config.LLM_MODEL_NAME)
    app.state.agent = create_agent(model=llm, system_prompt=AGENT_PROMPT)
    app.state.store = VectorStore(load_embeddings(), llm)

    app.state.fast_converter = create_pdf_converter()
    app.state.ocr_converter = DocumentConverter() if config.MACHINE == "gpu" else None

    logger.info("Ready")
    yield


app = FastAPI(lifespan=lifespan)

s3 = boto3.client(
    "s3",
    region_name=config.S3_REGION,
    aws_access_key_id=config.S3_ACCESS_KEY,
    aws_secret_access_key=config.S3_SECRET_ACCESS_KEY,
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    logger.info(
        "%s %s -> %s in %.2fs",
        request.method,
        request.url.path,
        response.status_code,
        time.time() - start,
    )
    return response


async def ask_agent(question, context, history):
    prompt = RAG_PROMPT_TEMPLATE.format(
        previous_conversation=history,
        document_context=context,
        question=question,
    )
    result = await app.state.agent.ainvoke(
        {"messages": [{"role": "user", "content": prompt}]}
    )
    return result["messages"][-1].content


def process_pdf(data: UploadRequest):
    """Download one PDF from S3, turn it into markdown and index it."""
    pdf = data.files_data
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)

    # job id in front so two users can both upload "notes.pdf"
    local_path = config.DATA_DIR / f"{data.job_id}-{Path(pdf.filename).name}"

    try:
        s3.download_file(config.S3_BUCKET_NAME, pdf.s3key, str(local_path))

        wants_ocr = data.enable_advance_text_detection == "true"
        if wants_ocr and app.state.ocr_converter:
            converter = app.state.ocr_converter
        else:
            converter = app.state.fast_converter

        text = pdf_to_markdown(converter, local_path)
        index_document(text, data.session_id, app.state.store)
    finally:
        local_path.unlink(missing_ok=True)


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/api/upload")
async def upload(data: UploadRequest):
    """Called by the BullMQ worker, once per PDF."""
    try:
        # parsing takes a while, keep it off the event loop so chats still work
        await run_in_threadpool(process_pdf, data)
        await redis_server.hincrby(f"user:{data.session_id}", "processed_pdf", 1)
        return {"msg": "success"}
    except Exception as e:
        logger.exception("Failed to process %s", data.files_data.filename)
        return {"msg": "failed", "error": str(e)}


@app.post("/api/chat")
async def chat(data: ChatRequest):
    history_key = f"session:{data.session_id}:chats"

    try:
        chunks = await run_in_threadpool(
            app.state.store.search, data.session_id, data.question
        )
        history = [
            json.loads(turn) for turn in await redis_server.lrange(history_key, 0, -1)
        ]

        answer = await ask_agent(data.question, "\n\n".join(chunks), history)

        turn = {"user_question": data.question, "assistant_answer": answer}
        await redis_server.rpush(history_key, json.dumps(turn))
        await redis_server.expire(history_key, CHAT_HISTORY_TTL)

        return {"question": data.question, "answer": answer}
    except Exception as e:
        logger.exception("Chat failed")
        return {"question": data.question, "answer": None, "error": str(e)}


@app.post("/api/eval")
async def eval_answer(data: EvalRequest):
    """Used by the benchmark in evals/. Takes the context as given, no retrieval."""
    try:
        return {"answer": await ask_agent(data.question, data.context, history="None")}
    except Exception as e:
        logger.exception("Eval failed")
        return {"question": data.question, "answer": None, "error": str(e)}
