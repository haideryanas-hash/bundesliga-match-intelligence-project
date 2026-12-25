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

## Plan: BEFORE (plain view, all teams)
```
WindowAgg  (cost=2207.63..2648.24 rows=19584 width=28) (actual time=30.350..54.053 rows=19584.00 loops=1)
  Window: w1 AS (PARTITION BY unnamed_subquery.team_id ORDER BY unnamed_subquery.kickoff_utc, unnamed_subquery.match_id ROWS BETWEEN '4'::bigint PRECEDING AND CURRENT ROW)
  Storage: Memory  Maximum Storage: 17kB
  Buffers: shared hit=224
  ->  Sort  (cost=2207.60..2256.56 rows=19584 width=20) (actual time=30.327..32.386 rows=19584.00 loops=1)
        Sort Key: unnamed_subquery.team_id, unnamed_subquery.kickoff_utc, unnamed_subquery.match_id
        Sort Method: quicksort  Memory: 1534kB
        Buffers: shared hit=224
        ->  Append  (cost=0.00..811.52 rows=19584 width=20) (actual time=0.035..15.636 rows=19584.00 loops=1)
              Buffers: shared hit=224
              ->  Subquery Scan on unnamed_subquery  (cost=0.00..356.80 rows=9792 width=20) (actual time=0.034..6.614 rows=9792.00 loops=1)
                    Buffers: shared hit=112
                    ->  Seq Scan on fact_match m  (cost=0.00..258.88 rows=9792 width=107) (actual time=0.033..4.901 rows=9792.00 loops=1)
                          Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                          Buffers: shared hit=112
              ->  Subquery Scan on unnamed_subquery_1  (cost=0.00..356.80 rows=9792 width=20) (actual time=0.033..6.826 rows=9792.00 loops=1)
                    Buffers: shared hit=112
                    ->  Seq Scan on fact_match m_1  (cost=0.00..258.88 rows=9792 width=107) (actual time=0.032..5.092 rows=9792.00 loops=1)
                          Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                          Buffers: shared hit=112
Planning Time: 0.465 ms
Execution Time: 56.207 ms
```

## Plan: AFTER (index, all teams)
```
WindowAgg  (cost=1847.95..2288.56 rows=19584 width=28) (actual time=22.407..48.914 rows=19584.00 loops=1)
  Window: w1 AS (PARTITION BY team_id ORDER BY kickoff_utc, match_id ROWS BETWEEN '4'::bigint PRECEDING AND CURRENT ROW)
  Storage: Memory  Maximum Storage: 17kB
  Buffers: shared hit=256
  ->  Sort  (cost=1847.92..1896.88 rows=19584 width=20) (actual time=22.389..24.654 rows=19584.00 loops=1)
        Sort Key: team_id, kickoff_utc, match_id
        Sort Method: quicksort  Memory: 1534kB
        Buffers: shared hit=256
        ->  Seq Scan on mv_team_match  (cost=0.00..451.84 rows=19584 width=20) (actual time=0.036..5.709 rows=19584.00 loops=1)
              Buffers: shared hit=256
Planning Time: 0.166 ms
Execution Time: 51.066 ms
```

## Plan: BEFORE (plain view, one team)
```
WindowAgg  (cost=292.64..303.50 rows=544 width=28) (actual time=1.054..1.713 rows=544.00 loops=1)
  Window: w1 AS (ORDER BY unnamed_subquery.kickoff_utc, unnamed_subquery.match_id ROWS BETWEEN '4'::bigint PRECEDING AND CURRENT ROW)
  Storage: Memory  Maximum Storage: 17kB
  Buffers: shared hit=146
  ->  Sort  (cost=292.62..293.98 rows=544 width=20) (actual time=1.045..1.090 rows=544.00 loops=1)
        Sort Key: unnamed_subquery.kickoff_utc, unnamed_subquery.match_id
        Sort Method: quicksort  Memory: 46kB
        Buffers: shared hit=146
        ->  Result  (cost=10.39..267.91 rows=544 width=20) (actual time=0.076..0.860 rows=544.00 loops=1)
              Buffers: shared hit=146
              ->  Append  (cost=10.39..262.47 rows=544 width=20) (actual time=0.075..0.769 rows=544.00 loops=1)
                    Buffers: shared hit=146
                    ->  Subquery Scan on unnamed_subquery  (cost=10.39..129.87 rows=272 width=20) (actual time=0.074..0.364 rows=272.00 loops=1)
                          Buffers: shared hit=73
                          ->  Bitmap Heap Scan on fact_match m  (cost=10.39..127.15 rows=272 width=107) (actual time=0.073..0.317 rows=272.00 loops=1)
                                Recheck Cond: (home_team_id = 87)
                                Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                                Heap Blocks: exact=70
                                Buffers: shared hit=73
                                ->  Bitmap Index Scan on idx_match_home_kickoff  (cost=0.00..10.32 rows=272 width=0) (actual time=0.035..0.035 rows=272.00 loops=1)
                                      Index Cond: (home_team_id = 87)
                                      Index Searches: 1
                                      Buffers: shared hit=3
                    ->  Subquery Scan on unnamed_subquery_1  (cost=10.39..129.87 rows=272 width=20) (actual time=0.060..0.346 rows=272.00 loops=1)
                          Buffers: shared hit=73
                          ->  Bitmap Heap Scan on fact_match m_1  (cost=10.39..127.15 rows=272 width=107) (actual time=0.059..0.297 rows=272.00 loops=1)
                                Recheck Cond: (away_team_id = 87)
                                Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                                Heap Blocks: exact=70
                                Buffers: shared hit=73
                                ->  Bitmap Index Scan on idx_match_away_kickoff  (cost=0.00..10.32 rows=272 width=0) (actual time=0.030..0.031 rows=272.00 loops=1)
                                      Index Cond: (away_team_id = 87)
                                      Index Searches: 1
                                      Buffers: shared hit=3
Planning Time: 0.484 ms
Execution Time: 1.826 ms
```

## Plan: AFTER (index, one team)
```
WindowAgg  (cost=304.04..314.90 rows=544 width=28) (actual time=0.670..1.357 rows=544.00 loops=1)
  Window: w1 AS (ORDER BY kickoff_utc, match_id ROWS BETWEEN '4'::bigint PRECEDING AND CURRENT ROW)
  Storage: Memory  Maximum Storage: 17kB
  Buffers: shared hit=136
  ->  Sort  (cost=304.02..305.38 rows=544 width=20) (actual time=0.659..0.707 rows=544.00 loops=1)
        Sort Key: kickoff_utc, match_id
        Sort Method: quicksort  Memory: 46kB
        Buffers: shared hit=136
        ->  Bitmap Heap Scan on mv_team_match  (cost=16.50..279.30 rows=544 width=20) (actual time=0.123..0.454 rows=544.00 loops=1)
              Recheck Cond: (team_id = 87)
              Heap Blocks: exact=132
              Buffers: shared hit=136
              ->  Bitmap Index Scan on idx_mv_team_match_team_kickoff  (cost=0.00..16.37 rows=544 width=0) (actual time=0.069..0.069 rows=544.00 loops=1)
                    Index Cond: (team_id = 87)
                    Index Searches: 1
                    Buffers: shared hit=4
Planning Time: 0.151 ms
Execution Time: 1.445 ms
```

## Plan: BEFORE (plain view, last 10 matches)
```
Limit  (cost=274.22..274.25 rows=10 width=20) (actual time=1.048..1.053 rows=10.00 loops=1)
  Buffers: shared hit=146
  ->  Sort  (cost=274.22..275.58 rows=544 width=20) (actual time=1.047..1.050 rows=10.00 loops=1)
        Sort Key: unnamed_subquery.kickoff_utc DESC
        Sort Method: top-N heapsort  Memory: 26kB
        Buffers: shared hit=146
        ->  Append  (cost=10.39..262.47 rows=544 width=20) (actual time=0.080..0.866 rows=544.00 loops=1)
              Buffers: shared hit=146
              ->  Subquery Scan on unnamed_subquery  (cost=10.39..129.87 rows=272 width=20) (actual time=0.079..0.388 rows=272.00 loops=1)
                    Buffers: shared hit=73
                    ->  Bitmap Heap Scan on fact_match m  (cost=10.39..127.15 rows=272 width=107) (actual time=0.078..0.338 rows=272.00 loops=1)
                          Recheck Cond: (home_team_id = 87)
                          Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                          Heap Blocks: exact=70
                          Buffers: shared hit=73
                          ->  Bitmap Index Scan on idx_match_home_kickoff  (cost=0.00..10.32 rows=272 width=0) (actual time=0.038..0.038 rows=272.00 loops=1)
                                Index Cond: (home_team_id = 87)
                                Index Searches: 1
                                Buffers: shared hit=3
              ->  Subquery Scan on unnamed_subquery_1  (cost=10.39..129.87 rows=272 width=20) (actual time=0.059..0.419 rows=272.00 loops=1)
                    Buffers: shared hit=73
                    ->  Bitmap Heap Scan on fact_match m_1  (cost=10.39..127.15 rows=272 width=107) (actual time=0.059..0.369 rows=272.00 loops=1)
                          Recheck Cond: (away_team_id = 87)
                          Filter: (is_finished AND (home_goals_ft IS NOT NULL) AND (away_goals_ft IS NOT NULL))
                          Heap Blocks: exact=70
                          Buffers: shared hit=73
                          ->  Bitmap Index Scan on idx_match_away_kickoff  (cost=0.00..10.32 rows=272 width=0) (actual time=0.031..0.031 rows=272.00 loops=1)
                                Index Cond: (away_team_id = 87)
                                Index Searches: 1
                                Buffers: shared hit=3
Planning Time: 0.474 ms
Execution Time: 1.119 ms
```

## Plan: AFTER (index, last 10 matches)
```
Limit  (cost=0.29..19.49 rows=10 width=20) (actual time=0.033..0.044 rows=10.00 loops=1)
  Buffers: shared hit=12
  ->  Index Scan Backward using idx_mv_team_match_team_kickoff on mv_team_match  (cost=0.29..1044.99 rows=544 width=20) (actual time=0.032..0.041 rows=10.00 loops=1)
        Index Cond: (team_id = 87)
        Index Searches: 1
        Buffers: shared hit=12
Planning Time: 0.116 ms
Execution Time: 0.067 ms
```
