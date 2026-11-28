"""Permanent gates for the post-terminal runtime boundary closure."""

from __future__ import annotations

import inspect
from dataclasses import fields

from core.easycrypt.session import (
    session_episode_timeline,
    session_managed_goal_view,
    session_projection,
)
from core.easycrypt.commands.compiler_commands import handle_compiler_input_v2
from workflow import proof_acceptance
from workflow.node import proof_node_resume
from workflow.agents import prover
from workflow.proof_management.types import ManagedTurn
from workflow.proof_state_compiler.service import ProofStateCompilerService
from workflow.tree.result import TreeRunResult
from workflow.tree.supervisor import NodeSupervisor


def test_existing_typed_boundaries_carry_proof_and_session_scope() -> None:
    assert "committed_tactics" in {item.name for item in fields(ManagedTurn)}
    assert "managed_session_dirs" in {item.name for item in fields(TreeRunResult)}


def test_prover_has_no_retired_mtime_session_selector() -> None:
    assert not hasattr(prover, "_find_latest_session_id")


def test_tree_session_identity_is_namespaced_without_changing_node_identity(
    tmp_path,
) -> None:
    left = NodeSupervisor(
        lambda *args, **kwargs: ["worker"],
        str(tmp_path),
        session_namespace="a1b2c3d4e5f6",
    )
    right = NodeSupervisor(
        lambda *args, **kwargs: ["worker"],
        str(tmp_path),
        session_namespace="0f1e2d3c4b5a",
    )

    assert left._session_tag("0.0") == "prover_a1b2c3d4e5f6_tree_0_0"
    assert right._session_tag("0.0") == "prover_0f1e2d3c4b5a_tree_0_0"
    assert left._session_tag("0.0") != right._session_tag("0.0")


def test_resume_capsules_require_an_explicit_managed_session_set() -> None:
    parameter = inspect.signature(
        proof_node_resume.create_resume_capsules,
    ).parameters["session_dirs"]
    assert parameter.default is inspect.Parameter.empty
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY


def test_acceptance_does_not_resummarize_close_from_raw_events() -> None:
    source = inspect.getsource(proof_acceptance)
    assert "read_event_file" not in source
    assert "summarize_events" not in source
    assert "has_candidate_closed" not in source
    assert "projection.goals_discharged" in source
    assert "candidate_closed" not in source


def test_upper_lifecycle_vocabulary_is_not_candidate_closed() -> None:
    timeline_source = inspect.getsource(session_episode_timeline)
    assert '"candidate_closed"' not in timeline_source
    assert "session_completion_candidate" in timeline_source


def test_projection_owns_qed_committed_for_acceptance_and_managed_view() -> None:
    assert hasattr(session_projection.ProofStateProjection, "qed_committed")
    adapter_sources = (
        inspect.getsource(proof_acceptance),
        inspect.getsource(session_managed_goal_view.build_managed_goal_view),
    )
    assert all("projection.qed_committed" in source for source in adapter_sources)
    assert all(
        "projection.goals_discharged and projection.history.has_qed"
        not in source
        for source in adapter_sources
    )


def test_compiler_state_input_and_resource_loading_have_distinct_calls() -> None:
    input_source = inspect.getsource(handle_compiler_input_v2)
    assert "load_requested_declarations" not in input_source
    service_source = inspect.getsource(ProofStateCompilerService)
    assert "load_compiler_resources_v2" in service_source
