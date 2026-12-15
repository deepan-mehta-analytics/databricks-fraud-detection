"""The bundle job matches spec §6-7: release -> ingest, one retry, paused 10-minute schedule."""  # module docstring

# ── Imports ───────────────────────────────────────────────────
import re                 # warehouse-name check
from pathlib import Path  # locate the YAML

import yaml               # PyYAML parser

from fraud_ingest.contract import ANCHOR_DEFAULT  # the pipeline's anchor must match the producer
from fraud_ingest.release import PARAM_NAMES  # parameters the release notebook reads
from fraud_model.scoring import SCORING_PARAM_NAMES  # parameters the score notebook reads

PIPELINE_FILE = Path(__file__).resolve().parents[1] / "resources" / "fraud_silver_pipeline.yml"  # pipeline definition path

BUNDLE_FILE = Path(__file__).resolve().parents[1] / "databricks.yml"  # bundle root (variables)

JOB_FILE = Path(__file__).resolve().parents[1] / "resources" / "fraud_ingest_job.yml"  # job definition path


def load_job() -> dict:  # load and return the fraud_ingest job block from the bundle YAML
    return yaml.safe_load(JOB_FILE.read_text(encoding="utf-8"))["resources"]["jobs"]["fraud_ingest"]  # the job block


def load_pipeline() -> dict:  # load and return the fraud_silver pipeline block from the bundle YAML
    return yaml.safe_load(PIPELINE_FILE.read_text(encoding="utf-8"))["resources"]["pipelines"]["fraud_silver"]  # the block


def test_tasks_run_release_ingest_silver_score_gold_then_monitor():  # verify task graph and retry policy
    tasks = {t["task_key"]: t for t in load_job()["tasks"]}  # tasks by key
    assert set(tasks) == {"release", "ingest", "silver", "score", "gold",  # load and alert...
                          "monitor", "refresh_operations", "refresh_platform",  # ...then monitor (no export: R2 unreachable, measured)...
                          "check_stages_behind", "check_rejected_rows"}  # ...then the two health checks (Phase 6b)
    assert tasks["ingest"]["depends_on"] == [{"task_key": "release"}]  # ingest waits for release
    assert tasks["silver"]["depends_on"] == [{"task_key": "ingest"}]  # Silver waits for Bronze
    assert tasks["score"]["depends_on"] == [{"task_key": "silver"}]  # scoring waits for features
    assert tasks["gold"]["depends_on"] == [{"task_key": "score"}]  # alerts wait for scores
    assert tasks["ingest"]["max_retries"] == 1  # absorbs the designed schema-evolution restart
    assert all("max_retries" not in tasks[k] for k in ("score", "gold"))  # failures must be loud, not retried
    assert tasks["release"]["notebook_task"]["notebook_path"] == "../notebooks/02_release.py"  # release notebook
    assert tasks["ingest"]["notebook_task"]["notebook_path"] == "../notebooks/03_ingest_bronze.py"  # ingest notebook
    assert tasks["score"]["notebook_task"]["notebook_path"] == "../notebooks/05_score_transactions.py"  # score notebook
    assert tasks["silver"]["pipeline_task"] == {  # runs the bundle's pipeline, never a full refresh by default
        "pipeline_id": "${resources.pipelines.fraud_silver.id}", "full_refresh": False}  # exact reference


def test_pipeline_is_serverless_triggered_and_targets_the_project_schema():  # spec §4, §7
    pipeline = load_pipeline()  # the pipeline block
    assert pipeline["name"] == "fraud-silver"  # name shown in the workspace
    assert pipeline["serverless"] is True  # Free Edition is serverless-only
    assert pipeline["continuous"] is False  # triggered: active only while the job runs it
    assert (pipeline["catalog"], pipeline["schema"]) == ("${var.catalog}", "${var.schema}")  # same place as Bronze
    assert pipeline["configuration"] == {  # anchor matches the producer; source follows the shared location
        "anchor": ANCHOR_DEFAULT, "bronze_table": "${var.catalog}.${var.schema}.bronze_transactions"}  # exact values


def test_job_and_pipeline_share_one_location():  # security review S-1: Bronze and Silver can never split
    variables = yaml.safe_load(BUNDLE_FILE.read_text(encoding="utf-8"))["variables"]  # bundle variables
    assert {k: v["default"] for k, v in variables.items() if "default" in v} == {"catalog": "workspace", "schema": "fraud"}  # defaults
    defaults = {p["name"]: p["default"] for p in load_job()["parameters"]}  # job parameter defaults
    assert (defaults["catalog"], defaults["schema"]) == ("${var.catalog}", "${var.schema}")  # same variables
    sql = (PIPELINE_FILE.parents[1] / "pipelines" / "silver" / "01_checked_transactions.sql").read_text(encoding="utf-8")  # verdict view
    assert "FROM ${bronze_table}" in sql and "workspace.fraud" not in sql  # source comes from configuration only


def test_pipeline_lists_exactly_the_four_sql_files_in_order():  # spec §7
    paths = [lib["file"]["path"] for lib in load_pipeline()["libraries"]]  # library paths
    assert paths == [f"../pipelines/silver/{name}" for name in (  # relative to resources/
        "01_checked_transactions.sql", "02_transactions.sql",  # verdict view and clean table
        "03_rejected_transactions.sql", "04_transaction_features.sql")]  # rejected shelf and features


def test_schedule_is_defined_but_paused_and_runs_never_overlap():  # verify schedule and concurrency guard
    job = load_job()  # the job block
    assert job["schedule"]["pause_status"] == "PAUSED"  # enabled only for recorded demos
    assert job["schedule"]["quartz_cron_expression"] == "0 0/10 * * * ?"  # every 10 minutes
    assert job["max_concurrent_runs"] == 1  # release runs must not overlap


def test_job_exposes_every_release_and_scoring_parameter():  # location + release options + scoring options
    from fraud_model.windows import SCORE_FROM_STEP_DEFAULT  # module default
    params = {p["name"]: p["default"] for p in load_job()["parameters"]}  # declared job parameters
    assert set(params) == {"catalog", "schema", *PARAM_NAMES, *SCORING_PARAM_NAMES}  # nothing missing, nothing extra
    assert params["score_from_step"] == str(SCORE_FROM_STEP_DEFAULT) and params["model_alias"] == "champion"  # agreed defaults


TRAIN_JOB_FILE = Path(__file__).resolve().parents[1] / "resources" / "fraud_train_job.yml"  # training job definition


def test_train_job_is_on_demand_and_its_defaults_match_the_module():  # spec §5, Q3
    from fraud_model import windows  # module constants
    job = yaml.safe_load(TRAIN_JOB_FILE.read_text(encoding="utf-8"))["resources"]["jobs"]["fraud_train"]  # the job block
    assert job["name"] == "fraud-train" and "schedule" not in job and job["max_concurrent_runs"] == 1  # by hand, one at a time
    assert [t["task_key"] for t in job["tasks"]] == ["train"]  # one task
    assert job["tasks"][0]["notebook_task"]["notebook_path"] == "../notebooks/04_train_model.py"  # the training notebook
    defaults = {p["name"]: p["default"] for p in job["parameters"]}  # parameter defaults
    assert defaults == {"catalog": "${var.catalog}", "schema": "${var.schema}",  # shared location
                        "cut_step": str(windows.CUT_STEP_DEFAULT), "label_delay_days": str(windows.LABEL_DELAY_DAYS_DEFAULT),  # windows
                        "comparison_days": str(windows.COMPARISON_DAYS_DEFAULT),  # comparison length
                        "negative_sample_rate": str(windows.NEGATIVE_SAMPLE_RATE_DEFAULT), "seed": str(windows.SEED_DEFAULT)}  # sampling


MODEL_NOTEBOOKS = ("04_train_model.py", "05_score_transactions.py", "07_evaluate_model.py")  # notebooks that train or load the model


def notebook_cells(name: str) -> list[str]:  # split a Databricks source notebook into its cells
    text = (JOB_FILE.parents[1] / "notebooks" / name).read_text(encoding="utf-8")  # notebook source
    return [cell.strip() for cell in text.split("# COMMAND ----------")]  # cells in order


def test_model_notebooks_install_the_same_scikit_learn_first():  # a model pickled on one scikit-learn minor must load on the same one
    from fraud_model.runtime import SKLEARN_VERSION  # the one pinned version
    for name in MODEL_NOTEBOOKS:  # train, score, evaluate
        cells = notebook_cells(name)  # the notebook's cells
        assert cells[0] == f"# Databricks notebook source\n# MAGIC %pip install --quiet scikit-learn=={SKLEARN_VERSION}", name  # install first
        assert "dbutils.library.restartPython()" in cells[1], name  # load the installed version before any import


def test_jobs_declare_no_environment_blocks():  # the deploy drops job environments on notebook tasks (M4b attempt 3), so the pin lives in the notebooks
    train_job = yaml.safe_load(TRAIN_JOB_FILE.read_text(encoding="utf-8"))["resources"]["jobs"]["fraud_train"]  # the training job
    for job in (train_job, load_job()):  # both jobs
        assert "environments" not in job and all("environment_key" not in t for t in job["tasks"])  # no ignored settings


def test_gold_task_runs_its_sql_file_on_the_looked_up_warehouse():  # spec §11: no warehouse ID in the repo
    variables = yaml.safe_load(BUNDLE_FILE.read_text(encoding="utf-8"))["variables"]  # bundle variables
    name = variables["warehouse_id"]["lookup"]["warehouse"]  # warehouse found by name at deploy time
    assert name and not re.fullmatch(r"[0-9a-f]{16}", name)  # a name, never a raw ID
    tasks = {t["task_key"]: t for t in load_job()["tasks"]}  # tasks by key
    assert tasks["gold"]["sql_task"] == {"warehouse_id": "${var.warehouse_id}", "file": {"path": "../sql/gold/gold.sql"}}  # exact block


def test_monitor_and_refresh_tasks_follow_gold_on_the_looked_up_warehouse():  # Phase 6a spec §5.1, §5.3
    tasks = {t["task_key"]: t for t in load_job()["tasks"]}  # tasks by key
    assert tasks["monitor"]["depends_on"] == [{"task_key": "gold"}]  # views are rebuilt after Gold, so Gold can never be hurt
    assert tasks["monitor"]["sql_task"] == {  # the monitoring SQL file...
        "warehouse_id": "${var.warehouse_id}", "file": {"path": "../sql/monitoring/monitoring.sql"}}  # ...on the named warehouse
    for key, dashboard in (("refresh_operations", "fraud_operations"), ("refresh_platform", "platform_health")):  # both refreshes
        assert tasks[key]["depends_on"] == [{"task_key": "monitor"}], key  # after the views are current
        assert tasks[key]["dashboard_task"] == {  # the bundle's own dashboard...
            "dashboard_id": f"${{resources.dashboards.{dashboard}.id}}", "warehouse_id": "${var.warehouse_id}"}, key  # ...no ID in the repo
    assert all("max_retries" not in tasks[k] for k in ("monitor", "refresh_operations", "refresh_platform"))  # failures stay loud


HEALTH_CHECK_TASKS = {"check_stages_behind": "fraud_health_stages_behind",  # task key -> alert resource key...
                      "check_rejected_rows": "fraud_health_rejected_rows"}  # ...(resources/fraud_health_checks.yml)
RECIPIENT = "${workspace.current_user.userName}"  # the deploying engineer, filled in at deploy (no address in the repo)


def test_job_emails_the_deploying_user_on_failure_and_long_runs():  # Phase 6b spec §5.1
    job = load_job()  # the job block
    assert job["health"] == {"rules": [{"metric": "RUN_DURATION_SECONDS", "op": "GREATER_THAN", "value": 1800}]}  # over 30 minutes
    assert job["email_notifications"] == {"on_failure": [RECIPIENT],  # failed, timed out or internal error...
                                          "on_duration_warning_threshold_exceeded": [RECIPIENT]}  # ...or too long; nothing else
    assert job["notification_settings"] == {"no_alert_for_canceled_runs": True,  # a cancel by hand is not a fault...
                                            "no_alert_for_skipped_runs": True}  # ...nor a skipped overlapping run


def test_health_check_tasks_run_last_even_after_a_failure():  # Review Focus 1, spec §4-5.5
    tasks = {t["task_key"]: t for t in load_job()["tasks"]}  # tasks by key
    for key, alert in HEALTH_CHECK_TASKS.items():  # both checks
        assert tasks[key]["depends_on"] == [{"task_key": "monitor"}], key  # last in the run
        assert tasks[key]["run_if"] == "ALL_DONE", key  # also after an earlier failure
        assert tasks[key]["alert_task"]["alert_id"] == f"${{resources.alerts.{alert}.id}}", key  # the bundle's own alert, no ID
        assert tasks[key]["alert_task"]["warehouse_id"] == "${var.warehouse_id}", key  # looked up by name
        assert "max_retries" not in tasks[key], key  # a broken check stays loud


def test_health_check_tasks_add_no_subscribers():  # Review Focus 5: one email per problem, sent by the alert
    tasks = {t["task_key"]: t for t in load_job()["tasks"]}  # tasks by key
    for key in HEALTH_CHECK_TASKS:  # both checks
        assert "subscribers" not in tasks[key]["alert_task"], key  # the alert's own recipient only


def test_bundle_does_not_sync_dashboard_files():  # ruling R9: the bundle docs' advice against duplicate dashboards
    bundle = yaml.safe_load(BUNDLE_FILE.read_text(encoding="utf-8"))  # bundle root
    assert bundle["sync"] == {"exclude": ["dashboards/*.lvdash.json"]}  # deployed as resources, not as files


def test_check_target_is_a_throwaway_development_copy():  # G-25 spec §3.3: proves the location follows the target
    targets = yaml.safe_load(BUNDLE_FILE.read_text(encoding="utf-8"))["targets"]  # bundle targets
    assert targets["dev"]["default"] is True  # plain commands still mean dev
    check = targets["check"]  # the throwaway target
    assert check["mode"] == "development"  # schedules paused, per-user copy
    assert check["variables"]["schema"] == "fraud_check"  # its own schema, never fraud
    assert check["presets"]["name_prefix"] == "[check ${workspace.current_user.short_name}] "  # dev mode needs the user in the prefix; views strip only "[dev ...] ", so check runs stay out
