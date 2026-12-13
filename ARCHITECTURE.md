# Talent Market Scout architecture

```text
START -> intake -> [clarify <-> validate] -> plan_search -> approve
                                                           | edit or cancel
                                                           v
                      report <- enough or limit <- extract <- screen <- search
                        |                            |                    ^
                       END                           +--- broaden --------+
```

State stores the original role, location and details, clarification questions and answers, the plan, search count, deduplication keys, accepted ads, notes and validated brief. Each graph invocation uses a fresh thread. The intake node stores questions before the interrupt so resuming does not repeat the first model call. InMemorySaver checkpoints the thread. Command resumes the paused node with answers in order. Validation identifies unresolved indexes and preserves other responses. A model checks semantic conflicts, while Python catches common vague answers. A text check requires editing locations absent from the supplied geography, details and replies. It cannot establish geographic correctness and may flag aliases. Approval uses another interrupt before tool selection. The approved plan guides search and relevance screening. Original requests and corrections remain in run notes.

Search validates tool arguments and deduplicates ads before screening. The screen node delegates to src/nodes/screening.py. The native System One adapter sends one ad per choice request directly over loopback. The supervisor controls all decisions in llm and shadow, and only uncertain decisions in hybrid. Each specialist has its own rubric and shares the same client. LangGraph enforces coverage even when a language model omits records.

Supervisor batches use local indexes. Invalid indexes are dropped and missing or duplicate outputs are retried once. Remaining unresolved ads are recorded separately. The extract node requests skills only for accepted ads, so a missing skill record cannot remove an accepted ad from demand or salary counts. Benchmark mode always processes three windows. The default stops at 20 accepted ads or three windows.

See [Decision design](DECISION_ARCHITECTURE.md) for the proposal. The current implementation uses graph-directed delegation. Hosted Jev, automated server discovery and semantic skill disambiguation are outside this version.

## Failure modes

One page per search biases coverage toward top-ranked results. Truncated descriptions can omit skills. Reposts with changed text can survive deduplication. Identical descriptions can collapse separate vacancies. An API outage can leave no usable evidence. Check notes before relying on a provisional outlook. Model failures can end the run. Restarting loses checkpoints.

## Next steps

Validate against real runs and manually labelled relevance examples, add pagination with a spend limit, then introduce durable checkpoints for cross-session resumes. Calibrate outlook against actual time-to-fill data.


## Occupational screening

The hierarchical-v2 rubric uses the approved primary role. For broad HR manager requests, src/nodes/occupation.py separates managing an HR function from working on HR software or performing specialist support. Explicit unrelated titles can end screening early. Ambiguous ownership can require supervisor review. Direct HR management titles conflicting with a negative occupation vote go to review. Geographic and mandatory constraint checks still apply. Shadow mode keeps the supervisor in control. The policy has no access to local evaluation labels.

The policy is English-language and relies on truncated text. A specialist job with unmentioned broader responsibilities can be excluded. Evaluate with independently labeled postings and report unresolved cases separately.
