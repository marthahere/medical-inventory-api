-- query plans for the two queries the api leans on most

SELECT id AS uid FROM users WHERE email = 'seed@example.com' \gset
SELECT id AS sid FROM supplies WHERE user_id = :uid AND name = 'supply 1' \gset

\echo '=== plan 1: stock for one supply ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT COALESCE(SUM(delta), 0) FROM stock_movements WHERE supply_id = :sid;

\echo '=== plan 2: list a user supplies with their stock ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT s.id, s.name, COALESCE(SUM(m.delta), 0)
FROM supplies s
LEFT JOIN stock_movements m ON m.supply_id = s.id
WHERE s.user_id = :uid
GROUP BY s.id
ORDER BY s.name;
