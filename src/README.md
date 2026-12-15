# src/

Python modules shared by notebooks and tests. Stdlib only at module level;
PySpark is imported lazily inside the one function that needs it
(`ingest.start_bronze_ingest`), so the package imports cleanly in local
tests without a Spark install.

`fraud_ingest/`:

- `contract.py` — segment boundaries, PaySim-column-to-record-field map, file
  naming, and Auto Loader schema hints shared by the producer and consumer.
- `split.py` — one-time producer step: converts the PaySim CSV into one
  JSON Lines file per step in the outbox.
- `scenarios.py` — opt-in transforms (schema-change `channel` field,
  malformed `amount` values) applied to released copies, never to outbox
  files.
- `release_log.py` — the `ReleaseEntry` row type plus an in-memory log
  (local tests) and a Delta-table-backed log (workspace).
- `release.py` — release task: copies the next PaySim steps from the
  outbox into the landing folder, following backfill-first / K-per-run /
  no-double-release rules, and applies the duplicate/late/schema-change/
  malformed scenarios.
- `ingest.py` — consumer: one Auto Loader stream from the landing folder
  into the Bronze table (`Trigger.AvailableNow`).

`fraud_model/` (Phase 4, no Spark; pandas and scikit-learn):

- `windows.py` — training and comparison windows, the label delay and defaults.
- `features.py` — the one feature builder used by training, scoring and evaluation.
- `metrics.py` — precision and recall at 50 alerts per hour, and PR-AUC.
- `training.py` — model builders, the comparison, a scoring helper and importances.
- `scoring.py` — the scoring decision-log schema and rows.
- `runtime.py` — library-version checks and the "no model yet" guard.

`fraud_silver/`:

- `expected.py` — the local reference model of the Silver pipeline (Bronze
  simulation from the CSV and scenarios, verdict rules 1–9, strict-past
  features for one receiver). It gives exact expected values for the workspace
  checks S2–S5. Stdlib only.

`fraud_gold/`:

- `expected.py` — the local reference for Gold: Silver payments per scored
  hour, alerts per hour (at most 50), the closing cutoff and closed cases,
  and the late-alert rule the Gold SQL mirrors. Gives the expected values
  for the workspace checks G3–G10, plus `silver_counts`, `fraud_with_verdicts`
  and `hours_with_verdicts` for the monitoring printout (`--monitoring`,
  `--since`). Stdlib only.

`fraud_monitoring/`:

- `dashboards.py` — the two AI/BI dashboards as code: the word lists, the
  jargon list, small building blocks (dataset, bar, table, counter, text,
  layout) and the Fraud operations and Platform health definitions.
  `scripts/build_dashboards.py` writes them to `dashboards/`.
