"""Shot-mix aggregations: team 2s/3s shares, and each player's on/off split and impact.

For a player P on team T (regular season, that team only):
  with    = T's field goals while P is on the floor
  without = T's field goals while P is off the floor (team total minus "with")
  2s share of FGA = 2PA / FGA,   2s share of FGM = 2PM / FGM
  impact  = with − without, in percentage points of 2s share. Positive = T leans more on 2s
            with P on the floor; negative = more on 3s.
"""
import functools

import pandas as pd

from .colors import NBA_AVERAGE, WNBA_AVERAGE, pick_two
from .config import MIN_MINUTES_LEAGUE, MIN_MINUTES_TEAM, N_SEASONS, SMALL_SAMPLE_FGA
from .leagues import LEAGUES

# ESPN scoreboard abbreviations that differ from the box-score ones
ABBR = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTAH": "UTA", "WSH": "WAS"}


def share(two: float, three: float) -> float | None:
    total = two + three
    return two / total if total else None


def available_seasons(lg: str = "nba") -> list[int]:
    """The (up to) 5 most recent processed seasons, oldest first; the last one is the current season."""
    found = sorted(int(f.stem.rsplit("_", 1)[-1]) for f in LEAGUES[lg].processed.glob("onoff_games_*.parquet"))
    return found[-N_SEASONS:]


@functools.cache
def _raw(season: int, lg: str = "nba"):
    P = LEAGUES[lg].processed
    return (pd.read_parquet(P / f"onoff_games_{season}.parquet"),
            pd.read_parquet(P / f"team_games_{season}.parquet"),
            pd.read_parquet(P / f"own_games_{season}.parquet"),
            pd.read_parquet(P / f"players_{season}.parquet"),
            pd.read_parquet(P / f"teams_{season}.parquet").rename(columns={"team_abbreviation": "abbr"}))


@functools.cache
def load(season: int, window: int | None = None, lg: str = "nba"):
    """Season totals, or totals over each team's last `window` games (on/off computed inside those
    games only). Returns (onoff, totals, players, teams) in the same shapes either way:
      onoff:   team, player, gp, secs, fga2, fga3, fgm2, fgm3 (team's shots with him on)
      totals:  team, games, fga2, fga3, fgm2, fgm3
      players: team, player, name, pos, headshot, fga_own, fg3a_own, fgm_own, fg3m_own"""
    on_g, team_g, own_g, info, teams = _raw(season, lg)
    if window:
        team_g = (team_g.sort_values(["team_id", "game_date", "game_id"])
                  .groupby("team_id").tail(window))
        keep = team_g[["team_id", "game_id"]]
        on_g = on_g.merge(keep, on=["team_id", "game_id"])
        own_g = own_g.merge(keep, on=["team_id", "game_id"])
    shots = ["fga2", "fga3", "fgm2", "fgm3"]
    onoff = on_g.groupby(["team_id", "player_id"]).agg(
        gp=("game_id", "nunique"), secs=("secs", "sum"), **{c: (c, "sum") for c in shots}).reset_index()
    totals = team_g.groupby("team_id").agg(games=("game_id", "nunique"), **{c: (c, "sum") for c in shots}).reset_index()
    own = own_g.groupby(["team_id", "player_id"])[["fga_own", "fg3a_own", "fgm_own", "fg3m_own"]].sum().reset_index()
    players = own.merge(info, on="player_id")
    return onoff, totals, players, teams


@functools.cache
def moves(season: int, lg: str = "nba") -> dict:
    """Trades within a season, from the games themselves (a player's games count for the team he
    suited up for that night). -> {(team_id, player_id): {"from": abbr|None, "to": abbr|None,
    "current": bool}}. "to" = the team he played for next (traded away), "from" = the team before.
    current = this is the team of his latest game of the season."""
    on_g, team_g, _, _, teams = _raw(season, lg)
    abbr = teams.set_index("team_id").abbr.to_dict()
    g = on_g[["team_id", "player_id", "game_id"]].merge(team_g[["team_id", "game_id", "game_date"]],
                                                        on=["team_id", "game_id"])
    stints = (g.groupby(["player_id", "team_id"]).game_date.agg(["min", "max"]).reset_index()
              .sort_values(["player_id", "min"]))
    out = {}
    for pid, grp in stints.groupby("player_id"):
        tids = list(grp.team_id)
        last_tid = grp.loc[grp["max"].idxmax(), "team_id"]
        for i, tid in enumerate(tids):
            out[(int(tid), int(pid))] = {
                "from": abbr.get(tids[i - 1]) if i > 0 else None,
                "to": abbr.get(tids[i + 1]) if i + 1 < len(tids) else None,
                "current": tid == last_tid,
            }
    return out


def scale(season: int, window: int | None, lg: str = "nba") -> float:
    """Share of a full season's games a window covers: thresholds shrink with it."""
    if not window:
        return 1.0
    _, totals, _, _ = load(season, None, lg)
    return min(1.0, window / max(totals.games.median(), 1))


def _colors(abbr, primary=None, alternate=None, lg="nba"):
    """Team colours from the official palette (skipping white / black); ESPN's pair as fallback."""
    from .build import team_colors  # local import: build imports stats
    return team_colors(*pick_two(abbr, (primary, alternate), lg))


def _team_info(t, lg: str = "nba") -> dict:
    return {"id": int(t.team_id), "abbr": t.abbr, "name": t.team_display_name,
            "color": f"#{t.team_color}" if t.team_color else None, "logo": t.team_logo,
            "color_raw": t.team_color or None, "alt_raw": t.team_alternate_color or None,
            "colors": _colors(t.abbr, t.team_color, t.team_alternate_color, lg)}


def _split(fga2, fga3, fgm2, fgm3) -> dict:
    return {"fga": fga2 + fga3, "fgm": fgm2 + fgm3, "fga2": share(fga2, fga3), "fgm2": share(fgm2, fgm3),
            "fg_pct": (fgm2 + fgm3) / (fga2 + fga3) if fga2 + fga3 else None,
            "p2": fgm2 / fga2 if fga2 else None, "p3": fgm3 / fga3 if fga3 else None}


def _per_game(fga2, fga3, fgm2, fgm3, games) -> dict:
    return {"fga_pg": (fga2 + fga3) / games, "fgm_pg": (fgm2 + fgm3) / games,
            "fga2_pg": fga2 / games, "fga3_pg": fga3 / games}


def league_row(season: int, window: int | None = None, lg: str = "nba") -> dict:
    """The league average as if it were a team: pooled shots, per-game = per team-game."""
    _, totals, _, _ = load(season, window, lg)
    s = totals[["games", "fga2", "fga3", "fgm2", "fgm3"]].sum()
    league = LEAGUES[lg]
    avg = WNBA_AVERAGE if lg == "wnba" else NBA_AVERAGE
    return {"id": None, "abbr": None, "name": f"{league.name} Average", "color": None,
            "colors": _colors(None, *avg, lg=lg), "logo": league.logo,
            "games": round(s.games / len(totals)), **_split(s.fga2, s.fga3, s.fgm2, s.fgm3),
            **_per_game(s.fga2, s.fga3, s.fgm2, s.fgm3, s.games)}


@functools.cache
def teams_table(season: int, window: int | None = None, lg: str = "nba") -> list[dict]:
    """One row per team: its shot mix over the season (or last `window` games)."""
    _, totals, _, teams = load(season, window, lg)
    rows = []
    for t in teams.merge(totals, on="team_id").itertuples():
        rows.append({**_team_info(t, lg), "games": int(t.games),
                     **_split(t.fga2, t.fga3, t.fgm2, t.fgm3),
                     **_per_game(t.fga2, t.fga3, t.fgm2, t.fgm3, t.games)})
    rows.sort(key=lambda r: r["name"])
    return rows


def _impact(row, team, small_fga: float) -> dict:
    """Player row (on-court sums) + team totals -> with / without / impact."""
    on = _split(row.fga2, row.fga3, row.fgm2, row.fgm3)
    off = _split(team.fga2 - row.fga2, team.fga3 - row.fga3, team.fgm2 - row.fgm2, team.fgm3 - row.fgm3)
    diff = lambda k: on[k] - off[k] if on[k] is not None and off[k] is not None else None
    return {"on": on, "off": off, "imp_fga": diff("fga2"), "imp_fgm": diff("fgm2"),
            "imp_fg": diff("fg_pct"), "imp_p2": diff("p2"), "imp_p3": diff("p3"),
            "small": min(on["fga"], off["fga"]) < small_fga}


@functools.cache
def player_rows(season: int, window: int | None = None, lg: str = "nba") -> list[dict]:
    """Every player-team stint with its on/off split, impact and the player's own shot mix."""
    onoff, totals, players, teams = load(season, window, lg)
    small_fga = SMALL_SAMPLE_FGA * scale(season, window, lg)
    team_tot = totals.set_index("team_id")
    info = players.set_index(["team_id", "player_id"])
    team_by_id = {int(t.team_id): _team_info(t, lg) for t in teams.itertuples()}
    mv = moves(season, lg)
    rows = []
    for r in onoff.itertuples():
        if r.team_id not in team_tot.index or (r.team_id, r.player_id) not in info.index:
            continue
        p = info.loc[(r.team_id, r.player_id)]
        team = team_tot.loc[r.team_id]
        own2a = p.fga_own - p.fg3a_own
        rows.append({
            "id": int(r.player_id), "name": p["name"], "pos": p.pos, "headshot": p.headshot,
            "team": team_by_id[int(r.team_id)], "gp": int(r.gp), "min": r.secs / 60,
            "mpg": r.secs / 60 / r.gp if r.gp else 0,
            "on_share": r.secs / (team.games * 48 * 60),  # share of team minutes (ignores OT)
            "own_fga": int(p.fga_own), "own_fga2": share(own2a, p.fg3a_own),
            "own": {"fga": (int(own2a), int(p.fg3a_own)), "fgm": (int(p.fgm_own - p.fg3m_own), int(p.fg3m_own))},
            **_impact(r, team, small_fga),
            **{k: v for k, v in mv.get((int(r.team_id), int(r.player_id)), {"from": None, "to": None, "current": True}).items()},
        })
    return rows


def team_page(season: int, abbr: str, window: int | None = None, lg: str = "nba") -> dict | None:
    team = next((t for t in teams_table(season, window, lg) if t["abbr"] == abbr), None)
    if team is None:
        return None
    min_min = MIN_MINUTES_TEAM * scale(season, window, lg)
    # New arrivals (traded in) show even before they reach the minute minimum; players traded away
    # are listed after the current roster
    rows = [r for r in player_rows(season, window, lg) if r["team"]["abbr"] == abbr
            and (r["min"] >= min_min or (r["from"] and r["current"]))]
    rows.sort(key=lambda r: (not r["current"], -r["mpg"]))
    return {**team, "players": rows}


def league_players(season: int, basis: str = "fga", window: int | None = None, lg: str = "nba") -> list[dict]:
    """Players tab: biggest swings first (either direction) on attempts or makes."""
    min_min = MIN_MINUTES_LEAGUE * scale(season, window, lg)
    rows = [r for r in player_rows(season, window, lg) if r["min"] >= min_min]
    return sorted(rows, key=lambda r: -abs(r[f"imp_{basis}"] or 0))


def leaders(season: int, n: int = 10, window: int | None = None, lg: str = "nba") -> dict:
    """Biggest pushes toward 2s and toward 3s, for attempts and for makes; reliable samples only.
    -> {"fga": {"twos": [...], "threes": [...]}, "fgm": {...}}"""
    out = {}
    for basis in ("fga", "fgm"):
        key = f"imp_{basis}"
        pool = sorted((r for r in league_players(season, window=window, lg=lg) if not r["small"] and r[key] is not None),
                      key=lambda r: r[key])
        out[basis] = {"threes": pool[:n], "twos": pool[::-1][:n]}
    return out


@functools.cache
def _lineups_raw(season: int, lg: str = "nba"):
    P = LEAGUES[lg].processed
    return (pd.read_parquet(P / f"shots_{season}.parquet"),
            pd.read_parquet(P / f"stints_{season}.parquet"))


def lineup_table(season: int, abbr: str, window: int | None = None, lg: str = "nba") -> dict:
    """Every five-man unit a team used (in the window) with its shots and minutes, for the in-browser
    combination tool: {"players": {id: name}, "units": [[ [ids], secs, fga2, fga3, fgm2, fgm3 ], ...]}.
    Any on/off combination is a sum over the units that match it."""
    shots, stints = _lineups_raw(season, lg)
    _, totals, players, teams = load(season, window, lg)
    tid = int(teams.loc[teams.abbr == abbr, "team_id"].iat[0])
    games = set(_window_games(season, window, lg).get(tid, []))
    sh = shots[(shots.team_id == tid) & shots.game_id.isin(games)]
    st = stints[(stints.team_id == tid) & stints.game_id.isin(games)]
    key = lambda f: ",".join(map(str, f))
    units: dict[str, list] = {}
    for f, sec in zip(st.five, st.secs):
        u = units.setdefault(key(f), [list(map(int, f)), 0.0, 0, 0, 0, 0])
        u[1] += float(sec)
    for f, v, m in zip(sh.five, sh.value, sh.made):
        u = units.setdefault(key(f), [list(map(int, f)), 0.0, 0, 0, 0, 0])
        u[2 if v == 2 else 3] += 1
        if m:
            u[4 if v == 2 else 5] += 1
    for u in units.values():
        u[1] = round(u[1])
    names = players[players.team_id == tid].set_index("player_id")["name"].to_dict()
    return {"players": {int(k): v for k, v in names.items()}, "units": list(units.values())}


@functools.cache
def _window_games(season: int, window: int | None, lg: str = "nba") -> dict:
    """team id -> game ids in the window (each team's last `window` games, or all)."""
    _, team_g, _, _, _ = _raw(season, lg)
    g = team_g.sort_values(["team_id", "game_date", "game_id"])
    if window:
        g = g.groupby("team_id").tail(window)
    return g.groupby("team_id").game_id.apply(list).to_dict()


def without(season: int, abbr: str, out_ids: list[int], window: int | None = None, lg: str = "nba") -> dict | None:
    """Team split over the time none of `out_ids` was on the floor (what the team looks like without
    them). None if the team never played without all of them in the window."""
    units = lineup_table(season, abbr, window, lg)["units"]
    out = set(out_ids)
    a2 = a3 = m2 = m3 = secs = 0
    for five, sec, x2, x3, y2, y3 in units:
        if out.isdisjoint(five):
            secs += sec; a2 += x2; a3 += x3; m2 += y2; m3 += y3
    if not a2 + a3:
        return None
    return {**_split(a2, a3, m2, m3), "mins": secs / 60}
