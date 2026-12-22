"""Let an LLM grade how relevant each retrieved chunk is (0-4).

Used to label the golden dataset. Reads input.json, writes evaluation_results.json:

    python evals/testing.py
"""
import json
import os
import time

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

MODEL = "openai/gpt-oss-120b"
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

PROMPT = """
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


def grade_chunk(query, chunk_id, chunk_content):
    prompt = PROMPT.format(query=query, chunk_id=chunk_id, chunk_content=chunk_content)

    try:
        response = client.chat.completions.create(
            model=MODEL,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": "You are an academic RAG evaluation expert. Return only valid JSON.",
                },
                {"role": "user", "content": prompt},
            ],
        )
        score = int(json.loads(response.choices[0].message.content)["relevance_score"])
        if score not in range(5):
            raise ValueError(f"score out of range: {score}")
        return {"chunk_id": chunk_id, "relevance_score": score}
    except Exception as e:
        print(f"  {chunk_id} failed: {e}")
        return {"chunk_id": chunk_id, "relevance_score": None, "reason": str(e)}


def main():
    with open("input.json", encoding="utf-8") as f:
        questions = json.load(f)["questions"]

    results = []
    for question in questions:
        print(question["question_id"], question["query"])
        grades = []
        for chunk in question["retrieved_chunks"]:
            grades.append(
                grade_chunk(question["query"], chunk["chunk_id"], chunk["chunk_content"])
            )
            time.sleep(0.2)
        results.append(
            {
                "question_id": question["question_id"],
                "query": question["query"],
                "chunk_evaluations": grades,
            }
        )

    with open("evaluation_results.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "model": MODEL,
                "total_questions": len(results),
                "evaluation_results": results,
            },
            f,
            indent=4,
            ensure_ascii=False,
        )
    print(f"Graded {len(results)} questions")


if __name__ == "__main__":
    main()
