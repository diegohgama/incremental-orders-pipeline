-- Últimas execuções, em UTC
SELECT seq, ts, source, state, ms, details FROM runs ORDER BY seq DESC LIMIT 20;

-- Dias com divergências. Esperado: nenhuma linha.
WITH expected AS (
  SELECT day, count(*) AS n, sum(cents) AS gross
  FROM orders WHERE status='paid' GROUP BY day
), days AS (SELECT day FROM daily UNION SELECT day FROM expected)
SELECT days.day, n, paid, gross, revenue
FROM days LEFT JOIN daily USING(day) LEFT JOIN expected USING(day)
WHERE n IS NOT paid OR gross IS NOT revenue;

-- Histórico de revisões de cada pedido
SELECT id, revision, day, status, cents FROM events ORDER BY id, revision;
