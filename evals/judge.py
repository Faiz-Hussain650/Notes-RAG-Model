"""LLM-as-a-judge scores for the generated answers.

Not called deepeval.py, because that name hides the library we import here.
"""
import random
import re
import time

from deepeval.metrics import AnswerRelevancyMetric, GEval, HallucinationMetric
from deepeval.test_case import LLMTestCase, SingleTurnParams
from litellm.exceptions import RateLimitError

THRESHOLD = 0.7
MAX_RETRIES = 6


def seconds_to_wait(error, attempt):
    if isinstance(error, RateLimitError):
        # Groq says how long to wait, e.g. "try again in 7.66s"
        hint = re.search(r"try again in ([\d.]+)s", str(error), re.IGNORECASE)
        wait = float(hint.group(1)) + 2 if hint else min(5 * 2**attempt, 60)
    else:
        # usually the judge returning broken JSON, a retry normally fixes it
        wait = min(3 * 2**attempt, 30)
    return wait + random.uniform(0, 2)


def measure(metric, test_case):
    """Returns the score, or None when every retry failed."""
    name = metric.__class__.__name__

    for attempt in range(MAX_RETRIES + 1):
        try:
            metric.measure(test_case)
            return float(metric.score)
        except Exception as e:
            if attempt == MAX_RETRIES:
                print(f"{name}: giving up, {e}")
                return None
            wait = seconds_to_wait(e, attempt)
            print(f"{name}: {type(e).__name__}, retrying in {wait:.0f}s")
            time.sleep(wait)


def evaluate_rag_answer(question, generated_answer, expected_answer, context, judges):
    test_case = LLMTestCase(
        input=question,
        actual_output=generated_answer,
        expected_output=expected_answer,
        retrieval_context=context,
        context=context,
    )

    # spread over different models and keys to stay under the free tier limits
    metrics = {
        "answer_relevancy": AnswerRelevancyMetric(threshold=THRESHOLD, model=judges[3]),
        "answer_correctness": GEval(
            name="Answer Correctness",
            criteria=(
                "Evaluate whether the generated answer is "
                "factually accurate and matches the expected answer."
            ),
            evaluation_params=[
                SingleTurnParams.INPUT,
                SingleTurnParams.ACTUAL_OUTPUT,
                SingleTurnParams.EXPECTED_OUTPUT,
            ],
            threshold=THRESHOLD,
            model=judges[1],
        ),
        "hallucination": HallucinationMetric(threshold=THRESHOLD, model=judges[0]),
    }

    scores = {}
    for name, metric in metrics.items():
        scores[name] = measure(metric, test_case)
        print(f"{name}: {scores[name]}")
        time.sleep(5)
    return scores
