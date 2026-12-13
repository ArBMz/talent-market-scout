from typing import TypedDict


class State(TypedDict, total=False):
    role: str
    location: str
    details: str
    questions: list[str]
    answers: list[str]
    plan: dict
    adzuna_calls: int
    stop_search: bool
    attempt: int
    seen: list[str]
    jobs: list[dict]
    notes: list[str]
    brief: dict
    pending: list[int]
    prompts: list[str]
    rounds: int
    action: str
    warning: str
    fresh: list[dict]
    batch_results: list[dict]
    audit: list[dict]
    clarification_audit: list[dict]
