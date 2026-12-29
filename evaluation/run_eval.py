"""LAWTRACE evaluation lab.   python -m evaluation.run_eval   (from the repo root)

Measures, on a dev split (used while building) and a held-out test split (written before tuning,
never tuned on):

* Retrieval: Hit@1, Hit@3, Hit@5 and MRR.
    - answer-level: a retrieved guide/concept/case also counts if it cites the expected provision
      (that is what the user sees: the answer built from it cites that provision)
    - strict: only the exact expected document id counts
* Routing accuracy: smalltalk vs legal vs general, for the full system.
* Ablation: the same retrieval metrics for each retriever configuration.

Writes evaluation/results.json (shown in the app's Lab page) and evaluation/results.md.
Optional: --ragas runs RAGAS faithfulness / answer relevancy when ragas and an AI key are configured.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("WEB_FALLBACK", "false")  # evaluation stays offline and deterministic
os.environ.setdefault("LLM_PROVIDER", "offline")  # no network calls during evaluation
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from lawtrace import conversation, knowledge  # noqa: E402
from lawtrace.generation import respond  # noqa: E402
from lawtrace.generation.llm import Engine  # noqa: E402
from lawtrace.retrieval import ABLATIONS, get_index, search  # noqa: E402

OFFLINE = Engine("offline")


def load(split: str | None = None) -> list[dict]:
    items = json.loads((HERE / "eval_set.json").read_text(encoding="utf-8"))
    return [i for i in items if split in (None, i.get("split"))]


def _history(item: dict) -> list[dict]:
    return [{"role": "user", "content": h} for h in item.get("history", [])]


def _matches(doc: dict, expected: set[str], strict: bool) -> bool:
    if doc["id"] in expected:
        return True
    return (not strict) and doc["type"] in ("guide", "concept", "case") and bool(expected & set(doc.get("refs", [])))


def bootstrap_ci(hits: list[float], n: int = 2000, seed: int = 7) -> tuple[float, float]:
    """95% bootstrap confidence interval for a mean of 0/1 outcomes."""
    import random

    rng = random.Random(seed)
    means = sorted(sum(rng.choice(hits) for _ in hits) / len(hits) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def retrieval_metrics(items: list[dict], config, k: int = 5) -> dict:
    idf = get_index().bm25.idf
    out = {}
    for strict in (False, True):
        h1 = h3 = h5 = rr = 0.0
        n = 0
        misses = []
        firsts: list[float] = []
        t0 = time.perf_counter()
        for it in items:
            if not it["expected"]:
                continue
            n += 1
            q = conversation.resolve(it["q"], _history(it), idf).query
            res, _ = search(q, k=k, config=config)
            exp = set(it["expected"])
            rank = next((r + 1 for r, d in enumerate(res) if _matches(d, exp, strict)), None)
            h1 += rank == 1
            firsts.append(1.0 if rank == 1 else 0.0)
            h3 += rank is not None and rank <= 3
            h5 += rank is not None
            rr += 1 / rank if rank else 0
            if rank != 1 and not strict:
                misses.append({"q": it["q"], "expected": it["expected"], "got": [d["id"] for d in res[:3]]})
        ms = (time.perf_counter() - t0) * 1000 / max(n, 1)
        key = "strict" if strict else "answer"
        lo, hi = bootstrap_ci(firsts) if firsts else (0.0, 0.0)
        out[key] = {"n": n, "hit@1": h1 / n, "hit@3": h3 / n, "hit@5": h5 / n, "mrr": rr / n, "ms_per_query": round(ms, 1),
                    "hit@1_ci": [round(lo, 3), round(hi, 3)]}
        if not strict:
            out["misses"] = misses
    return out


def routing_metrics(items: list[dict]) -> dict:
    ok, rows = 0, []
    by_route: dict[str, list[int]] = {}
    for it in items:
        t = respond(it["q"], _history(it), engine=OFFLINE)
        got = "legal" if t.route in ("legal", "partial") else t.route
        want = it["route"]
        hit = got == want
        ok += hit
        by_route.setdefault(want, [0, 0])
        by_route[want][0] += hit
        by_route[want][1] += 1
        if not hit:
            rows.append({"q": it["q"], "expected": want, "got": t.route})
    return {"accuracy": ok / len(items), "n": len(items),
            "by_route": {k: {"correct": v[0], "n": v[1]} for k, v in by_route.items()}, "errors": rows}


def evaluate() -> dict:
    dev, test = load("dev"), load("test")
    full = ABLATIONS["LAWTRACE v2 (full)"]
    result = {
        "generated": dt.date.today().isoformat(),
        "corpus": knowledge.stats(),
        "retrievers": get_index().retriever_names,
        "dev": retrieval_metrics(dev, full),
        "test": retrieval_metrics(test, full),
        "routing": {"dev": routing_metrics(dev), "test": routing_metrics(test)},
        "ablation": [],
        "notes": ("The test split was written before the v2 engine was built and was not used for tuning; fusion weights "
                  "were chosen by grid search on the dev split. Answer-level metrics credit a retrieved guide, concept or "
                  "case that cites the expected provision. With about 45 test questions, one question moves Hit@1 by "
                  "about 2 points, so configurations within the confidence interval are statistically tied."),
    }
    for name, cfg in ABLATIONS.items():
        d = retrieval_metrics(dev, cfg)
        t = retrieval_metrics(test, cfg)
        result["ablation"].append({"name": name, "dev": {k: v for k, v in d["answer"].items()},
                                   "test": {k: v for k, v in t["answer"].items()}})
    # backwards-compatible top-level keys used by older UI code
    result.update({"n": result["test"]["answer"]["n"], "hit@1": result["test"]["answer"]["hit@1"],
                   "hit@5": result["test"]["answer"]["hit@5"], "mrr": result["test"]["answer"]["mrr"],
                   "refusal_accuracy": result["routing"]["test"]["accuracy"]})
    return result


def markdown(m: dict) -> str:
    def row(name, d):
        return f"| {name} | {d['hit@1']:.1%} | {d['hit@3']:.1%} | {d['hit@5']:.1%} | {d['mrr']:.3f} | {d['ms_per_query']} ms |"

    out = ["### Retrieval (held-out test split, answer-level)", "",
           "| Configuration | Hit@1 | Hit@3 | Hit@5 | MRR | Latency |", "|---|---|---|---|---|---|"]
    out += [row(a["name"], a["test"]) for a in m["ablation"]]
    out += ["", "### Full system", "", "| Split | Questions | Hit@1 | Hit@5 | MRR | Strict Hit@1 | Routing accuracy |", "|---|---|---|---|---|---|---|"]
    for s in ("dev", "test"):
        a, st, r = m[s]["answer"], m[s]["strict"], m["routing"][s]
        ci = a.get("hit@1_ci", [0, 0])
        out.append(f"| {s} | {a['n']} legal + {r['n'] - a['n']} other | {a['hit@1']:.1%} (95% CI {ci[0]:.0%}–{ci[1]:.0%}) | {a['hit@5']:.1%} | {a['mrr']:.3f} | {st['hit@1']:.1%} | {r['accuracy']:.1%} |")
    out += ["", f"_{m['notes']}_"]
    return "\n".join(out) + "\n"


def ragas_eval():  # pragma: no cover - needs network + keys
    from datasets import Dataset
    from ragas import evaluate as r_eval
    from ragas.metrics import answer_relevancy, faithfulness

    from lawtrace.generation import ask

    items = [i for i in load("test") if i["expected"]][:20]
    rows = {"question": [], "answer": [], "contexts": []}
    for it in items:
        out = ask(it["q"])
        rows["question"].append(it["q"])
        rows["answer"].append(out["answer"])
        rows["contexts"].append([r.get("text", "") for r in out["results"]])
    print(r_eval(Dataset.from_dict(rows), metrics=[faithfulness, answer_relevancy]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ragas", action="store_true")
    ap.add_argument("--show-misses", action="store_true")
    a = ap.parse_args()
    m = evaluate()
    (HERE / "results.json").write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    (HERE / "results.md").write_text(markdown(m), encoding="utf-8")
    print(markdown(m))
    if a.show_misses:
        for s in ("dev", "test"):
            for x in m[s]["misses"]:
                print(s, "not first:", x)
            for x in m["routing"][s]["errors"]:
                print(s, "routing:", x)
    if a.ragas:
        ragas_eval()
