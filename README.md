# Shot Mix (NBA + WNBA)

**Live site: [ctravasos.github.io/nba-shot-mix](https://ctravasos.github.io/nba-shot-mix/)**

A static site showing every NBA and WNBA team's mix of 2s and 3s (share of field-goal attempts and of makes) and
how each player changes it: the team's mix with him on the floor, without him, and the difference.
The five most recent seasons, rebuilt automatically every morning from fresh play-by-play. A new season
takes over automatically once its first games are played, and the oldest one drops off.

## What's on the site

- **Today**: yesterday / today / tomorrow's games; matchup pages with injuries and each team's split without its players who are out.
- **Teams**: every team's FGA and FGM 2s share, 2P% / 3P%, plus the league's biggest on/off swings.
- **Combine players** (team pages): pick up to 5 players On / Off and get the team's split for exactly that situation.
- **Games filter**: Season or each team's last 5 / 10 / 15 / 20 games, on every page.
- **Team pages**: team totals vs league, then each player's With / Without / Impact, for attempts or makes.
- **Players**: every player-team stint with 300+ minutes, sortable by impact.

## How it works

- **Shot mix**: 2s share of FGA = 2PA ÷ FGA; 2s share of FGM = 2PM ÷ FGM. Free throws excluded.
- **Lineups**: ESPN play-by-play has no on-court columns, so lineups are rebuilt per period from each
  player's first event (anything other than checking in = he started the period), filled from box-score starters / the
  previous period's closing five, then walked through substitutions. Rebuilt minutes match box-score
  minutes within ~0.3 per player-game; <0.2% of shots have an unresolved lineup.
- **Impact** = team 2s share with him on − without him, in percentage points (+ = more 2s, − = more 3s).
  Raw on/off: it reflects teammates and opponents too. Splits under 150 team FGA are flagged.
- **2 vs 3**: ESPN's `points_attempted` from 2024-25 on. Older seasons use points scored for makes and text + court
  position for misses (99.8% accurate on seasons with the answer).
- **Data**: ESPN play-by-play and box scores from the
  [sportsdataverse](https://github.com/sportsdataverse) daily releases. Regular season only.

## Tech

Python (pandas, pyarrow, requests) for the data pipeline, Jinja2 templates rendered to a plain
static site, vanilla JS/CSS, deployed with GitHub Actions to GitHub Pages on a daily schedule.

| File | What it does |
|---|---|
| [`shotmix/data.py`](shotmix/data.py) | downloads play-by-play, rebuilds lineups, counts 2s/3s on and off for every player |
| [`shotmix/stats.py`](shotmix/stats.py) | team tables, on/off splits, impact, leaders |
| [`shotmix/build.py`](shotmix/build.py) | renders `templates/` into `site/` |
| [`shotmix/leagues.py`](shotmix/leagues.py) | what differs between the NBA and WNBA (sources, quarter length, season labels, URLs) |
| [`shotmix/today.py`](shotmix/today.py) | ESPN scoreboard + injury reports for the Today page |
| [`shotmix/colors.py`](shotmix/colors.py) | official team colour palettes |
| [`shotmix/config.py`](shotmix/config.py) | seasons, minute and sample-size thresholds |
| [`run.py`](run.py) | CLI: `update`, `build`, `serve` |
| [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) | daily rebuild and deploy |

## Running locally

```bash
pip install -r requirements.txt
python run.py update --all   # first run: downloads 5 NBA + 5 WNBA seasons of play-by-play (~150 MB)
python run.py build          # renders the static site into site/
python run.py serve          # preview at http://localhost:8000
```

On GitHub, the Actions workflow rebuilds every morning (several times a day, since scheduled jobs
often start late), on every push to `main`, and on demand.
