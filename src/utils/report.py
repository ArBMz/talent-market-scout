from collections import Counter
from statistics import median, quantiles
from datetime import datetime, timezone
from math import isfinite
from ..schemas import Brief, Insight
from .currencies import CURRENCIES


def salary(row, currency):
    if str(row.get("salary_is_predicted", 0)).lower() not in ("0", "false"):
        return None
    if not currency or row.get("currency", currency) != currency:
        return None
    try:
        lo, hi = float(row["salary_min"]), float(row["salary_max"])
        if not 0 < lo <= hi or not isfinite(hi):
            return None
        factor = {"annual": 1, "hourly": 2080, "monthly": 12}[row.get("period", "annual")]
        midpoint = (lo / 2 + hi / 2) * factor
        return midpoint if isfinite(midpoint) else None
    except (ValueError, TypeError, KeyError):
        return None


def make_brief(s, as_of=None):
    now = datetime.fromtimestamp(as_of, timezone.utc) if as_of is not None else datetime.now(timezone.utc)
    jobs = s["jobs"]
    n = len(jobs)
    currency = CURRENCIES.get(s["plan"]["country"])
    pay = [(j, salary(j, currency)) for j in jobs]
    paid = [j for j,v in pay if v]
    values = [v for _,v in pay if v]
    employers = Counter(j["company"] for j in jobs if j["company"])
    skills = Counter(k for j in jobs for k in j["skills"])
    dated, recent = [], []
    for j in jobs:
        try:
            age = now - datetime.fromisoformat(j["created"])
            if age.days >= 0:
                dated.append(j)
            if 0 <= age.days < 7:
                recent.append(j)
        except (TypeError, ValueError):
            continue
    insights = []

    def add(text, rows):
        count = len(rows)
        confidence = "High" if count >= 20 else "Medium" if count >= 5 else "Low"
        insights.append(Insight(finding=text, postings=count, confidence=confidence,
                                ids=[j["id"] for j in rows]))

    if dated:
        add(f"{len(recent)} of {len(dated)} dated ads posted in the past 7 days.", dated)
    for company, count in employers.most_common(3):
        add(f"{company} advertised {count} {'role' if count == 1 else 'roles'}.", [j for j in jobs if j["company"] == company])
    band = "Insufficient evidence for a salary band"
    if len(values) >= 5 and len(values) >= n * 0.20:
        text = f"Median annual midpoint {currency} {median(values):,.0f}."
        q1, _, q3 = quantiles(values, method="inclusive")
        band = f"{currency} {q1:,.0f} to {q3:,.0f} annually (middle 50%)"
        text += " " + band
        add(text, paid)
    if n:
        add(f"{len(values)}/{n} ({len(values)/n:.0%}) have usable disclosed pay.", jobs)
    for skill, count in skills.most_common(5):
        add(f"{skill} appears in {count} {'ad' if count == 1 else 'ads'}.", [j for j in jobs if skill in j["skills"]])
    outlook, reason = "Competitive", "Competition is uncertain with limited evidence on employer demand."
    if len(employers) >= 10 and len(recent) >= 15:
        outlook, reason = "Hard to fill", "At least ten employers are advertising and recent demand is high."
    elif len(employers) >= 4:
        reason = f"{len(employers)} employers are recruiting in this sample."
    elif n >= 10 and sum(employers.values()) == n and len(dated) == n and len(recent) < 3:
        outlook, reason = "Favourable", "Few competing employers and few verified recent ads suggest less pressure."
    if not n:
        reason = "Provisional default only. No matching ads were verified, so competition is unknown."
    notes = list(s["notes"]) + [f"Q: {q} A: {a}" for q,a in zip(s["questions"], s.get("answers", []))]
    notes += s["plan"]["assumptions"] + [f"Request: {s['role']} in {s['location']}. {s.get('details','')}", f"Analysed {n} relevant ads from {sum(not key.startswith('content:') for key in s['seen'])} unique candidates.",
        "Outlook estimates employer pressure only. Candidate supply is unknown."]
    if band.startswith("Insufficient"):
        notes.append("Pay guidance requires at least five valid ranges covering 20% of relevant ads.")
    else:
        notes.append("Band uses the middle 50% of annual midpoints. Monthly pay uses 12 months and hourly pay uses 2,080 hours. Check seniority before setting a budget.")
    if len(dated) < n:
        notes.append(f"Missing or invalid dates for {n-len(dated)} ads.")
    if n < 20:
        notes.append("Below target of 20. Treat findings as directional.")
    prefix = "SYNTHETIC DEMO. " if s["notes"][0].startswith("SYNTHETIC") else ""
    summary = (f"{prefix}{s['plan']['titles'][0]} in {s['plan']['location']} returned {n} relevant "
               f"{'ad' if n == 1 else 'ads'} from {len(employers)} named "
               f"{'employer' if len(employers) == 1 else 'employers'}.")
    if not n:
        summary += " Confirm the location and try a broader job title before making hiring decisions."
    else:
        if skills:
            top, count = skills.most_common(1)[0]
            summary += f" Highlight {top} in the job description if required for the role ({count}/{n} ads)."
        summary += (f" Compare your budget with the {len(values)} disclosed ranges after checking seniority."
                    if not band.startswith("Insufficient") else
                    f" With {len(values)} of {n} ads disclosing usable pay, validate compensation independently.")
    return Brief(summary=summary,
        insights=insights, recommendations={"Title": Counter(j["title"] for j in jobs).most_common(1)[0][0] if jobs else s["plan"]["titles"][0],
        "Salary": band, "Skills": list(dict(skills.most_common(5)))}, outlook=outlook, reason=reason,
        notes=notes, sources={j["id"]:j["url"].split("?")[0].split("#")[0] for j in jobs}).model_dump()


def markdown(data):
    b = Brief.model_validate(data)
    lines = ["# Talent Market Scout", "", b.summary, "", "## Evidence"]
    lines += [f"- {i.finding} ({i.confidence}, n={i.postings})" for i in b.insights]
    lines += ["", "## Recommendations"]
    for key, value in b.recommendations.items():
        lines.append(f"- **{key}** {', '.join(value) or 'Unknown' if isinstance(value,list) else value}")
    lines += ["", f"## Outlook — {b.outlook}", b.reason, "", "## Run notes"]
    lines += ["- " + note for note in b.notes]
    lines += ["", "## Sources"] + [f"- {k} {v}" for k,v in b.sources.items()]
    return "\n".join(lines) + "\n"
