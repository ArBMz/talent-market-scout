# Talent Market Scout architecture

```text
START -> intake -> plan_search -> approve -> search -> report -> END
           |           ^            |          |
           v           |            |          +-> retry if sparse (twice)
         clarify -> validate        +-> edit and review again, or cancel
           ^           |
           +-----------+ unresolved (three answer rounds total)
```

State stores the original role, location and details, clarification questions and answers, the plan, search count, deduplication keys, accepted ads, notes and validated brief. Each graph invocation uses a fresh thread. The intake node stores questions before the interrupt so resuming does not repeat the first model call. InMemorySaver checkpoints the thread. Command resumes the paused node with answers in order. Validation identifies unresolved indexes and preserves other responses. A model checks semantic conflicts, while Python catches common vague answers. A text check requires editing locations absent from the supplied geography, details and replies. It cannot establish geographic correctness and may flag aliases. Approval uses another interrupt before tool selection. The approved plan guides search and relevance screening. Original requests and corrections remain in run notes.

The planner proposes variants. A tool-bound model chooses one allowed query per pass. Python validates arguments, caps attempts, removes duplicates and splits ads into groups of 25. Each structured response selects relevant indexes and skills. The report computes metrics from the original rows to keep numerical claims traceable. The offline path substitutes fixtures for external calls.

## Failure modes

One page per search biases coverage toward top-ranked results. Truncated descriptions can omit skills. Reposts with changed text can survive deduplication. Identical descriptions can collapse separate vacancies. An API outage can leave no usable evidence. Check notes before relying on a provisional outlook. Model failures can end the run. Restarting loses checkpoints.

## Next steps

Validate against real runs and manually labelled relevance examples, add pagination with a spend limit, then introduce durable checkpoints for cross-session resumes. Calibrate outlook against actual time-to-fill data.
