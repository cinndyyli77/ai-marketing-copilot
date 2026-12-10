"""End-to-end test against a running API (for example the Docker container).

    python scripts/api_smoke_test.py                       # http://localhost:8000, mode=auto
    python scripts/api_smoke_test.py --mode live           # force real Groq calls (needs the key in the container)

Uses only the Python standard library. Writes:
    test_results/api_test_results.json   every request, status, pass/fail, latency
    test_results/api_test_results.md     summary table for the report
    test_results/responses/*.json        the generated plans and summaries
"""
import argparse
import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRIEFS = ROOT / "genai_planner" / "campaign_briefs"
OUT = ROOT / "test_results"
SAMPLES = ["savings_account", "credit_card", "retirement_product"]


def request(base, method, path, body=None, form=None, timeout=180):
    data, headers = None, {}
    if body is not None:
        data, headers = json.dumps(body).encode(), {"Content-Type": "application/json"}
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as err:
        status, raw = err.code, err.read()
    except Exception as err:  # server down, timeout
        return 0, {"error": str(err)}, (time.perf_counter() - started) * 1000
    latency = (time.perf_counter() - started) * 1000
    try:
        payload = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        payload = raw.decode(errors="replace")
    return status, payload, latency


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--mode", choices=["auto", "live", "cached"], default="auto")
    parser.add_argument("--pause", type=float, default=None,
                        help="Seconds to wait between live generation calls (Groq rate limits). "
                             "Default: 20 when a key is configured, otherwise 0.")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    (OUT / "responses").mkdir(parents=True, exist_ok=True)
    results = []

    def check(name, endpoint, status, payload, latency, expected, ok_extra=True, note=""):
        passed = status == expected and ok_extra
        results.append({"test": name, "endpoint": endpoint, "expected_status": expected,
                        "status": status, "passed": passed, "latency_ms": round(latency, 1),
                        "note": note})
        print(f"{'PASS' if passed else 'FAIL'}  {status:>3}  {latency:8.0f} ms  {name}"
              + (f"  [{note}]" if note else ""))
        return passed

    # 1. System and data
    s, health, ms = request(base, "GET", "/health")
    if s == 0:
        raise SystemExit(f"Cannot reach {base}: {health['error']}. Is the container running?")
    check("Health check", "GET /health", s, health, ms, 200,
          note=f"key configured: {health.get('groq_api_key_configured')}")
    live = bool(health.get("groq_api_key_configured")) and args.mode != "cached"
    pause = args.pause if args.pause is not None else (20 if live else 0)

    s, ins, ms = request(base, "GET", "/customer-insights")
    check("Customer insights", "GET /customer-insights", s, ins, ms, 200,
          ok_extra=isinstance(ins, dict) and ins.get("dataset_summary", {}).get("sample_size") == 41176,
          note="41,176 records" if s == 200 else "")

    s, ana, ms = request(base, "POST", "/analyze-data", form={"dataset": "bank-additional-full"})
    check("Analyze built-in UCI data", "POST /analyze-data", s, ana, ms, 200,
          ok_extra=isinstance(ana, dict) and "historical_insights" in ana)

    s, briefs, ms = request(base, "GET", "/sample-briefs")
    check("List sample briefs", "GET /sample-briefs", s, briefs, ms, 200,
          ok_extra=isinstance(briefs, list) and len(briefs) == 3)

    # 2. Generate and summarize the three sample campaigns
    for i, name in enumerate(SAMPLES):
        if i and live and pause:
            time.sleep(pause)
        brief = json.loads((BRIEFS / f"{name}.json").read_text(encoding="utf-8"))
        s, gen, ms = request(base, "POST", f"/generate-campaign-plan?mode={args.mode}",
                             body={"campaign_brief": brief})
        meta = gen.get("metadata", {}) if isinstance(gen, dict) else {}
        valid = meta.get("validation", {}).get("passed") is True
        note = (f"mode={meta.get('mode')}, attempts={meta.get('attempts')}, valid={valid}"
                if s == 200 else str(gen.get("detail", gen) if isinstance(gen, dict) else gen)[:120])
        check(f"Generate plan: {name}", "POST /generate-campaign-plan", s, gen, ms, 200,
              ok_extra=valid, note=note)
        (OUT / "responses" / f"{name}_generate_response.json").write_text(
            json.dumps(gen, indent=2, ensure_ascii=False), encoding="utf-8")

        if s == 200:
            s2, summ, ms2 = request(base, "POST", "/summarize-campaign",
                                    body={"campaign_plan": gen["campaign_plan"], "campaign_brief": brief})
            check(f"Summarize plan: {name}", "POST /summarize-campaign", s2, summ, ms2, 200,
                  ok_extra=isinstance(summ, dict) and summ.get("validation", {}).get("passed") is True)
            (OUT / "responses" / f"{name}_summary_response.json").write_text(
                json.dumps(summ, indent=2, ensure_ascii=False), encoding="utf-8")

    # 3. Error handling
    bad = json.loads((BRIEFS / "savings_account.json").read_text(encoding="utf-8"))
    bad["estimated_budget"] = -100
    s, body, ms = request(base, "POST", "/generate-campaign-plan", body={"campaign_brief": bad})
    check("Reject invalid brief (negative budget)", "POST /generate-campaign-plan", s, body, ms, 422)

    new = json.loads((BRIEFS / "savings_account.json").read_text(encoding="utf-8"))
    new["product_name"] = "Brief With No Cached Plan"
    s, body, ms = request(base, "POST", "/generate-campaign-plan?mode=cached", body={"campaign_brief": new})
    check("Cached mode, unknown brief", "POST /generate-campaign-plan", s, body, ms, 404)

    s, body, ms = request(base, "POST", "/analyze-data", form={"dataset": "missing"})
    check("Unknown dataset name", "POST /analyze-data", s, body, ms, 404)

    # 4. Summary
    passed = sum(r["passed"] for r in results)
    gen_ms = [r["latency_ms"] for r in results
              if r["endpoint"] == "POST /generate-campaign-plan" and r["expected_status"] == 200 and r["passed"]]
    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_url": base, "requested_mode": args.mode,
        "groq_api_key_configured": health.get("groq_api_key_configured"),
        "model": health.get("model"),
        "tests_total": len(results), "tests_passed": passed,
        "success_rate": round(passed / len(results), 4),
        "plans_returned_and_valid": f"{len(gen_ms)}/{len(SAMPLES)}",
        "generation_latency_ms": ({"mean": round(statistics.mean(gen_ms), 1), "min": min(gen_ms),
                                   "max": max(gen_ms)} if gen_ms else None),
        "results": results,
    }
    (OUT / "api_test_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    lines = [f"# API test results ({summary['run_at']})", "",
             f"- Base URL: {base}; mode requested: {args.mode}; Groq key configured: "
             f"{summary['groq_api_key_configured']}",
             f"- **Tests passed: {passed}/{len(results)} ({summary['success_rate']:.0%})**",
             f"- Campaign plans returned and valid: {summary['plans_returned_and_valid']}"]
    if gen_ms:
        lat = summary["generation_latency_ms"]
        lines.append(f"- Generation latency: mean {lat['mean']:.0f} ms "
                     f"(min {lat['min']:.0f} ms, max {lat['max']:.0f} ms)")
    lines += ["", "| Test | Endpoint | Expected | Status | Result | Latency (ms) | Note |",
              "|---|---|---|---|---|---|---|"]
    lines += [f"| {r['test']} | `{r['endpoint']}` | {r['expected_status']} | {r['status']} | "
              f"{'PASS' if r['passed'] else 'FAIL'} | {r['latency_ms']:.0f} | {r['note']} |" for r in results]
    (OUT / "api_test_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n{passed}/{len(results)} tests passed ({summary['success_rate']:.0%}). "
          f"Plans returned and valid: {summary['plans_returned_and_valid']}.")
    if gen_ms:
        print(f"Mean generation latency: {summary['generation_latency_ms']['mean']:.0f} ms")
    print(f"Saved: {OUT / 'api_test_results.md'}")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
