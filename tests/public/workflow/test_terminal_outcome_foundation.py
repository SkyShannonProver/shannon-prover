"""Permanent architecture gates for the single terminal-outcome owner."""

from __future__ import annotations

import inspect
from dataclasses import fields

import pytest

from workflow.schemas.prover_result import (
    PROVER_RUN_INFRASTRUCTURE_INVALID,
    PROVER_RUN_VERIFIED,
    ProverResult,
    summary_consistency_errors,
)
from workflow.tree.session_observer import WorkflowSessionSnapshot
from workflow.tree.result import SessionClosureCandidate, TreeRunResult
from workflow.tree.trackers import _snapshot_has_completion_candidate


def test_tree_handoff_has_no_final_proof_verdict() -> None:
    tree_fields = {field.name for field in fields(TreeRunResult)}
    candidate_fields = {field.name for field in fields(SessionClosureCandidate)}
    assert "proved" not in tree_fields
    assert "verified" not in tree_fields
    assert "proved" not in candidate_fields
    assert "verified" not in candidate_fields
    assert "termination_reason" in tree_fields


def test_tree_handoff_does_not_rederive_completion_from_status_or_qed() -> None:
    snapshot = WorkflowSessionSnapshot(
        session_dir="/tmp/not-authoritative",
        exists=True,
        ok=True,
        status="session_closed_pending_verification",
        goals_discharged=True,
        qed_committed=True,
        session_completion_candidate=False,
    )

    assert _snapshot_has_completion_candidate(snapshot) is False
    with pytest.raises(ValueError, match="committed qed authority"):
        SessionClosureCandidate.from_snapshot(
            node_id="Tree-test",
            snapshot=snapshot,
            target_file="/tmp/source.ec",
            target_lemma="L",
        )


def test_verified_prover_result_requires_passing_verification() -> None:
    with pytest.raises(ValueError, match="passing verification"):
        ProverResult(status=PROVER_RUN_VERIFIED)
    result = ProverResult(
        status=PROVER_RUN_VERIFIED,
        verification={"status": "pass", "method": "test"},
    )
    assert result.is_verified


def test_infrastructure_invalid_requires_explicit_error() -> None:
    with pytest.raises(ValueError, match="requires an error"):
        ProverResult(status=PROVER_RUN_INFRASTRUCTURE_INVALID)


@pytest.mark.parametrize("verified", [False, True])
def test_summary_is_a_strict_projection_of_canonical_result(verified):
    result = ProverResult(
        status="verified" if verified else "incomplete",
        verification={"status": "pass"} if verified else {},
    )
    summary = {
        "final_prover_result_id": result.result_id,
        "final_prover_result_status": result.status,
        "final_proved": verified,
    }
    assert not summary_consistency_errors(result, summary)
    for invalid in ("false", "true", 0, 1, None, not verified):
        summary["final_proved"] = invalid
        assert summary_consistency_errors(result, summary) == (
            "summary final_proved contradicts prover result",
        )
    del summary["final_proved"]
    assert summary_consistency_errors(result, summary)


def test_summary_reports_all_projection_mismatches():
    assert summary_consistency_errors(ProverResult(), {}) == (
        "summary prover result identity drifted",
        "summary prover result status drifted",
        "summary final_proved contradicts prover result",
    )


def test_tree_runner_has_no_mutable_last_attribute_contract() -> None:
    from workflow.tree.supervisor import run_tree_prover

    source = inspect.getsource(run_tree_prover)
    assert "last_session" not in source
    assert "last_ec_session_dir" not in source
    assert "last_destructive" not in source


def test_current_terminal_consumers_do_not_parse_console_success() -> None:
    from workflow import project_driver
    from workflow.reporting import run_report_bundle

    driver_source = inspect.getsource(project_driver.run_one_lemma)
    report_source = inspect.getsource(run_report_bundle._outcome)
    assert "Proved: True" not in driver_source
    assert "Verification PASSED" not in driver_source
    assert "summary.json" not in report_source
    assert "prover_run_result.json" not in report_source  # delegated reader
    assert "_terminal_result" in report_source
