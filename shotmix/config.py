# ESPN labels seasons by the year they end: 2027 = the 2026-27 season
CURRENT_SEASON = 2027
SEASONS = list(range(CURRENT_SEASON - 5, CURRENT_SEASON + 1))  # current + prior 5

MIN_MINUTES_TEAM = 60     # team pages list players with at least this many on-court minutes
MIN_MINUTES_LEAGUE = 100  # Players tab only lists player-team stints above this
DEFAULT_MIN_MPG = 0       # Players tab: starting value of the minutes-per-game filter
WINDOWS = [None, 5, 10, 15, 20]  # game windows offered (None = whole season, the default)
SMALL_SAMPLE_FGA = 150    # on or off splits with fewer team FGA than this are flagged as noisy


def season_label(season: int) -> str:
    return f"{season - 1}-{str(season)[-2:]}"
