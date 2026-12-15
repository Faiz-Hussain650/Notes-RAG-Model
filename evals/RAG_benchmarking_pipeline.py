# WHOLE TEST FLOW 
import os
import time
from dotenv import load_dotenv
from pathlib import Path
from langchain_huggingface import HuggingFaceEmbeddings
import requests
from qdrant_client import QdrantClient, models
import json
from deepeval.models import LiteLLMModel

from evals.deepeval import evaluate_rag_answer

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH)

embedding_model = HuggingFaceEmbeddings(
    model_name="BAAI/bge-small-en-v1.5"
)
API_KEY_1 = os.getenv("GROQ_API_KEY_1")
API_KEY_2 = os.getenv("GROQ_API_KEY")
judge_kwargs = {"temperature": 0, "generation_kwargs": {"response_format": {"type": "json_object"}}}
judge_llm1 = LiteLLMModel(model="groq/openai/gpt-oss-120b", api_key=API_KEY_1, **judge_kwargs)
judge_llm2 = LiteLLMModel(model="groq/openai/gpt-oss-20b", api_key=API_KEY_1, **judge_kwargs)
judge_llm3 = LiteLLMModel(model="groq/openai/gpt-oss-120b", api_key=API_KEY_2, **judge_kwargs)
judge_llm4 = LiteLLMModel(model="groq/openai/gpt-oss-20b", api_key=API_KEY_2, **judge_kwargs)
judge_llm = [judge_llm1, judge_llm2, judge_llm3, judge_llm4]
client = QdrantClient(url=os.getenv("QDRANT_URL"), api_key=os.getenv("QDRANT_API_KEY"))

# METRICS CAlCULATION FUNCTION
def calculate_metrics(golden_block, retrieved_chunks_id, evaluation_metrics):

  k=len(retrieved_chunks_id)
  golden_embeddings_id = [ embed["chunk_id"] for embed in golden_block["required_chunks"] ]

  # CALC HIT@K
  # Now hit means atleast one common element in both the lists,
  # meaning we can check if any value in retrieved_list intersects with golden_embedings,
  # by converting it into sets and using intersection '&'

  number_hit = len(set(retrieved_chunks_id) & set(golden_embeddings_id))
  if number_hit >= 1 or golden_block["type"]=="invalid" :
    hit = 1
  else :
    hit = 0
  evaluation_metrics['Hit_Rate'].append(hit)

  # CALC RECALL@K
  # Now for recall
  # We have to all relevant element number and find its ratio
  # i.e itself the number_hit as it finds the intersects meaning common elements

  # recall = number_hit / k if number_hit else 0
  recall = number_hit / len(golden_embeddings_id) if golden_embeddings_id else 0
  evaluation_metrics['Recall_Rate'].append(recall)

  # CALC PRECISION@K
  # Precision is simply checking how many we got relevant from the retieved chunks

  precision = number_hit / len(retrieved_chunks_id) if retrieved_chunks_id else 0
  evaluation_metrics['Precision_Rate'].append(precision)

  # CALC MRR
  # We find the position value 1,0.5,0.25,....
  # formula - MRR = 1 / position

  first_relevant_rank = 0
  for rank, chunk_id in enumerate(retrieved_chunks_id,start=1):
    if chunk_id in golden_embeddings_id:
      first_relevant_rank = rank
      break
  MRR = 1 / first_relevant_rank if first_relevant_rank else 0
  evaluation_metrics['MRR_Rate'].append(MRR)

  # CALC MAP
  # Quite similar to MRR, Just we find the rank of every relevant chunk
  # And calc its avg

  relevant_rank = 1
  rank_values = []
  for pos, chunk_id in enumerate(retrieved_chunks_id,start=1):
    if chunk_id in golden_embeddings_id:
      curr_rank = relevant_rank / pos
      rank_values.append(curr_rank)
      relevant_rank += 1
  avg_MAP = sum(rank_values) / len(golden_embeddings_id) if golden_embeddings_id else 0
  evaluation_metrics['MAP_Rate'].append(avg_MAP)

  # CALC next
  # RANGE 0-4
  # nDCG = DCG / IDCG
  # DCG = ( 2^(relevence_score_retrieved) - 1 ) / log2(rank_pos + 1 )
  # IF we are having 5 retieved chunks - thhen we have to calculate DCG for each and then sum as value

  import math
  relevant_scores = [ float(next((golden_chunk["relevant"] for golden_chunk in golden_block["required_chunks"]
                           if golden_chunk["chunk_id"] == chunk ), 0))
                                  for chunk in retrieved_chunks_id ]
  dcg_sum = 0
  for i , relevance in enumerate(relevant_scores,1):
    dcg = ( ( 2 ** relevance ) - 1 ) / math.log2(i + 1)
    dcg_sum += dcg

  golden_scores = [ float(golden_chunk["relevant"]) for golden_chunk in golden_block["required_chunks"] ]
  ideal_ranked_scores = sorted(golden_scores, reverse=True)
  idcg_sum = 0
  for i , relevance in enumerate(ideal_ranked_scores[:len(relevant_scores)],1):
    dcg = ( ( 2 ** relevance ) - 1 ) / math.log2(i + 1)
    idcg_sum += dcg
  ndcg = dcg_sum / idcg_sum if idcg_sum else 0
  evaluation_metrics['nDCG_Rate'].append(ndcg)


# RETRIEVER FUNCTION
def retriever(golden_dataset,evaluation_metrics,k_type_way=False,k=3):
  for golden_block in golden_dataset:
    query = golden_block["question"]
    type_of_query = golden_block["type"]

    # Use provided k for general evaluation
    # Now since we had the type of question
    # Depending on the type the expected chunks might varies
    # Thus we will provide respective
    if k_type_way :
      match type_of_query:
        case "defination":
          k=2
        case "list":
          k=2
        case "explain":
          k=5
        case "difference":
          k=2
        case "code":
          k=4
        case _ :
          k=3

    query_vector = embedding_model.embed_query(query)
    retrieved_data = client.query_points(
        collection_name="golden_dataset",
        query=query_vector,
        limit=7,
        score_threshold=0.67,
        with_payload=True,
        with_vectors=False
      )
    reranked_data = rerank_chunks(
        query=query,
        retrieved_points=retrieved_data.points,
        final_k=k
    )

    # retrieved_chunks_id = [ data.payload["metadata"]["chunk_id"] for data in retrieved_data.points ]
    retrieved_chunks_id = [ data["chunk_id"] for data in reranked_data ]
    retrieved_rerank_score = [ data["relevance_score"] for data in reranked_data ]
    retrieved_documents = [ data["document"] for data in reranked_data ]

    print(f"\n =======Retrieved Chunks=========")
    print(f"Question - {query} { [ embed['chunk_id'] for embed in golden_block['required_chunks'] ]} ")
    print(f"Retrieved - {retrieved_chunks_id} Rerank Score - {retrieved_rerank_score} k - {k} ")

    calculate_metrics(golden_block, retrieved_chunks_id, evaluation_metrics)
    calculate_generation(query, golden_block["answer"], retrieved_documents,evaluation_metrics)

# ReRanker Function
def rerank_chunks(query: str,retrieved_points: list,final_k: int = 5):
    JINA_API_KEY = os.getenv("JINA_API_KEY")
    if not JINA_API_KEY:
        raise ValueError("JINA_API_KEY is missing")

    JINA_RERANK_URL = "https://api.jina.ai/v1/rerank"
    JINA_MODEL = "jina-reranker-v3.5"

    text_documents = []
    for point in retrieved_points:
        payload = point.payload or {}
        text = payload.get("page_content")
        if not text:
            raise ValueError(
                f"Missing document text in Qdrant point {point.id}"
            )
        text_documents.append(text)

    payload = {
        "model": JINA_MODEL,
        "query": query,
        "documents": text_documents,
        "top_n": min(final_k, len(text_documents)),
        "return_documents": True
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
            "chunk_id": original_point.payload.get("metadata", {}).get("chunk_id"),
            "document": result.get("document", {}).get("text", ""),
            "relevance_score": result["relevance_score"],
            "original_index": original_index
        })

    return ranked_chunks

# GENERATION PIPELINE FUNCTION
def calculate_generation(question,og_answer,retrieved_context,evaluation_metrics):
  
    payload = {
        "question": question,
        "context": retrieved_context
    }

    generated_response = requests.post("http://localhost:8000/api/eval", json=payload )
    generated_response.raise_for_status()
    gen_answer = generated_response.json()["answer"]
    
    generation_metrics = evaluate_rag_answer(question, gen_answer, og_answer, retrieved_context, judge_llm)

    metric_names = [
        "answer_correctness",
        "answer_relevancy",
        "faithfulness",
        # "hallucination"
    ]

    for name in metric_names:
        result = generation_metrics.get(name)

        if result and result.get("status") == "completed":
            evaluation_metrics[name].append(result["score"])
        else:
            print(f"Skipping {name}: evaluation failed")


def safe_average(values):
    if not values:
        return None

    return sum(values) / len(values)


def display_res(evaluation_metrics):

    # RETRIEVAL METRICS
    hit_rate = safe_average(evaluation_metrics['Hit_Rate'])
    recall_rate = safe_average(evaluation_metrics['Recall_Rate'])
    precision_rate = safe_average(evaluation_metrics['Precision_Rate'])
    mrr_rate = safe_average(evaluation_metrics['MRR_Rate'])
    map_rate = safe_average(evaluation_metrics['MAP_Rate'])
    ndcg_rate = safe_average(evaluation_metrics['nDCG_Rate'])

    # GENERATION METRICS
    answer_correctness = safe_average(evaluation_metrics['answer_correctness'])
    answer_relevancy = safe_average(evaluation_metrics['answer_relevancy'])
    # faithfulness = safe_average(evaluation_metrics['faithfulness'])
    hallucination = safe_average(evaluation_metrics['hallucination'])

    print("\n ====== RAG RETRIEVAL EVALUATION ======")

    print(f"Hit Rate@K:          {hit_rate if hit_rate is not None else 'N/A'}")
    print(f"Recall@K:            {recall_rate if recall_rate is not None else 'N/A'}")
    print(f"Precision@K:         {precision_rate if precision_rate is not None else 'N/A'}")
    print(f"MRR@K:               {mrr_rate if mrr_rate is not None else 'N/A'}")
    print(f"MAP@K:               {map_rate if map_rate is not None else 'N/A'}")
    print(f"nDCG@K:              {ndcg_rate if ndcg_rate is not None else 'N/A'}")

    print("\n ====== RAG GENERATION EVALUATION ======")

    print(f"Answer Correctness:  {answer_correctness if answer_correctness is not None else 'N/A'}")
    print(f"Answer Relevancy:    {answer_relevancy if answer_relevancy is not None else 'N/A'}")
    # print(f"Faithfulness:        {faithfulness if faithfulness is not None else 'N/A'}")
    print(f"Hallucination:       {hallucination if hallucination is not None else 'N/A'}")

    print("\n ====== RAW EVALUATION DATA ======")
    print(evaluation_metrics)


# MAIN FUNCTION
def main(golden_dataset,k_list:list):
  # TWO WAYS FOR PROVIDING K
  # FIRST EITHER A LIST OF Ks
  # OR PORVIDING K WITH RESPECT TO THE TYPE OF QUESTION
  k_type_way = True

  if k_type_way:
    evaluation_metrics = {
      "Hit_Rate": [],
      "Recall_Rate": [],
      "Precision_Rate": [],
      "MRR_Rate": [],
      "MAP_Rate": [],
      "nDCG_Rate": [],
      "answer_relevancy": [],
      "answer_correctness": [],
      "faithfulness":[],
      "hallucination":[]
    }
    retriever(golden_dataset,evaluation_metrics,k_type_way=k_type_way)
    display_res(evaluation_metrics)

  # Expected k to be list
  else:
    for n in k_list:
      evaluation_metrics = {
      "Hit_Rate": [],
      "Recall_Rate": [],
      "Precision_Rate": [],
      "MRR_Rate": [],
      "MAP_Rate": [],
      "nDCG_Rate": [],
      "answer_relevancy": [],
      "answer_correctness": [],
      "faithfulness":[],
      "hallucination":[]
      }
      retriever(golden_dataset,evaluation_metrics,k=n)
      display_res(evaluation_metrics)


BASE_DIR = Path(__file__).resolve().parent
json_path = BASE_DIR / "questions_with_chunks_and_relevance.json"
with open(json_path, "r", encoding="utf-8") as file:
    data = json.load(file)

# MAIN CALL
main(data, [1, 3, 5, 10])