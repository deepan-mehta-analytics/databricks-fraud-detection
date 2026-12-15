"""G-25 guard: runtime files take the project location from the bundle; hand-run scripts say where they point."""  # module docstring

# ── Imports ───────────────────────────────────────────────────
import re                 # pattern checks
from pathlib import Path  # locate the files

ROOT = Path(__file__).resolve().parents[1]  # repo root
RUNTIME = ["databricks.yml", "resources/**/*", "sql/gold/**/*", "sql/monitoring/**/*", "pipelines/**/*",  # what a deploy...
           "notebooks/**/*", "src/**/*", "dashboards/**/*"]  # ...uploads or runs
FIXED = re.compile(r"workspace\.fraud\b|/Volumes/workspace/fraud")  # a typed project location
WIDGET_DEFAULTS = ('dbutils.widgets.text("catalog", "workspace"', 'dbutils.widgets.text("schema", "fraud"')  # allowed: job parameters override them
HEADER = "-- Location: written for workspace.fraud; edit these names to run against another target (e.g. fraud_check)."  # hand-run header
HAND_RUN = ["10_fraud_ingest_setup", "20_verify_bronze", "30_silver_setup", "31_verify_silver", "40_verify_model",  # owner-run...
            "50_governance", "51_export_setup", "52_abac_probe", "53_verify_gold", "61_verify_monitoring",  # ...SQL editor...
            "62_verify_health_checks"]  # ...scripts that name tables


def runtime_files() -> list[Path]:  # every text file a deploy uploads or runs
    found = {p for pattern in RUNTIME for p in ROOT.glob(pattern) if p.is_file()}  # matching files
    return sorted(p for p in found if "__pycache__" not in p.parts and p.suffix not in (".pyc", ".png", ".gif"))  # text only


def test_runtime_files_name_no_fixed_location():  # a target's schema must never be bypassed
    offenders = []  # (file, line number) of every typed location
    for path in runtime_files():  # each runtime file
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):  # each line
            if FIXED.search(line) and not line.lstrip().startswith(WIDGET_DEFAULTS):  # typed, and not a widget default
                offenders.append(f"{path.relative_to(ROOT)}:{number}")  # record it
    assert not offenders, offenders  # lists every file to fix


def test_hand_run_scripts_carry_the_location_header():  # the owner sees where each script points before running it
    for name in HAND_RUN:  # each script
        assert HEADER in (ROOT / "sql" / f"{name}.sql").read_text(encoding="utf-8").splitlines(), name  # its own line
