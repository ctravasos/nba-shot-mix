"""What differs between the NBA and the WNBA. Everything else (lineups, on/off, splits) is shared."""
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASES = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/{slug}"


@dataclass(frozen=True)
class League:
    key: str            # "nba" / "wnba"
    name: str           # "NBA" / "WNBA"
    quarter_secs: float  # regulation quarter length
    url_prefix: str     # "" for the NBA (default), "wnba/" for the WNBA
    data_sub: str       # data/raw/<sub>, data/processed/<sub> ("" keeps the NBA where it was)
    logo: str
    season_starts_month: int  # first month a new season can start (Oct for the NBA, May for the WNBA)
    spans_years: bool   # NBA seasons span two years ("2026-27"); WNBA seasons are one year ("2026")

    @property
    def raw(self) -> Path:
        return ROOT / "data" / "raw" / self.data_sub

    @property
    def processed(self) -> Path:
        return ROOT / "data" / "processed" / self.data_sub

    def source(self, kind: str, season: int) -> str:
        folder = {"play_by_play": f"espn_{self.key}_pbp", "player_box": f"espn_{self.key}_player_boxscores"}[kind]
        return f"{RELEASES}/{folder}/{kind}_{season}.parquet"

    @property
    def scoreboard(self) -> str:
        return ESPN.format(slug=self.key) + "/scoreboard?dates={date}"

    @property
    def summary(self) -> str:
        return ESPN.format(slug=self.key) + "/summary?event={id}"

    def season_label(self, season: int) -> str:
        return f"{season - 1}-{str(season)[-2:]}" if self.spans_years else str(season)

    def latest_possible_season(self, today: date | None = None) -> int:
        """The season that could be under way (data.current_season falls back one if ESPN has no
        regular-season games for it yet)."""
        today = today or date.today()
        if self.spans_years:  # NBA: Oct 2026 - Jun 2027 is "2027"
            return today.year + 1 if today.month >= self.season_starts_month else today.year
        return today.year if today.month >= self.season_starts_month else today.year - 1


NBA = League("nba", "NBA", 720.0, "", "", "https://a.espncdn.com/i/teamlogos/leagues/500/nba.png", 10, True)
WNBA = League("wnba", "WNBA", 600.0, "wnba/", "wnba", "https://a.espncdn.com/i/teamlogos/leagues/500/wnba.png", 5, False)
LEAGUES = {"nba": NBA, "wnba": WNBA}
