"""Occupation boundaries for broad HR-management searches. No employer or posting IDs."""
import re

HR_SCOPE = (
    "The primary job must manage general HR, employee lifecycle service delivery, "
    "or own broad people strategy. Include assistant HR managers and strategic HR partners "
    "with broad responsibility. A people department, HR software product or managing a task "
    "does not establish this. Reject roles limited to recruiting, administration, data reporting, "
    "sales, consulting or software delivery. If a generic title and excerpt do not establish "
    "scope, return review. Prefer actual duties to employer background."
)


def words(value):
    return re.sub(r"[^a-z0-9]+", " ", (value or "").casefold()).strip()


def hr_management(role):
    title = words(role).replace("human resources", "hr")
    return bool(re.fullmatch(
        r"(?:(?:senior|sr|junior|assistant|associate|regional|global|group|country) )*"
        r"(?:hr (?:operations |generalist )?manager|manager hr|head of hr|hr director|director of hr|"
        r"people operations manager)", title))


def occupation_guard(role, row):
    """Return a hard exclusion, a reason for adjudication, or no intervention."""
    if not hr_management(role):
        return None
    title = words(row.get("title")).replace("human resources", "hr")
    duties = words(row.get("description"))
    hr_lead = re.search(r"\b(?:hr manager|manager hr|hr director|head of hr|hr business partner|hrbp)\b", title)
    if not hr_lead and re.search(
        r"\b(?:lead|leads|manage|manages|oversee|oversees|own|owns) (?:the )?(?:full |global |end to end )?"
        r"(?:hr function|hr operations|hr service delivery|people function|people strategy)\b", duties
    ):
        return "review", "Duties indicate HR ownership despite a different title."
    if not hr_lead:
        if re.search(r"\b(?:telecaller|sales (?:associate|executive|head|manager|representative|"
                     r"development representative)|account executive|business development executive)\b", title):
            return "reject", "Sales or outbound calling is the primary occupation."
        if re.search(r"\b(?:developer|architect|tester|programmer|software engineer|"
                     r"data migration consultant)\b", title):
            return "reject", "Technical delivery role, including software built for HR users."
        if re.search(r"\b(?:analyst|recruiter|administrator|coordinator|intern|hr admin)\b", title):
            return "reject", "Specialist or support role without HR management scope."
    if re.search(r"\b(?:leads?|manages?|delivers?) hr technology projects\b", duties):
        return ("review" if hr_lead else "reject"), "Project delivery for HR technology."
    if re.search(r"\b(?:specialist|intelligence|digital|analytics|reporting|m a|consultant|"
                 r"founding hr|hrbp|hr business partner|talent management|hris)\b", title):
        return "review", "Verify broad responsibility beyond a specialist or advisory function."
    if not re.search(r"\b(?:hr|people)\b", title):
        return "review", "Generic title requires direct evidence of HR ownership."
    return None
