"""Check the case-study proofs with the repository-managed EasyCrypt; no model is used.

Usage, from the repository root after the installation in README.md:

    uv run python eval/case_studies/check.py            # every case study
    uv run python eval/case_studies/check.py mlkem      # one of them

Each case study directory holds the final proof files of one recorded run,
ported to the pinned EasyCrypt release (see its PORTING.md), together with the
supplied dependencies. A case passes when EasyCrypt checks every listed file
with the same provers and timeout as Shannon's final verification.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.easycrypt.ec_env import (  # noqa: E402
    VERIFICATION_SMT_TIMEOUT_SECONDS,
    easycrypt_command,
    get_ec_env,
    smt_arguments,
)

HERE = Path(__file__).resolve().parent


def check(case: str, environment: dict[str, str]) -> bool:
    directory = HERE / case
    manifest = json.loads((directory / "case.json").read_text(encoding="utf-8"))
    passed = True
    for name in manifest["check"]:
        command = easycrypt_command(
            "-no-eco", *smt_arguments(VERIFICATION_SMT_TIMEOUT_SECONDS)
        ) + ["-I", str(ROOT / "easycrypt-src" / "theories"), "-I", str(directory),
             str(directory / name)]
        started = time.monotonic()
        result = subprocess.run(command, env=environment, capture_output=True, text=True)
        elapsed = time.monotonic() - started
        if result.returncode == 0:
            print(f"PASS {case}/{name} ({elapsed:.0f} s)", flush=True)
            continue
        passed = False
        report = [line for line in (result.stderr or result.stdout).splitlines()
                  if "[critical]" in line]
        print(f"FAIL {case}/{name} ({elapsed:.0f} s): "
              f"{report[-1] if report else 'easycrypt exited ' + str(result.returncode)}",
              flush=True)
    return passed


def main(argv: list[str]) -> int:
    cases = argv or sorted(p.name for p in HERE.iterdir() if (p / "case.json").is_file())
    environment = get_ec_env()
    results = [check(case, environment) for case in cases]
    print(f"{sum(results)} of {len(results)} case studies checked")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
