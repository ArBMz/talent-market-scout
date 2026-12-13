# Talent Market Scout Agent

*Technical write-up · Aritra*

Talent Market Scout turns a role and location into a hiring brief. A recruiter can trace each finding to the postings behind it and see when the evidence is too thin to recommend a salary.

## Architecture and state

The web app and CLI share a LangGraph workflow. Intake routes clear requests to planning and ambiguous ones to clarification. After approval, the graph searches, screens ads, extracts skills and builds the report. If fewer than 20 ads qualify, the graph can widen the search from 14 to 30 and then 60 days, subject to the request budget. The web app caps each live run at one Adzuna request.

A Python TypedDict holds the original request, answers, approved plan, seen IDs, accepted ads and audit notes. Keeping these together lets the graph broaden a search without counting the same ad twice by ID. LangChain binds the search tool to the model. Python checks the proposed arguments, calculates statistics and validates the brief with Pydantic. Separating screening from skill extraction keeps a missing skill record from erasing a valid posting.

## Human review and resumption

For “Engineer in Texas,” the agent can ask for a discipline and a city. It saves the questions before pausing with interrupt(). InMemorySaver checkpoints the thread, and Command(resume=...) supplies the answers on that same thread. The graph revisits unresolved answers and stops after three unsuccessful rounds. A second pause lets the user edit, approve or cancel the plan before any search. Edits return to review.

## Failure modes

In a Texas software engineering run, hybrid screening accepted all 50 ads. The specialists accepted 32 and referred 18 to the supervisor, which accepted all 18. Two AI trainer listings warranted closer review. This run showed fewer postings needed supervisor screening, but it did not establish better accuracy.

The same vacancy can appear in several cities and inflate demand. Ad counts also tell us little about candidate supply. Only six of the 50 ads disclosed usable pay, below the 20% coverage threshold, so the brief withheld a salary band. In-memory checkpoints are lost on restart.

## What I would build next

I would first label borderline roles and multi-city reposts across several markets, then compare precision and recall for supervisor-only and hybrid screening. I would also persist checkpoints so reviewers could resume after a restart.
