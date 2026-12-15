"""G-25 guard: runtime files take the project location from the bundle; hand-run scripts say where they point."""  # module docstring

# ── Imports ───────────────────────────────────────────────────
import re                 # pattern checks
from pathlib import Path  # locate the files

ROOT = Path(__file__).resolve().parents[1]  # repo root
RUNTIME = ["databricks.yml", "resources/**/*", "sql/gold/**/*", "sql/monitoring/**/*", "pipelines/**/*",  # what a deploy...
           "notebooks/**/*", "src/**/*", "dashboards/**/*"]  # ...uploads or runs
THREE_PART = re.compile(r"`?workspace`?\s*\.\s*`?fraud`?\b|/Volumes/workspace/fraud", re.I)  # any case, with or without backticks
TWO_PART = re.compile(r"`?\bfraud`?\.`?[a-z_]+", re.I)  # schema.table, no space after the dot (prose like "were fraud. Empty" is not a name)
TEXT_TYPES = (".py", ".sql", ".yml", ".yaml", ".json")  # runtime text files; READMEs are documentation
SQL_LIKE = (".sql", ".yml", ".yaml", ".json")  # where a bare fraud.<table> is a table name (in Python it may be a dict)
HEADER = "-- Location: written for workspace.fraud; edit these names to run against another target (e.g. fraud_check)."  # hand-run header
HAND_RUN = ["10_fraud_ingest_setup", "20_verify_bronze", "30_silver_setup", "31_verify_silver", "40_verify_model",  # owner-run...
            "50_governance", "51_export_setup", "52_abac_probe", "53_verify_gold", "61_verify_monitoring",  # ...SQL editor...
            "62_verify_health_checks"]  # ...scripts that name tables


def runtime_files() -> list[Path]:  # every runtime text file a deploy uploads or runs
    found = {p for pattern in RUNTIME for p in ROOT.glob(pattern) if p.is_file()}  # matching files
    return sorted(p for p in found if "__pycache__" not in p.parts and p.suffix in TEXT_TYPES)  # text types only


def fixed_location(line: str, suffix: str) -> bool:  # does this line type the project location?
    return bool(THREE_PART.search(line) or (suffix in SQL_LIKE and TWO_PART.search(line)))  # three-part anywhere, two-part in SQL-like files


def test_guard_catches_every_spelling():  # review M3: case, backticks and two-part names
    for line in ("FROM workspace.fraud.t", "FROM WORKSPACE.FRAUD.t", "FROM `workspace`.`fraud`.t", "/Volumes/workspace/fraud/raw"):  # three-part
        assert fixed_location(line, ".py"), line  # caught in any file type
    for line in ("FROM fraud.alert_cases", "JOIN `fraud`.`silver_transactions`"):  # two-part
        assert fixed_location(line, ".sql") and fixed_location(line, ".yml"), line  # caught in SQL-like files
    for line in ("fraud.items()", "schema: fraud_check", "from fraud_gold.expected import X"):  # legitimate text
        assert not fixed_location(line, ".py"), line  # never flagged in Python
    assert not fixed_location("schema: fraud_check", ".yml")  # nor the check schema in YAML
    assert not fixed_location("COMMENT 'the share that were fraud. Empty until'", ".sql")  # nor prose in a SQL comment


def test_runtime_files_name_no_fixed_location():  # a target's schema must never be bypassed
    offenders = []  # (file, line number) of every typed location
    for path in runtime_files():  # each runtime file
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):  # each line
            if fixed_location(line, path.suffix):  # a typed location
                offenders.append(f"{path.relative_to(ROOT)}:{number}")  # record it
    assert not offenders, offenders  # lists every file to fix


def test_hand_run_scripts_carry_the_location_header():  # the owner sees where each script points before running it
    for name in HAND_RUN:  # each script
        assert HEADER in (ROOT / "sql" / f"{name}.sql").read_text(encoding="utf-8").splitlines(), name  # its own line
