# ER diagram

Paste into any Mermaid viewer (GitHub renders it automatically) and export as PNG for the report.

```mermaid
erDiagram
    dim_league ||--o{ fact_match : "league_shortcut"
    dim_team   ||--o{ fact_match : "home_team_id"
    dim_team   ||--o{ fact_match : "away_team_id"
    dim_venue  |o--o{ fact_match : "venue_id"
    fact_match ||--o{ fact_goal : "match_id (ON DELETE CASCADE)"
    fact_match ||--o{ elo_rating : "match_id"
    dim_team   ||--o{ elo_rating : "team_id"
    fact_match ||--o| model_predictions : "match_id"
    dim_league ||--o{ official_table : "league_shortcut"
    dim_team   ||--o{ official_table : "team_id"
    dim_team   ||--o{ sim_results : "team_id"
    dim_league ||--o{ sim_results : "league_shortcut"
    etl_run_log ||--o{ dq_results : "run_id"

    dim_league { varchar league_shortcut PK
                 varchar league_name
                 smallint tier }
    dim_team   { int team_id PK
                 varchar team_name
                 varchar short_name
                 varchar icon_url }
    dim_venue  { int venue_id PK
                 varchar city
                 varchar stadium }
    fact_match { int match_id PK
                 varchar league_shortcut FK
                 smallint season_start_year
                 smallint matchday
                 timestamptz kickoff_utc
                 int home_team_id FK
                 int away_team_id FK
                 smallint home_goals_ht
                 smallint away_goals_ht
                 smallint home_goals_ft
                 smallint away_goals_ft
                 boolean is_finished
                 int attendance
                 int venue_id FK
                 timestamptz last_update_utc }
    fact_goal  { int goal_id PK
                 int match_id FK
                 smallint minute
                 int scorer_id
                 varchar scorer_name
                 smallint score_home_after
                 smallint score_away_after
                 boolean is_penalty
                 boolean is_own_goal
                 boolean is_overtime }
    official_table { varchar league_shortcut PK
                 smallint season_start_year PK
                 int team_id PK
                 int official_points }
    table_validation { varchar league_shortcut PK
                 smallint season_start_year PK
                 int team_id PK
                 int official_points
                 int computed_points
                 int points_diff
                 varchar diagnosis }
    elo_rating { int team_id PK
                 int match_id PK
                 numeric rating_before
                 numeric rating_after
                 numeric k_factor
                 boolean is_home }
    elo_params { smallint param_id PK
                 numeric k_factor
                 numeric home_bonus
                 numeric draw_theta }
    model_predictions { int match_id PK
                 numeric p_home
                 numeric p_draw
                 numeric p_away
                 char outcome
                 boolean is_test }
    sim_results { varchar league_shortcut PK
                 smallint season_start_year PK
                 smallint as_of_matchday PK
                 int team_id PK
                 numeric expected_points
                 numeric p_title
                 numeric p_top4
                 numeric p_relegation }
    etl_run_log { bigint run_id PK
                 varchar pipeline_step
                 varchar status }
    dq_results { bigint check_id PK
                 bigint run_id FK
                 varchar rule_name
                 boolean passed }
```

Views: `fact_team_match` (2 rows per finished match), `season_completeness`, and the materialised view `mv_team_match`.
