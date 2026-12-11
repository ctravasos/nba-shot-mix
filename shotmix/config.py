from datetime import date

# ESPN labels seasons by the year they end: 2027 = the 2026-27 season
N_SEASONS = 5  # the site keeps the 5 most recent seasons; older data is deleted


def latest_possible_season(today: date | None = None) -> int:
    """The season that could be under way: from October on it's next year's, before that this
    year's. data.update() falls back a season if ESPN has no regular-season games for it yet."""
    today = today or date.today()
    return today.year + 1 if today.month >= 10 else today.year


MIN_MINUTES_TEAM = 60     # team pages list players with at least this many on-court minutes
MIN_MINUTES_LEAGUE = 100  # Players tab only lists player-team stints above this
DEFAULT_MIN_MPG = 0       # Players tab: starting value of the minutes-per-game filter
WINDOWS = [None, 5, 10, 15, 20]  # game windows offered (None = whole season, the default)
SMALL_SAMPLE_FGA = 150    # on or off splits with fewer team FGA than this are flagged as noisy


def season_label(season: int) -> str:
    return f"{season - 1}-{str(season)[-2:]}"
