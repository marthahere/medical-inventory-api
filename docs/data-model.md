# Data model

```mermaid
erDiagram
    users ||--o{ supplies : owns
    users ||--o{ stock_movements : makes
    users ||--o{ import_jobs : uploads
    supplies ||--o{ stock_movements : has
```

## Tables

**users**: one row per account, with an email and a password hash. Everything else belongs to a user.

**supplies**: the things being tracked, like gloves or masks. Each has a name and a unit and belongs to one user. It doesn't store a quantity.

**stock_movements**: the ledger. Every time stock comes in (positive `delta`) or goes out (negative) a row is added, and rows are never edited. A supply's stock is the sum of its deltas. It carries `user_id` too even though the supply knows its owner, which lets the idempotency key be unique per user without a join.

**import_jobs**: one row per uploaded CSV. It holds the file, a status, the number of attempts, a lease time and an error message if it failed. The worker uses this table as its queue.

## Constraints

- `users.email` is unique so two accounts can't share an email.
- `supplies (user_id, name)` is unique. Imports find supplies by name and two with the same name would be a coin flip. Two different users can both have "gloves".
- `stock_movements.delta <> 0`, because a movement of zero is almost certainly a bug.
- `stock_movements (user_id, idempotency_key)` is unique, which is what stops a retried request or a re-run import row from being counted twice.
- `import_jobs.status` has to be queued, running, done or failed. A typo would hide a job from the worker forever.
- Foreign keys stop movements for supplies that don't exist and supplies for users that don't exist.

Stock not going below zero isn't a database rule because it's a sum across many rows. The code locks the supply row, adds up the stock and only then inserts so two requests can't both take the last units.

## Queries

I seeded a local database with 100 supplies and 200000 movements (`scripts/seed_for_plans.sql`) and ran `scripts/plans.sql`.

**Stock for one supply** runs on every movement and on `GET /supplies/{id}`:

```
Aggregate  (actual time=0.820..0.820 rows=1)
  -> Index Scan using ix_movements_supply on stock_movements
       Index Cond: (supply_id = 3)
Execution Time: 0.861 ms
```

It uses `ix_movements_supply` and only reads that supply's 2,000 rows.

**All of a user's supplies with their stock** is `GET /supplies` and it's the slowest:

```
Sort
  -> HashAggregate  (Group Key: s.id)
       -> Hash Right Join
            -> Seq Scan on stock_movements m   (rows=200003)
            -> Hash -> Seq Scan on supplies s  (Filter: user_id = 3)
Execution Time: 121.325 ms
```

There's no index here. In my test one user owns almost every movement so reading the whole table is the right call and an index wouldn't help.

## What breaks first at ten times the data

The supplies list. It adds up every movement a user has ever made on every request so I'd expect it to get roughly ten times slower, which would be over a second a call (I haven't tested that). The single-supply lookup stays fast because the index narrows it down. The fix is a `balance` column on `supplies` that's updated in the same transaction as each movement, where the supply row is already locked. The ledger stays the source of truth and the balance can be rebuilt from it.