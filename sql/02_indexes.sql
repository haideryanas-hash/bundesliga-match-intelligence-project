-- =====================================================================
-- 02_indexes.sql - indexes on the columns we join and filter on
-- =====================================================================
CREATE INDEX IF NOT EXISTS idx_match_league_season_md ON fact_match (league_shortcut, season_start_year, matchday);
CREATE INDEX IF NOT EXISTS idx_match_kickoff          ON fact_match (kickoff_utc);
CREATE INDEX IF NOT EXISTS idx_match_home_kickoff     ON fact_match (home_team_id, kickoff_utc);
CREATE INDEX IF NOT EXISTS idx_match_away_kickoff     ON fact_match (away_team_id, kickoff_utc);
CREATE INDEX IF NOT EXISTS idx_match_venue            ON fact_match (venue_id);
CREATE INDEX IF NOT EXISTS idx_goal_match             ON fact_goal (match_id);
CREATE INDEX IF NOT EXISTS idx_goal_scorer            ON fact_goal (scorer_id);
CREATE INDEX IF NOT EXISTS idx_elo_match              ON elo_rating (match_id);
CREATE INDEX IF NOT EXISTS idx_pred_test              ON model_predictions (is_test, league_shortcut, season_start_year);
-- The index used in the EXPLAIN ANALYZE proof (query 14 / task 18)
CREATE INDEX IF NOT EXISTS idx_mv_team_match_team_kickoff ON mv_team_match (team_id, kickoff_utc);
