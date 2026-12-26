"""Pick out the MET Malaysia warnings that matter on land in the Klang Valley."""

import re
from datetime import datetime

# Matches 'Selangor (Petaling and Klang)', 'W.P. Putrajaya' and so on. Districts in
# brackets are kept, because a warning often covers only part of Selangor.
AREA = re.compile(
    r"(?:Kuala Lumpur|Putrajaya|Selangor|Klang Valley|Peninsular Malaysia)"
    r"(?:\s*\([^)]*\))?",
    re.IGNORECASE,
)


def klang_valley_warnings(warnings: list[dict], now: datetime) -> list[dict]:
    """Return land warnings for the Klang Valley that have not expired.

    'now' must be Malaysian time without a timezone, like the times in the feed.
    """
    results = []
    for warning in warnings:
        title = warning["warning_issue"]["title_en"] or ""
        text = warning["text_en"] or ""
        # Sea warnings also name Selangor, but mean the waters off its coast.
        if re.search(r"\bseas?\b", title, re.IGNORECASE):
            continue
        areas = list(dict.fromkeys(AREA.findall(text)))
        if not areas:
            continue

        starts, ends = warning["valid_from"], warning["valid_to"]
        if ends and datetime.fromisoformat(ends) < now:
            continue
        upcoming = bool(starts) and datetime.fromisoformat(starts) > now
        results.append(
            {
                "title": title,
                "status": "upcoming" if upcoming else "active",
                "areas": areas,
                "valid_from": starts,
                "valid_to": ends,
                "text": text,
            }
        )
    results.sort(key=lambda warning: warning["valid_from"] or "")
    return results
