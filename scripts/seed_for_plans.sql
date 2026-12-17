-- fills the local db with fake data so query plans mean something
-- safe to run more than once. it clears the old seed data first

DELETE FROM stock_movements WHERE user_id IN (SELECT id FROM users WHERE email = 'seed@example.com');
DELETE FROM supplies WHERE user_id IN (SELECT id FROM users WHERE email = 'seed@example.com');
DELETE FROM users WHERE email = 'seed@example.com';

-- nobody can log in as this user because the hash isn't a real one
INSERT INTO users (email, password_hash) VALUES ('seed@example.com', 'not-a-real-hash');

-- 100 supplies
INSERT INTO supplies (user_id, name, unit)
SELECT u.id, 'supply ' || g, 'box'
FROM users u, generate_series(1, 100) g
WHERE u.email = 'seed@example.com';

-- 2000 movements for each one, so 200k rows
INSERT INTO stock_movements (user_id, supply_id, delta, reason, idempotency_key)
SELECT s.user_id, s.id, 1 + (g % 5), 'seed', 'seed-' || s.id || '-' || g
FROM supplies s, generate_series(1, 2000) g
WHERE s.name LIKE 'supply %';

-- makes postgres look at the new data before it plans anything
ANALYZE users;
ANALYZE supplies;
ANALYZE stock_movements;
