# Benchmark ingestion and temporal evaluation

## Choose a source

Run the examples from the repository root with the project virtual environment
activated. Offline generation and validation use Python 3.11+ and do not open
database connections. The import command uses the backend dependencies and
the local `DATABASE_URL`. Apply Alembic head before importing.

### Offline UI and test data

```sh
python -m ml_engine.data.synthetic_benchmark
python -m ml_engine.data.ingest validate --demo data/synthetic/demo_seed.csv
```

The default seed is 42. A second run preserves identical output and refuses
to overwrite a different file. To experiment, pass `--seed` and a different
`--output` path under `data/synthetic/`. The generator writes 16,800 posts
from 320 fictional creators across 72 topics. The four archetypes are Mega
low-engagement, Micro consistent, Mid rapid-growth and Suspicious spike.
The `topic` and `archetype` CSV columns are for inspection. They are excluded
from the common training record. The output is synthetic and cannot support
competition results or verification claims.

The demo validator requires both `data_source_type=DEMO_SEED` and creator IDs
beginning with `DEMO_SEED:`. Neither the Admin API nor the import command
accepts this source. Generated CSV and validation files are ignored by Git.
No automated demo-to-database path exists.

### Official competition file

Place the supplied file under `data/raw/`. Keep one consistent performance
measure per dataset. Replace the example filename below with the supplied name.

```sh
python -m ml_engine.data.ingest validate data/raw/competition.csv
python -m ml_engine.data.ingest import data/raw/competition.csv
```

Both commands print JSON. Validation failures return exit status 1 without
writes. The CLI is for trusted operators with database access. An authenticated
ADMIN can also use the [API docs](http://127.0.0.1:8000/docs) to submit
`POST /api/v1/admin/benchmarks/ingest`. Send one multipart file in the
`file` field. Set `dry_run=true` to validate without storing a snapshot.

The API requires Content-Length. Invalid CSV returns 422 with the report.
An oversized upload returns 413. The local importer supports 32 MiB and
150,000 input rows. A missing bearer token returns 401 and non-admin accounts
receive 403. No endpoint accepts a source override.

## CSV contract

Use UTF-8 with an optional BOM, standard CSV quoting and this header in any order.

```csv
creator_id,creator_name,date,caption,performance,followers
```

- All six values are required. Names and creator IDs have a 255-character limit.
  IDs are strings, including leading zeroes. Outer whitespace is stripped.
- Dates are ISO calendar dates or ISO timestamps. A missing time zone means UTC.
  Offsets are converted to UTC. Keep the observed creator name and follower count
  on each record. No backfilling, future-dependent ranking or imputation occurs.
- Performance and followers are non-negative, signed 64-bit integer counts.
  Performance is left generic because the file may represent views or likes.
- The only optional competition field is `data_source_type`. If supplied,
  every value must be `BENCHMARK_CSV`. The importer assigns this tag itself.
- Deduplication uses the creator ID, normalized timestamp and caption.
  Identical repeats count once. Conflicting names or metrics at the same key
  require correction before import. No conflicting observation wins by file order.

Each report provides input and unique post counts, creator counts, removed
duplicates, affected creator IDs with their valid counts, UTC bounds, and
error messages with occurrence counts and up to ten sample CSV line numbers.
Quality requires at least 300 creators, 40 posts each, 12,000 unique posts
and 12 calendar months between the earliest and latest posts. A February 29
anniversary falls on February 28 the following year. Invalid inputs expose
no rows to training or persistence.

## Snapshot identity and isolation

The canonical rows are sorted by publication time, creator ID and caption.
A SHA-256 digest of the normalized records identifies the dataset independently
of CSV record order, line endings and identical duplicates. A single PostgreSQL
transaction inserts the dataset, posts and audit entry. A repeated import returns
`already_imported=true` and `inserted_posts=0`. Changed observations create a new
snapshot. Keep experiments pinned to one dataset ID.

The competition format provides no verified social platform or internal account
ID. The isolated `benchmark_datasets` and `benchmark_posts` tables preserve
external identifiers without creating users, modifying creator profiles, or
writing OAuth posts. PostgreSQL enforces the source, publication bounds and
computed split. Updates to saved observations or their cutoff are rejected.

## Safe training input

Compute `T_end` once from the maximum publication timestamp of the complete,
validated dataset. Use elapsed UTC days, including the lower bound of
each held-out window.

| Label | UTC publication time | Use |
| --- | --- | --- |
| TRAIN | Before T_end − 112 days | Fit models and preprocessing |
| TUNING | From T_end − 112 days up to but excluding T_end − 56 days | Select settings |
| FINAL_TEST | From T_end − 56 days through T_end | Final evaluation only |

Use this pattern inside a routine with an estimator that accepts records.

```python
from ml_engine.data.ingest import read_csv
from ml_engine.data.splits import Split, SplitGuard

dataset = read_csv("data/synthetic/demo_seed.csv", demo=True)
train = (row for row in dataset.rows if row.split == Split.TRAIN)
SplitGuard(estimator).fit(train)
```

The guard checks the whole batch before calling the estimator. It rejects
unlabelled inputs, mixed sources or cutoffs and either holdout split. It
removes split metadata before handing records to the estimator. Database
callers can use `await load_training_rows(db, dataset_id)` from
`backend.app.services.benchmarks`. That function selects TRAIN in SQL and
rechecks time boundaries before returning records. Future trainers must use
these entry points and fit their feature transformations on TRAIN only.
Direct SQL and third-party trainers invoked outside the guard do not inherit
its checks. No model training or official dataset evaluation runs in Prompt 02.
