"""Official team colours, in order (primary, secondary, tertiary, ...).

The bars use the first two that aren't white or black (or nearly so). ESPN only supplies two colours
per team, often with white or black as the second, so the full palettes live here. Teams with nothing
but black / white / silver (Nets, Spurs) fall back to the listed colours in order.
"""

PALETTES: dict[str, list[str]] = {
    "ATL": ["c8102e", "fdb927", "000000", "9ea2a2"],
    "BKN": ["000000", "ffffff", "777d84"],
    "BOS": ["007a33", "ba9653", "963821", "ffffff", "000000"],
    "CHA": ["1d1160", "00788c", "a1a1a4"],
    "CHI": ["ce1141", "000000"],
    "CLE": ["860038", "fdbb30", "041e42", "000000"],
    "DAL": ["00538c", "b8c4ca", "002b5e", "000000"],
    "DEN": ["0e2240", "fec524", "8b2131", "1d428a"],
    "DET": ["c8102e", "1d42ba", "bec0c2", "002d62"],
    "GS": ["1d428a", "ffc72c"],
    "HOU": ["ce1141", "c4ced4", "000000"],
    "IND": ["002d62", "fdbb30", "bec0c2"],
    "LAC": ["c8102e", "1d428a", "bec0c2", "000000"],
    "LAL": ["552583", "fdb927", "000000"],
    "MEM": ["5d76a9", "12173f", "f5b112", "707271"],
    "MIA": ["98002e", "f9a01b", "000000"],
    "MIL": ["00471b", "eee1c6", "0077c0", "000000"],
    "MIN": ["0c2340", "236192", "78be20", "9ea2a2"],
    "NO": ["0c2340", "c8102e", "85714d"],
    "NY": ["006bb6", "f58426", "bec0c2", "000000"],
    "OKC": ["007ac1", "ef3b24", "002d62", "fdbb30"],
    "ORL": ["0077c0", "c4ced4", "000000"],
    "PHI": ["006bb6", "ed174c", "002b5c", "c4ced4"],
    "PHX": ["1d1160", "e56020", "000000", "63727a", "f9ad1b"],
    "POR": ["e03a3e", "000000"],
    "SA": ["c4ced4", "000000"],
    "SAC": ["5a2d81", "63727a", "000000"],
    "TOR": ["ce1141", "000000", "a1a1a4", "b4975a"],
    "UTAH": ["4e008e", "79a3dc", "000000"],
    "WSH": ["002b5c", "e31837", "c4ced4"],
}

WNBA_PALETTES: dict[str, list[str]] = {
    "ATL": ["e31837", "5091cc", "c4d600"],
    "CHI": ["5091cd", "ffd520", "000000"],
    "CON": ["f05023", "0a2240", "dc4405"],
    "DAL": ["002b5c", "c4d600", "e31837"],
    # Valkyries: violet, black, gold (official logo violet b896d4; black skipped -> gold for 3s)
    "GS": ["b896d4", "000000", "c9a227", "ffffff"],
    "IND": ["002d62", "e03a3e", "fdbb30"],
    "LA": ["552583", "fdb927", "000000"],
    "LV": ["a7a8aa", "c8102e", "000000"],
    "MIN": ["266092", "79bc43", "0c2340", "9ea2a2"],
    "NY": ["86cebc", "6ec6e8", "000000"],
    "PHX": ["3c286e", "fa4b0a", "f5a800"],
    # Fire: red, blue, pink (official logo: red c8102e, pink df4598, pale blue cee5eb)
    "POR": ["c8102e", "df4598", "cee5eb", "000000"],
    "SEA": ["2c5235", "fee11a", "ffffff"],
    # Tempo: Bordeaux, borealis blue (official logo: 441e36 light, b3c7e7 dark)
    "TOR": ["441e36", "b3c7e7", "000000", "ffffff"],
    "WSH": ["e03a3e", "002b5c", "c4ced4"],
    # Houston Comets (the Connecticut Sun relocated, from 2027): red, navy, silver
    "HOU": ["c8102e", "0c2340", "c4ced4"],
}

NBA_AVERAGE = ["1d428a", "c8102e"]
WNBA_AVERAGE = ["ff6f00", "1d1d1b"]  # WNBA orange


def _rgb(h: str) -> tuple[int, int, int]:
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def is_black_or_white(h: str) -> bool:
    """Near-black (all channels dark) or near-white (all channels light and low saturation)."""
    r, g, b = _rgb(h)
    return max(r, g, b) < 40 or (min(r, g, b) > 225 and max(r, g, b) - min(r, g, b) < 30)


def pick_two(abbr: str | None, fallback: tuple[str | None, str | None] = (None, None),
             league: str = "nba") -> list[str]:
    """Palette reordered with black / white last: real colours first (primary, then the next, ...),
    so the bars use the first two that aren't black or white whenever a team has two."""
    table = WNBA_PALETTES if league == "wnba" else PALETTES
    palette = table.get(abbr or "") or [c for c in fallback if c and str(c) != "nan"]
    if not palette:
        return list(NBA_AVERAGE)
    real = [c for c in palette if not is_black_or_white(c)]
    rest = [c for c in palette if is_black_or_white(c)]
    return real + rest
