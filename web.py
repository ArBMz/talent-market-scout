"""Local demo server. All job searches use generated postings."""
import argparse
import json
import time
import os
from dataclasses import dataclass
from dotenv import load_dotenv
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from uuid import uuid4

from langgraph.types import Command

from src.config import live_model, PROVIDERS
from src.nodes.hierarchical import Margins
from src.tools.decisions import SystemOne
from src.graph import build_graph, clean
from src.schemas import Plan
from src.utils.report import markdown, salary
from src.utils.currencies import CURRENCIES

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
pending = {}
lock = Lock()


def display(state):
    jobs = state["jobs"]
    currency = CURRENCIES.get(state["plan"]["country"])
    brief = state["brief"]
    return dict(stage="report", plan=state["plan"], brief=brief, markdown=markdown(brief),
                screened=len(state["audit"]), attempts=state["attempt"],
                employers=Counter(j["company"] for j in jobs if j["company"]).most_common(),
                skills=Counter(k for j in jobs for k in j["skills"]).most_common(),
                jobs=[dict(id=j["id"], title=j["title"], company=j["company"], skills=j["skills"],
                           annual=salary(j, currency)) for j in jobs], currency=currency)


@dataclass
class Run:
    graph: object
    config: dict
    label: str
    client: SystemOne | None = None

    def close(self):
        if self.client:
            self.client.close()


def new_run(data, local, cloud):
    mode = data.get("mode", "llm" if local else "offline")
    provider = data.get("provider", "llama.cpp")
    config = {"configurable": {"thread_id": uuid4().hex}}
    if mode == "offline":
        return Run(build_graph(synthetic=True, adzuna_limit=0), config, "Offline demo")
    if mode not in ("llm", "shadow", "hybrid") or provider not in PROVIDERS:
        raise ValueError
    if provider != "llama.cpp" and not cloud:
        raise ValueError
    model = live_model(provider)
    options = {}
    client = None
    if mode != "llm":
        strategy = data.get("strategy", "hierarchical")
        if strategy not in ("single", "hierarchical"):
            raise ValueError
        configured = int(os.getenv("DECISION_PORT") or 8081)
        port = int(data.get("port") or configured)
        alias = clean(data.get("alias")) or os.getenv("DECISION_MODEL", "")
        key = os.getenv("DECISION_API_KEY", "") if port == configured else ""
        options.update(strategy=strategy, margin=Margins(float(data.get("accept", .15)),
                                                        float(data.get("reject", .15))))
        client = SystemOne(port, alias, key)
    graph = build_graph(model, synthetic=True, adzuna_limit=0, mode=mode, client=client, **options)
    return Run(graph, config, f"{PROVIDERS[provider][0]} · {mode}", client)


def step(data, local=False, cloud=False):
    action = data["action"]
    if action == "start":
        role, location = clean(data["role"]), clean(data["location"])
        if not role or not location or max(len(role), len(location)) > 100:
            raise ValueError
        run = new_run(data, local, cloud)
        payload = dict(role=role, location=location, details="")
    else:
        with lock:
            entry = pending.pop(data["token"], None)
        if not entry or time.monotonic() > entry[0]:
            if entry:
                entry[1].close()
            return dict(stage="error", message="This review expired. Start a new search.")
        _, run, prompt = entry
        if action == "cancel":
            run.close()
            return dict(stage="cancelled")
        try:
            payload = resume(data, prompt)
        except Exception:
            run.close()
            raise
    try:
        state = run.graph.invoke(payload, run.config)
    except Exception:
        run.close()
        raise
    if not state.get("__interrupt__"):
        run.close()
        state["brief"]["notes"].append("Web screening: " + run.label + ".")
        if run.client:
            audit = state["audit"]
            counts = Counter(item["route"] for item in audit)
            reviewed = sum("supervisor" in item for item in audit)
            state["brief"]["notes"].append(
                f"Specialist routing: {counts['match']} matches, {counts['reject']} rejections, "
                f"{counts['review']} for review, {counts['pending']} unavailable. "
                f"Supervisor screened {reviewed}/{len(audit)} ads.")
        return display(state) | {"label": run.label}
    prompt = state["__interrupt__"][0].value
    token = uuid4().hex
    with lock:
        now = time.monotonic()
        for key in list(pending):
            if pending[key][0] <= now or len(pending) >= 32:
                pending.pop(key)[1].close()
        pending[token] = now + 1800, run, prompt
    return dict(stage="clarify" if isinstance(prompt, list) else "review", token=token,
                prompt=prompt, label=run.label)


def resume(data, prompt):
    action = data["action"]
    if isinstance(prompt, list):
        if action != "answer" or len(data["answers"]) != len(prompt):
            raise ValueError
        reply = [clean(a) for a in data["answers"]]
    elif action == "edit":
        titles = [clean(t) for t in data["titles"].split(",") if clean(t)]
        plan = Plan(titles=titles, location=clean(data["location"]),
                    country=clean(data["country"]).lower(),
                    assumptions=prompt["plan"]["assumptions"] + ["Search plan edited by reviewer."])
        reply = dict(action="edit", plan=plan.model_dump())
    elif action == "approve" and not prompt["warning"]:
        reply = dict(action="approve")
    else:
        raise ValueError
    return Command(resume=reply)


def example(role, location, answers=None):
    result = step(dict(action="start", role=role, location=location))
    if answers:
        result = step(dict(action="answer", token=result["token"], answers=answers))
    return step(dict(action="approve", token=result["token"]))


class Handler(BaseHTTPRequestHandler):
    def respond(self, body, mime="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/example":
            return self.respond(json.dumps(self.server.example).encode())
        if self.path not in ASSETS:
            return self.send_error(404)
        name, mime = ASSETS[self.path]
        self.respond((ROOT / "web" / name).read_bytes(), mime)

    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if (self.path != "/step" or self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 16384:
                raise ValueError
            result = step(json.loads(self.rfile.read(size)), self.server.local, self.server.cloud)
        except (KeyError, ValueError, TypeError, AttributeError):
            result = dict(stage="error", message="Check your provider settings, answers and plan. Use up to three titles.")
        except Exception as exc:
            print("Run failed:", type(exc).__name__)
            result = dict(stage="error", message="Run failed. Check the supervisor and decision server settings or use Offline mode.")
        self.respond(json.dumps(result).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--local", action="store_true", help="Use llama.cpp for new searches")
    parser.add_argument("--allow-cloud", action="store_true", help="Offer cloud supervisors for this session")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.local = args.local
        server.cloud = args.allow_cloud
        server.example = example("Data Analyst", "Bangalore") | {
            "local": args.local, "cloud": args.allow_cloud,
            "decisionPort": os.getenv("DECISION_PORT") or "8081"}
        print(f"Open http://127.0.0.1:{server.server_port}/  (Ctrl+C to stop)", flush=True)
        server.serve_forever()
