# Decision screening

Talent Market Scout separates market research from posting classification. The [main graph](ARCHITECTURE.md) owns the workflow. The supervisor handles clarification, planning, search tool selection and skill extraction in model-backed searches. Python routes each posting and computes the final statistics.

## Screening modes

| Mode | Final relevance decision | Decision service |
| --- | --- | --- |
| Supervisor only | Supervisor for every posting | Unused |
| Shadow | Supervisor for every posting | Records independent votes for comparison |
| Hybrid | Specialist for decisive cases, supervisor for reviews | Required |

Offline synthetic runs use known controls. Offline replay of the original labelled snapshot uses saved labels. Neither path measures model accuracy.

## How hybrid routing works

~~~mermaid
flowchart TD
    A[New posting] --> B{Strategy}
    B -->|Single| C[Combined relevance check]
    B -->|Hierarchical| D[Geography and occupation]
    D -->|Decisive rejection| R[Reject]
    D -->|Continue| E[Check applicable seniority and constraints]
    E --> F{Aggregate mandatory checks}
    C --> F
    F -->|Decisive rejection| R
    F -->|All checks pass| M[Accept]
    F -->|Uncertain| S[Supervisor review]
    S -->|Match| M
    S -->|Reject| R
    S -->|Unresolved| U[Record separately]
    M --> K[Extract skills]
~~~

The single strategy asks one question per new posting. The hierarchical strategy evaluates one dimension at a time. Exact location matches can pass locally. Missing or ambiguous evidence may require review. Seniority and other constraints apply only when the request specifies them. A decisive rejection can stop processing early.

The routing margin is the difference between the two highest probabilities for a single question. A match or rejection must meet its own configured threshold. An explicit review or a smaller gap sends the case to the supervisor unless another mandatory check rejects it. The occupation guard sends a negative vote for a direct HR management title to review when the title conflicts with the vote.

## Service boundaries

The supervisor uses a chat interface with structured output and tool calling. A separate local HTTP client posts choice questions directly to `/v1/systemone` on loopback. The graph calls this client deterministically. The supervisor cannot choose an arbitrary endpoint or change the routing policy. Credentials are scoped to configured ports.

Python verifies the label set, probability range, sum and winning choice. A transient failure or malformed decision gets one retry. A failed specialist can leave a shadow comparison incomplete. Hybrid mode stops on service failure. The optional CLI answer check can flag contradictions during clarification.

## Auditing and limits

Supervisor batches contain up to 25 postings. Local indexes preserve alignment. Missing or duplicate records get one retry. Unresolved records remain visible in the audit. Only accepted ads proceed to skill extraction, and missing skills do not remove an ad from demand counts.

CLI runs save individual decisions and stage timings under the private `runs/` directory. The web report summarizes routing counts. Fewer supervisor reviews do not establish better accuracy or lower overall latency. Use the [offline evaluation](OFFLINE_EVALUATION.md) to compare predictions with labels.
