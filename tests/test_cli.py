import json
import subprocess
import sys
from pathlib import Path

from fmdesk.cli import main
from tests import guardrails as g

ROOT = Path(__file__).resolve().parents[1]


def test_demo_prints_report_without_banned_phrases(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "FACTS AND SOURCES" in out and "GAP LIST" in out
    assert g.scan_text_for_banned(out) == []


def test_demo_single_scenario(capsys):
    assert main(["demo", "--scenario", "below_threshold"]) == 0
    out = capsys.readouterr().out
    assert "FMSE-THRESHOLD" in out and "below the configured threshold" in out


def test_unknown_scenario_is_a_clean_error(capsys):
    assert main(["demo", "--scenario", "nope"]) == 2
    assert "unknown scenario" in capsys.readouterr().err


def test_generate_writes_pdfs_truth_and_manifest(tmp_path, capsys):
    assert main(["generate", "--seed", "5", "--out", str(tmp_path), "--scenario", "good_a"]) == 0
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["synthetic"] is True and manifest["files"]
    assert all(name.split("/")[-1].startswith("synth_") for name in manifest["files"])


def test_python_dash_m_entry_point():
    res = subprocess.run([sys.executable, "-m", "fmdesk", "demo", "--scenario", "good_a"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0 and "GAP LIST" in res.stdout
