from datetime import datetime

from weather import klang_valley_warnings

NOW = datetime(2026, 12, 26, 16, 0)

# Shortened from real MET warnings issued on 26 December 2026.
STORM = (
    "Thunderstorms, heavy rain and strong winds are expected over the states of "
    "Perlis • Selangor (Hulu Langat, Petaling and Klang) • W.P. Putrajaya • "
    "Negeri Sembilan (Seremban) until 7:00 PM; Saturday, 26 December 2026."
)
SEA = "Thunderstorms are expected over the waters of Perak • Selangor • Johor."
EAST_COAST = "Continuous rain is expected over the states of Terengganu • Pahang."


def warning(text, title="Thunderstorms Warning", start="14:00", end="19:00"):
    return {
        "warning_issue": {"title_en": title},
        "valid_from": start and f"2026-12-26T{start}:00",
        "valid_to": end and f"2026-12-26T{end}:00",
        "text_en": text,
    }


def test_active_storm_lists_only_klang_valley_areas():
    [result] = klang_valley_warnings([warning(STORM)], NOW)
    assert result["status"] == "active"
    assert result["areas"] == [
        "Selangor (Hulu Langat, Petaling and Klang)",
        "Putrajaya",
    ]


def test_sea_warning_is_ignored():
    sea = warning(SEA, title="Strong Winds and Rough Seas Warning")
    assert klang_valley_warnings([sea], NOW) == []


def test_other_states_are_ignored():
    assert klang_valley_warnings([warning(EAST_COAST)], NOW) == []


def test_expired_warning_is_ignored():
    assert klang_valley_warnings([warning(STORM, end="15:00")], NOW) == []


def test_future_warning_is_upcoming():
    [result] = klang_valley_warnings([warning(STORM, start="17:00")], NOW)
    assert result["status"] == "upcoming"


def test_missing_text_and_dates():
    assert klang_valley_warnings([warning(None, start=None, end=None)], NOW) == []
    [result] = klang_valley_warnings([warning(STORM, start=None, end=None)], NOW)
    assert result["status"] == "active"
