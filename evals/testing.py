
import os
import json
import time
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

# Initialize Groq client
client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)

MODEL = "openai/gpt-oss-120b"


def evaluate_chunk(query, chunk_content, chunk_id):

    prompt = f"""
You are an expert academic document relevance evaluator.

Evaluate how relevant the following document chunk
is to the user's query.

Query:
{query}

Document Chunk:
{chunk_content}

Document Chunk ID:
{chunk_id}

Assign a relevance score:

4: Directly answers the query.
3: Highly relevant supporting information.
2: Partially relevant.
1: Tangentially relevant.
0: Completely irrelevant.

Important:
- Evaluate semantic relevance, not keyword overlap.
- Do not reward a chunk simply for containing similar words.
- Do not assume information absent from the chunk.
- Evaluate the chunk independently.
- Return a valid JSON object only.

Required JSON format:
{{
    "relevance_score": 0
}}
"""

    try:

        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an academic RAG evaluation expert. "
                        "Return only valid JSON."
                    )
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0,
            response_format={"type": "json_object"}
        )

        result = json.loads(
            response.choices[0].message.content
        )

        score = int(result["relevance_score"])

        if score not in range(5):
            raise ValueError(f"Invalid relevance score: {score}")

        return {
            "chunk_id": chunk_id,
            "relevance_score": score,
        }

    except Exception as e:

        print(f"Error evaluating chunk {chunk_id}: {e}")

        return {
            "chunk_id": chunk_id,
            "relevance_score": None,
            "reason": str(e)
        }


def evaluate_dataset(input_file, output_file):

    # Load complete input JSON
    with open(input_file, "r", encoding="utf-8") as file:
        dataset = json.load(file)

    evaluation_results = []

    for question in dataset["questions"]:

        question_id = question["question_id"]
        query = question["query"]

        print(f"\nEvaluating Question: {question_id}")

        chunk_results = []

        for chunk in question["retrieved_chunks"]:

            chunk_id = chunk["chunk_id"]
            chunk_content = chunk["chunk_content"]

            print(f"  Evaluating Chunk: {chunk_id}")

            result = evaluate_chunk(
                query=query,
                chunk_content=chunk_content,
                chunk_id=chunk_id
            )

            chunk_results.append(result)

            # Small delay between requests
            time.sleep(0.2)

        evaluation_results.append({
            "question_id": question_id,
            "query": query,
            "chunk_evaluations": chunk_results
        })

    # Save evaluation results
    with open(output_file, "w", encoding="utf-8") as file:

        json.dump(
            {
                "model": MODEL,
                "total_questions": len(evaluation_results),
                "evaluation_results": evaluation_results
            },
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"\nEvaluation completed!")
    print(f"Results saved to: {output_file}")


if __name__ == "__main__":

    evaluate_dataset(
        input_file="input.json",
        output_file="evaluation_results.json"
    )
