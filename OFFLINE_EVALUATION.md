# Offline evaluation | HR Manager, Bangalore

Run from the project directory with the virtual environment activated. The evaluator reads the private postings.json and reference.csv under runs/evaluation-3ce97268c6. They are excluded from Git. It never fetches jobs, even if the dataset is missing or expired. Keep these files local and follow the data provider's usage conditions.

~~~cmd
python evaluate.py
python evaluate.py --mode llm -v
python evaluate.py --mode specialist --strategy single -v
python evaluate.py --mode specialist --strategy hierarchical -v
python evaluate.py --mode shadow --strategy hierarchical -v
python evaluate.py --mode hybrid --strategy hierarchical --margin 0.20 -v
~~~

The default saved mode scores prior_verdict with no servers. LLM mode uses the local llama.cpp supervisor. Specialist uses the local System One endpoint only, and review decisions stay unresolved. Shadow records both classifiers on all ads. Hybrid requests supervisor decisions only for the routed reviews. Both use the existing local .env settings. No cloud provider, interactive approval or external job search is involved.

Use the same dataset fingerprint across comparisons. The fixed snapshot includes 49 original IDs, including possible reposts. Labels are assistant judgments and the routing rules were developed using these examples. This measures development-set performance. Confirm improvements with an independent set before relying on them.

Each run saves results.json and comparison.csv in a unique benchmarks subdirectory. Classification timing excludes model client setup, skill extraction, planning and report writing. The saved score uses the original cached run and has no new inference time. Specialist timing excludes failed calls. Compare repeated runs under similar load.

The confusion matrix has reference rows and prediction columns. Exclude the four ambiguous references from binary metrics. Unresolved positives count against recall and F1. Unresolved negatives receive no true-negative credit. Check coverage and correct_fraction alongside precision, especially when comparing models with different review rates. A missing metric means its denominator was zero.

## Asymmetric review thresholds

~~~cmd
python evaluate.py --mode hybrid --strategy hierarchical --accept-margin 0.35 --reject-margin 0.20 -v
~~~

A match requires a top-two probability gap of at least 0.35. A rejection requires at least 0.20. Smaller gaps and explicit review choices go to review, subject to later mandatory exclusions. These thresholds apply to model decisions only. Both main.py and evaluate.py accept the overrides. Unspecified thresholds inherit --margin. The margins field records both effective values, and individual model results include gap and threshold.
