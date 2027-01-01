"""Score Analyst V2 research runs against the evaluation corpus.

Reads what one or more runs of a case wrote (`run1/`, `run2/`, ... or a flat
folder) and the corpus in `data/analyst_eval/cases.json`. Per run: markers,
topics, the verifier's own counts. Across runs of the same case: whether each
one led with the same topic. Stdlib only. The details go to `--out`, which the
workflow encrypts; the console shows verdicts and counts.

    python scripts/analyst/eval_research.py --dir data/research --case albrk_equity_discovery --out score.json
    python scripts/analyst/eval_research.py --units      # the workflow's matrix, from BANKS/PERIOD/KIND/CASES
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CASES = REPO / "data" / "analyst_eval" / "cases.json"


def corpus() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))["cases"]


MOST_USD = 5  # a typing mistake must not become a bill


def units(env) -> list[dict]:
    """One job per case, or per bank. Everything that reaches a shell later is checked here."""
    if env.get("BASE_ONLY") == "true":
        return [{"name": "base", "bank": "", "period": "", "kind": "", "case": "", "usd": 0}]
    wanted = [c.strip() for c in env.get("CASES", "").split(",") if c.strip()]
    if wanted:
        cases = {c["case_id"]: c for c in corpus()}
        if unknown := [c for c in wanted if c != "all" and c not in cases]:
            raise SystemExit(f"no such case: {', '.join(unknown)}")
        out = [{"name": i, "case": i, **{k: c[k] for k in ("bank", "period", "kind")}} for i, c in cases.items() if "all" in wanted or i in wanted]
    else:
        period, kind = env.get("PERIOD", ""), env.get("KIND", "")
        out = [{"name": f"{b}-{period}-{kind}", "bank": b, "period": period, "kind": kind, "case": ""} for b in (x.strip().upper() for x in env.get("BANKS", "").split(",")) if b]
    for u in out:
        if not re.fullmatch(r"[A-Z]{2,8}", u["bank"]) or not re.fullmatch(r"\d{4}Q[1-4]", u["period"]) or u["kind"] not in ("consolidated", "unconsolidated"):
            raise SystemExit(f"bad bank, period or kind: {u}")
    if not out:
        raise SystemExit("nothing to research")
    amount = (env.get("MAX_USD") or "0").strip()
    if not re.fullmatch(r"\d+(\.\d+)?", amount) or float(amount) > MOST_USD:
        raise SystemExit(f"max_usd must be a number from 0 to {MOST_USD}")
    for u in out:  # what one investigation may spend
        u["usd"] = round(float(amount) / (len(out) * int(env.get("REPEAT") or 1)), 4)
    return out


def fold(s: str) -> str:
    return s.replace("İ", "I").replace("ı", "i").lower()


def finding_text(f: dict) -> str:
    parts = [f.get("thesis", ""), f.get("materiality_rationale", "")]
    for c in f.get("claims", []):
        parts.append(json.dumps(c, ensure_ascii=False))
    for c in f.get("caveats", []):
        parts.append(c)
    return fold(" ".join(parts))


def score_case(case: dict, run_dir: Path) -> dict:
    tag = f"{case['bank']}_{case['period']}_{case['kind']}"
    findings_p = run_dir / f"findings_{tag}.json"
    verification_p = run_dir / f"verification_{tag}.json"
    if not findings_p.exists() or not verification_p.exists():
        return {"case_id": case["case_id"], "status": "NO_RUN", "detail": f"missing artifacts for {tag}"}

    findings = json.loads(findings_p.read_text(encoding="utf-8"))
    verification = json.loads(verification_p.read_text(encoding="utf-8"))
    verdict_of = {v["finding_id"]: v["verdict"] for v in verification.get("findings", [])}
    verified = [f for f in findings if verdict_of.get(f.get("finding_id")) in ("pass", "flag")]
    texts = [finding_text(f) for f in verified]
    all_text = " ".join(texts)

    problems: list[str] = []
    hits: list[str] = []

    for group in case.get("expected_markers", []):
        matched = [m for m in group if fold(m) in all_text]
        if matched:
            hits.append(f"expected: {matched[0]}")
        else:
            problems.append(f"missing expected marker group {group}")
    for group in case.get("alternative_markers", []):
        matched = [m for m in group if fold(m) in all_text]
        if matched:
            hits.append(f"alternative: {matched[0]}")
    for m in case.get("forbidden_markers", []):
        if re.search(rf"\b{re.escape(fold(m))}\b", all_text):
            problems.append(f"FORBIDDEN marker present: {m}")

    for tool in case.get("required_evidence_tools", []):
        evid_p = run_dir / f"evidence_{tag}.jsonl"
        cited = set()
        if evid_p.exists():
            by_id = {}
            for line in evid_p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    by_id[rec["evidence_id"]] = rec["tool"]
            for f in verified:
                for c in f.get("claims", []):
                    for eid in c.get("evidence_ids", []):
                        if eid in by_id:
                            cited.add(by_id[eid])
        if tool not in cited:
            problems.append(f"required evidence tool not cited by a verified finding: {tool}")

    topics = [f.get("topic_id") for f in verified]
    for group in case.get("expected_topics", []):
        if any(t in topics for t in group):
            hits.append(f"topic: {next(t for t in topics if t in group)}")
        else:
            problems.append(f"no finding on any of {group}")

    agenda_p = run_dir / f"agenda_{tag}.json"
    for t in json.loads(agenda_p.read_text(encoding="utf-8"))["outcome"] if agenda_p.exists() else []:
        if t["outcome"] in ("unanswered", "failed_checks"):
            problems.append(f"topic of the quarter left without an answer: {t['topic']} ({t['outcome']})")

    abstained = not verified
    if abstained and not case.get("abstention_ok", False) and case.get("expected_markers"):
        problems.append("abstained where a material finding was expected")
    if abstained and case.get("abstention_ok", False):
        hits.append("abstention (acceptable)")

    summ = verification.get("summary", {})
    for metric in ("unsupported_numeric_claims", "association_mismatches", "contradictions", "reversed_directions"):
        if summ.get(metric, 0) > 0:
            problems.append(f"verifier: {metric}={summ[metric]} (publication bar is zero)")

    status = "PASS" if not problems else "FAIL"
    return {
        "case_id": case["case_id"], "status": status,
        "lead": topics[0] if topics else None, "topics": topics,
        "verified_findings": len(verified), "emitted_findings": len(findings),
        "hits": hits, "problems": problems, "verifier_summary": summ,
    }


def score_runs(case: dict, folder: Path) -> dict:
    """Every run of one case, and whether they tell the same main story."""
    dirs = sorted(p for p in folder.glob("run*") if p.is_dir()) or [folder]
    runs = [score_case(case, d) for d in dirs]
    ran = [r for r in runs if r["status"] != "NO_RUN"]
    leads = [r["lead"] for r in ran]
    sets = [set(r["topics"]) for r in ran]
    return {
        "case_id": case["case_id"], "runs": runs, "ran": len(ran), "passed": sum(r["status"] == "PASS" for r in ran),
        "same_lead": len(set(leads)) <= 1 if ran else None,
        "topics_in_every_run": len(set.intersection(*sets)) if sets else 0, "topics_in_any_run": len(set.union(*sets)) if sets else 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, default=REPO / "data" / "research")
    ap.add_argument("--case")
    ap.add_argument("--out", type=Path, help="write the full scores here; without it they are printed")
    ap.add_argument("--units", action="store_true")
    a = ap.parse_args()
    if a.units:
        print("units=" + json.dumps(units(os.environ)))
        return 0
    cases = [c for c in corpus() if a.case in (None, c["case_id"])]
    if not cases:
        print(f"no such case: {a.case}", file=sys.stderr)
        return 2
    scores = [score_runs(c, a.dir) for c in cases]
    if a.out:
        a.out.write_text(json.dumps(scores, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in scores:
        if not s["ran"]:
            print(f"{s['case_id']}: NO_RUN")
            continue
        print(f"{s['case_id']}: {s['passed']}/{s['ran']} runs pass, same lead topic: {'yes' if s['same_lead'] else 'NO'}, "
              f"topics in every run {s['topics_in_every_run']} of {s['topics_in_any_run']}")
        if not a.out:
            for r in s["runs"]:
                for mark, lines in (("+", r.get("hits", [])), ("!", r.get("problems", []))):
                    for line in lines:
                        print(f"    {mark} {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
