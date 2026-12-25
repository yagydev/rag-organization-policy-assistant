"""Score search, and optionally answers, against a fixed set of questions.

    python -m scripts.evaluate               # search only
    python -m scripts.evaluate --answers     # also generate answers (calls the chat model)

data/eval_questions.json: [{"question": "...", "expect": ["*kafka*"]}]
"expect" lists file name patterns that count as a correct source. An empty list means
the documents cannot answer the question, so the assistant should say so.
"""
import json
import re
import sys
import time
from fnmatch import fnmatchcase
from pathlib import Path

QUESTIONS = Path("data/eval_questions.json")
TOP_K = 5
REFUSAL = re.compile(r"not (?:found|available|provided|mentioned|covered|specified|included)"
                     r"|(?:does|do) not (?:contain|include|provide|mention|have)|no (?:relevant )?information", re.I)


def load(path: Path) -> list[dict]:
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not cases or not all(isinstance(c.get("question"), str) and isinstance(c.get("expect"), list) for c in cases):
        raise ValueError(f'{path} must be a list of {{"question": "...", "expect": [...]}}')
    return cases


def first_hit(names: list[str], patterns: list[str]) -> int:
    """Position of the first expected source, from 1; 0 if none is there."""
    for position, name in enumerate(names, 1):
        if any(fnmatchcase(name.lower(), p.lower()) for p in patterns):
            return position
    return 0


def refused(answer: str) -> bool:
    # only the opening counts: a long answer may mention one missing detail at the end
    return bool(REFUSAL.search(answer[:250]))


def summarize(rows: list[dict]) -> dict:
    answerable = [r for r in rows if r["expect"]]
    unanswerable = [r for r in rows if not r["expect"]]
    report = {"questions": len(rows)}
    if answerable:
        report[f"source in top {TOP_K}"] = f"{sum(r['rank'] > 0 for r in answerable)}/{len(answerable)}"
        report["source ranked first"] = f"{sum(r['rank'] == 1 for r in answerable)}/{len(answerable)}"
        report["mean reciprocal rank"] = round(sum(1 / r["rank"] for r in answerable if r["rank"]) / len(answerable), 2)
    answered = [r for r in rows if "refused" in r]
    if answered:
        report["answered when it should"] = (f"{sum(not r['refused'] for r in answered if r['expect'])}/"
                                             f"{sum(bool(r['expect']) for r in answered)}")
        report["refused when it should"] = (f"{sum(r['refused'] for r in answered if not r['expect'])}/"
                                            f"{len(unanswerable)}")
    return report


def main(args: list[str]) -> None:
    if args not in ([], ["--answers"]):
        sys.exit("Usage: python -m scripts.evaluate [--answers]")
    if not QUESTIONS.exists():
        sys.exit(f"{QUESTIONS} not found; copy data/eval_questions.example.json and edit it")
    from backend.app.rag.retriever import retrieve_context

    rows = []
    for case in load(QUESTIONS):
        result = retrieve_context(case["question"], top_k=TOP_K, departments=None)
        names = [r["document_name"] for r in result["results"]]
        row = {**case, "rank": first_hit(names, case["expect"]), "sources": names}
        if args:
            from backend.app.rag.generator import generate_answer
            try:
                row["answer"] = generate_answer(query=result["query"], context=result["context"])
                row["refused"] = refused(row["answer"])
            except Exception as error:
                print(f"No answer ({type(error).__name__}): {case['question']}")
            time.sleep(2)  # stay under the chat model's rate limit
        rows.append(row)

    for row in rows:
        wrong = bool(row["expect"]) and not row["rank"]
        if wrong or ("refused" in row and row["refused"] == bool(row["expect"])):
            why = "source not found" if wrong else ("refused" if row["expect"] else "should have refused")
            print(f"MISS ({why}): {row['question']}\n     got: {', '.join(dict.fromkeys(row['sources']))}")
    for name, value in summarize(rows).items():
        print(f"{name}: {value}")
    Path("data/eval_results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
