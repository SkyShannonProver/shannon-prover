"""The case studies README.md points readers to: files, records and the check."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CASES = ROOT / "eval" / "case_studies"


def _cases() -> list[Path]:
    return sorted(p for p in CASES.iterdir() if (p / "case.json").is_file())


def test_every_case_lists_its_files_and_marks_exactly_the_ported_ones() -> None:
    cases = _cases()
    assert [p.name for p in cases] == ["chacha", "dilithium", "mee", "mlkem"]
    for case in cases:
        record = json.loads((case / "case.json").read_text(encoding="utf-8"))
        listed = {f["path"] for f in record["files"]}
        on_disk = {p.name for p in case.iterdir() if p.suffix in {".ec", ".eca"}}
        assert listed == on_disk, case.name
        assert set(record["check"]) <= listed, case.name
        for entry in record["files"]:
            digest = hashlib.sha256((case / entry["path"]).read_bytes()).hexdigest()
            assert entry["ported"] == (digest != entry["recorded_sha256"]), (
                case.name, entry["path"])
        ported = [f["path"] for f in record["files"] if f["ported"]]
        notes = (case / "PORTING.md").read_text(encoding="utf-8")
        for name in ported:
            assert name in notes, (case.name, name)
        for name in sorted(on_disk):
            assert "admit" not in (case / name).read_text(encoding="utf-8"), name


@pytest.mark.easycrypt
def test_check_command_passes_on_a_case() -> None:
    result = subprocess.run(
        [sys.executable, str(CASES / "check.py"), "mee"],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS mee/RCPA_CMA.ec" in result.stdout
    assert "1 of 1 case studies checked" in result.stdout
