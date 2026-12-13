import argparse
from time import perf_counter
from contextlib import ExitStack
from src.tools.decisions import SystemOne
from src.nodes.screening import metrics
from src.nodes.hierarchical import Margins, add_margin_options, timing
import os
import json
from pathlib import Path
from uuid import uuid4
from langgraph.types import Command
from openai import OpenAIError
from src.config import PROVIDERS, live_model
from src.graph import build_graph
from src.utils.report import markdown


def review_plan(payload):
    plan = payload["plan"]
    print("\nReview search plan")
    print("Original request:", " | ".join(filter(None, payload["request"])))
    for question, answer in payload["answers"]:
        print(question, answer)
    print("Titles in priority order:", " / ".join(plan["titles"]))
    print("Location:", plan["location"], "Country:", plan["country"])
    print("Target 20 relevant ads. Search windows: 14, 30, then 60 days if needed.")
    for note in plan["assumptions"]:
        print("Assumption:", note)
    warning = payload["warning"]
    if warning:
        print("Warning:", warning)
    while True:
        options = "[e]dit / [c]ancel" if warning else "[a]pprove / [e]dit / [c]ancel"
        choice = input(options + ": ").strip().lower()
        if choice in {"c", "cancel"}:
            return {"action": "cancel"}
        if choice in {"a", "approve"} and not warning:
            return {"action": "approve"}
        if choice in {"e", "edit"}:
            print("Enter keeps each default. Replace the entire title list to change it.")
            titles = input("Titles separated by commas: ").strip()
            titles = [t.strip() for t in titles.split(",")] if titles else plan["titles"]
            location = input("Location: ").strip() or ("" if warning else plan["location"])
            country = input("Two-letter country code: ").strip().lower() or plan["country"]
            if not (1 <= len(titles) <= 3 and all(titles) and location and
                    len(country) == 2 and country.isascii() and country.isalpha()):
                print("Provide 1-3 titles, a location and a two-letter country code.")
                continue
            return {"action": "edit", "plan": dict(titles=titles, location=location,
                    country=country, assumptions=["User edited the proposed search plan."])}


def main():
    parser = argparse.ArgumentParser(description="Talent Market Scout")
    parser.add_argument("role", nargs="?")
    parser.add_argument("location", nargs="?")
    parser.add_argument("--provider", choices=PROVIDERS, help="Skip the connection dialog")
    parser.add_argument("--details", default="")
    parser.add_argument("--demo", action="store_true", help="Synthetic examples only")
    parser.add_argument("--out", type=Path, default=Path("runs") / uuid4().hex[:10])
    parser.add_argument("-v", "--verbose", action="store_true", help="Show graph decisions and search progress")
    parser.add_argument("--mode", choices=["llm", "shadow", "hybrid"],
                        help="Supervisor only, compare decisions, or delegate screening")
    parser.add_argument("--strategy", choices=["single", "hierarchical"], default="single",
                        help="Specialist screening: one combined question or separate mandatory checks")
    parser.add_argument("--decision-port", type=int, help="Local System One port (default 8081)")
    parser.add_argument("--decision-model", help="Optional llama.cpp decision model alias")
    parser.add_argument("--margin", type=float, default=0.15, help="Top-two gap below which hybrid asks the supervisor")
    parser.add_argument("--check-answers", action="store_true", help="Also classify clarification replies")
    parser.add_argument("--benchmark", action="store_true", help="Use all three synthetic windows")
    parser.add_argument("--max-adzuna-calls", type=int, choices=range(4), default=1,
                        help="Per-run HTTP request cap. Zero uses cache only.")
    parser.add_argument("--cache-adzuna", action="store_true", help="Reuse exact searches for one hour")
    add_margin_options(parser)
    args = parser.parse_args()
    try:
        Margins.from_args(args)
    except ValueError as exc:
        parser.error(str(exc))
    if args.benchmark and not args.demo:
        parser.error("--benchmark requires --demo")
    if args.demo and not args.provider and args.mode in {"hybrid", "shadow"}:
        parser.error("Specify --provider llama.cpp or another supervisor for decision modes")
    if not 0 <= args.margin <= 1:
        parser.error("--margin must be between 0 and 1")
    model = None if args.demo and not args.provider else live_model(args.provider)
    if args.mode is None and not args.provider and model is not None:
        modes = {"1":"llm", "2":"shadow", "3":"hybrid"}
        while args.mode not in modes.values():
            choice = input("Screening: 1 LLM, 2 shadow, 3 hybrid [1]: ").strip().lower() or "1"
            args.mode = modes.get(choice, choice)
        if args.mode != "llm" and args.decision_port is None:
            port = input(f"Local System One port [{os.getenv('DECISION_PORT') or '8081'}]: ").strip()
            args.decision_port = int(port) if port else None
    args.mode = args.mode or "llm"
    if args.strategy == "hierarchical" and args.mode == "llm":
        parser.error("--strategy hierarchical requires --mode hybrid or shadow")
    if args.mode == "llm" and (args.check_answers or args.decision_port is not None or args.decision_model):
        parser.error("Select --mode hybrid or shadow for decision options")
    if not args.demo and args.max_adzuna_calls and not all(os.getenv(k) for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")):
        print("Live postings require ADZUNA_APP_ID and ADZUNA_APP_KEY in .env.")
        if args.provider or input("Use synthetic postings with this model? [y/N] ").strip().lower() not in ("y", "yes"):
            raise SystemExit("For synthetic postings add --demo.")
        args.demo = True
    if args.demo:
        print("Synthetic postings only. No real market data.")
    else:
        print(f"Adzuna budget: {args.max_adzuna_calls} requests maximum this run. No network retries.")
    if args.role is None:
        args.role = input("Hiring role: ").strip()
    if args.location is None:
        args.location = input("Location: ").strip()
    if not args.role.strip() or not args.location.strip():
        parser.error("Provide a non-empty role and location.")
    if args.out.exists():
        parser.error("Choose a new output directory.")
    with ExitStack() as stack:
        client = None
        if args.mode != "llm":
            configured = int(os.getenv("DECISION_PORT") or "8081")
            port = args.decision_port if args.decision_port is not None else configured
            client = SystemOne(port, args.decision_model or os.getenv("DECISION_MODEL", ""),
                               os.getenv("DECISION_API_KEY", "") if port == configured else "")
            stack.callback(client.close)
            print(f"Using {args.mode} screening at http://127.0.0.1:{port}/v1/systemone")
        run(args, model, client)


def run(args, model, client):
    cache = args.cache_adzuna or args.max_adzuna_calls == 0
    graph = build_graph(model, synthetic=args.demo, verbose=args.verbose, mode=args.mode,
                        client=client, margin=Margins.from_args(args), check_answers=args.check_answers,
                        benchmark=args.benchmark, strategy=args.strategy,
                        adzuna_limit=args.max_adzuna_calls,
                        cache_dir=Path(__file__).resolve().parent / "runs" / ".adzuna" if cache else None)
    started = perf_counter()
    user_time = 0.0
    config = {"configurable": {"thread_id": uuid4().hex}}
    state = graph.invoke(dict(role=args.role, location=args.location, details=args.details), config)
    while state.get("__interrupt__"):
        prompt = state["__interrupt__"][0].value
        pause = perf_counter()
        reply = review_plan(prompt) if isinstance(prompt, dict) else [input(q + " ").strip() for q in prompt]
        user_time += perf_counter() - pause
        state = graph.invoke(Command(resume=reply), config)
    if state.get("action") == "cancel":
        print("Cancelled before searching. No report saved.")
        return
    brief = state["brief"]
    report = markdown(brief)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "brief.json").write_text(json.dumps(brief, indent=2), encoding="utf8")
    (args.out / "brief.md").write_text(report, encoding="utf8")
    audit = state["audit"]
    record = dict(adzuna_calls=state["adzuna_calls"], mode=args.mode if model else "offline", synthetic=args.demo,
                  supervisor=getattr(model, "model_name", None), benchmark=args.benchmark,
                  elapsed_seconds=round(perf_counter()-started-user_time, 3), margin=args.margin, margins=vars(Margins.from_args(args)),
                  plan=state["plan"], postings=audit, clarifications=state.get("clarification_audit", []))
    if args.demo:
        record["synthetic_metrics"] = {"final": metrics(audit)}
        if client:
            record["synthetic_metrics"]["specialist"] = metrics(audit, "route")
        print("Synthetic evaluation:", json.dumps(record["synthetic_metrics"]))
    if client:
        record["strategy"] = args.strategy
        record["stage_timing"] = timing(audit)
        print("Specialist stages:", json.dumps(record["stage_timing"]))
        record["disagreements"] = sum(
            r["route"] in {"match", "reject"} and r["final"] in {"match", "reject"}
            and r["route"] != r["final"] for r in audit)
        record["review_count"] = sum(r["route"] == "review" for r in audit)
    (args.out / "decisions.json").write_text(json.dumps(record, indent=2), encoding="utf8")
    print(report)
    print("Saved to", args.out.resolve())


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Cancelled.") from None
    except (ValueError, RuntimeError, OSError) as exc:
        raise SystemExit(str(exc)) from None
    except OpenAIError:
        raise SystemExit("Model request failed. Check server availability, credentials, model ID, tool support and quota.") from None
