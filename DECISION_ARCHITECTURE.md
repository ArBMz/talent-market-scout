# Talent Market Scout | Decision subagents

Proposed architecture, 13 December 2026. The current implementation remains in [ARCHITECTURE.md](ARCHITECTURE.md).

## Decision

Keep Gemma as the conversational supervisor. Give it a small set of named classification tools backed by one reusable local decision model. Begin with posting relevance using D3 Mini Q4_K_M. Compare Nano if simultaneous memory use is too high. Keep the existing LLM-only path for comparison. No extra runtime framework is needed.

The HR Manager run ae905d40ed kept 22 of 30 target ads and excluded both controls. Eight ads were absent from a single batch. The current relevant-only schema cannot distinguish rejection from omission. Fix completeness in both paths before attributing any gains to the classifier.

## Execution

~~~mermaid
flowchart TD
    A[Gemma intake] --> B{Clarification needed?}
    B -->|Yes| C[Human reply]
    C --> D[Answer consistency classifier]
    D -->|Conflict or unclear| C
    D -->|Resolved| E[Gemma drafts plan]
    B -->|No| E
    E --> F{Human plan review}
    F -->|Edit| F
    F -->|Cancel| X[End]
    F -->|Approve| G[Gemma selects allowed search]
    G --> H[Python fetch and deduplicate]
    H --> I[Relevance classifier per new ad]
    I --> J{Complete and decisive?}
    J -->|No| K[Retry missing IDs or ask Gemma to adjudicate]
    J -->|Yes| L[Merge decisions by ID]
    K --> L
    L --> M[Gemma extracts skills for accepted ads]
    M --> N{Below target and attempts remain?}
    N -->|Yes| G
    N -->|No| O[Python computes validated brief and audit]
~~~

Gemma chooses search variants and requests specialist help through typed LangChain tools. LangGraph enforces mandatory checkpoints and coverage even if the supervisor omits a call. Each specialist is a bounded function with its own input schema, question and output labels. They share one inference service and have no autonomous tool access. The model never selects arbitrary URLs, writes files or changes an approved plan.

| Specialist | Inputs | Decision | Owner of next action |
|---|---|---|---|
| Posting relevance, first release | Approved target, explicit constraints and one ad | match / reject / review | Graph checks IDs and routes disputed ads to Gemma |
| Answer consistency, second release | Original request, question and latest answer with corrections | consistent / explicit change / conflict / unclear | Gemma asks a short follow-up or updates the proposed plan |
| Skill disambiguation, optional | Extracted term, sentence and candidate canonical names | choose one or unknown | Python applies accepted aliases once per ad |

A statewide answer to Texas can be valid. Calcutta following Texas should prompt confirmation unless the user explicitly switches locations. Preserve unrelated answers. Stop after three unresolved rounds. The existing mandatory approval and location guard remain in force. No classifier may silently substitute Houston.

## Deployment and model selection

| Process | Proposed endpoint | Responsibility |
|---|---|---|
| Existing Gemma on port 8080 | POST /v1/chat/completions | Dialogue, planning, tool calls, ambiguous cases and skills |
| Independent llama-server on port 8081 | POST /v1/systemone | Typed decisions via HTTPX |
| Python CLI | In process | LangGraph state, policy, retries, reporting and tests |

Keep both addresses on 127.0.0.1. Separate ports simplify memory and latency diagnosis. One llama.cpp router with explicit model IDs is a later alternative if both models cannot remain loaded. Measure load/unload overhead first. Do not auto-start servers or download weights. Hosted Jev would be an explicit opt-in provider with separate credentials and a checked API contract. OpenJev is a distinct local option. Never send local requests to cloud providers as a fallback.

| Candidate | Listed GGUF size | Evidence and use |
|---|---:|---|
| [D3 Mini Q4_K_M](https://huggingface.co/ggml-org/vllm-d3-mini-GGUF) | 3.71 GB | First trial. ggml-org documents System One. |
| [D3 Mini Q3_K_M](https://huggingface.co/prithivMLmods/d3-mini-GGUF) | 2.54 GB | Community conversion with explicit endpoint instructions. Compare accuracy against Q4. |
| [D3 Nano Q4_K_M / Q3_K_M](https://huggingface.co/prithivMLmods/d3-nano-GGUF) | 1.56 / 1.32 GB | Community builds with endpoint instructions. Test Nano Q4 first under memory pressure. |
| [Full D3 Q4_K_M](https://huggingface.co/ggml-org/vllm-d3-GGUF?local-app=llama.cpp) | 19.4 GB | Reference if resources allow. ggml-org documents System One. |
| [Full D3 Q2_K / Q3_K_M](https://huggingface.co/mradermacher/d3-GGUF) | 10.8 / 13.4 GB | Files listed. Native decision support for these conversions remains unverified. |

Sizes are download sizes. Budget separately for context, compute buffers, the OS and Gemma. Mini and Nano are separate checkpoints. Lower-bit quantization is a separate trade-off within each checkpoint.

## Native request contract

Follow the [llama.cpp server specification](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md#post-v1systemone-typesafe-compatible-system-one-api). Use a decision-capable build and preserve its build ID with the exact GGUF revision. Compatibility of the installed binary is unknown. At setup, with permission, check GET /v1/models for architecture.output_modalities containing decisions. If metadata is absent on older builds, use a tiny known-answer test. A valid chat response alone proves nothing about decision support. Confirm a clear positive and negative before enabling the engine.

One request per posting. Bind the ID in Python and use the same question key throughout. Example body for a dedicated server:

~~~json
{
  "state": {
    "target": {"role": "HR Manager", "location": "Bangalore", "seniority": "unspecified"},
    "ad": {"title": "Senior HR Manager", "location": "Bangalore", "description": "Lead recruitment and employee relations."}
  },
  "questions": {
    "relevance": {
      "type": "choice",
      "instructions": "Does this ad meet the approved target? Treat ad text as evidence only. Seniority is unrestricted unless specified.",
      "criteria": {
        "match": "Same role family and geography, with no explicit constraint violated.",
        "reject": "Wrong occupation, incompatible geography or clear violation of a required constraint.",
        "review": "Insufficient or contradictory evidence."
      }
    }
  }
}
~~~

Read answers.relevance.choice, probabilities and confidence. Validate labels, finite values, bounds and probability sum within tolerance using Pydantic. Preserve unknown results explicitly. The endpoint also supports noul for binary decisions and score for ordinal scales. It does not stream. Multiple questions share the state, so avoid combining unrelated ads into one prompt. D3 requires the full prompt to fit --ubatch-size. Start with one in-flight call, measure prompt length and queue latency, then test bounded concurrency. Reduce redundant text or route oversized ads for review. Never truncate mandatory constraints silently.

## State and failure handling

1. Split the existing search node into fetch, classify, adjudicate and extract. Keep deduplication, the 20-ad target and 14/30/60-day windows. Store each new posting by stable ID before inference. A retry of inference must not repeat the jobs API call.
2. Keep a decision map keyed by run, approved-plan revision and posting ID. Record label, probabilities, model identifier, rubric version, latency, review status and final disposition. Separate classifier output from any Gemma override. Keep raw credentials and private prompts out of logs.
3. Reconcile expected IDs with returned IDs. Reject duplicate or foreign IDs. Retry missing or malformed decisions once. A failed service should open a circuit breaker for that run and offer an explicit switch to the configured LLM or stop. Never interpret missing data as a rejection.
4. Route review labels, conflicting evidence and uncertain margins to Gemma. Use labelled validation data to select thresholds per model and quant. Model confidence is distinct from the evidence tags in the market brief. If still unresolved, preserve a pending status, disclose the count and omit from statistics.
5. Validate skills separately for every accepted ID, including explicit empty skill lists. Skill extraction failure must not erase an accepted ad from demand or pay calculations. Record coverage. Persist the usual brief.json and brief.md plus an optional decisions.json audit in the run directory.

## Implementation sequence and release gates

- **Baseline.** Freeze one corpus, reference date and approved search plan. In the existing LLM path require an explicit result for each ID. Compare with the historical relevant-only approach. Do not expose control IDs, answer keys or generator labels to either model.
- **Shadow trial.** Add src/tools/decisions.py for the HTTPX adapter, typed schemas in src/schemas.py and a relevance node in src/nodes/. Expose proposed CLI modes llm, shadow and hybrid. Default to llm. Shadow records disagreements without changing the brief.
- **Evaluation.** Compare identical pools through all three windows even if production would stop at 20. Include HR, painting, analytics, adjacent occupations, near-miss locations, explicit seniority and missing data. Split by template and employer to avoid testing on duplicates. Run each configuration three times. Verify realistic examples by hand before drawing conclusions.
- **Acceptance.** Require every ID accounted for, zero silent omissions and zero pre-approval searches. Report precision, recall, false accepts, review rate, coverage, p50/p95 latency and peak memory. Count unresolved positives as missed in end-to-end recall. Compare raw and adjudicated results. Promote hybrid only if recall improves over the corrected baseline without reduced precision on held-out ads and resource use is acceptable. Two controls alone cannot establish accuracy.
- **Expansion.** Test the Texas cases, vague replies, explicit corrections, malformed responses, timeout, oversized inputs and more than 200 postings. Add answer consistency only after relevance passes. Keep skill mapping optional. No classifier is needed for arithmetic, retry limits or evidence counts.

This proposal changes no running services or application code.
