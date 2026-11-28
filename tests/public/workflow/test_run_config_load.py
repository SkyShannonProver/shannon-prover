"""Run config rejects misspellings and normalizes only known retired fields."""

import json
import pytest

from workflow.schemas.config import ProverConfig, RunConfig


def test_load_accepts_config_with_retired_iteration_and_mode_keys(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "file": "toy.ec",
                "lemma": "L",
                "include_dir": "theories",
                "max_iterations": 2,
                "eval_mode": True,
                "prover": {
                    "mode": "tree",
                    "timeout_minutes": 7,
                    "tree_initial_provers": 1,
                },
            }
        ),
        encoding="utf-8",
    )

    config = RunConfig.load(path)

    assert config.lemma == "L"
    assert config.include_dir == "theories"
    assert config.eval_mode is True
    assert config.prover.timeout_minutes == 7
    assert config.prover.tree_initial_provers == 1
    saved = config.to_dict()
    assert "max_iterations" not in saved
    assert "mode" not in saved["prover"]


def test_load_accepts_run_configs_saved_through_october(tmp_path):
    """Saved run directories keep loading under --config.

    These are the retired fields, with the values they carry, of the run
    configs saved between 2026-07 and 2026-10.
    """

    path = tmp_path / "config.json"
    path.write_text(json.dumps({
        "file": "toy.ec",
        "lemma": "L",
        "max_iterations": 1,
        "human_proof_dir": None,
        "record_proof_bank": None,
        "use_planner": False,
        "prover": {
            "mode": "tree",
            "max_rounds": 40,
            "max_stale_rounds": 4,
            "parallelism": 4,
            "kill_gap_tactics": 2,
            "kill_gap_idle_seconds": 60,
            "warmup_seconds": 180,
            "timeout_minutes": 7,
        },
    }))

    config = RunConfig.load(path)

    assert config.prover.timeout_minutes == 7
    saved = config.to_dict()
    assert saved == RunConfig(
        file="toy.ec", lemma="L", prover=ProverConfig(timeout_minutes=7),
    ).to_dict()


@pytest.mark.parametrize("extra, message", [
    ({"use_planner": True}, "config.use_planner selects behavior that was removed"),
    ({"human_proof_dir": "proofs"}, "config.human_proof_dir selects"),
    ({"record_proof_bank": True}, "config.record_proof_bank selects"),
    ({"source_manfiest": "source.json"}, "config.source_manfiest"),
    ({"prover": {"timeout_minuts": 1}}, "config.prover.timeout_minuts"),
    ({"prover": {"mode": "retired"}}, "only accepts historical 'tree'"),
    ({"prover": None}, "config.prover must be a JSON object"),
    ({"source_manifest": True}, "source_manifest must be a string"),
])
def test_load_rejects_invalid_config(tmp_path, extra, message):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"file": "toy.ec", "lemma": "L", **extra}))
    with pytest.raises(ValueError, match=message):
        RunConfig.load(path)


@pytest.mark.parametrize("value", [None, [], "config"])
def test_load_requires_json_object(tmp_path, value):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="run config must be a JSON object"):
        RunConfig.load(path)


def test_source_manifest_survives_config_roundtrip(tmp_path):
    config = RunConfig(file="toy.ec", lemma="L", source_manifest="source.json")
    path = tmp_path / "config.json"
    config.save(path)
    assert RunConfig.load(path).to_dict() == config.to_dict()


@pytest.mark.parametrize("override", [None, "", "other.json"])
def test_cli_source_manifest_override(tmp_path, monkeypatch, override):
    import sys
    from workflow import orchestrator
    config = RunConfig(file="toy.ec", lemma="L", source_manifest="source.json")
    path = tmp_path / "config.json"
    config.save(path)
    argv = ["orchestrator", "--config", str(path)]
    if override is not None:
        argv.extend(["--source-manifest", override])
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr("workflow.proc_lifecycle.install_terminal_signal_handlers", lambda: None)
    captured = []
    monkeypatch.setattr(orchestrator, "run", captured.append)
    orchestrator.main()
    assert captured[0].source_manifest == ("source.json" if override is None else override)
