-- ── Gold SQL task `export` (designed to run after `gold`). Spec §10, ADR 0011. ──
-- Location: from the job parameters catalog and schema (G-25); never type the names here.
-- Run by hand: set the editor parameters catalog = workspace and schema = fraud first.
-- NOT WIRED INTO THE JOB: Free Edition serverless can't resolve *.r2.cloudflarestorage.com (DNS probe, 2026-10-11),
-- so this stays as documented-but-blocked. It runs as written on a workspace whose compute can reach R2.
-- Copies newly closed cases to the external table on Cloudflare R2, created once by sql/51_export_setup.sql.
-- No account names: files outside Unity Catalog can't be masked, so only what an auditor needs leaves (data minimisation).

USE CATALOG IDENTIFIER(:catalog);                                              -- the catalog the job parameter names (G-25)
USE SCHEMA IDENTIFIER(:schema);                                                -- the schema the job parameter names (G-25)

-- ── Refuse to run as anyone outside fraud_engineers: masked or filtered reads would corrupt the tables (final review I1) ──
SELECT assert_true(is_account_group_member('fraud_engineers'),                 -- the job identity must be an engineer...
                   'Export must run as a member of fraud_engineers, masked or filtered reads would corrupt the tables');  -- ...or stop before reading anything

MERGE INTO closed_alerts_export AS e                           -- the external table (files in R2)
USING (SELECT transaction_id, step, risk_score, model_version, verdict, closed_at  -- what an auditor needs
       FROM alert_cases                                         -- the case table
       WHERE status = 'closed') AS c                                            -- closed cases only
ON e.transaction_id = c.transaction_id                                          -- one row per case
WHEN NOT MATCHED THEN INSERT (transaction_id, step, risk_score, model_version, verdict, closed_at)  -- columns
  VALUES (c.transaction_id, c.step, c.risk_score, c.model_version, c.verdict, c.closed_at);  -- copied once
