from app.core.config import CHUNK_SIZE, CHUNK_OVERLAP, EMBEDDING_MODEL_NAME
from app.rag.loader import PDFLoader
from app.rag.chunker import LangchainTextChunker
from app.rag.embeddings import EmbeddingModel
from app.rag.vectorstore import VectorStore

from langchain.agents import create_agent
from langchain_core.prompts import PromptTemplate
from langchain_groq import ChatGroq
from dotenv import load_dotenv
import logging

logger = logging.getLogger(__name__)

class RAGEngine:
    """
    Singleton-style RAG Engine.
    Initialized once and serves all queries
    """

    def __init__(self, file, document_text, session_id, embedding_model, vector_store, agent):
        self.file = file
        self.document_text = document_text
        self.session_id = session_id
        self.embedding_model = embedding_model
        self.store = vector_store
        self.agent = agent
        self._initialize()

    def _initialize(self):
        load_dotenv()
        logger.info("Initializing RAG Engine for session %s", self.session_id)

        # 1. Extract or receive document text
        if self.document_text is not None:
            logger.info("Using pre-converted Markdown text")
            text = self.document_text
        elif self.file is not None:
            logger.info("Loading PDF and extracting text...")
            text = PDFLoader(self.file).load_pdf()
        else:
            raise ValueError(
                "Either file or document_text must be provided"
            )
        if not text or not text.strip():
            raise ValueError("Document contains no extractable text")
        logger.info("Document extraction completed")

        # 2.Divides in chunks
        logger.info("Splitting in chunks...")
        chunks=LangchainTextChunker(CHUNK_SIZE, CHUNK_OVERLAP).chunk(text=text)
        logger.info("Splitting in chunks completed")

        # 3.Store embeddings in Qdrant
        logger.info("Generating embeddings...")
        self.store.add(
            self.session_id,
            chunks
        )
        logger.info("Embeddings stored successfully")

        return {
            "msg":"success"
        }

    def generate_answer(self, session_id:str, store, question:str):
        """
        Geneate an answer using the vectore store with a grounded prompt.
        Retrieve top -k chunls and pass them to llm with a strict prompt
        """
        logger.info("Inside generating answer")
        
        logger.info("Initialize Vector Search...")
        contexts= self.store.search(session_id=self.session_id ,query=question,)
        logger.info("Vector search completed...")
        combined_text="\n\n".join(contexts)

        prompt_template=f"""
        You are a helpfile assistant. Use only the information provided in the context below to answer the question.
        If the answer is not present in the context, respond with "I don't know"
        If the answer is not 

        Context: {combined_text}

        question: {question}

        Write a comprehensive answer suitable for a 10-mark exam question. 
        Include definition, working principle, advantages, disadvantages, applications, and a conclusion with headings and sub-headings and points/markdown. 
        Use around 600-1000 words. Dont mention the number of words in answer.

        answer:
        """

        logger.info("Invoking Agent")
        result=self.agent.invoke({
            "messages":[
                {"role":"user", "content":prompt_template}
            ]
        }) 
        logger.info("Got answer from the agent")

        return result['messages'][-1].content
    
    