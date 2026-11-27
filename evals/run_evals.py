# -*- coding: utf-8 -*-
"""
DevMind -- RAG Evaluation Runner
==================================
Loads evals/golden_set.jsonl (43 questions) and evaluates the DevMindRetriever
against ground-truth chunk titles.

Metrics:
    hit@1, hit@3, hit@5  -- fraction of questions where a correct title appears in top-k
    MRR                   -- Mean Reciprocal Rank (rank of first correct title)
    abstention_acc        -- For negative controls: fraction where ALL scores < threshold

Usage:
    python evals/run_evals.py
    python evals/run_evals.py --threshold 0.35
    python evals/run_evals.py --compare evals/results/baseline_pre_chunk_cleanup.json
    python evals/run_evals.py --sweep                      # tune threshold
    python evals/run_evals.py --k 10 --threshold 0.4
    python evals/run_evals.py --output evals/results/baseline_pre_chunk_cleanup.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

# Fix Windows cp1252 terminal encoding issues
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
EVALS_DIR = BASE_DIR / "evals"
RESULTS_DIR = EVALS_DIR / "results"
GOLDEN_SET_PATH = EVALS_DIR / "golden_set.jsonl"

# Ensure scripts/ is importable
_SCRIPTS_DIR = BASE_DIR / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from retrieval import DevMindRetriever, DEFAULT_MODEL  # noqa: E402
from llm_gateway import LLMGatewayError, generate as gateway_generate, judge as gateway_judge  # noqa: E402

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DEFAULT_THRESHOLD = 0.55  # abstention score threshold (tuned via --sweep)
DEFAULT_K = 5


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _git_hash() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, cwd=BASE_DIR
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _load_golden_set(path: Path) -> list[dict]:
    items = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def _rank_of_first_hit(results: list[dict], expected_titles: set[str]) -> int | None:
    """Return 1-based rank of the first hit, or None if no hit in results."""
    for rank, r in enumerate(results, 1):
        if r.get("title", "") in expected_titles:
            return rank
    return None


def compute_context_precision(retrieved_titles: list[str], expected_titles: set[str]) -> float:
    """Fraction of retrieved top-k chunks whose title is in expected_titles."""
    if not retrieved_titles:
        return 0.0
    hits = sum(1 for t in retrieved_titles if t in expected_titles)
    return round(hits / len(retrieved_titles), 4)


def compute_context_recall(retrieved_titles: list[str], expected_titles: set[str]) -> float:
    """Fraction of expected_titles that appear in retrieved_titles."""
    if not expected_titles:
        return 1.0
    retrieved_set = set(retrieved_titles)
    hits = sum(1 for t in expected_titles if t in retrieved_set)
    return round(hits / len(expected_titles), 4)


def _judge_ragas_pair(question: str, results: list[dict]) -> dict:
    """
    Lightweight LLM-as-judge equivalent of RAGAs faithfulness & answer_relevance
    using scripts/llm_gateway.py. Returns None scores if no LLM is reachable.
    """
    context_text = "\n\n".join(
        f"[{i+1}] {r.get('title', '?')} ({r.get('section', '')}): {r.get('content', '')}"
        for i, r in enumerate(results)
    )
    try:
        answer = gateway_generate(
            [
                {
                    "role": "system",
                    "content": (
                        "Answer the question using ONLY the provided context. "
                        "If the context does not contain the answer, say 'I don't have that in the portfolio.'"
                    ),
                },
                {"role": "user", "content": f"Context:\n{context_text}\n\nQuestion: {question}"},
            ],
            temperature=0.1,
            max_tokens=300,
        )
        faith = gateway_judge(
            f"Context:\n{context_text}\n\nAnswer:\n{answer}\n\n"
            "Score faithfulness from 0.0 to 1.0: what fraction of claims in the Answer are "
            "directly supported by the Context without extrapolation?",
        )
        rel = gateway_judge(
            f"Question: {question}\n\nAnswer:\n{answer}\n\n"
            "Score answer_relevance from 0.0 to 1.0: how directly and completely does the Answer "
            "address the Question?",
        )
        return {
            "generated_answer": answer,
            "faithfulness": faith["score"],
            "answer_relevance": rel["score"],
        }
    except LLMGatewayError as exc:
        return {
            "generated_answer": None,
            "faithfulness": None,
            "answer_relevance": None,
            "ragas_error": str(exc),
        }


# ---------------------------------------------------------------------------
# Core evaluation
# ---------------------------------------------------------------------------

def run_evaluation(
    retriever: DevMindRetriever,
    golden_set: list[dict],
    k: int = DEFAULT_K,
    threshold: float = DEFAULT_THRESHOLD,
    ragas: bool = False,
) -> dict:
    """Run evaluation and return a results dict."""

    # Per-question results
    question_results = []

    # Aggregate accumulators
    hits_at = {1: 0, 3: 0, 5: 0}
    mrr_sum = 0.0
    ctx_prec_sum = 0.0
    ctx_rec_sum = 0.0
    faith_scores: list[float] = []
    rel_scores: list[float] = []
    answerable_count = 0

    # Negative controls
    abstention_correct = 0
    abstention_total = 0

    # Per-category
    categories: dict[str, dict] = defaultdict(lambda: {
        "total": 0, "hits_at_1": 0, "hits_at_3": 0, "hits_at_5": 0,
        "mrr_sum": 0.0, "abstention_total": 0, "abstention_correct": 0
    })

    for item in golden_set:
        qid = item["id"]
        question = item["question"]
        member = item.get("member")
        source_type = item.get("source_type")
        category = item.get("category", "unknown")
        expected_titles = set(item.get("expected_titles", []))
        expected_chunks = item.get("expected_chunks", [])
        is_negative = len(expected_titles) == 0 and len(expected_chunks) == 0

        # Run retrieval
        results = retriever.search(
            query=question,
            top_k=max(k, 5),
            source_type=source_type,
            member=member,
        )

        qr = {
            "id": qid,
            "question": question,
            "category": category,
            "member": member,
            "source_type": source_type,
            "is_negative": is_negative,
            "retrieved_titles": [r.get("title", "") for r in results],
            "retrieved_scores": [round(r.get("score", 0), 4) for r in results],
            "expected_titles": sorted(expected_titles),
        }

        categories[category]["total"] += 1

        if is_negative:
            # Abstention: pass if ALL top-k scores are below threshold
            top_scores = [r.get("score", 0) for r in results[:k]]
            abstained = all(s < threshold for s in top_scores) if top_scores else True
            abstention_total += 1
            abstention_correct += int(abstained)
            categories[category]["abstention_total"] += 1
            categories[category]["abstention_correct"] += int(abstained)
            qr["abstained"] = abstained
            qr["max_score"] = max(top_scores, default=0.0)
        else:
            # Positive: compute hit@k and MRR
            answerable_count += 1
            rank = _rank_of_first_hit(results[:k], expected_titles)
            hit1 = _rank_of_first_hit(results[:1], expected_titles) is not None
            hit3 = _rank_of_first_hit(results[:3], expected_titles) is not None
            hit5 = _rank_of_first_hit(results[:5], expected_titles) is not None
            rr = (1.0 / rank) if rank else 0.0

            hits_at[1] += int(hit1)
            hits_at[3] += int(hit3)
            hits_at[5] += int(hit5)
            mrr_sum += rr

            top_k_titles = [r.get("title", "") for r in results[:k]]
            c_prec = compute_context_precision(top_k_titles, expected_titles)
            c_rec = compute_context_recall(top_k_titles, expected_titles)
            ctx_prec_sum += c_prec
            ctx_rec_sum += c_rec

            categories[category]["hits_at_1"] += int(hit1)
            categories[category]["hits_at_3"] += int(hit3)
            categories[category]["hits_at_5"] += int(hit5)
            categories[category]["mrr_sum"] += rr

            qr["hit@1"] = hit1
            qr["hit@3"] = hit3
            qr["hit@5"] = hit5
            qr["rr"] = round(rr, 4)
            qr["rank"] = rank
            qr["context_precision"] = c_prec
            qr["context_recall"] = c_rec

            if ragas:
                ragas_out = _judge_ragas_pair(question, results[:k])
                qr.update(ragas_out)
                if ragas_out.get("faithfulness") is not None:
                    faith_scores.append(ragas_out["faithfulness"])
                if ragas_out.get("answer_relevance") is not None:
                    rel_scores.append(ragas_out["answer_relevance"])

        question_results.append(qr)

    # Aggregate
    def safe_div(a, b):
        return round(a / b, 4) if b else 0.0

    agg = {
        "hit@1": safe_div(hits_at[1], answerable_count),
        "hit@3": safe_div(hits_at[3], answerable_count),
        "hit@5": safe_div(hits_at[5], answerable_count),
        "mrr": safe_div(mrr_sum, answerable_count),
        "abstention_acc": safe_div(abstention_correct, abstention_total),
        "context_precision": safe_div(ctx_prec_sum, answerable_count),
        "context_recall": safe_div(ctx_rec_sum, answerable_count),
        "faithfulness": round(sum(faith_scores) / len(faith_scores), 4) if faith_scores else None,
        "answer_relevance": round(sum(rel_scores) / len(rel_scores), 4) if rel_scores else None,
        "answerable_count": answerable_count,
        "abstention_count": abstention_total,
    }

    # Per-category breakdown
    cat_breakdown = {}
    for cat, c in sorted(categories.items()):
        pos = c["total"] - c["abstention_total"]
        neg = c["abstention_total"]
        cat_breakdown[cat] = {
            "total": c["total"],
            "hit@1": safe_div(c["hits_at_1"], pos),
            "hit@3": safe_div(c["hits_at_3"], pos),
            "hit@5": safe_div(c["hits_at_5"], pos),
            "mrr": safe_div(c["mrr_sum"], pos),
            "abstention_acc": safe_div(c["abstention_correct"], neg),
        }

    return {
        "aggregate": agg,
        "per_category": cat_breakdown,
        "per_question": question_results,
    }


# ---------------------------------------------------------------------------
# Threshold sweep
# ---------------------------------------------------------------------------

def sweep_threshold(retriever, golden_set, k=DEFAULT_K):
    """Sweep abstention threshold values and pick the best one."""
    negatives = [q for q in golden_set if not q.get("expected_titles")]
    positives = [q for q in golden_set if q.get("expected_titles")]

    thresholds = [round(0.05 * i, 2) for i in range(4, 14)]  # 0.20 to 0.65
    print("\n[Threshold Sweep]")
    print(f"  {'Threshold':>10}  {'AbstAcc':>9}  {'Hit@5(pos)':>11}  {'Score':>7}")
    print("  " + "-" * 44)

    best_score = -1.0
    best_t = DEFAULT_THRESHOLD
    results_by_t = {}

    for t in thresholds:
        result = run_evaluation(retriever, golden_set, k=k, threshold=t)
        agg = result["aggregate"]
        abs_acc = agg["abstention_acc"]
        h5 = agg["hit@5"]
        # Combined score: equal weight to both
        combined = 0.5 * abs_acc + 0.5 * h5
        print(f"  {t:>10.2f}  {abs_acc:>9.4f}  {h5:>11.4f}  {combined:>7.4f}")
        results_by_t[t] = combined
        if combined > best_score:
            best_score = combined
            best_t = t

    print(f"\n  >> Best threshold: {best_t} (combined score: {best_score:.4f})")
    return best_t


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def _bar(value: float, width: int = 20) -> str:
    try:
        filled = int(round(value * width))
        return "\u2588" * filled + "\u2591" * (width - filled)
    except Exception:
        filled = int(round(value * width))
        return "#" * filled + "." * (width - filled)


def print_report(results: dict, k: int, threshold: float):
    agg = results["aggregate"]
    cats = results["per_category"]

    print("\n" + "=" * 70)
    print(" DevMind RAG Evaluation Report")
    print("=" * 70)
    print(f"  Answerable questions : {agg['answerable_count']}")
    print(f"  Negative controls    : {agg['abstention_count']}")
    print(f"  Abstention threshold : {threshold}")
    print(f"  k                    : {k}")
    print()
    print(f"  {'Metric':<20} {'Score':>7}  {'Bar'}")
    print(f"  {'-'*60}")
    print(f"  {'Hit@1':<20} {agg['hit@1']:>7.4f}  {_bar(agg['hit@1'])}")
    print(f"  {'Hit@3':<20} {agg['hit@3']:>7.4f}  {_bar(agg['hit@3'])}")
    print(f"  {'Hit@5':<20} {agg['hit@5']:>7.4f}  {_bar(agg['hit@5'])}")
    print(f"  {'MRR':<20} {agg['mrr']:>7.4f}  {_bar(agg['mrr'])}")
    print(f"  {'Abstention Acc':<20} {agg['abstention_acc']:>7.4f}  {_bar(agg['abstention_acc'])}")
    print(f"  {'Context Precision (RAGAs-style retrieval)':<42} {agg['context_precision']:>7.4f}  {_bar(agg['context_precision'])}")
    print(f"  {'Context Recall (RAGAs-style retrieval)':<42} {agg['context_recall']:>7.4f}  {_bar(agg['context_recall'])}")
    if agg.get("faithfulness") is not None:
        print(f"  {'Faithfulness (LLM-judged)':<42} {agg['faithfulness']:>7.4f}  {_bar(agg['faithfulness'])}")
    if agg.get("answer_relevance") is not None:
        print(f"  {'Answer Relevance (LLM-judged)':<42} {agg['answer_relevance']:>7.4f}  {_bar(agg['answer_relevance'])}")

    print("\n" + "-" * 70)
    print(" Per-Category Breakdown")
    print("-" * 70)
    header = f"  {'Category':<32} {'H@1':>6} {'H@3':>6} {'H@5':>6} {'MRR':>6} {'AbsAcc':>8}"
    print(header)
    print(f"  {'-'*66}")

    # Sort by hit@5 ascending to show weakest first
    sorted_cats = sorted(cats.items(), key=lambda x: x[1]["hit@5"])
    for cat, c in sorted_cats:
        h1 = f"{c['hit@1']:.3f}" if c["total"] > c["abstention_acc"] or c["total"] > 0 else "  —  "
        h3 = f"{c['hit@3']:.3f}"
        h5 = f"{c['hit@5']:.3f}"
        mrr = f"{c['mrr']:.3f}"
        abs_acc = f"{c['abstention_acc']:.3f}" if c.get("abstention_acc", 0) > 0 or cat == "unanswerable" else "  —  "
        print(f"  {cat:<32} {h1:>6} {h3:>6} {h5:>6} {mrr:>6} {abs_acc:>8}")

    print()

    # Per-question failures
    failures = [
        q for q in results["per_question"]
        if not q.get("is_negative") and not q.get("hit@5", True)
    ]
    if failures:
        print(f"\n  ❌ Questions with no hit@5 ({len(failures)}):")
        for f in failures:
            print(f"     [{f['id']}] {f['question'][:60]}")
            print(f"        expected: {f['expected_titles'][:2]}")
            print(f"        got:      {f['retrieved_titles'][:3]}")
    print("=" * 70)


def print_compare(current: dict, previous: dict, prev_path: str):
    cur_agg = current["aggregate"]
    prv_agg = previous["aggregate"]

    print("\n" + "=" * 70)
    print(f" Comparison vs {Path(prev_path).name}")
    print("=" * 70)
    metrics = ["hit@1", "hit@3", "hit@5", "mrr", "abstention_acc"]
    print(f"  {'Metric':<20} {'Previous':>9} {'Current':>9} {'Delta':>8}")
    print(f"  {'-'*50}")
    for m in metrics:
        prev_v = prv_agg.get(m, 0)
        cur_v = cur_agg.get(m, 0)
        delta = cur_v - prev_v
        arrow = "▲" if delta > 0.001 else ("▼" if delta < -0.001 else "─")
        print(f"  {m:<20} {prev_v:>9.4f} {cur_v:>9.4f} {arrow}{abs(delta):>7.4f}")

    # Per-category delta
    print(f"\n  Per-Category Hit@5 Delta:")
    prev_cats = previous.get("per_category", {})
    cur_cats = current.get("per_category", {})
    all_cats = sorted(set(list(prev_cats.keys()) + list(cur_cats.keys())))
    for cat in all_cats:
        prev_h5 = prev_cats.get(cat, {}).get("hit@5", 0)
        cur_h5 = cur_cats.get(cat, {}).get("hit@5", 0)
        delta = cur_h5 - prev_h5
        arrow = "▲" if delta > 0.001 else ("▼" if delta < -0.001 else "─")
        print(f"    {cat:<32} {prev_h5:.3f} → {cur_h5:.3f}  {arrow}{abs(delta):.3f}")
    print("=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="DevMind RAG Evaluation Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    default_golden = (
        str(EVALS_DIR / "golden_demo.jsonl")
        if os.getenv("DEVMIND_MODE", "").strip().lower() == "demo" or not GOLDEN_SET_PATH.exists()
        else str(GOLDEN_SET_PATH)
    )
    parser.add_argument("--golden", default=default_golden,
                        help="Path to golden set JSONL")
    parser.add_argument("--db", default=None,
                        help="Optional path to ChromaDB directory (defaults to DEVMIND_MODE)")
    parser.add_argument("--split", default="all", choices=["all", "tune", "test"],
                        help="Filter golden set by split field (default: all)")
    parser.add_argument("--max-questions", type=int, default=None,
                        help="Cap number of questions evaluated (protects LLM quota)")
    parser.add_argument("--k", type=int, default=DEFAULT_K,
                        help=f"Retrieval top-k (default: {DEFAULT_K})")
    parser.add_argument("--threshold", "-t", type=float, default=DEFAULT_THRESHOLD,
                        help=f"Abstention score threshold (default: {DEFAULT_THRESHOLD})")
    parser.add_argument("--sweep", action="store_true",
                        help="Sweep threshold values and pick best (ignores --threshold)")
    parser.add_argument("--ragas", action="store_true",
                        help="Enable LLM-judged faithfulness and answer_relevance via llm_gateway")
    parser.add_argument("--output", "-o", default=None,
                        help="Save results JSON to this path (default: auto timestamp)")
    parser.add_argument("--compare", "-c", default=None,
                        help="Path to a previous result JSON to diff against")
    parser.add_argument("--no-save", action="store_true",
                        help="Don't save result to disk")
    args = parser.parse_args()

    golden_set = _load_golden_set(Path(args.golden))
    if args.split != "all":
        golden_set = [q for q in golden_set if q.get("split") == args.split]
    if args.max_questions is not None and args.max_questions > 0:
        golden_set = golden_set[:args.max_questions]
    print(f"[DevMind Evals] Loaded {len(golden_set)} questions from {args.golden} (split={args.split})")

    print("[DevMind Evals] Initialising retriever ...")
    retriever = DevMindRetriever(db_path=args.db)
    stats = retriever.stats()
    print(f"  Collection: {stats['collection']}, {stats['total_chunks']} chunks, "
          f"{stats['total_members']} members")

    threshold = args.threshold
    if args.sweep:
        threshold = sweep_threshold(retriever, golden_set, k=args.k)

    print(f"\n[DevMind Evals] Running evaluation (k={args.k}, threshold={threshold}, ragas={args.ragas}) ...")
    t0 = time.time()
    results = run_evaluation(retriever, golden_set, k=args.k, threshold=threshold, ragas=args.ragas)
    elapsed = time.time() - t0
    print(f"  Done in {elapsed:.1f}s")

    # Print report
    print_report(results, k=args.k, threshold=threshold)

    # Enrich with run metadata
    run_meta = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_hash(),
        "total_chunks": stats["total_chunks"],
        "threshold": threshold,
        "k": args.k,
        "model": DEFAULT_MODEL,
        "golden_set_size": len(golden_set),
        "split": args.split,
        "mode": os.getenv("DEVMIND_MODE", "auto"),
    }
    full_output = {**run_meta, **results}

    # Save
    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        if args.output:
            out_path = Path(args.output)
        else:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            out_path = RESULTS_DIR / f"eval_{ts}.json"
        out_path.write_text(json.dumps(full_output, indent=2), encoding="utf-8")
        print(f"\n[DevMind Evals] Results saved to {out_path}")

    # Compare
    if args.compare:
        cmp_path = Path(args.compare)
        if cmp_path.exists():
            prev = json.loads(cmp_path.read_text(encoding="utf-8"))
            print_compare(results, prev, str(cmp_path))
        else:
            print(f"[WARN] Compare file not found: {cmp_path}")

    # Print weakest categories
    cats = results["per_category"]
    sorted_cats = sorted(
        [(cat, c["hit@5"]) for cat, c in cats.items() if c["total"] > c.get("abstention_total", 0)],
        key=lambda x: x[1]
    )
    if sorted_cats:
        print(f"\n⚠️  Weakest categories by Hit@5:")
        for cat, h5 in sorted_cats[:3]:
            print(f"     {cat:<35} {h5:.3f}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
