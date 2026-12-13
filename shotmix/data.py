"""Download ESPN play-by-play / box scores, rebuild who is on the floor for every shot, and
count each team's 2s and 3s (attempted and made) with every player on and off the court.

ESPN's play-by-play has no lineup columns, so lineups are rebuilt per period:
  - a player is on the floor at the start of a period if his first event that period is
    anything other than checking in (a shot, rebound, foul, being subbed out, ...)
  - anyone still missing (played the whole period without touching the box score) is filled
    from the box-score starters (1st quarter) or the previous period's closing five
  - substitutions then swap players in and out, in order
Checked against box-score minutes: on-court minutes come within ~0.3 min per player-game.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import pyarrow.parquet as pq

from .config import N_SEASONS
from .leagues import LEAGUES, NBA, ROOT, League

# NBA folders (kept for code that only needs the NBA, e.g. stats defaults)
RAW = NBA.raw
PROCESSED = NBA.processed
REGULAR_SEASON = 2

PBP_COLS = ["game_id", "season_type", "sequence_number", "period_number", "type_text", "shooting_play",
            "points_attempted", "scoring_play", "team_id", "athlete_id_1", "athlete_id_2", "athlete_id_3",
            "start_quarter_seconds_remaining", "home_team_id", "away_team_id", "game_date", "game_play_number",
            "text", "score_value", "coordinate_x_raw", "coordinate_y_raw"]


def shot_value(shots: pd.DataFrame) -> pd.Series:
    """2 or 3 for each field-goal attempt.

    ESPN's points_attempted column exists from 2024-25 on; older files leave it blank. For those,
    makes use score_value (exact) and misses are inferred: the text ("three point" / "two point"),
    then the stated distance (23+ ft, or 22 ft from the corner), then court position. Checked on
    2024-25 to 2026-27, where the answer is known: 99.8% of attempts right, 3PA share within 0.1 pt.
    """
    known = shots.points_attempted.where(shots.points_attempted.isin([2, 3]))
    txt = shots.text.fillna("")
    three = txt.str.contains("three point", case=False)
    two = txt.str.contains("two point", case=False)
    ft = txt.str.extract(r"(\d+)-foot")[0].astype(float)
    x, y = shots.coordinate_x_raw - 25, shots.coordinate_y_raw - 5.25  # hoop at (25, 5.25) ft
    on_half = shots.coordinate_y_raw.between(-5, 47)
    corner = (x.abs() >= 21) & (y <= 9) & on_half
    geo = ((np.hypot(x, y) >= 20.5) | corner) & on_half  # threshold fit on seasons with the answer
    by_ft = (ft >= 23) | ((ft == 22) & corner)
    guess = np.where(three, 3, np.where(two, 2, np.where(ft.notna(), np.where(by_ft, 3, 2), np.where(geo, 3, 2))))
    guess = pd.Series(guess, index=shots.index)
    guess[txt.str.contains("heave", case=False) & ~two] = 3
    made = shots.scoring_play.fillna(False).astype(bool) & shots.score_value.isin([2, 3])
    guess[made] = shots.score_value[made]
    return known.fillna(guess).astype(int)


def download(season: int, force: bool = False, league: League = NBA) -> bool:
    """Fetch a season's files. False if ESPN hasn't published that season yet (404)."""
    league.raw.mkdir(parents=True, exist_ok=True)
    for kind in ("play_by_play", "player_box"):
        dest = league.raw / f"{kind}_{season}.parquet"
        if dest.exists() and not force:
            continue
        print(f"  downloading {league.key} {dest.name} ...")
        resp = requests.get(league.source(kind, season), timeout=300)
        if resp.status_code == 404:
            return False
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    return True


def has_regular_season(season: int, league: League = NBA) -> bool:
    """True once the season's play-by-play has regular-season games (not just preseason)."""
    path = league.raw / f"play_by_play_{season}.parquet"
    if not path.exists():
        return False
    return bool((pd.read_parquet(path, columns=["season_type"]).season_type == REGULAR_SEASON).any())


def current_season(league: League = NBA) -> int:
    """Newest season with regular-season games. Before opening night that is still last season;
    the new one takes over automatically once its first games are in the data."""
    season = league.latest_possible_season()
    if download(season, force=True, league=league) and has_regular_season(season, league):
        return season
    return season - 1


def site_seasons(current: int) -> list[int]:
    return list(range(current - N_SEASONS + 1, current + 1))


def prune(keep: list[int], league: League = NBA) -> None:
    """Delete raw and processed files for seasons outside the kept window (this league only:
    glob is not recursive, so the NBA's folders don't touch data/*/wnba/)."""
    for folder in (league.raw, league.processed):
        for f in folder.glob("*_*.parquet") if folder.exists() else []:
            year = f.stem.rsplit("_", 1)[-1]
            if year.isdigit() and int(year) not in keep:
                print(f"  removing {f.relative_to(ROOT)}")
                f.unlink()


def _id(x) -> int:
    return -1 if x != x else int(x)  # NaN -> -1


def extract_season(season: int, league: League = NBA) -> None:
    """Write per-game tables so any window of games can be summed later:
      onoff_games_{season}: team + player + game -> on-court seconds and the team's 2s/3s with him on
      team_games_{season}:  team + game (+ date) -> the team's 2s/3s
      own_games_{season}:   team + player + game -> his own FGA / 3PA / FGM / 3PM
    plus players_{season} (name, position) and teams_{season} (names, colours, logos)."""
    raw, out = league.raw, league.processed
    pbp_path = raw / f"play_by_play_{season}.parquet"
    have = set(pq.read_schema(pbp_path).names)  # older WNBA files have no points_attempted column
    pbp = pd.read_parquet(pbp_path, columns=[c for c in PBP_COLS if c in have])
    for c in PBP_COLS:
        if c not in pbp:
            pbp[c] = np.nan
    pbp = pbp[pbp.season_type == REGULAR_SEASON].copy()
    box = pd.read_parquet(raw / f"player_box_{season}.parquet")
    # All-Star / Rising Stars games are tagged regular season: keep only games between two teams that
    # play a real schedule (NBA teams appear in 10+ games by mid-November; All-Star sides in 1-3)
    team_games = pd.concat([pbp.drop_duplicates("game_id")[c] for c in ("home_team_id", "away_team_id")]).value_counts()
    real = set(team_games[team_games >= 10].index) if team_games.max() >= 10 else set(team_games.index)
    pbp = pbp[pbp.home_team_id.isin(real) & pbp.away_team_id.isin(real)]
    pbp = pbp.sort_values(["game_id", "game_play_number"])  # sequence_number is not chronological
    box = box[box.game_id.isin(pbp.game_id.unique()) & box.athlete_id.notna()].copy()
    box["athlete_id"] = box.athlete_id.astype(int)
    box["team_id"] = box.team_id.astype(int)

    team_of = dict(zip(zip(box.game_id, box.athlete_id), box.team_id))
    starters = box[box.starter.fillna(False).astype(bool)].groupby(["game_id", "team_id"]).athlete_id.apply(list).to_dict()

    # Events that don't put a player on the floor (bench technicals, ejections)
    not_on_floor = pbp.type_text.str.contains("Technical|Ejection", case=False, na=False).to_numpy()
    is_sub = (pbp.type_text == "Substitution").to_numpy()
    fga = pbp.shooting_play.fillna(False).astype(bool) & ~pbp.type_text.str.startswith("Free Throw", na=False)
    pbp["points_attempted"] = 0
    pbp.loc[fga, "points_attempted"] = shot_value(pbp[fga])
    is_fga = fga.to_numpy()
    cols = {c: pbp[c].to_numpy() for c in ["game_id", "period_number", "team_id", "athlete_id_1", "athlete_id_2",
                                           "athlete_id_3", "points_attempted", "scoring_play",
                                           "start_quarter_seconds_remaining"]}

    secs: dict[tuple, float] = {}           # (team, player, game) -> on-court seconds
    on_shots: dict[tuple, np.ndarray] = {}  # (team, player, game) -> [fga2, fga3, fgm2, fgm3]
    team_shots: dict[tuple, np.ndarray] = {}  # (team, game) -> [fga2, fga3, fgm2, fgm3]
    team_games: dict[int, set] = {}
    shot_rows: list[tuple] = []    # (team, game, value 2/3, made, five player ids)
    stint_rows: list[tuple] = []   # (team, game, seconds, five player ids) - time with an unchanged five
    game_date = dict(zip(pbp.game_id, pbp.game_date.astype(str).str[:10]))
    bad_lineup_shots = total_shots = 0

    # Row ranges per (game, period)
    keys = list(zip(cols["game_id"], cols["period_number"]))
    bounds = [0] + [i for i in range(1, len(keys)) if keys[i] != keys[i - 1]] + [len(keys)]
    prev_end: dict[int, set] = {}
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        gid, period = keys[lo]
        if lo == 0 or keys[lo - 1][0] != gid:
            prev_end = {}
        g_teams = {int(pbp.home_team_id.iat[lo]), int(pbp.away_team_id.iat[lo])}
        period_len = league.quarter_secs if period <= 4 else 300.0

        # 1. Who starts the period
        first: dict[int, str] = {}
        for i in range(lo, hi):
            if is_sub[i]:
                for a, kind in ((_id(cols["athlete_id_2"][i]), "start"), (_id(cols["athlete_id_1"][i]), "bench")):
                    if a > 0:
                        first.setdefault(a, kind)
            elif not not_on_floor[i]:
                for c in ("athlete_id_1", "athlete_id_2", "athlete_id_3"):
                    a = _id(cols[c][i])
                    if a > 0:
                        first.setdefault(a, "start")
        on = {t: set() for t in g_teams}
        for a, kind in first.items():
            t = team_of.get((gid, a))
            if kind == "start" and t in on:
                on[t].add(a)
        for t in g_teams:
            fill = starters.get((gid, t), []) if period == 1 else sorted(prev_end.get(t, ()))
            for a in fill:
                if len(on[t]) >= 5:
                    break
                if a not in first:
                    on[t].add(a)
        for t in g_teams:
            team_games.setdefault(t, set()).add(gid)
            team_shots.setdefault((t, gid), np.zeros(4))

        # 2. Walk the period: credit minutes between subs, credit shots to the five on the floor
        last = period_len
        for i in range(lo, hi):
            if is_sub[i]:
                now = cols["start_quarter_seconds_remaining"][i]
                if now == now:
                    for t, five in on.items():
                        if last - now > 0:
                            stint_rows.append((t, gid, last - now, tuple(sorted(five))))
                        for a in five:
                            secs[(t, a, gid)] = secs.get((t, a, gid), 0.0) + (last - now)
                    last = now
                p_in, p_out = _id(cols["athlete_id_1"][i]), _id(cols["athlete_id_2"][i])
                t = team_of.get((gid, p_out), team_of.get((gid, p_in)))
                if t in on:
                    on[t].discard(p_out)
                    if p_in > 0:
                        on[t].add(p_in)
                        secs.setdefault((t, p_in, gid), 0.0)
            elif is_fga[i]:
                t = _id(cols["team_id"][i])
                if t not in on:
                    continue
                k = (0 if cols["points_attempted"][i] == 2 else 1)
                made = bool(cols["scoring_play"][i])
                total_shots += 1
                if len(on[t]) != 5:
                    bad_lineup_shots += 1
                shot_rows.append((t, gid, k + 2, made, tuple(sorted(on[t]))))
                team_shots[(t, gid)][k] += 1
                if made:
                    team_shots[(t, gid)][k + 2] += 1
                for a in on[t]:
                    arr = on_shots.setdefault((t, a, gid), np.zeros(4))
                    arr[k] += 1
                    if made:
                        arr[k + 2] += 1
        for t, five in on.items():
            if last > 0:
                stint_rows.append((t, gid, last, tuple(sorted(five))))
            for a in five:
                secs[(t, a, gid)] = secs.get((t, a, gid), 0.0) + last
        prev_end = {t: set(v) for t, v in on.items()}

    rows = []
    for (t, a, g), sec in secs.items():
        shots = on_shots.get((t, a, g), np.zeros(4))
        rows.append({"team_id": t, "player_id": a, "game_id": int(g), "secs": sec,
                     "fga2": int(shots[0]), "fga3": int(shots[1]), "fgm2": int(shots[2]), "fgm3": int(shots[3])})
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(out / f"onoff_games_{season}.parquet", index=False)

    # Lineup-level tables for the player-combination tool and "team without X" (lineups as id lists)
    pd.DataFrame(shot_rows, columns=["team_id", "game_id", "value", "made", "five"]).assign(
        five=lambda d: d.five.map(list), game_id=lambda d: d.game_id.astype(int)
    ).to_parquet(out / f"shots_{season}.parquet", index=False)
    pd.DataFrame(stint_rows, columns=["team_id", "game_id", "secs", "five"]).assign(
        five=lambda d: d.five.map(list), game_id=lambda d: d.game_id.astype(int)
    ).to_parquet(out / f"stints_{season}.parquet", index=False)

    pd.DataFrame([{"team_id": t, "game_id": int(g), "game_date": game_date[g], "fga2": int(v[0]),
                   "fga3": int(v[1]), "fgm2": int(v[2]), "fgm3": int(v[3])} for (t, g), v in team_shots.items()]
                 ).to_parquet(out / f"team_games_{season}.parquet", index=False)

    # Player info: latest game wins (name / headshot); the player's own shooting by team
    box = box.sort_values("game_date")
    num = lambda c: pd.to_numeric(box[c], errors="coerce").fillna(0)
    box["fga_own"], box["fg3a_own"] = num("field_goals_attempted"), num("three_point_field_goals_attempted")
    box["fgm_own"], box["fg3m_own"] = num("field_goals_made"), num("three_point_field_goals_made")
    own = box[["team_id", "athlete_id", "game_id", "fga_own", "fg3a_own", "fgm_own", "fg3m_own"]]
    own.rename(columns={"athlete_id": "player_id"}).to_parquet(out / f"own_games_{season}.parquet", index=False)
    players = box.drop_duplicates("athlete_id", keep="last")[["athlete_id", "athlete_display_name", "athlete_short_name",
                                                              "athlete_position_abbreviation", "athlete_headshot_href"]]
    players = players.rename(columns={
        "athlete_id": "player_id", "athlete_display_name": "name", "athlete_short_name": "short",
        "athlete_position_abbreviation": "pos", "athlete_headshot_href": "headshot"})
    players.to_parquet(out / f"players_{season}.parquet", index=False)

    teams = box.drop_duplicates("team_id", keep="last")[["team_id", "team_abbreviation", "team_display_name",
                                                         "team_color", "team_alternate_color", "team_logo"]]
    teams.to_parquet(out / f"teams_{season}.parquet", index=False)
    print(f"  {league.key} {season}: {len(team_games and set().union(*team_games.values()))} games, {total_shots} FGA, "
          f"{bad_lineup_shots / max(total_shots, 1):.2%} of shots with an unresolved lineup")


def update(all_seasons: bool = False, force: bool = False) -> None:
    for league in LEAGUES.values():
        current = current_season(league)
        keep = site_seasons(current)
        print(f"  {league.name}: current season {league.season_label(current)}; keeping "
              f"{league.season_label(keep[0])} to {league.season_label(keep[-1])}")
        prune(keep, league)
        seasons = keep if all_seasons else [current]
        for season in seasons:
            # Current season changes daily (in season); past seasons only need downloading once
            if download(season, force=force or season == current, league=league):
                extract_season(season, league)
