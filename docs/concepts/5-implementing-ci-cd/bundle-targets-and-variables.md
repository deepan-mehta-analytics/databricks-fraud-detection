# Bundle Targets and Variables

**In plain words:** A Databricks Asset Bundle describes jobs, pipelines, dashboards and alerts as files. A **variable** is a name, such as `catalog` or `schema`, that those files use in place of a fixed value. A **target**, such as `dev` or `prod`, is a named place to deploy, and it can override any variable. So one set of files can be deployed several times, each copy pointing at its own data.

**Everyday analogy:** It is like one recipe printed for two kitchens: the steps are the same, and only the line "use the pantry in kitchen B" changes.

**Why real teams use it:** Dev, test and prod stay copies of the same code. A change is tried in one place before it reaches the others, and nobody edits table names by hand on the way ([docs](https://docs.databricks.com/aws/en/dev-tools/bundles/variables), [targets](https://docs.databricks.com/aws/en/dev-tools/bundles/settings#targets), [deployment modes](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes), checked 2026-12-15).

**How this repo uses it:** [`databricks.yml`](../../../databricks.yml) has two targets.
- `dev` uses the schema `fraud`.
- `check` is a throwaway copy in `mode: development`: it overrides `schema` to `fraud_check`, and every resource name starts with `[check <user>]`.

The job passes both variables to every task as job parameters:
- The Gold and monitoring SQL files start with `USE CATALOG IDENTIFIER(:catalog); USE SCHEMA IDENTIFIER(:schema);`.
- The dashboards set `dataset_catalog` and `dataset_schema`.
- The health-check alerts use `${var.catalog}.${var.schema}`.

A CI test fails if a typed location such as `workspace.fraud` comes back in a deployed file.

**What was verified:** 2026-12-15, at `e684dbc`.
- The `check` target was deployed, run and destroyed from the Databricks CLI.
- One run built every layer in `fraud_check` while dev's seven layers stayed identical.
- Its dashboards and alerts read `fraud_check`.
- Dev, redeployed from the workspace UI, kept its resources (0 created, 2 changed) and still read `fraud` ([GAPS §9](../../GAPS.md)).

**Key terms:** bundle variable, target, target override, `mode: development`, name prefix, `IDENTIFIER` clause, named parameter marker.

**Go deeper:** private study notes (drills, diagrams, traps) live outside the public repo.
