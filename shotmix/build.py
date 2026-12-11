"""Render the static site into site/."""
import os
import shutil
from datetime import datetime
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import stats, today
from .config import (DEFAULT_MIN_MPG, WINDOWS, MIN_MINUTES_LEAGUE, MIN_MINUTES_TEAM, SMALL_SAMPLE_FGA,
                     season_label)
from .data import ROOT

SITE = ROOT / "site"
EASTERN = ZoneInfo("America/New_York")
IMPACT_SCALE = 10  # change bars reach full width at ±10%

env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(),
                  trim_blocks=True, lstrip_blocks=True)
env.filters["pct0"] = lambda x: "–" if x is None else f"{x * 100:.0f}%"
env.filters["pct1"] = lambda x: "–" if x is None else f"{x * 100:.1f}%"


def pts(x: float | None) -> str:
    """Change in share, as a signed percentage with a real minus sign: +4.2% / −3.1%."""
    if x is None:
        return "–"
    if round(x * 100, 1) == 0:
        return "0.0%"
    return f"{x * 100:+.1f}%".replace("-", "−")


# --- Team colours on the dark surface ------------------------------------------------------------
SURFACE = (0x1E, 0x23, 0x2B)


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lum(rgb) -> float:
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def _contrast(a, b) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _lighten(rgb, t: float):
    return tuple(round(c + (255 - c) * t) for c in rgb)


def _hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _visible(h: str):
    """Lift a team colour until it clears 3:1 against the dark surface (black -> grey, navy -> blue)."""
    rgb = _rgb(h)
    t = 0.0
    while _contrast(rgb, SURFACE) < 3 and t < 1:
        t += 0.05
        rgb = _lighten(_rgb(h), t)
    return rgb


def text_on(rgb) -> str:
    return "#111" if _contrast(rgb, (17, 17, 17)) >= _contrast(rgb, (255, 255, 255)) else "#fff"


def _distance(a, b) -> float:
    """Rough perceptual distance (redmean-weighted RGB): ~0 same colour, 765 black vs white."""
    rm = (a[0] + b[0]) / 2
    dr, dg, db = (a[i] - b[i] for i in range(3))
    return ((2 + rm / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rm) / 256) * db * db) ** 0.5


NBA_BLUE, NBA_RED = "1d428a", "c8102e"  # NBA logo colours, used for the NBA Average row


def team_colors(*palette: str | None) -> dict:
    """2s = first palette colour, 3s = the next one that still looks different once both are lifted
    to show on the dark surface (e.g. Memphis navy lifts to near its blue, so 3s move on to gold).
    Only if nothing in the palette differs enough do 3s fall back to grey."""
    colors = [c for c in palette if c] or [NBA_BLUE, NBA_RED]
    c2 = _visible(colors[0])
    for c in colors[1:]:
        c3 = _visible(c)
        if _distance(c2, c3) >= 150:
            break
    else:
        # Nothing differs enough: take the most distinct listed colour that isn't black / white,
        # and only use grey when the team lists no other colour at all
        from .colors import is_black_or_white
        others = [c for c in colors[1:] if not is_black_or_white(c)]
        if others:
            c3 = max((_visible(c) for c in others), key=lambda rgb: _distance(c2, rgb))
        else:
            c3 = _visible("e8eaed" if _lum(c2) < 0.4 else "292f39")
    return {"c2": _hex(c2), "c3": _hex(c3), "t2": text_on(c2), "t3": text_on(c3)}


def colors_style(c: dict) -> str:
    """Inline CSS custom properties for a team's 2s/3s colours."""
    return f"--c2: {c['c2']}; --c3: {c['c3']}; --t2: {c['t2']}; --t3: {c['t3']}"


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# Set at build time from the data on disk: the newest processed season
CURRENT_SEASON = max(stats.available_seasons(), default=0)


def season_path(season: int) -> str:
    return "" if season == CURRENT_SEASON else f"{season_label(season)}/"


env.globals.update(
    base=os.environ.get("SITE_BASE", "").rstrip("/"),  # e.g. "/nba-shot-mix" on GitHub Pages
    pts=pts, ordinal=ordinal, round=round, colors_style=colors_style, season_path=season_path, season_label=season_label, CURRENT_SEASON=CURRENT_SEASON,
    MIN_MINUTES_TEAM=MIN_MINUTES_TEAM, MIN_MINUTES_LEAGUE=MIN_MINUTES_LEAGUE, SMALL_SAMPLE_FGA=SMALL_SAMPLE_FGA,
    IMPACT_SCALE=IMPACT_SCALE, LABEL_FIT=17, SWING_SCALE=8, PCT_SCALE=6, DEFAULT_MIN_MPG=DEFAULT_MIN_MPG,
)


def window_path(window: int | None) -> str:
    return f"last-{window}/" if window else ""


def window_label(window: int | None) -> str:
    return f"Last {window}" if window else "Season"


def url(page: str, season: int, window: int | None) -> str:
    """Site URL for a page ('' home, 'players/', 'teams/GS/') in a given season and game window."""
    return f"{env.globals['base']}/{window_path(window)}{page}{season_path(season)}"


env.globals.update(url=url, window_label=window_label, WINDOWS=WINDOWS)


def write(path: str, template: str, **ctx) -> None:
    out = SITE / path / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(env.get_template(template).render(**ctx), encoding="utf-8")


def _game_side(t: dict, inj: list[dict], by_abbr: dict, players: dict) -> dict:
    """One team on the Today / matchup page: season split, injuries, split without the players out."""
    team = by_abbr.get(t["abbr"])
    side = {**t, "injuries": inj, "n_out": sum(i["out"] for i in inj),
            "colors": team["colors"] if team else None, "c2": team["colors"]["c2"] if team else None,
            "fga2": team["fga2"] if team else None, "season": team, "without": None, "out_ids": []}
    if not team:
        return side
    swing = {p["id"]: p["imp_fga"] for p in players.get(t["abbr"], [])}
    for i in inj:
        i["swing"] = swing.get(i["id"])
    side["out_ids"] = [i["id"] for i in inj if i["out"] and i["id"] in swing]
    if side["out_ids"]:
        side["without"] = stats.without(CURRENT_SEASON, t["abbr"], side["out_ids"])
    return side


def build_today(common: dict) -> None:
    """Home page: yesterday / today / tomorrow's games; one matchup page per game."""
    teams = stats.teams_table(CURRENT_SEASON)
    by_abbr = {t["abbr"]: t for t in teams}
    players: dict[str, list] = {}
    for p in stats.player_rows(CURRENT_SEASON):
        players.setdefault(p["team"]["abbr"], []).append(p)
    ctx = {**common, "season": CURRENT_SEASON, "window": None}
    days = today.slate()
    for d in days:
        for g in d["games"]:
            inj = today.injuries(g["id"])
            for s in ("away", "home"):
                g[s] = _game_side(g[s], inj.get(g[s]["abbr"], []), by_abbr, players)
            write(f"games/{g['id']}", "game.html", page="", g=g, active="today", **ctx)
    write("", "today.html", page="", days=days, active="today", **ctx)
    print(f"  today: {sum(len(d['games']) for d in days)} games over 3 days")


def build() -> None:
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(ROOT / "static", SITE / "static")
    now = datetime.now(EASTERN)
    common = {"seasons": stats.available_seasons(), "updated": now.strftime("%b %d, %I:%M %p ET"),
              "build_id": now.strftime("%Y%m%d%H%M")}

    for season in common["seasons"]:
        sp = season_path(season)
        for window in WINDOWS:
            wp = window_path(window)
            k = stats.scale(season, window)
            ctx = {**common, "season": season, "window": window, "small_fga": round(SMALL_SAMPLE_FGA * k),
                   "min_league": round(MIN_MINUTES_LEAGUE * k), "min_team": round(MIN_MINUTES_TEAM * k)}
            teams = stats.teams_table(season, window)
            league = stats.league_row(season, window)
            by_fga = sorted(teams, key=lambda t: -t["fga2"])
            by_fgm = sorted(teams, key=lambda t: -t["fgm2"])
            write(f"{wp}teams/{sp}", "index.html", page="teams/", teams=[league] + teams, league=league,
                  leaders=stats.leaders(season, window=window), active="teams", **ctx)
            write(f"{wp}players/{sp}", "players.html", page="players/",
                  players=stats.league_players(season, "fgm", window), active="players", **ctx)
            for t in teams:
                tp = stats.team_page(season, t["abbr"], window)
                tp["rank_fga"] = by_fga.index(t) + 1
                tp["rank_fgm"] = by_fgm.index(t) + 1
                tp["colors"] = t["colors"]
                write(f"{wp}teams/{t['abbr']}/{sp}", "team.html", page=f"teams/{t['abbr']}/", t=tp, league=league,
                      lineups=stats.lineup_table(season, t["abbr"], window),
                      n_teams=len(teams), active="teams", **ctx)
        print(f"  {season_label(season)}: {len(teams)} teams x {len(WINDOWS)} windows")
    build_today(common)
    write("about", "about.html", active="about", **common)
    print(f"  built -> {SITE}")
