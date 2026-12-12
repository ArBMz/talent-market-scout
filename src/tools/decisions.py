"""Local llama.cpp System One transport. No cloud fallback or proxy routing."""
from math import isclose
from time import perf_counter

import httpx
from pydantic import BaseModel, Field, ValidationError


class Choice(BaseModel):
    choice: str
    confidence: float = Field(ge=0, le=1, strict=True)
    probabilities: dict[str, float]


class SystemOne:
    def __init__(self, port=8081, model="", key="", transport=None):
        if not 1 <= port <= 65535:
            raise ValueError("Invalid decision server port")
        # Studio requires the literal alias "default" for its Settings selection.
        # Dedicated llama.cpp servers can omit the field entirely.
        self.model = (model or "").strip() or ("default" if port == 8888 else "")
        self.client = httpx.Client(base_url=f"http://127.0.0.1:{port}/v1/",
            timeout=httpx.Timeout(60, connect=5), trust_env=False, transport=transport,
            headers={"Authorization": f"Bearer {key}"} if key else {})

    def close(self):
        self.client.close()

    def decide(self, name, state, instructions, criteria):
        payload = {"state": state, "questions": {name: {
            "type": "choice", "instructions": instructions, "criteria": criteria}}}
        if self.model:
            payload["model"] = self.model
        start = perf_counter()
        for attempt in range(2):
            try:
                response = self.client.post("systemone", json=payload)
                response.raise_for_status()
                data = response.json()
                result = Choice.model_validate(data["answers"][name], strict=True)
                probs = result.probabilities
                if (probs.keys() != criteria.keys() or result.choice not in probs
                        or not all(0 <= x <= 1 for x in probs.values())
                        or not isclose(sum(probs.values()), 1, abs_tol=0.001)
                        or probs[result.choice] < max(probs.values())):
                    raise ValueError("Invalid probability distribution")
                return dict(result.model_dump(), model=data.get("model") or self.model or "server default",
                            elapsed_ms=round((perf_counter()-start)*1000), attempts=attempt+1)
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status < 500 and status != 429:
                    raise RuntimeError(f"System One HTTP {status}. Check model, port, key and prompt size.") from None
                error = f"HTTP {status}"
            except httpx.RequestError as exc:
                error = type(exc).__name__
            except (ValueError, KeyError, TypeError, ValidationError):
                error = "invalid choice response"
        raise RuntimeError(f"System One failed twice ({error}). Check /v1/systemone or select --mode llm.")
