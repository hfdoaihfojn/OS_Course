-- Request 71: REMOTE_STAGES worker window, Android BOOTTIME (ns).
WITH window(start_ns, end_ns) AS (
  VALUES (126662823024119, 126663013747660)
), running AS (
  SELECT cpu, min(ts + dur, end_ns) - max(ts, start_ns) AS on_ns
  FROM sched JOIN thread USING (utid) CROSS JOIN window
  WHERE tid = 6357 AND dur > 0 AND ts < end_ns AND ts + dur > start_ns
)
SELECT 6357 AS worker_tid, group_concat(DISTINCT cpu) AS cores,
       round((end_ns - start_ns) / 1e6, 6) AS wall_ms,
       round(sum(on_ns) / 1e6, 6) AS running_ms,
       round((end_ns - start_ns - sum(on_ns)) / 1e6, 6) AS off_cpu_ms
FROM running CROSS JOIN window GROUP BY start_ns, end_ns;
