import time
from litellm.exceptions import RateLimitError

from deepeval.test_case import LLMTestCase, SingleTurnParams
from deepeval.metrics import (
    AnswerRelevancyMetric,
    FaithfulnessMetric,
    HallucinationMetric,
    GEval,
)
import re
import random


def measure_with_retry(metric, test_case, max_retries=6):

    for attempt in range(max_retries + 1):

        try:
            metric.measure(test_case)
            return True, None

        except Exception as e:
            error_message = str(e)

            if attempt == max_retries:
                print(f"\nMaximum retries exceeded for {metric.__class__.__name__}: {error_message}")
                return False, error_message

            if isinstance(e, RateLimitError):
                match = re.search(
                    r"try again in ([\d.]+)s",
                    error_message,
                    re.IGNORECASE
                )
                if match:
                    wait = float(match.group(1)) + 2
                else:
                    wait = min(5 * (2 ** attempt), 60)
                failure_kind = "Rate limit reached"
            elif "invalid json" in error_message.lower():
                wait = min(3 * (2 ** attempt), 30)
                failure_kind = "Evaluation model returned invalid JSON"
            else:
                wait = min(3 * (2 ** attempt), 30)
                failure_kind = "Evaluation request failed"

            wait += random.uniform(0, 2)

            print(f"\n{failure_kind}: {metric.__class__.__name__}")
            print(
                f"Attempt {attempt + 1}/{max_retries}. "
                f"Retrying in {wait:.1f}s..."
            )

            time.sleep(wait)

    return False, "Maximum retries exceeded"


def evaluate_rag_answer(
    question: str,
    generated_answer: str,
    expected_answer: str,
    retrieved_context: list[str],
    judge_llm
) -> dict:

    test_case = LLMTestCase(
        input=question,
        actual_output=generated_answer,
        expected_output=expected_answer,
        retrieval_context=retrieved_context,
        context=retrieved_context
    )

    metrics = {
        "answer_relevancy": AnswerRelevancyMetric(
            threshold=0.7,
            model=judge_llm[3]
        ),

        "answer_correctness": GEval(
            name="Answer Correctness",
            criteria=(
                "Evaluate whether the generated answer is "
                "factually accurate and matches the expected answer."
            ),
            evaluation_params=[
                SingleTurnParams.INPUT,
                SingleTurnParams.ACTUAL_OUTPUT,
                SingleTurnParams.EXPECTED_OUTPUT
            ],
            threshold=0.7,
            model=judge_llm[1]
        ),

        # "faithfulness": FaithfulnessMetric(
        #     threshold=0.7,
        #     model=judge_llm[2]
        # ),

        "hallucination": HallucinationMetric(
            threshold=0.7,
            model=judge_llm[0]
        )
    }

    results = {}

    for name, metric in metrics.items():

        print(f"\nEvaluating: {name}")

        success, error = measure_with_retry(metric, test_case)

        if not success:
            results[name] = {
            "score": None,
            "passed": None,
            "status": "failed",
            "error": error
            }
            continue

        results[name] = {
            "score": float(metric.score),
            "passed": bool(metric.is_successful()),
            "status": "completed"
        }

        print(f"Score: {metric.score}")

        time.sleep(5)

    return results
