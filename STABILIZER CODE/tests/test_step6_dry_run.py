"""Step 6 without --confirm must compile and report, and submit nothing."""

from scripts.step6_hardware import main
from stab422.paths import DATA_DIR


def _data_files():
    return set(DATA_DIR.glob("*")) if DATA_DIR.exists() else set()


def test_dry_run_reports_and_submits_nothing(capsys):
    before = _data_files()
    assert main(["--backend", "fake_kingston"]) == 0
    out = capsys.readouterr().out
    assert "Dry run only. Nothing was submitted." in out
    assert "WARNING" not in out  # only the paper control may gain SWAPs
    assert _data_files() == before
