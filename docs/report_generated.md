# Bundesliga Match Intelligence - generated results (2026-12-24 12:34)

## 1. Data loaded
| table | rows |
|---|---|
| fact_match | 9792 |
| fact_goal | 27982 |
| elo_rating | 19584 |
| sim_results | 1224 |

## 2. Seasons that are NOT complete (306 matches, all finished)
All league-seasons are complete.

## 3. Points exceptions against the official table (explain each one!)
| league_shortcut | season_start_year | team_name | official_points | computed_points | points_diff | official_matches | computed_matches | diagnosis | explanation |
|---|---|---|---|---|---|---|---|---|---|
| bl2 | 2010 | DSC Arminia Bielefeld | 0 | 20 | 20 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | Rot-Weiss Oberhausen | 0 | 28 | 28 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | VfL Osnabrück | 0 | 31 | 31 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | Karlsruher SC | 0 | 33 | 33 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | FC Ingolstadt 04 | 0 | 37 | 37 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | FSV Frankfurt | 0 | 38 | 38 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | SC Paderborn 07 | 0 | 39 | 39 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | 1. FC Union Berlin | 0 | 42 | 42 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | Alemannia Aachen | 0 | 48 | 48 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | TSV 1860 München | 0 | 52 | 52 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | MSV Duisburg | 0 | 52 | 52 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | Fortuna Düsseldorf | 0 | 53 | 53 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | Energie Cottbus | 0 | 55 | 55 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | Erzgebirge Aue | 0 | 56 | 56 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | SpVgg Greuther Fürth | 0 | 61 | 61 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | VfL Bochum | 0 | 65 | 65 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | FC Augsburg | 0 | 65 | 65 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |
| bl2 | 2010 | Hertha BSC | 0 | 74 | 74 | 0 | 34 | MISSING_OR_EXTRA_MATCHES | NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv |

Same points but a different number of matches:
_(no rows)_

## 4. Goal rows vs final score
| category | matches | pct_of_matches |
|---|---|---|
| ok: rows equal goals | 9425 | 96.25 |
| mismatch: no goal rows at all | 152 | 1.55 |
| mismatch: fewer goal rows than goals | 112 | 1.14 |
| mismatch: extra 0:0 placeholder row | 89 | 0.91 |
| mismatch: more goal rows than goals (other) | 14 | 0.14 |

## 5. Home advantage
| league_shortcut | season_start_year | home_win_pct | matches | note |
|---|---|---|---|---|
| bl1 | 2024 | 38.6 | 306 | lowest of both leagues |
| bl2 | 2021 | 38.9 | 306 | lowest in this league |

| league_shortcut | period | subgroup | matches | attendance_null_pct | home_win_pct | draw_pct | away_win_pct | avg_goal_margin_home |
|---|---|---|---|---|---|---|---|---|
| bl1 | 1 before (2010-2019) | all matches | 3060 | 53.6 | 45.3 | 24.0 | 30.7 | 0.35 |
| bl1 | 2 season 2020/21 | attendance > 0 | 11 | 0.0 | 72.7 | 0.0 | 27.3 | 1.64 |
| bl1 | 2 season 2020/21 | attendance 0 or NULL | 295 | 99.0 | 41.0 | 27.5 | 31.5 | 0.27 |
| bl1 | 3 after (2021 onwards) | all matches | 1530 | 97.6 | 44.1 | 24.9 | 31.0 | 0.36 |
| bl2 | 1 before (2010-2019) | all matches | 3060 | 65.0 | 43.1 | 28.9 | 28.0 | 0.3 |
| bl2 | 2 season 2020/21 | attendance > 0 | 11 | 0.0 | 63.6 | 27.3 | 9.1 | 1.18 |
| bl2 | 2 season 2020/21 | attendance 0 or NULL | 295 | 100.0 | 44.4 | 23.4 | 32.2 | 0.28 |
| bl2 | 3 after (2021 onwards) | all matches | 1530 | 98.8 | 43.5 | 25.5 | 31.0 | 0.28 |

## 6. Model
| param_id | fitted_at | train_first_season | train_last_season | k_factor | home_bonus | draw_theta | goal_a_home | goal_b_home | goal_a_away | goal_b_away | train_brier | n_train_matches |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-12-24 06:55:08.768703+00:00 | 2010 | 2018 | 16.0 | 60.0 | 0.62 | 0.42672 | 0.786013 | 0.186914 | -0.697617 | 0.62293 | 4896 |

Brier score on the TEST seasons (2019 onwards; lower is better):
| model_name | league_shortcut | split | n_matches | brier | log_loss |
|---|---|---|---|---|---|
| elo_poisson | ALL | test | 4284 | 0.61334 | 1.02331 |
| elo | ALL | test | 4284 | 0.61361 | 1.02411 |
| baseline | ALL | test | 4284 | 0.65087 | 1.07539 |
| elo_poisson | bl1 | test | 2142 | 0.59275 | 0.99417 |
| elo | bl1 | test | 2142 | 0.59277 | 0.9944 |
| baseline | bl1 | test | 2142 | 0.65045 | 1.07427 |
| elo_poisson | bl2 | test | 2142 | 0.63392 | 1.05246 |
| elo | bl2 | test | 2142 | 0.63445 | 1.05382 |
| baseline | bl2 | test | 2142 | 0.65128 | 1.07652 |

**Verdict:** the Elo model beats the naive baseline by 5.72% (Brier).

Elo favourite wins:
| league_shortcut | season | matches | favourite_won | favourite_won_pct_of_all | favourite_won_pct_of_decisive |
|---|---|---|---|---|---|
| ALL | all test seasons | 4284 | 2070 | 48.3 | 64.8 |
| bl1 | 2019 | 306 | 166 | 54.2 | 69.7 |
| bl1 | 2020 | 306 | 152 | 49.7 | 67.6 |
| bl1 | 2021 | 306 | 152 | 49.7 | 65.2 |
| bl1 | 2022 | 306 | 158 | 51.6 | 68.4 |
| bl1 | 2023 | 306 | 154 | 50.3 | 68.4 |
| bl1 | 2024 | 306 | 155 | 50.7 | 67.7 |
| bl1 | 2025 | 306 | 168 | 54.9 | 72.7 |
| bl1 | all test seasons | 2142 | 1105 | 51.6 | 68.5 |
| bl2 | 2019 | 306 | 126 | 41.2 | 60.6 |
| bl2 | 2020 | 306 | 139 | 45.4 | 59.4 |
| bl2 | 2021 | 306 | 132 | 43.1 | 60.0 |
| bl2 | 2022 | 306 | 146 | 47.7 | 62.7 |
| bl2 | 2023 | 306 | 159 | 52.0 | 67.7 |
| bl2 | 2024 | 306 | 124 | 40.5 | 56.4 |
| bl2 | 2025 | 306 | 139 | 45.4 | 59.9 |
| bl2 | all test seasons | 2142 | 965 | 45.1 | 61.0 |

## 7. Promoted teams: does Elo before promotion predict first-season points?
| promoted_team_seasons | avg_first_season_points | avg_elo_before_promotion | corr_elo_points |
|---|---|---|---|
| 32 | 35.8 | 1554.6 | 0.034 |

## 8. Data-quality rules (latest run)
| rule_name | severity | passed | failed_rows |
|---|---|---|---|
| attendance_plausible_0_to_100000 | WARN | False | 1 |
| goal_row_has_positive_running_score | WARN | False | 94 |
| goal_rows_equal_final_goals | WARN | False | 367 |
| points_diff_zero_except_documented | WARN | False | 18 |
| elo_never_null_and_between_1000_and_2200 | ERROR | True | 0 |
| elo_two_rows_per_finished_match | ERROR | True | 0 |
| goal_match_exists_in_fact_match | ERROR | True | 0 |
| home_team_differs_from_away_team | ERROR | True | 0 |
| kickoff_inside_season_window | ERROR | True | 0 |
| no_negative_scores | ERROR | True | 0 |
| p_title_sums_to_1_per_simulation | ERROR | True | 0 |
| p_top4_and_relegation_sums_per_simulation | ERROR | True | 0 |
| prediction_probabilities_sum_to_1 | ERROR | True | 0 |
| team_plays_34_matches_in_complete_season | ERROR | True | 0 |
| all_league_seasons_loaded | WARN | True | 0 |
| complete_season_all_matches_finished | WARN | True | 0 |
| finished_match_has_final_score | WARN | True | 0 |
| halftime_goals_not_above_final_goals | WARN | True | 0 |
| official_table_has_18_teams | WARN | True | 0 |
| season_has_306_matches | WARN | True | 0 |
| team_plays_once_per_matchday | WARN | True | 0 |

## 9. EXPLAIN ANALYZE
# EXPLAIN ANALYZE report - query 14 (rolling form, last 5 matches)

Generated 2026-12-24 12:34 on 19,584 team-match rows. Median execution time of 7 runs, in ms.

| Query | BEFORE: plain view | MIDDLE: materialised view, no index | AFTER: materialised view + index (team_id, kickoff_utc) |
|---|---|---|---|
| Q14 rolling form, all teams | 83.10 | 52.72 | 51.07 |
| Q14 rolling form, one team (id 87) | 1.83 | 4.94 | 1.59 |
| last 10 matches of one team (Team Profile page, id 87) | 1.07 | 3.30 | 0.07 |

## Result (computed from the measurements above)
* Q14, all teams: 1.6x faster (83.10 ms -> 51.07 ms)
* Q14, one team: no meaningful difference (1.83 ms vs 1.59 ms, within run-to-run noise)
* Last 10 matches of one team: 16.0x faster (1.07 ms -> 0.07 ms)

Interpretation: the index lets PostgreSQL read rows already ordered by team and kickoff, so the Sort node in front of
the window function (or the sort + LIMIT of a top-N query) disappears. A full scan of the whole table has to read
every row anyway, so an index cannot help it much; selective per-team queries benefit most. With only about 20,000
rows all variants run in milliseconds - the gap grows with the data. Always judge from the plans below.


