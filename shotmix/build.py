"""Render the static site into site/."""
import os
import shutil
from datetime import datetime
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import stats
from .config import CURRENT_SEASON, MIN_MINUTES_LEAGUE, MIN_MINUTES_TEAM, SMALL_SAMPLE_FGA, season_label
from .data import ROOT

SITE = ROOT / "site"
EASTERN = ZoneInfo("America/New_York")
IMPACT_SCALE = 10  # impact bars reach full width at ±10 pts

env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(),
                  trim_blocks=True, lstrip_blocks=True)
env.filters["pct0"] = lambda x: "–" if x is None else f"{x * 100:.0f}%"
env.filters["pct1"] = lambda x: "–" if x is None else f"{x * 100:.1f}%"


def pts(x: float | None) -> str:
    """Percentage-point difference with a real minus sign: +4.2 / −3.1."""
    if x is None:
        return "–"
    if round(x * 100, 1) == 0:
        return "0.0"
    return f"{x * 100:+.1f}".replace("-", "−")


def season_path(season: int) -> str:
    return "" if season == CURRENT_SEASON else f"{season_label(season)}/"


env.globals.update(
    base=os.environ.get("SITE_BASE", "").rstrip("/"),  # e.g. "/nba-shot-mix" on GitHub Pages
    pts=pts, season_path=season_path, season_label=season_label, CURRENT_SEASON=CURRENT_SEASON,
    MIN_MINUTES_TEAM=MIN_MINUTES_TEAM, MIN_MINUTES_LEAGUE=MIN_MINUTES_LEAGUE, SMALL_SAMPLE_FGA=SMALL_SAMPLE_FGA,
    IMPACT_SCALE=IMPACT_SCALE,
)


def write(path: str, template: str, **ctx) -> None:
    out = SITE / path / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(env.get_template(template).render(**ctx), encoding="utf-8")


def league_avg(teams: list[dict]) -> dict:
    fga2 = sum(t["fga2"] * t["fga"] for t in teams) / sum(t["fga"] for t in teams)
    fgm2 = sum(t["fgm2"] * t["fgm"] for t in teams) / sum(t["fgm"] for t in teams)
    return {"fga2": fga2, "fgm2": fgm2}


def build() -> None:
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(ROOT / "static", SITE / "static")
    now = datetime.now(EASTERN)
    common = {"seasons": stats.available_seasons(), "updated": now.strftime("%b %d, %I:%M %p ET"),
              "build_id": now.strftime("%Y%m%d%H%M")}

    for season in common["seasons"]:
        teams = stats.teams_table(season)
        league = league_avg(teams)
        by_fga = sorted(teams, key=lambda t: -t["fga2"])
        by_fgm = sorted(teams, key=lambda t: -t["fgm2"])
        sp = season_path(season)
        write(sp, "index.html", season=season, teams=teams, league=league, leaders=stats.leaders(season),
              active="teams", **common)
        write(f"players/{sp}", "players.html", season=season, players=stats.league_players(season),
              active="players", **common)
        for t in teams:
            page = stats.team_page(season, t["abbr"])
            page["rank_fga"] = by_fga.index(t) + 1
            page["rank_fgm"] = by_fgm.index(t) + 1
            write(f"teams/{t['abbr']}/{sp}", "team.html", season=season, t=page, league=league,
                  n_teams=len(teams), active="teams", **common)
        print(f"  {season_label(season)}: {len(teams)} teams")
    write("about", "about.html", active="about", **common)
    print(f"  built -> {SITE}")
