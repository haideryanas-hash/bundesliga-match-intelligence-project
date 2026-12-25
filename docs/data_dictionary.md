# Data dictionary

All tables are created by `sql/01_schema.sql`. "API" names refer to the OpenLigaDB JSON fields.

## Dimensions
| Table.column | Type | Meaning |
|---|---|---|
| dim_league.league_shortcut | VARCHAR(10) PK | `bl1` or `bl2` |
| dim_league.league_name | VARCHAR(100) | API `leagueName` without the season suffix |
| dim_league.tier | SMALLINT | 1 or 2 |
| dim_team.team_id | INT PK | API `teamId` |
| dim_team.team_name / short_name / icon_url | VARCHAR | Latest name, short name, badge URL (name taken from the newest match) |
| dim_venue.venue_id | INT PK | API `location.locationID` (often missing in recent seasons) |
| dim_venue.city / stadium | VARCHAR | API `locationCity` / `locationStadium` |

## Facts
| Table.column | Type | Meaning |
|---|---|---|
| fact_match.match_id | INT PK | API `matchID` |
| league_shortcut, season_start_year | VARCHAR / SMALLINT | League and season start year (2024 = 2024/25) |
| matchday | SMALLINT CHECK 1..34 | API `group.groupOrderID` |
| kickoff_utc | TIMESTAMPTZ | API `matchDateTimeUTC` (fallback: local time Europe/Berlin converted) |
| home_team_id, away_team_id | INT FK | `team1` = home, `team2` = away; CHECK they differ |
| home/away_goals_ht | SMALLINT NULL | `matchResults` entry "Halbzeitergebnis" (resultTypeID 1) |
| home/away_goals_ft | SMALLINT NULL | `matchResults` entry "Endergebnis" (resultTypeID 2) |
| is_finished | BOOLEAN | API `matchIsFinished` |
| attendance | INT NULL | API `numberOfViewers` (frequently NULL) |
| venue_id | INT NULL FK | API `location.locationID` |
| last_update_utc | TIMESTAMPTZ NULL | API `lastUpdateDateTime` (Berlin local time converted to UTC) |
| UNIQUE | | (league_shortcut, season_start_year, home_team_id, away_team_id) |
| fact_goal.goal_id | INT PK | API `goalID` |
| fact_goal.match_id | INT FK, cascade | Match |
| minute | SMALLINT NULL | `matchMinute` (stoppage time is recorded as 45 / 90 with `is_overtime`, sometimes as 91+) |
| scorer_id, scorer_name | INT / VARCHAR NULL | `goalGetterID` (0 becomes NULL), `goalGetterName` |
| score_home_after, score_away_after | SMALLINT | Running score after this goal (`scoreTeam1`, `scoreTeam2`) |
| is_penalty, is_own_goal, is_overtime | BOOLEAN | Flags from the API (own goal: the scorer plays for the opponent) |

## Validation
| Table.column | Meaning |
|---|---|
| official_table.* | API `getbltable` rows: points, matches, goals, goals against |
| table_validation.official_points / computed_points / points_diff | Official points, points rebuilt from fact_match, computed minus official |
| table_validation.official_matches / computed_matches / diagnosis | `OK`, `MISSING_OR_EXTRA_MATCHES`, `POINTS_DEDUCTION_CANDIDATE`, `OFFICIAL_HIGHER_SAME_MATCHES`, `TEAM_NOT_IN_OFFICIAL_TABLE`, `TEAM_NOT_IN_MATCHES` |
| documented_exception | Your written explanations (loaded from `docs/documented_exceptions.csv`) |

## Model tables
| Table.column | Meaning |
|---|---|
| elo_rating(team_id, match_id) PK | Two rows per finished match. `rating_before` is used for the prediction; `rating_after` includes the result; `k_factor` = base K x goal-difference multiplier; `is_home` |
| elo_params | The single active parameter set: K, home bonus (rating points), draw width theta, Poisson goal-model coefficients, training window, training Brier |
| model_predictions | One row per finished match: pre-match ratings, Elo probabilities (`p_*`), Elo+Poisson probabilities (`pp_*`), naive baseline (`b_*`), actual `outcome` H/D/A, `is_test` (season > 2018) |
| model_scores | Brier score and log loss per model, league and split |
| model_calibration | Predicted-probability buckets (width 0.1) vs actual frequency, test seasons |
| sim_results | Monte Carlo output per league, season, as-of matchday and team: expected points, p_title, p_top4, p_relegation (bottom 3), n_sims, run_at |

## Operations
| Table | Meaning |
|---|---|
| etl_run_log | One row per pipeline step and attempt: status, rows, watermark (newest `lastUpdateDateTime` seen), error text |
| dq_results | One row per data-quality rule and run: severity ERROR/WARN, passed, failed_rows |

## Views
`fact_team_match` (two rows per finished match: team, opponent, goals for/against, points, W/D/L), `season_completeness`
(matches, finished matches, teams, `is_complete`), `mv_team_match` (materialised `fact_team_match`, refreshed by the pipeline).
