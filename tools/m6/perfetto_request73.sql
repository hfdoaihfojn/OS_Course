-- Request 73: SCRFD Session.run window, Android BOOTTIME (ns).
WITH window(start_ns, end_ns) AS (
  VALUES (133963601100594, 133963640016636)
), running AS (
  SELECT tid, cpu, max(ts, start_ns) AS lo, min(ts + dur, end_ns) AS hi
  FROM sched JOIN thread USING (utid) CROSS JOIN window
  WHERE tid IN (15700, 15701) AND dur > 0 AND ts < end_ns AND ts + dur > start_ns
)
SELECT w.tid AS worker_tid, w.cpu AS worker_cpu,
       a.tid AS helper_tid, a.cpu AS helper_cpu,
       round((end_ns - start_ns) / 1e6, 6) AS run_ms,
       round(sum(min(w.hi, a.hi) - max(w.lo, a.lo)) / 1e6, 6) AS overlap_ms
FROM running w JOIN running a ON w.lo < a.hi AND a.lo < w.hi CROSS JOIN window
WHERE w.tid = 15700 AND a.tid = 15701 AND w.cpu != a.cpu
GROUP BY w.tid, w.cpu, a.tid, a.cpu, start_ns, end_ns;
