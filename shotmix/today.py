"""Today page data: ESPN's scoreboard (yesterday / today / tomorrow) and each game's injury report."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from .leagues import NBA, League

SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={date}"
SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={id}"
EASTERN = ZoneInfo("America/New_York")  # NBA game dates are Eastern
OUT_STATUSES = {"out", "doubtful"}       # treated as not playing for the "without" split


def _get(url: str) -> dict:
    try:
        resp = requests.get(url, timeout=20)
        resp.raise_for_status()
        return resp.json()
    except (requests.RequestException, ValueError):
        return {}


def games_on(day, league: League = NBA) -> list[dict]:
    games = []
    for e in _get(league.scoreboard.format(date=day.strftime("%Y%m%d"))).get("events", []):
        comp = e["competitions"][0]
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        if set(sides) != {"home", "away"}:
            continue
        games.append({
            "id": e["id"],
            "status": e["status"]["type"]["shortDetail"],
            "started": e["status"]["type"]["state"] != "pre",
            **{side: {"abbr": c["team"]["abbreviation"], "name": c["team"]["displayName"],
                      "short": c["team"].get("shortDisplayName") or c["team"]["displayName"],
                      "logo": c["team"].get("logo"), "score": c.get("score"),
                      "record": (c.get("records") or [{}])[0].get("summary")}
               for side, c in sides.items()},
        })
    return games


def injuries(game_id: str, league: League = NBA) -> dict[str, list[dict]]:
    """team abbreviation -> [{id, name, status, detail, out}] from ESPN's game summary."""
    out = {}
    for t in _get(league.summary.format(id=game_id)).get("injuries", []):
        rows = []
        for i in t.get("injuries", []):
            status = (i.get("status") or "").strip()
            rows.append({
                "id": int(i["athlete"]["id"]), "name": i["athlete"]["displayName"], "status": status,
                "detail": ((i.get("details") or {}).get("type") or (i.get("type") or {}).get("description") or ""),
                "out": status.lower() in OUT_STATUSES,
            })
        out[t["team"]["abbreviation"]] = rows
    return out


def slate(league: League = NBA) -> list[dict]:
    """Yesterday, today and tomorrow (Eastern). The page shows the visitor's current date in the
    browser, so it stays right even when a scheduled rebuild runs hours late."""
    today = datetime.now(EASTERN).date()
    days = []
    for offset in (-1, 0, 1):
        day = today + timedelta(days=offset)
        days.append({"date": day.isoformat(), "label": f"{day:%A, %B} {day.day}", "games": games_on(day, league),
                     "is_build_day": offset == 0})
    return days
