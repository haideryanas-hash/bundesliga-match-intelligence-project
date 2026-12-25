"""Schema validation of the parsed DataFrames with pandera (fails loudly on structural errors)."""
import pandas as pd

try:                                    # pandera >= 0.24 prefers the explicit pandas module
    import pandera.pandas as pa
except ImportError:                     # older pandera
    import pandera as pa

MATCH_SCHEMA = pa.DataFrameSchema(
    {
        "match_id": pa.Column(int, unique=True),
        "league_shortcut": pa.Column(str, pa.Check.isin(["bl1", "bl2"])),
        "season_start_year": pa.Column(int, pa.Check.in_range(2000, 2100)),
        "matchday": pa.Column(int, pa.Check.in_range(1, 34)),
        "home_team_id": pa.Column(int),
        "away_team_id": pa.Column(int),
        "is_finished": pa.Column(bool),
    },
    checks=pa.Check(lambda df: (df["home_team_id"] != df["away_team_id"]).all(),
                    error="home_team_id must differ from away_team_id"),
    coerce=False,
)


def validate_matches(df: pd.DataFrame) -> pd.DataFrame:
    """Raise pandera.errors.SchemaError if the parsed matches break the contract."""
    if df.empty:
        return df
    return MATCH_SCHEMA.validate(df, lazy=False)
