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

## Synthetic evaluation

Try python main.py --demo --verbose "Commercial Painter" Kolkata and approve the plan. The offline rules use known labels. To test model filtering, use --demo --provider llama.cpp with the server running and its model alias configured. Check the final [CHECK] line or run notes for the two deliberately irrelevant ads. This check only measures rejection of those controls. A model that rejects everything can also exclude both, so check the accepted counts.

The generator covers painting, HR, software and analytics, with generic skills for other roles. The 14, 30 and 60 day windows contain 8, 20 and 30 target postings respectively, plus duplicates, a different occupation and a location mismatch. Dates are relative to the run. An unrestricted offline search should reach 20 accepted ads after two passes, with 18 valid dates and 12 usable ranges in supported markets. Synthetic pay exercises unit conversion and exclusions and is unsuitable for hiring decisions.

## Live search

Copy .env.example to .env if needed. Set ADZUNA_APP_ID and ADZUNA_APP_KEY for real postings. The selected model processes the request, clarifications and posting excerpts. Cloud charges may apply. Local inference uses loopback and live searches still contact Adzuna.

Each run writes brief.json and brief.md under runs/ in a fresh directory. Use --out with a new path to choose another location. JSON maps finding IDs to source links. Check run notes for failed requests and small samples.

Read [Architecture](ARCHITECTURE.md) for limitations and [Specification](SPECIFICATION.md) for calculation rules. Tested locally with Python 3.13. Live API results have not been verified.
