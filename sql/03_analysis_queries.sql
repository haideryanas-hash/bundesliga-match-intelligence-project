-- =====================================================================
-- 03_analysis_queries.sql  -  the 18 SQL analysis tasks of the brief
-- Each block starts with "-- @query <id> | <title>" and holds ONE statement.
-- Run them in psql / DBeaver, with `python -m src.run_queries`, or in the Streamlit
-- page "SQL Query Results".
-- Conventions: a finished match has is_finished = TRUE and both full-time scores.
--              points: win 3, draw 1, loss 0.  Table order: points, goal difference, goals scored.
-- =====================================================================


-- @query q01a_final_tables | Q1a. Final table of every season, rebuilt from fact_match only
WITH team_match AS (
    SELECT league_shortcut, season_start_year, home_team_id AS team_id,
           home_goals_ft AS gf, away_goals_ft AS ga
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
    UNION ALL
    SELECT league_shortcut, season_start_year, away_team_id,
           away_goals_ft, home_goals_ft
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
), agg AS (
    SELECT league_shortcut, season_start_year, team_id,
           COUNT(*) AS played,
           SUM(CASE WHEN gf > ga THEN 1 ELSE 0 END) AS won,
           SUM(CASE WHEN gf = ga THEN 1 ELSE 0 END) AS drawn,
           SUM(CASE WHEN gf < ga THEN 1 ELSE 0 END) AS lost,
           SUM(gf) AS goals_for, SUM(ga) AS goals_against, SUM(gf - ga) AS goal_diff,
           SUM(CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END) AS points
    FROM team_match GROUP BY league_shortcut, season_start_year, team_id
)
SELECT a.league_shortcut, a.season_start_year,
       ROW_NUMBER() OVER (PARTITION BY a.league_shortcut, a.season_start_year
                          ORDER BY a.points DESC, a.goal_diff DESC, a.goals_for DESC, t.team_name) AS position,
       t.team_name, a.played, a.won, a.drawn, a.lost, a.goals_for, a.goals_against, a.goal_diff, a.points
FROM agg a JOIN dim_team t USING (team_id)
ORDER BY a.league_shortcut, a.season_start_year, position;


-- @query q01b_champions | Q1b. Champion of every league-season (first place of Q1a)
WITH team_match AS (
    SELECT league_shortcut, season_start_year, home_team_id AS team_id, home_goals_ft AS gf, away_goals_ft AS ga
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
    UNION ALL
    SELECT league_shortcut, season_start_year, away_team_id, away_goals_ft, home_goals_ft
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
), agg AS (
    SELECT league_shortcut, season_start_year, team_id, COUNT(*) AS played, SUM(gf) AS gf, SUM(ga) AS ga,
           SUM(CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END) AS points
    FROM team_match GROUP BY league_shortcut, season_start_year, team_id
), ranked AS (
    SELECT a.*, ROW_NUMBER() OVER (PARTITION BY league_shortcut, season_start_year
                                   ORDER BY points DESC, gf - ga DESC, gf DESC) AS position
    FROM agg a
)
SELECT r.league_shortcut, r.season_start_year, t.team_name AS champion, r.points, r.gf - r.ga AS goal_diff, r.played
FROM ranked r JOIN dim_team t USING (team_id)
WHERE r.position = 1
ORDER BY r.league_shortcut, r.season_start_year;


-- @query q02a_home_win_rate | Q2a. Home win %, draw % and away win % per season
SELECT league_shortcut, season_start_year, COUNT(*) AS matches,
       ROUND(100.0 * AVG(CASE WHEN home_goals_ft > away_goals_ft THEN 1.0 ELSE 0 END), 1) AS home_win_pct,
       ROUND(100.0 * AVG(CASE WHEN home_goals_ft = away_goals_ft THEN 1.0 ELSE 0 END), 1) AS draw_pct,
       ROUND(100.0 * AVG(CASE WHEN home_goals_ft < away_goals_ft THEN 1.0 ELSE 0 END), 1) AS away_win_pct
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
GROUP BY league_shortcut, season_start_year
ORDER BY league_shortcut, season_start_year;


-- @query q02b_lowest_home_win_rate | Q2b. Season with the lowest home win rate (per league and overall)
WITH rates AS (
    SELECT league_shortcut, season_start_year,
           ROUND(100.0 * AVG(CASE WHEN home_goals_ft > away_goals_ft THEN 1.0 ELSE 0 END), 1) AS home_win_pct,
           COUNT(*) AS matches
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
    GROUP BY league_shortcut, season_start_year
), ranked AS (
    SELECT r.*, RANK() OVER (PARTITION BY league_shortcut ORDER BY home_win_pct) AS rank_in_league,
           RANK() OVER (ORDER BY home_win_pct) AS rank_overall
    FROM rates r
)
SELECT league_shortcut, season_start_year, home_win_pct, matches,
       CASE WHEN rank_overall = 1 THEN 'lowest of both leagues' ELSE 'lowest in this league' END AS note
FROM ranked WHERE rank_in_league = 1
ORDER BY home_win_pct;


-- @query q03_closed_stadiums | Q3. Home win rate in 2020/21 (attendance 0 or NULL) vs the seasons before and after
-- Caution: attendance is often NULL in OpenLigaDB for ordinary seasons too, so the NULL share is shown.
WITH base AS (
    SELECT league_shortcut, season_start_year, attendance, home_goals_ft, away_goals_ft,
           CASE WHEN season_start_year < 2020 THEN '1 before (2010-2019)'
                WHEN season_start_year = 2020 THEN '2 season 2020/21'
                ELSE '3 after (2021 onwards)' END AS period,
           CASE WHEN COALESCE(attendance, 0) = 0 THEN 'attendance 0 or NULL' ELSE 'attendance > 0' END AS fans
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
)
SELECT league_shortcut, period,
       CASE WHEN period = '2 season 2020/21' THEN fans ELSE 'all matches' END AS subgroup,
       COUNT(*) AS matches,
       ROUND(100.0 * AVG(CASE WHEN attendance IS NULL THEN 1.0 ELSE 0 END), 1) AS attendance_null_pct,
       ROUND(100.0 * AVG(CASE WHEN home_goals_ft > away_goals_ft THEN 1.0 ELSE 0 END), 1) AS home_win_pct,
       ROUND(100.0 * AVG(CASE WHEN home_goals_ft = away_goals_ft THEN 1.0 ELSE 0 END), 1) AS draw_pct,
       ROUND(100.0 * AVG(CASE WHEN home_goals_ft < away_goals_ft THEN 1.0 ELSE 0 END), 1) AS away_win_pct,
       ROUND(AVG(home_goals_ft - away_goals_ft), 2) AS avg_goal_margin_home
FROM base
GROUP BY league_shortcut, period, CASE WHEN period = '2 season 2020/21' THEN fans ELSE 'all matches' END
ORDER BY league_shortcut, period, subgroup;


-- @query q04a_goals_per_match | Q4a. Goals per match per season
SELECT league_shortcut, season_start_year, COUNT(*) AS matches,
       SUM(home_goals_ft + away_goals_ft) AS goals,
       ROUND(AVG(home_goals_ft + away_goals_ft), 2) AS goals_per_match,
       ROUND(AVG(home_goals_ft), 2) AS home_goals_per_match,
       ROUND(AVG(away_goals_ft), 2) AS away_goals_per_match
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
GROUP BY league_shortcut, season_start_year
ORDER BY league_shortcut, season_start_year;


-- @query q04b_goals_by_15_min | Q4b. Goals by 15-minute bucket (stoppage time recorded as minute 45 / 90 stays in the bucket)
SELECT m.league_shortcut,
       CASE WHEN g.minute IS NULL THEN 'unknown minute'
            WHEN g.minute <= 15 THEN '01-15'
            WHEN g.minute <= 30 THEN '16-30'
            WHEN g.minute <= 45 THEN '31-45 (incl. 45+)'
            WHEN g.minute <= 60 THEN '46-60'
            WHEN g.minute <= 75 THEN '61-75'
            WHEN g.minute <= 90 THEN '76-90 (incl. 90+)'
            ELSE 'after 90 (recorded minute > 90)' END AS minute_bucket,
       COUNT(*) AS goals,
       COUNT(*) FILTER (WHERE g.is_overtime) AS stoppage_time_goals,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY m.league_shortcut), 1) AS pct_of_league_goals
FROM fact_goal g JOIN fact_match m USING (match_id)
GROUP BY m.league_shortcut,
         CASE WHEN g.minute IS NULL THEN 'unknown minute'
              WHEN g.minute <= 15 THEN '01-15' WHEN g.minute <= 30 THEN '16-30'
              WHEN g.minute <= 45 THEN '31-45 (incl. 45+)' WHEN g.minute <= 60 THEN '46-60'
              WHEN g.minute <= 75 THEN '61-75' WHEN g.minute <= 90 THEN '76-90 (incl. 90+)'
              ELSE 'after 90 (recorded minute > 90)' END
ORDER BY m.league_shortcut, minute_bucket;


-- @query q05a_halftime_leader | Q5a. Probability of winning when leading at halftime
WITH ht AS (
    SELECT league_shortcut,
           CASE WHEN home_goals_ht > away_goals_ht THEN 'H' WHEN home_goals_ht < away_goals_ht THEN 'A' ELSE 'D' END AS ht_leader,
           CASE WHEN home_goals_ft > away_goals_ft THEN 'H' WHEN home_goals_ft < away_goals_ft THEN 'A' ELSE 'D' END AS ft_winner
    FROM fact_match
    WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
      AND home_goals_ht IS NOT NULL AND away_goals_ht IS NOT NULL
)
SELECT league_shortcut, COUNT(*) AS matches_with_halftime_leader,
       SUM(CASE WHEN ht_leader = ft_winner THEN 1 ELSE 0 END) AS leader_won,
       SUM(CASE WHEN ft_winner = 'D' THEN 1 ELSE 0 END) AS leader_drew,
       SUM(CASE WHEN ft_winner NOT IN ('D', ht_leader) THEN 1 ELSE 0 END) AS leader_lost,
       ROUND(100.0 * AVG(CASE WHEN ht_leader = ft_winner THEN 1.0 ELSE 0 END), 1) AS p_win_when_leading_pct
FROM ht WHERE ht_leader <> 'D'
GROUP BY ROLLUP(league_shortcut)
ORDER BY league_shortcut;


-- @query q05b_comebacks_per_season | Q5b. Matches won by the team that was behind at halftime, per season
SELECT league_shortcut, season_start_year, COUNT(*) AS matches_won_from_behind_at_ht
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL AND home_goals_ht IS NOT NULL AND away_goals_ht IS NOT NULL
  AND ((home_goals_ht < away_goals_ht AND home_goals_ft > away_goals_ft)
    OR (away_goals_ht < home_goals_ht AND away_goals_ft > home_goals_ft))
GROUP BY league_shortcut, season_start_year
ORDER BY league_shortcut, season_start_year;


-- @query q05c_comeback_matches | Q5c. The 30 most recent matches won by the team that was behind at halftime
SELECT m.league_shortcut, m.season_start_year, m.matchday, CAST(m.kickoff_utc AS date) AS match_date,
       th.team_name AS home, ta.team_name AS away,
       m.home_goals_ht || ':' || m.away_goals_ht AS halftime, m.home_goals_ft || ':' || m.away_goals_ft AS full_time
FROM fact_match m
JOIN dim_team th ON th.team_id = m.home_team_id JOIN dim_team ta ON ta.team_id = m.away_team_id
WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.home_goals_ht IS NOT NULL AND m.away_goals_ht IS NOT NULL
  AND ((m.home_goals_ht < m.away_goals_ht AND m.home_goals_ft > m.away_goals_ft)
    OR (m.away_goals_ht < m.home_goals_ht AND m.away_goals_ft > m.home_goals_ft))
ORDER BY m.kickoff_utc DESC LIMIT 30;


-- @query q06_biggest_comebacks | Q6. Biggest comebacks: a team trailed by 2+ goals and still won (from the running score in fact_goal)
WITH g AS (
    SELECT match_id,
           MAX(score_away_after - score_home_after) AS max_home_deficit,
           MAX(score_home_after - score_away_after) AS max_away_deficit
    FROM fact_goal GROUP BY match_id
)
SELECT m.league_shortcut, m.season_start_year, m.matchday, CAST(m.kickoff_utc AS date) AS match_date,
       th.team_name AS home, ta.team_name AS away, m.home_goals_ft || ':' || m.away_goals_ft AS full_time,
       CASE WHEN m.home_goals_ft > m.away_goals_ft THEN th.team_name ELSE ta.team_name END AS comeback_team,
       CASE WHEN m.home_goals_ft > m.away_goals_ft THEN g.max_home_deficit ELSE g.max_away_deficit END AS deficit_overcome
FROM fact_match m
JOIN g USING (match_id)
JOIN dim_team th ON th.team_id = m.home_team_id JOIN dim_team ta ON ta.team_id = m.away_team_id
WHERE (m.home_goals_ft > m.away_goals_ft AND g.max_home_deficit >= 2)
   OR (m.away_goals_ft > m.home_goals_ft AND g.max_away_deficit >= 2)
ORDER BY deficit_overcome DESC, ABS(m.home_goals_ft - m.away_goals_ft) DESC, m.kickoff_utc DESC
LIMIT 25;


-- @query q07a_late_drama_summary | Q7a. Goals after minute 85 that changed the match result, per season
WITH ordered AS (
    SELECT g.goal_id, g.match_id, g.minute, g.score_home_after AS home_after, g.score_away_after AS away_after,
           COALESCE(LAG(g.score_home_after) OVER w, 0) AS home_before,
           COALESCE(LAG(g.score_away_after) OVER w, 0) AS away_before
    FROM fact_goal g
    WINDOW w AS (PARTITION BY g.match_id ORDER BY g.score_home_after + g.score_away_after, g.goal_id)
), late AS (
    SELECT o.*, SIGN(home_before - away_before) AS state_before, SIGN(home_after - away_after) AS state_after
    FROM ordered o WHERE o.minute > 85
)
SELECT m.league_shortcut, m.season_start_year,
       COUNT(*) AS late_goals_changing_result,
       SUM(CASE WHEN l.state_after = SIGN(m.home_goals_ft - m.away_goals_ft) THEN 1 ELSE 0 END) AS result_stood_at_full_time
FROM late l JOIN fact_match m USING (match_id)
WHERE l.state_before <> l.state_after
GROUP BY m.league_shortcut, m.season_start_year
ORDER BY m.league_shortcut, m.season_start_year;


-- @query q07b_late_winners | Q7b. Latest late goals (after 85') that turned a draw or a deficit into a lead that stood
WITH ordered AS (
    SELECT g.goal_id, g.match_id, g.minute, g.scorer_name, g.score_home_after AS home_after, g.score_away_after AS away_after,
           COALESCE(LAG(g.score_home_after) OVER w, 0) AS home_before,
           COALESCE(LAG(g.score_away_after) OVER w, 0) AS away_before
    FROM fact_goal g
    WINDOW w AS (PARTITION BY g.match_id ORDER BY g.score_home_after + g.score_away_after, g.goal_id)
)
SELECT m.league_shortcut, m.season_start_year, CAST(m.kickoff_utc AS date) AS match_date,
       th.team_name AS home, ta.team_name AS away, o.minute, o.scorer_name,
       o.home_before || ':' || o.away_before AS score_before, o.home_after || ':' || o.away_after AS score_after,
       m.home_goals_ft || ':' || m.away_goals_ft AS full_time
FROM ordered o JOIN fact_match m USING (match_id)
JOIN dim_team th ON th.team_id = m.home_team_id JOIN dim_team ta ON ta.team_id = m.away_team_id
WHERE o.minute > 85 AND SIGN(o.home_before - o.away_before) <> SIGN(o.home_after - o.away_after)
  AND SIGN(o.home_after - o.away_after) <> 0
  AND SIGN(o.home_after - o.away_after) = SIGN(m.home_goals_ft - m.away_goals_ft)
ORDER BY m.kickoff_utc DESC LIMIT 25;


-- @query q08a_top_scorers | Q8a. Top 10 scorers per league-season (own goals excluded)
WITH scorers AS (
    SELECT m.league_shortcut, m.season_start_year, g.scorer_id, MAX(g.scorer_name) AS scorer_name,
           COUNT(*) AS goals, COUNT(*) FILTER (WHERE g.is_penalty) AS penalty_goals
    FROM fact_goal g JOIN fact_match m USING (match_id)
    WHERE g.scorer_id IS NOT NULL AND NOT g.is_own_goal
    GROUP BY m.league_shortcut, m.season_start_year, g.scorer_id
), ranked AS (
    SELECT s.*, ROW_NUMBER() OVER (PARTITION BY league_shortcut, season_start_year
                                   ORDER BY goals DESC, penalty_goals ASC, scorer_name) AS rank
    FROM scorers s
)
SELECT league_shortcut, season_start_year, rank, scorer_name, goals, penalty_goals,
       ROUND(100.0 * penalty_goals / goals, 1) AS penalty_share_pct
FROM ranked WHERE rank <= 10
ORDER BY league_shortcut, season_start_year, rank;


-- @query q08b_penalty_share | Q8b. Share of penalties among all goals per season (own goals excluded)
SELECT m.league_shortcut, m.season_start_year, COUNT(*) AS goals,
       COUNT(*) FILTER (WHERE g.is_penalty) AS penalty_goals,
       ROUND(100.0 * COUNT(*) FILTER (WHERE g.is_penalty) / COUNT(*), 1) AS penalty_share_pct
FROM fact_goal g JOIN fact_match m USING (match_id)
WHERE NOT g.is_own_goal
GROUP BY m.league_shortcut, m.season_start_year
ORDER BY m.league_shortcut, m.season_start_year;


-- @query q09a_attendance_per_stadium | Q9a. Average attendance per stadium (matches with attendance > 0)
SELECT v.stadium, v.city, COUNT(*) AS matches_with_attendance, ROUND(AVG(m.attendance)) AS avg_attendance,
       MAX(m.attendance) AS max_attendance
FROM fact_match m JOIN dim_venue v USING (venue_id)
WHERE m.attendance > 0
GROUP BY v.stadium, v.city
HAVING COUNT(*) >= 5
ORDER BY avg_attendance DESC;


-- @query q09b_attendance_vs_points | Q9b. Correlation between attendance and home points
WITH home AS (
    SELECT league_shortcut, attendance,
           CASE WHEN home_goals_ft > away_goals_ft THEN 3 WHEN home_goals_ft = away_goals_ft THEN 1 ELSE 0 END AS home_points
    FROM fact_match
    WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL AND attendance > 0
)
SELECT COALESCE(league_shortcut, 'ALL') AS league_shortcut, COUNT(*) AS matches,
       ROUND(CAST(CORR(attendance, home_points) AS numeric), 3) AS corr_attendance_home_points,
       ROUND(AVG(home_points), 2) AS avg_home_points
FROM home GROUP BY ROLLUP(league_shortcut) ORDER BY league_shortcut;


-- @query q10_most_goals_matchday | Q10. The matchdays with the most goals in history
SELECT league_shortcut, season_start_year, matchday, COUNT(*) AS matches,
       SUM(home_goals_ft + away_goals_ft) AS goals,
       ROUND(AVG(home_goals_ft + away_goals_ft), 2) AS goals_per_match
FROM fact_match
WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
GROUP BY league_shortcut, season_start_year, matchday
HAVING COUNT(*) >= 5
ORDER BY goals DESC, season_start_year DESC
LIMIT 10;


-- @query q11a_points_exceptions | Q11a. Team-seasons where computed points differ from the official table
SELECT v.league_shortcut, v.season_start_year, t.team_name, v.official_points, v.computed_points, v.points_diff,
       v.official_matches, v.computed_matches, v.diagnosis,
       COALESCE(d.explanation, 'NOT DOCUMENTED YET - investigate and add to docs/documented_exceptions.csv') AS explanation
FROM table_validation v
JOIN dim_team t USING (team_id)
LEFT JOIN documented_exception d USING (league_shortcut, season_start_year, team_id)
WHERE v.points_diff <> 0
ORDER BY v.league_shortcut, v.season_start_year, v.points_diff;


-- @query q11b_match_count_exceptions | Q11b. Same points but a different number of matches (missing results) - also needs an explanation
SELECT v.league_shortcut, v.season_start_year, t.team_name, v.official_points, v.computed_points,
       v.official_matches, v.computed_matches, v.diagnosis
FROM table_validation v JOIN dim_team t USING (team_id)
WHERE v.points_diff = 0 AND v.diagnosis <> 'OK'
ORDER BY v.league_shortcut, v.season_start_year;


-- @query q12a_goal_rows_vs_score | Q12a. Do the fact_goal rows per match equal home_goals_ft + away_goals_ft? Mismatch share and cause
WITH per_match AS (
    SELECT m.match_id, m.home_goals_ft + m.away_goals_ft AS expected_goals,
           COALESCE(g.n, 0) AS goal_rows, COALESCE(g.phantom, 0) AS phantom_rows
    FROM fact_match m
    LEFT JOIN (SELECT match_id, COUNT(*) AS n,
                      COUNT(*) FILTER (WHERE score_home_after + score_away_after = 0) AS phantom
               FROM fact_goal GROUP BY match_id) g USING (match_id)
    WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
)
SELECT CASE WHEN goal_rows = expected_goals THEN 'ok: rows equal goals'
            WHEN goal_rows = 0 THEN 'mismatch: no goal rows at all'
            WHEN goal_rows < expected_goals THEN 'mismatch: fewer goal rows than goals'
            WHEN phantom_rows > 0 THEN 'mismatch: extra 0:0 placeholder row'
            ELSE 'mismatch: more goal rows than goals (other)' END AS category,
       COUNT(*) AS matches,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_matches
FROM per_match
GROUP BY 1
ORDER BY matches DESC;


-- @query q12b_goal_mismatch_by_season | Q12b. Mismatch percentage per league-season
WITH per_match AS (
    SELECT m.league_shortcut, m.season_start_year, m.home_goals_ft + m.away_goals_ft AS expected_goals,
           COALESCE(g.n, 0) AS goal_rows
    FROM fact_match m LEFT JOIN (SELECT match_id, COUNT(*) AS n FROM fact_goal GROUP BY match_id) g USING (match_id)
    WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
)
SELECT league_shortcut, season_start_year, COUNT(*) AS matches,
       SUM(CASE WHEN goal_rows <> expected_goals THEN 1 ELSE 0 END) AS mismatching_matches,
       ROUND(100.0 * AVG(CASE WHEN goal_rows <> expected_goals THEN 1.0 ELSE 0 END), 2) AS mismatch_pct
FROM per_match
GROUP BY league_shortcut, season_start_year
ORDER BY league_shortcut, season_start_year;


-- @query q13_unbeaten_streaks | Q13. Longest unbeaten streak per team across seasons (gaps and islands on fact_team_match)
WITH seq AS (
    SELECT team_id, match_id, kickoff_utc, (result <> 'L') AS unbeaten,
           ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY kickoff_utc, match_id) AS rn_all,
           ROW_NUMBER() OVER (PARTITION BY team_id, (result <> 'L') ORDER BY kickoff_utc, match_id) AS rn_same_state
    FROM fact_team_match
), islands AS (
    SELECT team_id, rn_all - rn_same_state AS island, COUNT(*) AS streak_matches,
           MIN(kickoff_utc) AS streak_start, MAX(kickoff_utc) AS streak_end
    FROM seq WHERE unbeaten
    GROUP BY team_id, rn_all - rn_same_state
), best AS (
    SELECT i.*, ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY streak_matches DESC, streak_start) AS rn
    FROM islands i
)
SELECT t.team_name, b.streak_matches, CAST(b.streak_start AS date) AS streak_start, CAST(b.streak_end AS date) AS streak_end
FROM best b JOIN dim_team t USING (team_id)
WHERE b.rn = 1
ORDER BY b.streak_matches DESC, t.team_name;


-- @query q14a_rolling_form | Q14a. Rolling form: points in the last 5 matches (including the current one) for every team and match
SELECT team_id, match_id, league_shortcut, season_start_year, matchday, kickoff_utc, points,
       SUM(points) OVER w AS points_last_5,
       COUNT(*) OVER w AS matches_in_window
FROM fact_team_match
WINDOW w AS (PARTITION BY team_id ORDER BY kickoff_utc, match_id ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)
ORDER BY team_id, kickoff_utc;


-- @query q14b_current_form | Q14b. Current form: last 5 matches of every team in the newest season
WITH form AS (
    SELECT team_id, league_shortcut, season_start_year, matchday, kickoff_utc,
           SUM(points) OVER (PARTITION BY team_id ORDER BY kickoff_utc, match_id
                             ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS points_last_5,
           ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY kickoff_utc DESC, match_id DESC) AS recency
    FROM fact_team_match
)
SELECT t.team_name, f.league_shortcut, f.season_start_year, f.matchday, f.points_last_5
FROM form f JOIN dim_team t USING (team_id)
WHERE f.recency = 1 AND f.season_start_year = (SELECT MAX(season_start_year) FROM fact_match)
ORDER BY f.league_shortcut, f.points_last_5 DESC, t.team_name;


-- @query q15a_promoted_teams | Q15a. Promoted teams: first-season points in bl1 vs their Elo before promotion
WITH team_season AS (
    SELECT team_id, league_shortcut, season_start_year, SUM(points) AS points, COUNT(*) AS played
    FROM fact_team_match GROUP BY team_id, league_shortcut, season_start_year
), promoted AS (
    SELECT b1.team_id, b1.season_start_year AS bl1_season, b1.points AS first_season_points, b1.played
    FROM team_season b1
    JOIN team_season b2 ON b2.team_id = b1.team_id AND b2.season_start_year = b1.season_start_year - 1
                       AND b2.league_shortcut = 'bl2'
    WHERE b1.league_shortcut = 'bl1'
), last_bl2_elo AS (
    SELECT DISTINCT ON (e.team_id, m.season_start_year)
           e.team_id, m.season_start_year AS bl2_season, e.rating_after AS elo_before_promotion
    FROM elo_rating e JOIN fact_match m USING (match_id)
    WHERE m.league_shortcut = 'bl2'
    ORDER BY e.team_id, m.season_start_year, m.kickoff_utc DESC, m.match_id DESC
)
SELECT t.team_name, p.bl1_season, p.first_season_points, p.played, l.elo_before_promotion
FROM promoted p
JOIN last_bl2_elo l ON l.team_id = p.team_id AND l.bl2_season = p.bl1_season - 1
JOIN dim_team t ON t.team_id = p.team_id
ORDER BY p.bl1_season, p.first_season_points DESC;


-- @query q15b_promoted_summary | Q15b. Does Elo before promotion predict first-season points? (correlation over all promoted teams)
WITH team_season AS (
    SELECT team_id, league_shortcut, season_start_year, SUM(points) AS points
    FROM fact_team_match GROUP BY team_id, league_shortcut, season_start_year
), promoted AS (
    SELECT b1.team_id, b1.season_start_year AS bl1_season, b1.points AS first_season_points
    FROM team_season b1
    JOIN team_season b2 ON b2.team_id = b1.team_id AND b2.season_start_year = b1.season_start_year - 1
                       AND b2.league_shortcut = 'bl2'
    WHERE b1.league_shortcut = 'bl1'
), last_bl2_elo AS (
    SELECT DISTINCT ON (e.team_id, m.season_start_year)
           e.team_id, m.season_start_year AS bl2_season, e.rating_after AS elo_before_promotion
    FROM elo_rating e JOIN fact_match m USING (match_id)
    WHERE m.league_shortcut = 'bl2'
    ORDER BY e.team_id, m.season_start_year, m.kickoff_utc DESC, m.match_id DESC
)
SELECT COUNT(*) AS promoted_team_seasons, ROUND(AVG(p.first_season_points), 1) AS avg_first_season_points,
       ROUND(AVG(l.elo_before_promotion), 1) AS avg_elo_before_promotion,
       ROUND(CAST(CORR(l.elo_before_promotion, p.first_season_points) AS numeric), 3) AS corr_elo_points
FROM promoted p JOIN last_bl2_elo l ON l.team_id = p.team_id AND l.bl2_season = p.bl1_season - 1;


-- @query q16a_top_elo_ratings | Q16a. Top 10 highest Elo ratings ever reached, with date
SELECT t.team_name, e.rating_after AS elo, CAST(m.kickoff_utc AS date) AS reached_on,
       m.league_shortcut, m.season_start_year, m.matchday
FROM elo_rating e JOIN fact_match m USING (match_id) JOIN dim_team t ON t.team_id = e.team_id
ORDER BY e.rating_after DESC, m.kickoff_utc
LIMIT 10;


-- @query q16b_peak_elo_per_team | Q16b. Peak Elo of each club (top 10 clubs)
WITH peak AS (
    SELECT DISTINCT ON (e.team_id) e.team_id, e.rating_after AS peak_elo, m.kickoff_utc, m.league_shortcut, m.season_start_year
    FROM elo_rating e JOIN fact_match m USING (match_id)
    ORDER BY e.team_id, e.rating_after DESC, m.kickoff_utc
)
SELECT t.team_name, p.peak_elo, CAST(p.kickoff_utc AS date) AS reached_on, p.league_shortcut, p.season_start_year
FROM peak p JOIN dim_team t USING (team_id)
ORDER BY p.peak_elo DESC LIMIT 10;


-- @query q17_elo_favourite_wins | Q17. Test seasons: share of matches where the Elo favourite won
WITH p AS (
    SELECT league_shortcut, season_start_year, outcome,
           CASE WHEN p_home >= p_away THEN 'H' ELSE 'A' END AS favourite
    FROM model_predictions WHERE is_test
)
SELECT COALESCE(league_shortcut, 'ALL') AS league_shortcut,
       COALESCE(CAST(season_start_year AS text), 'all test seasons') AS season,
       COUNT(*) AS matches,
       SUM(CASE WHEN outcome = favourite THEN 1 ELSE 0 END) AS favourite_won,
       ROUND(100.0 * AVG(CASE WHEN outcome = favourite THEN 1.0 ELSE 0 END), 1) AS favourite_won_pct_of_all,
       ROUND(100.0 * SUM(CASE WHEN outcome = favourite THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN outcome <> 'D' THEN 1 ELSE 0 END), 0), 1) AS favourite_won_pct_of_decisive
FROM p
GROUP BY ROLLUP(league_shortcut, season_start_year)
ORDER BY league_shortcut, season_start_year;


-- @query q18a_explain_before | Q18a. EXPLAIN ANALYZE of query 14 BEFORE: window over the plain view fact_team_match (no materialised view, no index)
EXPLAIN (ANALYZE, BUFFERS)
SELECT team_id, match_id, kickoff_utc, points,
       SUM(points) OVER (PARTITION BY team_id ORDER BY kickoff_utc, match_id ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS points_last_5
FROM fact_team_match;


-- @query q18b_explain_after | Q18b. EXPLAIN ANALYZE of query 14 AFTER: same window over mv_team_match, which has the index (team_id, kickoff_utc)
EXPLAIN (ANALYZE, BUFFERS)
SELECT team_id, match_id, kickoff_utc, points,
       SUM(points) OVER (PARTITION BY team_id ORDER BY kickoff_utc, match_id ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS points_last_5
FROM mv_team_match;
