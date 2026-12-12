import argparse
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
    args = parser.parse_args()
    model = None if args.demo and not args.provider else live_model(args.provider)
    if not args.demo and not all(os.getenv(k) for k in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")):
        print("Live postings require ADZUNA_APP_ID and ADZUNA_APP_KEY in .env.")
        if args.provider or input("Use synthetic postings with this model? [y/N] ").strip().lower() not in ("y", "yes"):
            raise SystemExit("For synthetic postings add --demo.")
        args.demo = True
    if args.demo:
        print("Synthetic postings only. No real market data.")
    if args.role is None:
        args.role = input("Hiring role: ").strip()
    if args.location is None:
        args.location = input("Location: ").strip()
    if not args.role.strip() or not args.location.strip():
        parser.error("Provide a non-empty role and location.")
    if args.out.exists():
        parser.error("Choose a new output directory.")
    graph = build_graph(model, synthetic=args.demo, verbose=args.verbose)
    config = {"configurable": {"thread_id": uuid4().hex}}
    state = graph.invoke(dict(role=args.role, location=args.location, details=args.details), config)
    while state.get("__interrupt__"):
        prompt = state["__interrupt__"][0].value
        reply = review_plan(prompt) if isinstance(prompt, dict) else [input(q + " ").strip() for q in prompt]
        state = graph.invoke(Command(resume=reply), config)
    if state.get("action") == "cancel":
        print("Cancelled before searching. No report saved.")
        return
    brief = state["brief"]
    report = markdown(brief)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "brief.json").write_text(json.dumps(brief, indent=2), encoding="utf8")
    (args.out / "brief.md").write_text(report, encoding="utf8")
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
