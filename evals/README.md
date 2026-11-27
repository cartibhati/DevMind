# DevMind RAG Evaluation Suite

This folder contains the evaluation runner (`run_evals.py`), the public fictional demo benchmark (`golden_demo.jsonl`), and the static dashboard generator (`dashboard/generate.py`).

> **Privacy Note:** Private evaluation sets (`evals/golden_set.jsonl`) and local run outputs (`evals/results/baseline_*.json`, `evals/results/eval_*.json`) are `.gitignore`d and never pushed to GitHub. Only demo runs (`demo_*.json`) on the fictional corpus are committed.

---

## Files

* `golden_demo.jsonl`: **44 curated questions** over the fictional `data/demo_corpus/` (*Alex Rivera*, *Jordan Lee*, *Samira Patel*), split evenly into:
  * `tune` (`22` questions: `11` answerable + `11` unanswerable) — used for `--sweep` threshold selection (`0.55`).
  * `test` (`22` questions: `11` answerable + `11` unanswerable) — held-out evaluation split.
* `run_evals.py`: Evaluates retrieval (`hit@1`, `hit@3`, `hit@5`, `mrr`, `abstention_acc`), deterministic RAGAs-style retrieval metrics (`context_precision`, `context_recall`), and opt-in `--ragas` LLM-judged metrics (`faithfulness`, `answer_relevance`) via `scripts/llm_gateway.py` (`"judge"` profile).
* `dashboard/generate.py`: Generates the static HTML dashboard (`evals/dashboard/index.html` and `docs/index.html`) from `demo_*.json` result files.

---

## Usage

```powershell
# Tune abstention threshold on the tune split only
$env:DEVMIND_MODE="demo"
python evals/run_evals.py --golden evals/golden_demo.jsonl --split tune --sweep --output evals/results/demo_tune.json

# Evaluate on the held-out test split
python evals/run_evals.py --golden evals/golden_demo.jsonl --split test --threshold 0.55 --output evals/results/demo_test.json

# Optional: run LLM-judged faithfulness & answer_relevance (requires GROQ_API_KEY / GEMINI_API_KEY or Ollama)
python evals/run_evals.py --golden evals/golden_demo.jsonl --split test --ragas --max-questions 10
```

---

## Schema (`golden_demo.jsonl`)

Each line is a JSON object with:
- `id` (`str`): Unique identifier (`d01`–`d44`).
- `split` (`"tune" | "test"`): Split assignment to prevent threshold overfitting.
- `question` (`str`): Natural-language query.
- `member` (`str | null`): Optional fictional member filter (`"alex"`, `"jordan"`, `"samira"`).
- `source_type` (`str | null`): Optional source filter (`"repos"`, `"certificates"`, `"linkedin"`, `"portfolio"`).
- `category` (`str`): Evaluation category (`single-repo fact`, `tech-stack keyword lookup`, `cross-repo / team-wide`, `certificates / credentials`, `linkedin / portfolio`, `member-scoped: ...`, `unanswerable`).
- `expected_titles` (`list[str]`): Expected document stems (`[]` for unanswerable negative controls).
- `expected_chunks` (`list[dict]`): Expected `{"title": ..., "section": ...}` references.
