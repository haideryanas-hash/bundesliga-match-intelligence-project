-- =====================================================================
-- 01_schema.sql  -  Bundesliga Match Intelligence (PostgreSQL 16)
-- Safe to run many times (IF NOT EXISTS everywhere).
-- =====================================================================

-- ---------- shared pipeline tables -----------------------------------
CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pipeline_step  VARCHAR(100) NOT NULL,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    status         VARCHAR(20) NOT NULL CHECK (status IN ('RUNNING','SUCCESS','FAILED')),
    rows_extracted INT,
    rows_loaded    INT,
    watermark      TEXT,
    error_message  TEXT
);

CREATE TABLE IF NOT EXISTS dq_results (
    check_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id      BIGINT REFERENCES etl_run_log(run_id),
    rule_name   VARCHAR(150) NOT NULL,
    table_name  VARCHAR(100) NOT NULL,
    severity    VARCHAR(10) NOT NULL CHECK (severity IN ('ERROR','WARN')),
    passed      BOOLEAN NOT NULL,
    failed_rows INT NOT NULL DEFAULT 0,
    checked_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- dimensions ------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_league (
    league_shortcut VARCHAR(10)  PRIMARY KEY,
    league_name     VARCHAR(100) NOT NULL,
    tier            SMALLINT     NOT NULL CHECK (tier IN (1, 2))
);

CREATE TABLE IF NOT EXISTS dim_team (
    team_id    INT          PRIMARY KEY,
    team_name  VARCHAR(100) NOT NULL,
    short_name VARCHAR(50),
    icon_url   VARCHAR(300)
);

CREATE TABLE IF NOT EXISTS dim_venue (
    venue_id INT          PRIMARY KEY,
    city     VARCHAR(100),
    stadium  VARCHAR(150)
);

-- ---------- facts -----------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_match (
    match_id          INT         PRIMARY KEY,
    league_shortcut   VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year SMALLINT    NOT NULL,                       -- 2024 means 2024/25
    matchday          SMALLINT    NOT NULL CHECK (matchday BETWEEN 1 AND 34),
    kickoff_utc       TIMESTAMPTZ NOT NULL,
    home_team_id      INT         NOT NULL REFERENCES dim_team(team_id),
    away_team_id      INT         NOT NULL REFERENCES dim_team(team_id),
    home_goals_ht     SMALLINT CHECK (home_goals_ht >= 0),
    away_goals_ht     SMALLINT CHECK (away_goals_ht >= 0),
    home_goals_ft     SMALLINT CHECK (home_goals_ft >= 0),
    away_goals_ft     SMALLINT CHECK (away_goals_ft >= 0),
    is_finished       BOOLEAN     NOT NULL,
    attendance        INT CHECK (attendance >= 0),
    venue_id          INT REFERENCES dim_venue(venue_id),
    last_update_utc   TIMESTAMPTZ,
    CHECK (home_team_id <> away_team_id),
    UNIQUE (league_shortcut, season_start_year, home_team_id, away_team_id)
);

CREATE TABLE IF NOT EXISTS fact_goal (
    goal_id          INT      PRIMARY KEY,
    match_id         INT      NOT NULL REFERENCES fact_match(match_id) ON DELETE CASCADE,
    minute           SMALLINT,
    scorer_id        INT,
    scorer_name      VARCHAR(100),
    score_home_after SMALLINT NOT NULL CHECK (score_home_after >= 0),
    score_away_after SMALLINT NOT NULL CHECK (score_away_after >= 0),
    is_penalty       BOOLEAN  NOT NULL,
    is_own_goal      BOOLEAN  NOT NULL,
    is_overtime      BOOLEAN  NOT NULL
);

-- ---------- official table (ground truth) and validation --------------
CREATE TABLE IF NOT EXISTS official_table (
    league_shortcut      VARCHAR(10) NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year    SMALLINT    NOT NULL,
    team_id              INT         NOT NULL REFERENCES dim_team(team_id),
    official_points      INT         NOT NULL,
    official_matches     INT,
    official_goals       INT,
    official_goals_against INT,
    PRIMARY KEY (league_shortcut, season_start_year, team_id)
);

CREATE TABLE IF NOT EXISTS table_validation (
    league_shortcut   VARCHAR(10) NOT NULL,
    season_start_year SMALLINT    NOT NULL,
    team_id           INT         NOT NULL,
    official_points   INT         NOT NULL,
    computed_points   INT         NOT NULL,
    points_diff       INT         NOT NULL,                       -- computed minus official
    official_matches  INT,
    computed_matches  INT,
    diagnosis         VARCHAR(40),
    PRIMARY KEY (league_shortcut, season_start_year, team_id)
);

-- Exceptions you have investigated and documented (loaded from docs/documented_exceptions.csv)
CREATE TABLE IF NOT EXISTS documented_exception (
    league_shortcut   VARCHAR(10) NOT NULL,
    season_start_year SMALLINT    NOT NULL,
    team_id           INT         NOT NULL,
    explanation       TEXT        NOT NULL,
    PRIMARY KEY (league_shortcut, season_start_year, team_id)
);

-- ---------- model tables (marts) --------------------------------------
CREATE TABLE IF NOT EXISTS elo_rating (
    team_id       INT          NOT NULL REFERENCES dim_team(team_id),
    match_id      INT          NOT NULL REFERENCES fact_match(match_id) ON DELETE CASCADE,
    rating_before NUMERIC(8,2) NOT NULL,
    rating_after  NUMERIC(8,2) NOT NULL,
    k_factor      NUMERIC(6,2) NOT NULL,   -- effective K = base K x goal-difference multiplier
    is_home       BOOLEAN      NOT NULL,
    PRIMARY KEY (team_id, match_id)
);

CREATE TABLE IF NOT EXISTS elo_params (
    param_id         SMALLINT PRIMARY KEY CHECK (param_id = 1),   -- one active parameter set
    fitted_at        TIMESTAMPTZ NOT NULL,
    train_first_season SMALLINT NOT NULL,
    train_last_season  SMALLINT NOT NULL,
    k_factor         NUMERIC(6,2) NOT NULL,
    home_bonus       NUMERIC(6,2) NOT NULL,
    draw_theta       NUMERIC(6,4) NOT NULL,
    goal_a_home      NUMERIC(10,6) NOT NULL,
    goal_b_home      NUMERIC(10,6) NOT NULL,
    goal_a_away      NUMERIC(10,6) NOT NULL,
    goal_b_away      NUMERIC(10,6) NOT NULL,
    train_brier      NUMERIC(8,5),
    n_train_matches  INT
);

CREATE TABLE IF NOT EXISTS model_predictions (
    match_id          INT PRIMARY KEY REFERENCES fact_match(match_id) ON DELETE CASCADE,
    league_shortcut   VARCHAR(10) NOT NULL,
    season_start_year SMALLINT    NOT NULL,
    is_test           BOOLEAN     NOT NULL,
    rating_home       NUMERIC(8,2) NOT NULL,
    rating_away       NUMERIC(8,2) NOT NULL,
    p_home            NUMERIC(7,6) NOT NULL,   -- Elo ordered-logit model
    p_draw            NUMERIC(7,6) NOT NULL,
    p_away            NUMERIC(7,6) NOT NULL,
    pp_home           NUMERIC(7,6) NOT NULL,   -- Elo + Poisson goal model (stretch idea)
    pp_draw           NUMERIC(7,6) NOT NULL,
    pp_away           NUMERIC(7,6) NOT NULL,
    b_home            NUMERIC(7,6) NOT NULL,   -- naive baseline (training-season rates)
    b_draw            NUMERIC(7,6) NOT NULL,
    b_away            NUMERIC(7,6) NOT NULL,
    outcome           CHAR(1)     NOT NULL CHECK (outcome IN ('H','D','A'))
);

CREATE TABLE IF NOT EXISTS model_scores (
    model_name      VARCHAR(30) NOT NULL,
    league_shortcut VARCHAR(10) NOT NULL,      -- 'ALL' or a league
    split           VARCHAR(10) NOT NULL CHECK (split IN ('train','test')),
    n_matches       INT         NOT NULL,
    brier           NUMERIC(8,5) NOT NULL,
    log_loss        NUMERIC(8,5) NOT NULL,
    PRIMARY KEY (model_name, league_shortcut, split)
);

CREATE TABLE IF NOT EXISTS model_calibration (
    model_name       VARCHAR(30) NOT NULL,
    outcome_class    VARCHAR(3)  NOT NULL,     -- H, D, A or ALL
    bucket_low       NUMERIC(3,2) NOT NULL,
    bucket_high      NUMERIC(3,2) NOT NULL,
    n                INT         NOT NULL,
    mean_predicted   NUMERIC(7,6),
    actual_frequency NUMERIC(7,6),
    PRIMARY KEY (model_name, outcome_class, bucket_low)
);

CREATE TABLE IF NOT EXISTS sim_results (
    league_shortcut   VARCHAR(10)  NOT NULL REFERENCES dim_league(league_shortcut),
    season_start_year SMALLINT     NOT NULL,
    as_of_matchday    SMALLINT     NOT NULL,
    team_id           INT          NOT NULL REFERENCES dim_team(team_id),
    expected_points   NUMERIC(5,1) NOT NULL,
    p_title           NUMERIC(5,4) NOT NULL CHECK (p_title BETWEEN 0 AND 1),
    p_top4            NUMERIC(5,4) NOT NULL CHECK (p_top4 BETWEEN 0 AND 1),
    p_relegation      NUMERIC(5,4) NOT NULL CHECK (p_relegation BETWEEN 0 AND 1),
    n_sims            INT          NOT NULL,
    run_at            TIMESTAMPTZ  NOT NULL,
    PRIMARY KEY (league_shortcut, season_start_year, as_of_matchday, team_id)
);

-- ---------- views ------------------------------------------------------
-- Two rows per finished match (one per team). Built from fact_match only.
CREATE OR REPLACE VIEW fact_team_match AS
SELECT m.match_id, m.league_shortcut, m.season_start_year, m.matchday, m.kickoff_utc,
       m.home_team_id AS team_id, m.away_team_id AS opponent_id, TRUE AS is_home,
       m.home_goals_ft AS goals_for, m.away_goals_ft AS goals_against,
       CASE WHEN m.home_goals_ft > m.away_goals_ft THEN 3
            WHEN m.home_goals_ft = m.away_goals_ft THEN 1 ELSE 0 END AS points,
       CASE WHEN m.home_goals_ft > m.away_goals_ft THEN 'W'
            WHEN m.home_goals_ft = m.away_goals_ft THEN 'D' ELSE 'L' END AS result,
       m.attendance
FROM fact_match m
WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
UNION ALL
SELECT m.match_id, m.league_shortcut, m.season_start_year, m.matchday, m.kickoff_utc,
       m.away_team_id, m.home_team_id, FALSE,
       m.away_goals_ft, m.home_goals_ft,
       CASE WHEN m.away_goals_ft > m.home_goals_ft THEN 3
            WHEN m.away_goals_ft = m.home_goals_ft THEN 1 ELSE 0 END,
       CASE WHEN m.away_goals_ft > m.home_goals_ft THEN 'W'
            WHEN m.away_goals_ft = m.home_goals_ft THEN 'D' ELSE 'L' END,
       m.attendance
FROM fact_match m
WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL;

-- A season is complete only with exactly 306 matches, all finished with a final score.
CREATE OR REPLACE VIEW season_completeness AS
SELECT league_shortcut, season_start_year,
       COUNT(*)                                                    AS n_matches,
       COUNT(*) FILTER (WHERE is_finished AND home_goals_ft IS NOT NULL
                          AND away_goals_ft IS NOT NULL)           AS n_finished,
       COUNT(DISTINCT home_team_id)                                AS n_teams,
       (COUNT(*) = 306 AND COUNT(*) FILTER (WHERE is_finished AND home_goals_ft IS NOT NULL
                          AND away_goals_ft IS NOT NULL) = 306)    AS is_complete
FROM fact_match
GROUP BY league_shortcut, season_start_year;

-- Materialised copy of fact_team_match: refreshed in the mart step, indexed in 02_indexes.sql
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_team_match AS
SELECT * FROM fact_team_match WITH DATA;
