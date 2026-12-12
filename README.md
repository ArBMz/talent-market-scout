# Talent Market Scout

A Python CLI that turns a hiring request into a Markdown brief and an auditable JSON report. It asks for clarification when needed, searches Adzuna, screens ads with the selected model, then computes counts and compensation locally.

## Quick start in PowerShell

From the project directory, create the environment if needed with `python -m venv .venv`.

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py "Data Analyst" Bangalore --demo
python main.py Engineer Texas --demo
python -m unittest discover -s tests -v
```

## Review before searching

Every run pauses before searching, including demos. Use a to approve, e to change titles or geography, or c to cancel without saving a report. Edits return to review. Supply up to three comma-separated titles and a two-letter country code such as in or us. Offline demos use xx for unknown geography.

Try python main.py --verbose Painter Texas. Model-based runs can ask targeted follow-ups. Three unresolved answer rounds end the run. Check country and title variants even if the model accepts your answers. Offline mode checks common vague replies only.

## Choose a data source

- Run `python main.py --demo "HR manager" Bangalore` for any role and location offline. Skills and pay are fictional. Unsupported country codes omit pay. No LLM or Adzuna requests are made.
- Run `python main.py` to select OpenAI, Gemini, Groq or llama.cpp. If Adzuna credentials are missing, enter y when prompted to use synthetic postings with that model. For llama.cpp, start your tool-capable server separately and enter its port and served model ID.
- Run `python main.py --demo --provider llama.cpp "HR manager" Bangalore` to skip the menu. Set LLAMA_CPP_MODEL and LLAMA_CPP_PORT in .env to match your server. Cloud provider options are openai, gemini and groq. Use the matching key in .env for unattended connection setup.

## Decision screening

Keep a tool-capable supervisor on port 8080. For shadow or hybrid, separately serve a native decision GGUF with a compatible llama.cpp build on port 8081. Example for a model file already on disk:

~~~cmd
llama-server -m "YOUR-DECISION-MODEL.gguf" --port 8081 --host 127.0.0.1
~~~

Use a build with [System One support](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md#post-v1systemone-typesafe-compatible-system-one-api). D3 prompts must fit the server microbatch. If the server rejects the prompt size, check its batch and microbatch settings. Configure LLAMA_CPP_MODEL and LLAMA_CPP_PORT for the supervisor. DECISION_PORT defaults to 8081. For Unsloth Studio on port 8888, set DECISION_PORT=8888 and DECISION_API_KEY in .env. Leave DECISION_MODEL blank to send the [default alias](https://github.com/unslothai/unsloth/discussions/17412) for the decision model selected in Settings > API. On other ports, set DECISION_MODEL=default explicitly for Studio or leave it empty for a dedicated llama.cpp server. For a router, set it to the served decision alias. DECISION_API_KEY is independent of the supervisor key.

Run these with the same approved target and no extra constraints for a comparable benchmark:

~~~cmd
python main.py --demo --provider llama.cpp --mode llm --benchmark -v "HR Manager" Bangalore
python main.py --demo --provider llama.cpp --mode shadow --benchmark -v "HR Manager" Bangalore
python main.py --demo --provider llama.cpp --mode hybrid --benchmark -v "HR Manager" Bangalore
~~~

| Mode | Who screens each posting |
|---|---|
| llm | Supervisor gives one explicit decision per ad. This is the default when using a provider flag. |
| shadow | The supervisor controls the report. A separate local classifier evaluates the same ads for comparison. A service failure leaves shadow results incomplete. |
| hybrid | The classifier decides clear cases. The supervisor handles review labels and close calls. A decision service failure stops the run. |

The interactive connection menu also offers these modes. Use --decision-port or --decision-model to override environment values. Add --check-answers to also classify clarification replies. Shadow records advice only. Hybrid requests confirmation on unresolved conflicts. The supervisor still validates replies. Approval remains mandatory.

The default --margin 0.15 is an experimental top-two probability gap, not an accuracy estimate. Benchmark mode keeps the primary query title and forces all three synthetic windows. Check that each run used the same approved plan. The metrics assume all same-role synthetic ads are relevant, so extra filters can invalidate that assumption. Unresolved positives count as missed. Coverage tracks explicit matches and rejections. Compare final metrics against specialist routing metrics, which count low-margin decisions as unresolved. The offline rule path knows the labels and is only a pipeline check.

Each decisions.json contains per-ad outcomes, missing skill flags, timing, model information when provided and synthetic metrics when applicable. It can contain private hiring details. Keep local run outputs out of version control.

## Hierarchical classification

The default --strategy single sends one combined question per ad. With --mode shadow or hybrid, try separate questions on the same approved plan and margin.

~~~cmd
python main.py --demo --provider llama.cpp --mode shadow --strategy hierarchical --benchmark -v "HR Manager" Bangalore
python main.py --demo --provider llama.cpp --mode hybrid --strategy hierarchical --benchmark -v "HR Manager" Bangalore
~~~

Compare the specialist metrics in shadow mode and the final metrics in hybrid mode. Check postings[].stages and stage_timing in decisions.json for individual decisions, rule counts and accumulated elapsed milliseconds for successful model calls. Raw probabilities apply to their own questions only. Multiple stages may increase latency.

Exact normalized location matches pass locally. Ambiguous work arrangements and missing locations trigger review. Other locations get a geography-only comparison. A separate question checks occupation. Common English level markers at the start of the approved title or in --details trigger seniority screening. Put other explicit requirements in --details. These checks use text heuristics and model judgments, not a verified geographic database. An unresolved stage requests supervisor review unless another mandatory check conclusively rejects the ad. Shadow mode always retains the supervisor verdict.

## Synthetic evaluation

Try python main.py --demo --verbose "Commercial Painter" Kolkata and approve the plan. The offline rules use known labels. To test model filtering, use --demo --provider llama.cpp with the server running and its model alias configured. Check the final [CHECK] line or run notes for the two deliberately irrelevant ads. This check only measures rejection of those controls. A model that rejects everything can also exclude both, so check the accepted counts.

The generator covers painting, HR, software and analytics, with generic skills for other roles. The 14, 30 and 60 day windows contain 8, 20 and 30 target postings respectively, plus duplicates, a different occupation and a location mismatch. Dates are relative to the run. An unrestricted offline search should reach 20 accepted ads after two passes, with 18 valid dates and 12 usable ranges in supported markets. Synthetic pay exercises unit conversion and exclusions and is unsuitable for hiring decisions.

## Live search

Copy .env.example to .env if needed. Set ADZUNA_APP_ID and ADZUNA_APP_KEY for real postings. The selected model processes the request, clarifications and posting excerpts. Cloud charges may apply. Local inference uses loopback and live searches still contact Adzuna.

Each run writes decisions.json, brief.json and brief.md under runs/ in a fresh directory. Use --out with a new path to choose another location. JSON maps finding IDs to source links. Check run notes for failed requests and small samples.

Read [Architecture](ARCHITECTURE.md) for limitations and [Specification](SPECIFICATION.md) for calculation rules. Tested locally with Python 3.13. Live API results have not been verified.
