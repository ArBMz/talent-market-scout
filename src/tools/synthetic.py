"""Deterministic fictional listings. Reference labels stay outside model inputs."""
from datetime import datetime, timedelta, timezone

from ..utils.currencies import CURRENCIES

EMPLOYERS = ("Juniper Works", "Harborline Group", "Cobalt Field", "Aster Ridge",
             "Birchstone", "Orchid Yard", "Northmere", "Redwood Lane")


def demo_country(location):
    city = location.split(",")[0].strip().casefold()
    if city in {"bangalore", "bengaluru", "kolkata", "calcutta", "mumbai", "delhi", "hyderabad", "pune"}:
        return "in"
    if city in {"texas", "austin", "houston", "dallas", "new york", "seattle"}:
        return "us"
    return "xx"


def profile(title):
    key = title.casefold()
    if "paint" in key:
        return ("finish walls and trim on occupied sites",
                ["Surface preparation", "Spray painting", "Colour matching", "Masking",
                 "Brushwork", "Site safety", "Coating inspection"])
    if any(word in key for word in ("hr ", "human resources", "recruit", "people operations")):
        return ("support hiring managers and resolve staff concerns",
                ["Recruitment", "Employee relations", "HRIS", "Onboarding",
                 "Payroll", "Workforce planning", "Performance management"])
    if "software" in key or "developer" in key:
        return ("maintain services and investigate production defects",
                ["Python", "Postgres", "Git", "PostgreSQL", "Docker", "REST APIs", "Testing"])
    if "analyst" in key or "data " in key:
        return ("turn sales records into weekly dashboards",
                ["SQL", "Excel", "Power BI", "Data cleaning", "Python", "MS Excel", "Tableau"])
    return ("coordinate daily work and handle requests",
            ["Communication", "Teamwork", "Scheduling", "Documentation",
             "Problem solving", "Quality control", "Time management"])


def pay(index, country):
    case = index % 10
    if case == 6 or country not in CURRENCIES:
        return {}
    period, divisor = (("annual", 1), ("monthly", 12), ("hourly", 2080))[index % 3]
    base = (48000 + index * 1800) * (12 if country == "in" else 1)
    fields = dict(period=period, currency=CURRENCIES[country],
                  salary_min=round(base / divisor, 2), salary_max=round(base * 1.2 / divisor, 2))
    if case == 7:
        fields["salary_is_predicted"] = 1
    elif case == 8:
        fields["currency"] = "EUR" if fields["currency"] != "EUR" else "USD"
    elif case == 9:
        fields["salary_max"] = 1
    return fields


def sample_jobs(title, location, days, country, now=None):
    now = now or datetime.now(timezone.utc)
    duty, pool = profile(title)
    rows = []
    for i, age in enumerate([1, 2, 3, 4, 6, 8, 11, 13, *range(15, 27), *range(31, 51, 2)]):
        if age >= days:
            continue
        skills = [pool[i % 3], pool[3 + i % 4]]
        if i % 2 == 0:
            skills.append(pool[(i + 1) % 3])
        if i % 5 == 0:
            skills.append(pool[2])
        skills = list(dict.fromkeys(skills))
        level = ("", "Senior ", "", "Junior ", "Lead ")[i % 5]
        experience = (3, 6, 4, 1, 7)[i % 5]
        description = (f"Join our team to {duty}. We need {experience} years of experience. "
                       f"Required skills: {', '.join(skills[:-1])} and {skills[-1]}.")
        rows.append(dict(id=f"demo-{i}", title=level + title, location=location,
                         company=EMPLOYERS[i % len(EMPLOYERS)], description=description,
                         created="" if i % 10 == 5 else (now - timedelta(days=age)).isoformat(),
                         **pay(i, country)))
    # A different occupation and an otherwise suitable ad in another market.
    if rows:
        other = "Piano Tutor" if "piano" not in title.lower() else "Delivery Driver"
        duty = "Teach scales and sight reading." if other == "Piano Tutor" else "Deliver parcels."
        rows.insert(2, dict(rows[0], id="demo-other", title=other, description=duty))
        elsewhere = "Oslo, Norway" if "oslo" not in location.lower() else "Lima, Peru"
        rows.insert(5, dict(rows[1], id="demo-away", location=elsewhere))
        rows.extend([rows[0].copy(), dict(rows[1], id="demo-repost")])
    return rows


DISTRACTORS = {"demo-other", "demo-away"}


def offline_matches(batch):
    matches = {}
    for k, row in enumerate(batch):
        if row["id"] in DISTRACTORS:
            continue
        text = row["description"].split("Required skills: ")[1].rstrip(".")
        matches[k] = text.replace(" and ", ", ").split(", ")
    return matches
