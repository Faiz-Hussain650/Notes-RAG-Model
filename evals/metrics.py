"""Retrieval metrics for a single question."""
import math


def dcg(relevances):
    return sum((2**rel - 1) / math.log2(i + 1) for i, rel in enumerate(relevances, 1))


def retrieval_metrics(retrieved, required_chunks, question_type=None):
    """
    retrieved:        chunk ids in the order the retriever returned them
    required_chunks:  golden chunks, each with a chunk_id and a relevance of 0-4
    """
    relevance = {c["chunk_id"]: float(c["relevant"]) for c in required_chunks}
    hits = len(set(retrieved) & set(relevance))

    # ranks (starting at 1) where a relevant chunk showed up
    ranks = [i for i, chunk_id in enumerate(retrieved, 1) if chunk_id in relevance]

    ideal = sorted(relevance.values(), reverse=True)[: len(retrieved)]
    ideal_dcg = dcg(ideal)
    actual_dcg = dcg([relevance.get(chunk_id, 0) for chunk_id in retrieved])

    return {
        # questions marked "invalid" have no answer in the notes, finding nothing is right
        "hit_rate": 1 if hits or question_type == "invalid" else 0,
        "recall": hits / len(relevance) if relevance else 0,
        "precision": hits / len(retrieved) if retrieved else 0,
        "mrr": 1 / ranks[0] if ranks else 0,
        "map": sum(n / rank for n, rank in enumerate(ranks, 1)) / len(relevance)
        if relevance
        else 0,
        "ndcg": actual_dcg / ideal_dcg if ideal_dcg else 0,
    }
