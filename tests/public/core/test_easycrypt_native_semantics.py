"""Deterministic sentinel for the native EasyCrypt proof-term boundary."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from core.easycrypt.ec_runtime_identity import (
    discover_easycrypt_runtime_identity,
)
from core.easycrypt.ec_env import MANAGED_WHY3_CONFIG_ENV, get_ec_env
from core.easycrypt.proof_state_compiler.features.catalog import (
    production_feature_catalog,
)
from core.easycrypt.native_semantics import (
    NativeSemanticBatchRequest,
    NativeSemanticQuery,
    run_native_semantic_batch,
)
from core.easycrypt.native_semantics.companion import (
    NATIVE_SEMANTIC_FRAME_PREFIX,
    build_and_identify_companion,
    parse_companion_result_frame,
)
from core.easycrypt.session.session_projection import active_goal_hash_from_raw

pytestmark = pytest.mark.easycrypt


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests" / "public" / "fixtures" / "native_semantics"
TRUE_GOAL = """Current goal

Type variables: <none>

------------------------------------------------------------------------
true
"""
IMPLICIT_GOAL = """Current goal

Type variables: <none>

H: 0 = 1
------------------------------------------------------------------------
true
"""
LOCAL_HEAD_GOAL = """Current goal

Type variables: <none>

H: true
------------------------------------------------------------------------
true
"""
LOCAL_HEAD_INITIAL_GOAL = """Current goal

Type variables: <none>

------------------------------------------------------------------------
true => true
"""
COMPOUND_PREFIX_GOAL = r"""Current goal

Type variables: <none>

------------------------------------------------------------------------
forall (x : int), true => x + eps = x /\ holds x
"""
REAL_RELATION_GOAL = """Current goal

Type variables: <none>

x: real
y: real
------------------------------------------------------------------------
x <= y
"""
REAL_STRICT_RELATION_GOAL = """Current goal

Type variables: <none>

x: real
y: real
------------------------------------------------------------------------
x < y
"""
EQUIV_STATEMENT_GOAL = """Current goal

Type variables: <none>

------------------------------------------------------------------------
&1 (left ) : {x, y : int} [programs are in sync]
&2 (right) : {x, y : int}

pre = x{1} = x{2}

(1)  y <@ NativeStateCallee.bump(x)

post = y{1} = y{2}
"""
EQUIV_FUNCTION_GOAL = """Current goal

Type variables: <none>

------------------------------------------------------------------------
pre = arg{1} = arg{2}

    NativeStateCaller.run ~ NativeStateCaller.run

post = res{1} = res{2}
"""
EQUIV_FUNCTION_GOAL_NATIVE = EQUIV_FUNCTION_GOAL.replace(
    "NativeStateCaller.run\n\npost",
    "NativeStateCaller.run \n\npost",
)
EAGER_WHILE_GOAL = "\n".join((
    "Current goal",
    "",
    "Type variables: <none>",
    "",
    "------------------------------------------------------------------------",
    "&1 (left ) : {x : int}",
    "&2 (right) : {x : int}",
    "",
    "pre = true",
    "",
    "x <- 0                     (1)  while (false) {".ljust(57),
    "                           (1)  }".ljust(57),
    "while (true) {             (2)  x <- 0".ljust(57),
    "}                          (2)".ljust(57),
    "while (false) {            (3)  while (true) {".ljust(57),
    "}                          (3)  }".ljust(57),
    "",
    "post = true",
    "",
))
EAGER_WHILE_GUARD_GOAL = "\n".join((
    "Current goal",
    "",
    "Type variables: <none>",
    "",
    "------------------------------------------------------------------------",
    "&1 (left ) : {x : int}",
    "&2 (right) : {x : int}",
    "",
    "pre = true",
    "",
    "x <- 0                     (1)  while (false) {".ljust(57),
    "                           (1)  }".ljust(57),
    "while (true) {             (2)  x <- 0".ljust(57),
    "}                          (2)".ljust(57),
    "",
    "post = true",
    "",
))
INT_RELATION_GOAL = """Current goal

Type variables: <none>

x: int
y: int
------------------------------------------------------------------------
x <= y
"""
PURE_TAIL_MAP_GOAL = """Current goal

Type variables: <none>

m: (int, int) fmap
x: int
v: int
z: int option
Hupdate: m.[x <- v].[x] = z
------------------------------------------------------------------------
z = Some v
"""
PURE_TAIL_LIST_GOAL = """Current goal

Type variables: <none>

xs: int list
n: int
Hcat: size (xs ++ []) = n
------------------------------------------------------------------------
n = size xs
"""
PURE_TAIL_LOCAL_FACT_GOAL = """Current goal

Type variables: <none>

a: int
b: int
c: int
Ha: a = b
Hac: a = c
------------------------------------------------------------------------
b = c
"""
PURE_TAIL_AMBIGUOUS_GOAL = """Current goal

Type variables: <none>

m: (int, int) fmap
x: int
v: int
z1: int option
z2: int option
Hleft: m.[x <- v].[x] = z1
Hright: m.[x <- v].[x] = z2
------------------------------------------------------------------------
z1 = z2
"""
LOCAL_NAME_CLASH_GOAL = """Current goal

Type variables: <none>

x: int
H: x = 0
------------------------------------------------------------------------
x = 0 => x = 0
"""
CLEAR_IN_GOAL_GOAL = """Current goal

Type variables: <none>

------------------------------------------------------------------------
forall (y : int), y = y
"""
NESTED_CLASH_GOAL = """Current goal

Type variables: <none>

a: bool
b: bool
c: bool
H: a
------------------------------------------------------------------------
a /\\ b /\\ c => true
"""
INTRO_PATTERN_GOAL = """Current goal

Type variables: <none>

a: bool
b: bool
c: bool
d: bool
------------------------------------------------------------------------
a /\\ b /\\ c /\\ d => true
"""
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _request(
    *,
    request_id: str,
    context_file: Path,
    history_file: Path,
    include_dirs: tuple[Path, ...],
    operation: str,
    application_term: str,
    expected_goal_identity: str,
    expected_context_sha256: str,
    expected_history_sha256: str,
    evaluation_prefix: tuple[str, ...] = (),
) -> NativeSemanticBatchRequest:
    return NativeSemanticBatchRequest(
        batch_id=f"batch-{request_id}",
        context_file=context_file,
        history_file=history_file,
        include_dirs=include_dirs,
        queries=(NativeSemanticQuery(
            request_id=request_id,
            query_kind="proof_term_elaboration",
            payload={
                "operation": operation,
                "application_term": application_term,
            },
            evaluation_prefix=evaluation_prefix,
        ),),
        expected_goal_identity=expected_goal_identity,
        expected_context_sha256=expected_context_sha256,
        expected_history_sha256=expected_history_sha256,
    )


# Every realization kind a production feature declares, as the treatment
# asks.  The companion fails the batch for a kind it has no realizer for, so
# every native test here also checks that the two catalogs agree.
ALL_REALIZER_KINDS = tuple(sorted(
    codec.kind
    for definition in production_feature_catalog().definitions
    for codec in definition.realization_codecs
))


def _realized(descriptor: dict, kind: str) -> dict | None:
    """The payload of ``descriptor``'s realization when it has ``kind``.

    The realization's failure kind is folded back in, so the result reads
    like the feature's descriptor.
    """

    realization = descriptor["realization"]
    if realization is None or realization["kind"] != kind:
        return None
    assert realization["failure_kind"] == descriptor["native_failure_kind"]
    return {**realization["payload"], "failure_kind": realization["failure_kind"]}


def _diagnostic_request(
    *,
    request_id: str,
    context_file: Path,
    history_file: Path,
    query_kind: str,
    rejected_tactic: str,
    expected_goal_identity: str,
    observed_outcome_kind: str = "rejected",
    realizer_kinds: tuple[str, ...] = ALL_REALIZER_KINDS,
) -> NativeSemanticBatchRequest:
    payload = {
        "rejected_tactic": rejected_tactic,
        "observed_outcome_kind": observed_outcome_kind,
        "realizer_kinds": list(realizer_kinds),
    }
    return NativeSemanticBatchRequest(
        batch_id=f"batch-{request_id}",
        context_file=context_file,
        history_file=history_file,
        include_dirs=(),
        queries=(NativeSemanticQuery(
            request_id=request_id,
            query_kind=query_kind,
            payload=payload,
        ),),
        expected_goal_identity=expected_goal_identity,
        expected_context_sha256=_sha256(context_file),
        expected_history_sha256=_sha256(history_file),
    )


def _prefix_request(
    *,
    request_id: str,
    context_file: Path,
    history_file: Path,
    rejected_tactic: str,
    candidate_prefixes: tuple[str, ...],
    expected_goal_identity: str,
    realizer_kinds: tuple[str, ...] = ALL_REALIZER_KINDS,
) -> NativeSemanticBatchRequest:
    return NativeSemanticBatchRequest(
        batch_id=f"batch-{request_id}",
        context_file=context_file,
        history_file=history_file,
        include_dirs=(),
        queries=(NativeSemanticQuery(
            request_id=request_id,
            query_kind="tactic_prefix_diagnostic",
            payload={
                "rejected_tactic": rejected_tactic,
                "candidate_prefixes": list(candidate_prefixes),
                "realizer_kinds": list(realizer_kinds),
            },
        ),),
        expected_goal_identity=expected_goal_identity,
        expected_context_sha256=_sha256(context_file),
        expected_history_sha256=_sha256(history_file),
    )


def _selected_binding_set_request(
    *,
    request_id: str,
    selected_resource: str,
    module_candidates: tuple[str, ...],
) -> NativeSemanticBatchRequest:
    context = FIXTURES / "selected_binding_set_goal.ec"
    history = FIXTURES / "selected_binding_set_history.ec"
    return NativeSemanticBatchRequest(
        batch_id=f"batch-{request_id}",
        context_file=context,
        history_file=history,
        include_dirs=(),
        queries=(NativeSemanticQuery(
            request_id=request_id,
            query_kind="selected_application_binding_set",
            payload={
                "operation": "apply",
                "selected_resource": selected_resource,
                "module_candidates": list(module_candidates),
            },
        ),),
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )


def test_selected_binding_set_rejects_concrete_argument_reinterpretation(
) -> None:
    with pytest.raises(ValueError, match="binding-set payload"):
        NativeSemanticQuery(
            request_id="native-selected-binding-set-conseq-rejected",
            query_kind="selected_application_binding_set",
            payload={
                "operation": "conseq",
                "selected_resource": "RO_FinRO_D",
                "module_candidates": ["G2"],
            },
        )


@pytest.mark.parametrize(
    ("module_candidates", "expected_terms"),
    (
        (
            ("NativeBindingOne", "NativeBindingWrong"),
                ("native_binding_true (<: NativeBindingOne)",),
        ),
        (
            (
                "NativeBindingOne",
                "NativeBindingTwo",
                "NativeBindingWrong",
            ),
            (
                    "native_binding_true (<: NativeBindingOne)",
                    "native_binding_true (<: NativeBindingTwo)",
            ),
        ),
    ),
)
def test_native_selected_application_binding_set_returns_complete_checked_set(
    module_candidates: tuple[str, ...],
    expected_terms: tuple[str, ...],
) -> None:
    request = _selected_binding_set_request(
        request_id="native-selected-binding-set-" + str(len(expected_terms)),
        selected_resource="native_binding_true",
        module_candidates=module_candidates,
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["population_complete"] is True
    assert result.descriptor["candidate_module_term_count"] == len(
        module_candidates
    )
    assert result.descriptor["candidate_check_count"] == len(
        module_candidates
    )
    assert result.descriptor["typed_binding_count"] == len(expected_terms)
    assert result.descriptor["checked_completion_count"] == len(
        expected_terms
    )
    assert tuple(
        item["application_term"]
        for item in result.descriptor["checked_completions"]
    ) == expected_terms
    assert all(
        item["descriptor"]["result_convertible_to_current_goal"] is True
        and item["tactic_effect"] == "accepted_changed"
        for item in result.descriptor["checked_completions"]
    )


def test_native_selected_application_binding_set_reports_complete_zero_match(
) -> None:
    request = _selected_binding_set_request(
        request_id="native-selected-binding-set-zero",
        selected_resource="native_binding_false",
        module_candidates=("NativeBindingOne", "NativeBindingTwo"),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["population_complete"] is True
    assert result.descriptor["typed_binding_count"] == 2
    assert result.descriptor["checked_completion_count"] == 0
    assert result.descriptor["checked_completions"] == []


def test_native_selected_application_binding_set_never_exposes_overflow_prefix(
) -> None:
    candidates = tuple(
        "NativeBinding" + label
        for label in (
            "One", "Two", "Three", "Four", "Five", "Six", "Seven",
            "Eight", "Nine",
        )
    )
    request = _selected_binding_set_request(
        request_id="native-selected-binding-set-overflow",
        selected_resource="native_binding_pair",
        module_candidates=tuple(sorted(candidates)),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["population_complete"] is False
    assert result.descriptor["reason"] == (
        "native_binding_search_exceeds_bound"
    )
    assert result.descriptor["typed_binding_count"] == 65
    assert result.descriptor["checked_completion_count"] == 0
    assert result.descriptor["checked_completions"] == []


def test_native_semantic_adapter_preserves_structured_apperror() -> None:
    context = FIXTURES / "true_goal.ec"
    history = FIXTURES / "empty_history.ec"
    before = (context.read_bytes(), history.read_bytes())
    request = _request(
        request_id="native-not-functional-sentinel",
        context_file=context,
        history_file=history,
        include_dirs=(),
        operation="apply",
        application_term="trueI _",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    batch = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )
    result = batch.results[0]

    assert result.status == "rejected"
    assert result.structured_error == {
        "code": "not_functional",
        "message": "too many arguments",
    }
    assert batch.companion_identity.easycrypt_toolchain_build_id == (
        batch.runtime_identity.build_id
    )
    assert batch.companion_identity.why3_config_sha256 == _sha256(
        Path(get_ec_env()[MANAGED_WHY3_CONFIG_ENV])
    )
    assert (context.read_bytes(), history.read_bytes()) == before


def test_native_semantic_query_runs_in_exact_scratch_prefix_context() -> None:
    context = FIXTURES / "local_head_goal.ec"
    history = FIXTURES / "empty_history.ec"
    before = (context.read_bytes(), history.read_bytes())
    request = _request(
        request_id="native-scratch-prefix-local-head",
        context_file=context,
        history_file=history,
        include_dirs=(),
        operation="exact",
        application_term="H",
        evaluation_prefix=("move=> H.",),
        expected_goal_identity=active_goal_hash_from_raw(
            LOCAL_HEAD_INITIAL_GOAL
        ),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    )

    assert result.results[0].status == "accepted"
    assert result.results[0].descriptor["resolved_head"] == {
        "kind": "local",
        "identity": "H",
        "type_arguments": [],
    }
    assert (context.read_bytes(), history.read_bytes()) == before


def test_native_semantic_adapter_error_envelope_uses_schema_20() -> None:
    executable, _identity = build_and_identify_companion(
        "native_semantic_adapter",
        discover_easycrypt_runtime_identity(),
    )
    process = subprocess.run(
        [str(executable)],
        cwd=str(executable.parents[2]),
        env=get_ec_env(),
        input=json.dumps({"schema_version": 11}),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert process.returncode == 0
    payload = parse_companion_result_frame(
        process.stdout,
        prefix=NATIVE_SEMANTIC_FRAME_PREFIX,
    )
    assert payload == {
        "schema_version": 20,
        "kind": "native_semantic_batch_result",
        "status": "contract_error",
        "message": "unsupported request schema_version",
    }


@pytest.mark.parametrize(
    ("fixture", "history_fixture", "goal", "resource", "target"),
    (
        (
            "pure_tail_map_goal.ec",
            "pure_tail_map_history.ec",
            PURE_TAIL_MAP_GOAL,
            "get_setE",
            "Hupdate",
        ),
        (
            "pure_tail_list_goal.ec",
            "pure_tail_list_history.ec",
            PURE_TAIL_LIST_GOAL,
            "cats0",
            "Hcat",
        ),
        (
            "pure_tail_local_fact_goal.ec",
            "pure_tail_local_fact_history.ec",
            PURE_TAIL_LOCAL_FACT_GOAL,
            "Ha",
            "Hac",
        ),
    ),
)
def test_native_attempt_finds_one_unique_selected_rewrite_target(
    fixture: str,
    history_fixture: str,
    goal: str,
    resource: str,
    target: str,
) -> None:
    context = FIXTURES / fixture
    history = FIXTURES / history_fixture
    request = _diagnostic_request(
        request_id=f"native-pure-tail-{resource}",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=f"rewrite {resource}.",
        expected_goal_identity=active_goal_hash_from_raw(goal),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["operation_family"] == "rewrite"
    assert result.descriptor["exact_resource"] == resource
    assert result.descriptor["native_failure_kind"] == (
        "rewrite_target_mismatch"
    )
    assert _realized(result.descriptor, "pure_tail_recovery.rewrite_target") == {
        "source_operation": "rewrite",
        "selected_resource": resource,
        "target_kind": "hypothesis",
        "target_name": target,
        "candidate_tactic": f"rewrite {resource} in {target}.",
        "failure_kind": "rewrite_target_mismatch",
        "accepted_target_count": 1,
    }


def test_native_selected_rewrite_abstains_when_two_hypotheses_accept() -> None:
    context = FIXTURES / "pure_tail_ambiguous_goal.ec"
    history = FIXTURES / "pure_tail_ambiguous_history.ec"
    request = _diagnostic_request(
        request_id="native-pure-tail-ambiguous",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="rewrite get_setE.",
        expected_goal_identity=active_goal_hash_from_raw(
            PURE_TAIL_AMBIGUOUS_GOAL
        ),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["operation_family"] == "rewrite"
    assert _realized(result.descriptor, "pure_tail_recovery.rewrite_target") is None


def test_native_intro_pattern_repair_preserves_ordered_binders() -> None:
    context = FIXTURES / "intro_pattern_goal.ec"
    history = FIXTURES / "intro_pattern_history.ec"
    rejected_tactic = "move => [ha hb [hc hd]]."
    request = _diagnostic_request(
        request_id="native-intro-pattern-repair",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=rejected_tactic,
        expected_goal_identity=active_goal_hash_from_raw(INTRO_PATTERN_GOAL),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["operation_family"] == "intro_pattern"
    assert result.descriptor["native_failure_kind"] == (
        "intro_pattern_structure_mismatch"
    )
    assert _realized(result.descriptor, "operation_binding_repair.module_argument_syntax") is None
    assert _realized(result.descriptor, "intro_pattern_repair.nested_case") == {
        "source_operation": "intro_pattern",
        "surface_operation": "move",
        "attempted_pattern_kind": "nested_case",
        "binder_names": ["ha", "hb", "hc", "hd"],
        "candidate_tactic": "move => [# ha hb hc hd].",
        "failure_kind": "intro_pattern_structure_mismatch",
        "selected_pattern_count": 1,
    }


@pytest.mark.parametrize(
    "rejected_tactic",
    (
        "move => [ha [hb hc]] [hd].",
        "move => [ha hb [hc ha]].",
        "move => [# ha hb hc hd].",
    ),
)
def test_native_intro_pattern_repair_abstains_without_one_unique_tree(
    rejected_tactic: str,
) -> None:
    context = FIXTURES / "intro_pattern_goal.ec"
    history = FIXTURES / "intro_pattern_history.ec"
    request = _diagnostic_request(
        request_id="native-intro-pattern-abstain",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=rejected_tactic,
        expected_goal_identity=active_goal_hash_from_raw(INTRO_PATTERN_GOAL),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "rejected"
    assert result.descriptor == {}


def test_native_intro_pattern_repair_abstains_on_local_name_clash() -> None:
    """The recognizer runs the agent's tactic itself.

    A binder that clashes with an existing hypothesis raises LdeclError, not
    TcError.  It used to escape the recognizer and fail the whole batch; the
    flattened candidate clashes too, so the recognizer abstains.
    """

    request = _diagnostic_request(
        request_id="native-intro-pattern-name-clash",
        context_file=FIXTURES / "nested_clash_goal.ec",
        history_file=FIXTURES / "nested_clash_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic="move=> [H [hb hc]].",
        expected_goal_identity=active_goal_hash_from_raw(NESTED_CLASH_GOAL),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "rejected"
    assert result.descriptor == {}
    assert result.structured_error["code"] == "unsupported_attempt_shape"


def test_native_companion_has_a_realizer_for_every_feature_kind() -> None:
    assert len(ALL_REALIZER_KINDS) == 9
    request = _diagnostic_request(
        request_id="native-every-realizer-kind",
        context_file=FIXTURES / "nested_clash_goal.ec",
        history_file=FIXTURES / "nested_clash_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic="move=> [H [hb hc]].",
        expected_goal_identity=active_goal_hash_from_raw(NESTED_CLASH_GOAL),
    )
    run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )


def test_native_batch_fails_for_a_realizer_kind_the_companion_lacks() -> None:
    """A missing catalog line must not silently disable a feature."""

    request = _diagnostic_request(
        request_id="native-unknown-realizer-kind",
        context_file=FIXTURES / "nested_clash_goal.ec",
        history_file=FIXTURES / "nested_clash_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic="move=> [H [hb hc]].",
        expected_goal_identity=active_goal_hash_from_raw(NESTED_CLASH_GOAL),
        realizer_kinds=tuple(sorted((*ALL_REALIZER_KINDS, "retired_feature.kind"))),
    )
    with pytest.raises(
        RuntimeError, match="no native realizer for kind retired_feature.kind",
    ):
        run_native_semantic_batch(
            request,
            runtime_identity=discover_easycrypt_runtime_identity(),
            timeout=30,
        )


def test_native_semantic_adapter_exports_accepted_head_descriptor() -> None:
    context = FIXTURES / "true_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _request(
        request_id="native-accepted-descriptor",
        context_file=context,
        history_file=history,
        include_dirs=(),
        operation="apply",
        application_term="trueI",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    batch = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )
    result = batch.results[0]

    assert result.status == "accepted"
    assert result.descriptor["resolved_head"]["kind"] == "global"
    assert result.descriptor["resolved_head"]["identity"].endswith(".trueI")
    assert result.descriptor["arguments"] == []
    assert result.descriptor["residual_proof_premises"] == []
    assert result.descriptor["result"]["kind"] == "true"
    assert result.descriptor["can_concretize"] is True
    assert result.descriptor["result_convertible_to_current_goal"] is True


def test_native_descriptor_reports_nonconvertible_result_without_guessing() -> None:
    context = FIXTURES / "true_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _request(
        request_id="native-nonconvertible-result",
        context_file=context,
        history_file=history,
        include_dirs=(),
        operation="apply",
        application_term="native_adapter_false_certificate",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    batch = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )
    result = batch.results[0]

    assert result.status == "accepted"
    assert result.descriptor["result"]["kind"] == "false"
    assert result.descriptor["result_convertible_to_current_goal"] is False


def test_native_descriptor_preserves_module_slot_and_residual_proof_hole() -> None:
    context = FIXTURES / "proof_term_descriptor_goal.ec"
    history = FIXTURES / "proof_term_descriptor_history.ec"
    request = _request(
        request_id="native-module-proof-descriptor",
        context_file=context,
        history_file=history,
        include_dirs=(),
        operation="call",
        application_term=(
            "native_descriptor_certificate (<: NativeDescriptorImpl) _"
        ),
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    batch = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )
    result = batch.results[0]

    descriptor = result.descriptor
    assert descriptor["resolved_head"]["identity"].endswith(
        ".native_descriptor_certificate"
    )
    assert descriptor["explicit_hole_count"] == 1
    assert descriptor["implicit_argument_count"] == 0
    assert [item["actual"]["kind"] for item in descriptor["arguments"]] == [
        "module", "proof"
    ]
    assert descriptor["arguments"][0]["actual"]["identity"].endswith(
        ".NativeDescriptorImpl"
    )
    assert descriptor["arguments"][1]["actual"]["hole"] is True
    assert len(descriptor["residual_proof_premises"]) == 1
    premise = descriptor["residual_proof_premises"][0]["formula"]
    assert premise["kind"] == "bounded_hoare_function"
    assert premise["lossless"] is True
    assert premise["procedure"].endswith(".NativeDescriptorImpl./f")
    assert descriptor["result"]["procedure"] == premise["procedure"]


def test_native_descriptor_rejects_unconcretized_module_hole() -> None:
    context = FIXTURES / "proof_term_descriptor_goal.ec"
    history = FIXTURES / "proof_term_descriptor_history.ec"
    request = _request(
        request_id="native-module-hole-rejected",
        context_file=context,
        history_file=history,
        include_dirs=(),
        operation="call",
        application_term="native_descriptor_certificate _ _",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    batch = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )
    result = batch.results[0]

    assert result.status == "rejected"
    assert result.descriptor == {}
    assert result.structured_error["code"] == "cannot_infer_module"


@pytest.mark.parametrize(
    ("rejected_tactic", "candidate_application", "argument_kinds"),
    (
        (
            "call (native_descriptor_certificate "
            "(NativeDescriptorNest(NativeDescriptorImpl).O) _).",
            "native_descriptor_certificate "
            "(<: NativeDescriptorNest(NativeDescriptorImpl).O) _",
            ["module", "hole"],
        ),
        (
            "call (native_descriptor_certificate "
            "(NativeDescriptorNest(NativeDescriptorImpl).O)).",
            "native_descriptor_certificate "
            "(<: NativeDescriptorNest(NativeDescriptorImpl).O)",
            ["module"],
        ),
        (
            "call (native_descriptor_certificate "
            "NativeDescriptorNest(NativeDescriptorImpl).O).",
            "native_descriptor_certificate "
            "(<: NativeDescriptorNest(NativeDescriptorImpl).O)",
            ["module"],
        ),
    ),
)
def test_native_attempt_resolves_selected_first_module_argument_syntax(
    rejected_tactic: str,
    candidate_application: str,
    argument_kinds: list[str],
) -> None:
    context = FIXTURES / "proof_term_descriptor_goal.ec"
    history = FIXTURES / "proof_term_descriptor_history.ec"
    request = _diagnostic_request(
        request_id="native-module-syntax-" + hashlib.sha256(
            rejected_tactic.encode("utf-8")
        ).hexdigest()[:12],
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=rejected_tactic,
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["operation_family"] == "call"
    assert descriptor["exact_resource"] == "native_descriptor_certificate"
    assert descriptor["native_failure_kind"] == (
        "application_module_argument_syntax"
    )
    assert descriptor["argument_kinds"] == []
    assert descriptor["application_head"]["slots"][0]["kind"] == "module"
    assert _realized(descriptor, "intro_pattern_repair.nested_case") is None
    assert _realized(descriptor, "operation_binding_repair.module_argument_syntax") == {
        "source_operation": "call",
        "selected_resource": "native_descriptor_certificate",
        "module_argument_position": 1,
        "module_term_text": "NativeDescriptorNest(NativeDescriptorImpl).O",
        "candidate_application_term": candidate_application,
        "candidate_tactic": f"call ({candidate_application}).",
        "candidate_argument_kinds": argument_kinds,
        "failure_kind": "application_module_argument_syntax",
        "resolved_candidate_count": 1,
    }


@pytest.mark.parametrize(
    "rejected_tactic",
    (
        "call (native_descriptor_certificate "
        "NativeDescriptorNest (NativeDescriptorImpl).O).",
        "call (native_descriptor_certificate "
        "NativeDescriptorNest(NativeDescriptorImpl).O (* comment *) _).",
    ),
)
def test_native_module_syntax_repair_abstains_on_ambiguous_source(
    rejected_tactic: str,
) -> None:
    context = FIXTURES / "proof_term_descriptor_goal.ec"
    history = FIXTURES / "proof_term_descriptor_history.ec"
    request = _diagnostic_request(
        request_id="native-module-syntax-negative-" + hashlib.sha256(
            rejected_tactic.encode("utf-8")
        ).hexdigest()[:12],
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=rejected_tactic,
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "rejected"
    assert result.descriptor == {}


def test_native_module_syntax_repair_abstains_on_non_module_slot() -> None:
    context = FIXTURES / "proof_term_descriptor_goal.ec"
    history = FIXTURES / "proof_term_descriptor_history.ec"
    request = _diagnostic_request(
        request_id="native-module-syntax-non-module-slot",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="call (native_formula_head (NativeDescriptorImpl)).",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )
    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["native_failure_kind"] == (
        "call_applicability_failure"
    )
    assert _realized(result.descriptor, "operation_binding_repair.module_argument_syntax") is None


def test_native_descriptor_reports_easycrypt_inserted_implicit_arguments() -> None:
    context = FIXTURES / "proof_term_implicit_goal.ec"
    history = FIXTURES / "proof_term_implicit_history.ec"
    request = _request(
        request_id="native-implicit-descriptor",
        context_file=context,
        history_file=history,
        include_dirs=(),
        operation="apply",
        application_term="native_implicit_descriptor 1 H",
        expected_goal_identity=active_goal_hash_from_raw(IMPLICIT_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    batch = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )
    result = batch.results[0]

    descriptor = result.descriptor
    assert descriptor["input_mode"] == "implicit"
    assert len(descriptor["input_arguments"]) == 2
    assert descriptor["implicit_argument_count"] == 1
    assert [item["actual"]["kind"] for item in descriptor["arguments"]] == [
        "formula", "formula", "proof"
    ]
    assert [
        item["actual"]["formula"]["text"]
        for item in descriptor["arguments"][:2]
    ] == ["0", "1"]
    assert descriptor["residual_proof_premises"] == []


def test_native_batch_preserves_order_and_isolates_member_rejections() -> None:
    context = FIXTURES / "true_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = NativeSemanticBatchRequest(
        batch_id="native-mixed-batch",
        context_file=context,
        history_file=history,
        include_dirs=(),
        queries=(
            NativeSemanticQuery(
                request_id="accepted-first",
                query_kind="proof_term_elaboration",
                payload={"operation": "apply", "application_term": "trueI"},
            ),
            NativeSemanticQuery(
                request_id="rejected-second",
                query_kind="proof_term_elaboration",
                payload={"operation": "apply", "application_term": "trueI _"},
            ),
            NativeSemanticQuery(
                request_id="accepted-third",
                query_kind="proof_term_elaboration",
                payload={"operation": "exact", "application_term": "trueI"},
            ),
        ),
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )

    batch = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    )

    assert batch.batch_id == "native-mixed-batch"
    assert [item.request_id for item in batch.results] == [
        "accepted-first",
        "rejected-second",
        "accepted-third",
    ]
    assert [item.status for item in batch.results] == [
        "accepted", "rejected", "accepted"
    ]
    assert batch.results[1].structured_error == {
        "code": "not_functional",
        "message": "too many arguments",
    }
    assert batch.results[2].descriptor["resolved_head"]["identity"].endswith(
        ".trueI"
    )


def test_native_attempt_diagnostic_owns_parse_and_failure_kind() -> None:
    context = FIXTURES / "true_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _diagnostic_request(
        request_id="attempt-not-functional",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="apply (trueI _).",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["operation_family"] == "apply"
    assert result.descriptor["exact_resource"].endswith("trueI")
    assert result.descriptor["attempt_outcome"] == "rejected"
    assert result.descriptor["native_diagnostic_status"] == "blocker"
    assert result.descriptor["native_failure_kind"] == "not_functional"
    assert result.descriptor["application_head"]["resolved_head"][
        "identity"
    ].endswith(".trueI")


def test_native_tactic_prefix_diagnostic_reports_accepted_population() -> None:
    context = FIXTURES / "intro_pattern_goal.ec"
    history = FIXTURES / "intro_pattern_history.ec"
    rejected = "move=> H; rewrite H."
    request = _prefix_request(
        request_id="compound-prefix-native",
        context_file=context,
        history_file=history,
        rejected_tactic=rejected,
        candidate_prefixes=("move=> H.",),
        expected_goal_identity=active_goal_hash_from_raw(INTRO_PATTERN_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["rejected_tactic"] == rejected
    assert result.descriptor["candidate_prefixes"] == ["move=> H."]
    assert result.descriptor["accepted_prefixes"] == ["move=> H."]
    assert "selected_prefix" not in result.descriptor
    assert result.descriptor["native_failure_kind"]
    assert result.descriptor["native_error_message"]
    assert result.descriptor["boundary_failure_kind"]
    assert result.descriptor["boundary_error_message"]
    assert result.descriptor["goal_kind"] == "implication"


def test_native_tactic_prefix_diagnostic_reports_longest_accepted_prefix() -> None:
    context = FIXTURES / "compound_prefix_goal.ec"
    history = FIXTURES / "empty_history.ec"
    rejected = "move=> x _; rewrite /eps; smt()."
    prefixes = (
        "move=> x _.",
        "move=> x _; rewrite /eps.",
    )
    request = _prefix_request(
        request_id="compound-prefix-native-longest",
        context_file=context,
        history_file=history,
        rejected_tactic=rejected,
        candidate_prefixes=prefixes,
        expected_goal_identity=active_goal_hash_from_raw(
            COMPOUND_PREFIX_GOAL
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["candidate_prefixes"] == list(prefixes)
    assert result.descriptor["accepted_prefixes"] == list(prefixes)
    assert "cannot prove goal" in result.descriptor["native_error_message"]
    assert "cannot prove goal" in result.descriptor["boundary_error_message"]


@pytest.mark.parametrize(
    ("fixture", "history", "goal", "rejected", "prefixes", "accepted", "kind", "message"),
    (
        (
            "local_name_clash_goal.ec",
            "local_name_clash_history.ec",
            LOCAL_NAME_CLASH_GOAL,
            "move=> H; trivial.",
            ("move=> H.",),
            [],
            "local_declaration_error",
            "an hypothesis or variable named `H` already exists",
        ),
        (
            "local_name_clash_goal.ec",
            "local_name_clash_history.ec",
            LOCAL_NAME_CLASH_GOAL,
            "idtac; move=> H; trivial.",
            ("idtac.", "idtac; move=> H."),
            ["idtac."],
            "local_declaration_error",
            "an hypothesis or variable named `H` already exists",
        ),
        (
            # pose raises the clash inside EcLocation.LocError.
            "local_name_clash_goal.ec",
            "local_name_clash_history.ec",
            LOCAL_NAME_CLASH_GOAL,
            "idtac; pose H := 0; trivial.",
            ("idtac.", "idtac; pose H := 0."),
            ["idtac."],
            "local_declaration_error",
            "an hypothesis or variable named `H` already exists",
        ),
        (
            "clear_in_goal_goal.ec",
            "empty_history.ec",
            CLEAR_IN_GOAL_GOAL,
            "move=> _; trivial.",
            ("move=> _.",),
            [],
            "clear_error",
            "cannot clear _ that is/are used in the conclusion",
        ),
    ),
)
def test_native_tactic_prefix_diagnostic_reports_local_context_errors(
    fixture: str,
    history: str,
    goal: str,
    rejected: str,
    prefixes: tuple[str, ...],
    accepted: list[str],
    kind: str,
    message: str,
) -> None:
    """Name clashes and uncleared dependencies are tactic failures.

    EasyCrypt raises them outside TcError.  They used to escape the adapter
    and fail the whole native batch; they are now diagnosed with EasyCrypt's
    own message.
    """

    request = _prefix_request(
        request_id=f"compound-prefix-{kind}-{len(prefixes)}",
        context_file=FIXTURES / fixture,
        history_file=FIXTURES / history,
        rejected_tactic=rejected,
        candidate_prefixes=prefixes,
        expected_goal_identity=active_goal_hash_from_raw(goal),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["accepted_prefixes"] == accepted
    assert result.descriptor["native_failure_kind"] == kind
    assert result.descriptor["native_error_message"] == message
    assert result.descriptor["boundary_failure_kind"] == kind
    assert result.descriptor["boundary_error_message"] == message


@pytest.mark.parametrize(
    ("rejected", "message"),
    (
        (
            "idtac; have h : nosuchop = 0.",
            "unknown variable or constant: `nosuchop'",
        ),
        (
            "idtac; have h : x = true.",
            "operator `Top.Pervasive.=' cannot be applied to arguments of type:\n"
            "  [1]: int\n  [2]: bool\n"
            "its type is\n  'a -> 'a -> bool\n"
            "where the type parameters were inferred as:\n  'a = int\n"
            "its #2 argument is expected to have type\n  int\n"
            "but is applied to a value of type\n  bool",
        ),
    ),
)
def test_native_tactic_prefix_diagnostic_renders_typing_errors(
    rejected: str,
    message: str,
) -> None:
    """Typing errors carry EasyCrypt's message, not the OCaml constructor.

    They used to reach the agent as `EcLib.EcTyping.TyError(_, _, _)`.
    """

    request = _prefix_request(
        request_id="compound-prefix-typing-error",
        context_file=FIXTURES / "local_name_clash_goal.ec",
        history_file=FIXTURES / "local_name_clash_history.ec",
        rejected_tactic=rejected,
        candidate_prefixes=("idtac.",),
        expected_goal_identity=active_goal_hash_from_raw(LOCAL_NAME_CLASH_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["accepted_prefixes"] == ["idtac."]
    assert result.descriptor["native_failure_kind"] == "typing_error"
    assert result.descriptor["native_error_message"] == message


def _compound_prefix_result(
    request_id: str,
    rejected: str,
    prefixes: tuple[str, ...],
    *,
    fixture: str = "compound_prefix_goal.ec",
):
    request = _prefix_request(
        request_id=request_id,
        context_file=FIXTURES / fixture,
        history_file=FIXTURES / "empty_history.ec",
        rejected_tactic=rejected,
        candidate_prefixes=prefixes,
        expected_goal_identity=active_goal_hash_from_raw(
            COMPOUND_PREFIX_GOAL
        ),
    )
    return run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]


def test_native_tactic_prefix_keeps_only_easycrypt_tactic_separators() -> None:
    """``by`` takes every later ``;``: a cut inside its body is no prefix.

    Recorded failure: the boundary ``first by move=> t Ht.`` was reported
    with ``[by]: cannot close goals`` while EasyCrypt reported another error
    for the whole tactic.
    """

    rejected = "move=> x _; first by rewrite /eps; smt()."
    result = _compound_prefix_result(
        "compound-prefix-greedy-by",
        rejected,
        ("move=> x _.", "move=> x _; first by rewrite /eps."),
    )

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["candidate_prefixes"] == ["move=> x _."]
    assert descriptor["accepted_prefixes"] == ["move=> x _."]
    assert descriptor["boundary_tactic"] == "first by rewrite /eps; smt()."
    assert descriptor["boundary_error_message"] == (
        descriptor["native_error_message"]
    )


def test_native_tactic_prefix_without_a_separator_fails_closed() -> None:
    result = _compound_prefix_result(
        "compound-prefix-no-separator",
        "by move=> x _; smt().",
        ("by move=> x _.",),
    )

    assert result.status == "rejected"
    assert result.structured_error["code"] == "contract_error"


def test_native_tactic_prefix_rejects_a_multi_sentence_attempt() -> None:
    """The manager runs sentences one by one; one native action cannot."""

    result = _compound_prefix_result(
        "compound-prefix-multi-sentence",
        "move=> x _.\nsmt().",
        ("move=> x _.",),
    )

    assert result.status == "rejected"
    assert result.structured_error == {
        "code": "contract_error",
        "message": "request did not parse as one global action",
    }


def test_native_smt_resolves_its_hints_like_easycrypt() -> None:
    """``smt(L)`` gives L to the provers; an unknown L is EasyCrypt's error."""

    unknown = _compound_prefix_result(
        "compound-prefix-smt-unknown-hint",
        "move=> x _; smt(nosuchlemma).",
        ("move=> x _.",),
    )
    assert unknown.status == "accepted"
    assert unknown.descriptor["boundary_failure_kind"] == "scope_error"
    assert unknown.descriptor["boundary_error_message"] == (
        "cannot find lemma `nosuchlemma'"
    )

    hinted = _compound_prefix_result(
        "compound-prefix-smt-hint",
        "move=> x _; split; 2: smt(holds_all); rewrite nosuchlemma.",
        (
            "move=> x _.",
            "move=> x _; split.",
            "move=> x _; split; 2: smt(holds_all).",
        ),
    )
    assert hinted.status == "accepted"
    assert hinted.descriptor["accepted_prefixes"] == [
        "move=> x _.",
        "move=> x _; split.",
        "move=> x _; split; 2: smt(holds_all).",
    ]
    assert hinted.descriptor["boundary_tactic"] == "rewrite nosuchlemma."


@pytest.mark.parametrize(
    ("fixture", "smt_effect"),
    (
        # No prover left: EasyCrypt's smt fails, and so must the companion's.
        ("compound_prefix_no_z3_goal.ec", "rejected"),
        # A theory's prover settings end with the theory.
        ("compound_prefix_theory_prover_goal.ec", "accepted_changed"),
    ),
)
def test_native_smt_follows_the_files_prover_settings(
    fixture: str, smt_effect: str,
) -> None:
    result = _compound_prefix_result(
        "compound-prefix-prover-settings",
        "move=> x _; split; 1: smt(); rewrite nosuchlemma.",
        (
            "move=> x _.",
            "move=> x _; split.",
            "move=> x _; split; 1: smt().",
        ),
        fixture=fixture,
    )

    assert result.status == "accepted"
    assert result.descriptor["prefix_effects"] == [
        "accepted_changed", "accepted_changed", smt_effect,
    ]


def test_prefix_that_prints_the_same_goal_is_a_no_op() -> None:
    """``move=> x; move: x`` rebuilds the context but EasyCrypt prints the
    same goal, which the manager calls a no-op; so must the companion."""

    result = _compound_prefix_result(
        "compound-prefix-printed-no-op",
        "move=> x; move: x; rewrite nosuchlemma.",
        ("move=> x.", "move=> x; move: x."),
    )

    assert result.status == "accepted"
    assert result.descriptor["prefix_effects"] == [
        "accepted_changed", "accepted_no_progress",
    ]


def test_native_smt_runs_the_scope_provers() -> None:
    """``dft_prover_infos`` names no prover: smt used to prove nothing."""

    result = _compound_prefix_result(
        "compound-prefix-smt-provers",
        "move=> x _; split; 1: smt(); rewrite nosuchlemma.",
        (
            "move=> x _.",
            "move=> x _; split.",
            "move=> x _; split; 1: smt().",
        ),
    )

    assert result.status == "accepted"
    assert result.descriptor["prefix_effects"] == ["accepted_changed"] * 3
    assert result.descriptor["boundary_tactic"] == "rewrite nosuchlemma."


def test_native_no_progress_prefix_reuses_full_attempt_dispatch_for_suffix() -> None:
    context = FIXTURES / "real_relation_goal.ec"
    history = FIXTURES / "empty_history.ec"
    rejected = "idtac; transitivity 0%r."
    request = _prefix_request(
        request_id="compound-prefix-native-relation-handoff",
        context_file=context,
        history_file=history,
        rejected_tactic=rejected,
        candidate_prefixes=("idtac.",),
        expected_goal_identity=active_goal_hash_from_raw(REAL_RELATION_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["prefix_effects"] == ["accepted_no_progress"]
    assert descriptor["accepted_prefixes"] == ["idtac."]
    assert descriptor["boundary_tactic"] == "transitivity 0%r."
    boundary = descriptor["boundary_attempt"]
    assert boundary["operation_family"] == "transitivity"
    assert boundary["rejected_tactic"] == "transitivity 0%r."
    assert _realized(boundary, "relation_bridge_realization.bridge")["relation_family"] == "real_le"
    assert _realized(boundary, "relation_bridge_realization.bridge")["candidate_tactic"] == (
        "apply (ler_trans 0%r); first last."
    )


def test_native_state_changing_prefix_diagnoses_suffix_in_boundary_state() -> None:
    context = FIXTURES / "local_head_goal.ec"
    history = FIXTURES / "empty_history.ec"
    rejected = "move=> H; exact (H true)."
    request = _prefix_request(
        request_id="compound-prefix-native-changed-handoff",
        context_file=context,
        history_file=history,
        rejected_tactic=rejected,
        candidate_prefixes=("move=> H.",),
        expected_goal_identity=active_goal_hash_from_raw(
            LOCAL_HEAD_INITIAL_GOAL
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["prefix_effects"] == ["accepted_changed"]
    assert descriptor["accepted_prefixes"] == ["move=> H."]
    assert descriptor["boundary_tactic"] == "exact (H true)."
    boundary = descriptor["boundary_attempt"]
    assert boundary["operation_family"] == "exact"
    assert boundary["rejected_tactic"] == "exact (H true)."
    assert boundary["exact_resource"] == "H"
    assert boundary["application_head"]["resolved_head"] == {
        "kind": "local",
        "identity": "H",
        "type_arguments": [],
    }
    assert boundary["native_failure_kind"] in {
        "not_functional", "wrong_argument_kind", "native_user_error"
    }


def test_native_tactic_prefix_localizes_full_parse_error_to_exact_suffix() -> None:
    context = FIXTURES / "intro_pattern_goal.ec"
    history = FIXTURES / "intro_pattern_history.ec"
    request = _prefix_request(
        request_id="compound-prefix-parse-error",
        context_file=context,
        history_file=history,
        rejected_tactic="move=> H; this-is-not-a-tactic.",
        candidate_prefixes=("move=> H.",),
        expected_goal_identity=active_goal_hash_from_raw(INTRO_PATTERN_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["prefix_effects"] == ["accepted_changed"]
    assert descriptor["accepted_prefixes"] == ["move=> H."]
    assert descriptor["boundary_tactic"] == "this-is-not-a-tactic."
    assert descriptor["boundary_attempt"] is None
    assert descriptor["native_failure_kind"] == "parse_error"
    assert descriptor["boundary_failure_kind"] == "parse_error"


def test_native_attempt_identifies_unique_eager_while_dialect_repair() -> None:
    context = FIXTURES / "eager_while_goal.ec"
    history = FIXTURES / "eager_while_history.ec"
    tactic = (
        "eager while (H : x <- 0; ~ x <- 0; : true ==> true)."
    )
    request = _diagnostic_request(
        request_id="attempt-eager-while-dialect",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(EAGER_WHILE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["operation_family"] == "eager"
    assert descriptor["goal_kind"] == "equiv_statement"
    assert descriptor["native_failure_kind"] == "eager_while_dialect_mismatch"
    assert _realized(descriptor, "tactic_dialect_repair.eager_while") == {
        "source_operation": "eager",
        "eager_subform": "while",
        "attempted_shape": "explicit_statement_contract",
        "failure_kind": "eager_while_dialect_mismatch",
        "candidates": [{
            "invariant_text": "true",
            "candidate_tactic": "eager while (true).",
        }],
    }


def test_native_attempt_exposes_all_checked_submitted_eager_invariants() -> None:
    context = FIXTURES / "eager_while_goal.ec"
    history = FIXTURES / "eager_while_history.ec"
    tactic = "eager while (H : x <- 0; ~ x <- 0; : true ==> ={x})."
    request = _diagnostic_request(
        request_id="attempt-eager-while-choice",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(EAGER_WHILE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert _realized(result.descriptor, "tactic_dialect_repair.eager_while")["candidates"] == [
        {
            "invariant_text": "true",
            "candidate_tactic": "eager while (true).",
        },
        {
            "invariant_text": "={x}",
            "candidate_tactic": "eager while (={x}).",
        },
    ]


def test_native_attempt_identifies_eager_while_guard_mismatch() -> None:
    context = FIXTURES / "eager_while_guard_goal.ec"
    history = FIXTURES / "eager_while_history.ec"
    request = _diagnostic_request(
        request_id="attempt-eager-while-guard",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="eager while (true).",
        expected_goal_identity=active_goal_hash_from_raw(
            EAGER_WHILE_GUARD_GOAL
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["native_failure_kind"] == "eager_while_guard_mismatch"
    assert "both while guards" in descriptor["native_error_message"]
    assert _realized(descriptor, "tactic_dialect_repair.eager_while") == {
        "source_operation": "eager",
        "eager_subform": "while",
        "attempted_shape": "invariant",
        "failure_kind": "eager_while_guard_mismatch",
        "candidates": [],
    }


@pytest.mark.parametrize(
    "rejected_tactic",
    ("eager while (nosuchop).", "eager while (x{1} = true)."),
)
def test_native_eager_while_guard_abstains_on_ill_typed_invariant(
    rejected_tactic: str,
) -> None:
    """The guard recognizer runs the agent's tactic itself.

    An invariant that does not type raises TyError, not TcError.  It used to
    escape the recognizer and fail the whole batch.
    """

    request = _diagnostic_request(
        request_id="attempt-eager-while-ill-typed",
        context_file=FIXTURES / "eager_while_guard_goal.ec",
        history_file=FIXTURES / "eager_while_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic=rejected_tactic,
        expected_goal_identity=active_goal_hash_from_raw(
            EAGER_WHILE_GUARD_GOAL
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "rejected"
    assert result.descriptor == {}
    assert result.structured_error["code"] == "unsupported_attempt_shape"


def test_native_eager_while_dialect_abstains_on_non_phl_goal() -> None:
    context = FIXTURES / "true_goal.ec"
    request = _diagnostic_request(
        request_id="attempt-eager-while-on-formula",
        context_file=context,
        history_file=FIXTURES / "empty_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic=(
            "eager while (H : x <- 0; ~ x <- 0; : true ==> true)."
        ),
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "rejected"
    assert result.descriptor == {}
    assert result.structured_error["code"] == "parse_error"


@pytest.mark.parametrize(
    ("tactic", "operation", "failure_kind", "intermediate"),
    (
        (
            "transitivity 0%r.",
            "transitivity",
            "formula_transitivity_surface_mismatch",
            "0%r",
        ),
        (
            "change 0%r <= y.",
            "change",
            "change_target_not_convertible",
            "0%r",
        ),
    ),
)
def test_native_attempt_identifies_real_le_relation_realization(
    tactic: str,
    operation: str,
    failure_kind: str,
    intermediate: str,
) -> None:
    context = FIXTURES / "real_relation_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _diagnostic_request(
        request_id=f"attempt-real-bridge-{operation}",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(REAL_RELATION_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["operation_family"] == operation
    assert descriptor["native_failure_kind"] == failure_kind
    assert descriptor["application_head"] is None
    assert descriptor["proof_term"] is None
    bridge = _realized(descriptor, "relation_bridge_realization.bridge")
    assert bridge["source_operation"] == operation
    assert bridge["relation_family"] == "real_le"
    assert bridge["intermediate_text"] == intermediate
    assert bridge["intermediate_type"] == "real"
    assert bridge["candidate_tactic"] == (
        f"apply (ler_trans {intermediate}); first last."
    )
    assert bridge["failure_kind"] == failure_kind
    if operation == "change":
        assert bridge["source_target_present"] is True
        assert bridge["source_target_convertible_to_current_goal"] is False
        assert bridge[
            "source_target_right_convertible_to_current_right"
        ] is True
    else:
        assert bridge["source_target_present"] is False


def test_native_attempt_runs_only_requested_realizers() -> None:
    """An unrequested realizer does no work and claims nothing.

    The parsed rewrite keeps its native blocker under EasyCrypt's own error
    code; the unparsable transitivity, which only a realizer can describe,
    stays a parse error.
    """

    rewrite = run_native_semantic_batch(
        _diagnostic_request(
            request_id="native-pure-tail-unrequested",
            context_file=FIXTURES / "pure_tail_map_goal.ec",
            history_file=FIXTURES / "pure_tail_map_history.ec",
            query_kind="attempt_diagnostic",
            rejected_tactic="rewrite get_setE.",
            expected_goal_identity=active_goal_hash_from_raw(
                PURE_TAIL_MAP_GOAL
            ),
            realizer_kinds=("relation_bridge_realization.bridge",),
        ),
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]
    assert rewrite.status == "accepted"
    assert rewrite.descriptor["native_diagnostic_status"] == "blocker"
    assert rewrite.descriptor["realization"] is None
    assert rewrite.descriptor["native_failure_kind"] not in {
        "", "rewrite_target_mismatch",
    }

    transitivity = run_native_semantic_batch(
        _diagnostic_request(
            request_id="attempt-real-bridge-unrequested",
            context_file=FIXTURES / "real_relation_goal.ec",
            history_file=FIXTURES / "empty_history.ec",
            query_kind="attempt_diagnostic",
            rejected_tactic="transitivity 0%r.",
            expected_goal_identity=active_goal_hash_from_raw(
                REAL_RELATION_GOAL
            ),
            realizer_kinds=("pure_tail_recovery.rewrite_target",),
        ),
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]
    assert transitivity.status == "rejected"
    assert transitivity.structured_error["code"] == "parse_error"


def test_native_attempt_identifies_checked_int_le_relation_realization() -> None:
    context = FIXTURES / "int_relation_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _diagnostic_request(
        request_id="attempt-int-bridge-transitivity",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="transitivity 0.",
        expected_goal_identity=active_goal_hash_from_raw(INT_RELATION_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    bridge = _realized(result.descriptor, "relation_bridge_realization.bridge")
    assert bridge["source_operation"] == "transitivity"
    assert bridge["relation_family"] == "int_le"
    assert bridge["intermediate_text"] == "0"
    assert bridge["intermediate_type"] == "int"
    assert bridge["candidate_tactic"] == (
        "apply (Int.lez_trans 0); first last."
    )


def test_native_attempt_exposes_all_checked_real_lt_bridge_choices() -> None:
    context = FIXTURES / "real_strict_relation_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _diagnostic_request(
        request_id="attempt-real-strict-bridge-choice",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="transitivity 0%r.",
        expected_goal_identity=active_goal_hash_from_raw(
            REAL_STRICT_RELATION_GOAL
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert _realized(descriptor, "relation_bridge_realization.bridge") is None
    choice = _realized(descriptor, "relation_bridge_realization.choice")
    assert choice == {
        "source_operation": "transitivity",
        "relation_family": "real_lt",
        "goal_left_text": "x",
        "intermediate_text": "0%r",
        "goal_right_text": "y",
        "intermediate_type": "real",
        "failure_kind": "formula_transitivity_surface_mismatch",
        "choices": [
            {
                "certificate_family": "ler_lt_trans",
                "left_relation": "<=",
                "right_relation": "<",
                "candidate_tactic": (
                    "apply (ler_lt_trans 0%r); first last."
                ),
            },
            {
                "certificate_family": "ltr_le_trans",
                "left_relation": "<",
                "right_relation": "<=",
                "candidate_tactic": (
                    "apply (ltr_le_trans 0%r); first last."
                ),
            },
            {
                "certificate_family": "ltr_trans",
                "left_relation": "<",
                "right_relation": "<",
                "candidate_tactic": "apply (ltr_trans 0%r); first last.",
            },
        ],
    }


def test_native_attempt_identifies_phl_function_statement_boundary() -> None:
    context = FIXTURES / "equiv_statement_goal.ec"
    history = FIXTURES / "proc_history.ec"
    tactic = (
        "transitivity NativeStateCallee.bump "
        "(={arg} ==> ={res}) (={arg} ==> ={res})."
    )
    request = _diagnostic_request(
        request_id="attempt-phl-function-on-statement",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(EQUIV_STATEMENT_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["operation_family"] == "transitivity"
    assert descriptor["goal_kind"] == "equiv_statement"
    assert descriptor["native_failure_kind"] == (
        "phl_transitivity_boundary_mismatch"
    )
    assert _realized(descriptor, "relation_bridge_realization.bridge") is None
    assert _realized(descriptor, "relation_bridge_realization.choice") is None
    assert _realized(descriptor, "phl_transitivity_boundary_repair.boundary") == {
        "source_operation": "transitivity",
        "attempted_form": "function",
        "current_goal_form": "statement",
        "side": "",
        "failure_kind": "phl_transitivity_boundary_mismatch",
    }


def test_native_attempt_identifies_phl_statement_function_boundary() -> None:
    context = FIXTURES / "equiv_statement_goal.ec"
    history = FIXTURES / "empty_history.ec"
    tactic = (
        "transitivity{1} { y <@ NativeStateCallee.bump(x); } "
        "(={arg} ==> ={res}) (={arg} ==> ={res})."
    )
    request = _diagnostic_request(
        request_id="attempt-phl-statement-on-function",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(
            EQUIV_FUNCTION_GOAL_NATIVE
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["goal_kind"] == "equiv_function"
    assert descriptor["side"] == "left"
    assert _realized(descriptor, "phl_transitivity_boundary_repair.boundary") == {
        "source_operation": "transitivity",
        "attempted_form": "statement",
        "current_goal_form": "function",
        "side": "left",
        "failure_kind": "phl_transitivity_boundary_mismatch",
    }


def test_native_attempt_preserves_right_side_for_phl_statement_form() -> None:
    context = FIXTURES / "equiv_statement_goal.ec"
    history = FIXTURES / "empty_history.ec"
    tactic = (
        "transitivity{2} { y <@ NativeStateCallee.bump(x); } "
        "(={arg} ==> ={res}) (={arg} ==> ={res})."
    )
    request = _diagnostic_request(
        request_id="attempt-phl-statement-right-on-function",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(
            EQUIV_FUNCTION_GOAL_NATIVE
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["side"] == "right"
    assert _realized(result.descriptor, "phl_transitivity_boundary_repair.boundary")["side"] == "right"


@pytest.mark.parametrize(
    ("tactic", "history", "goal"),
    (
        (
            "transitivity NativeStateCallee.bump "
            "(={arg} ==> ={res}) (={arg} ==> ={res}).",
            "empty_history.ec",
            EQUIV_FUNCTION_GOAL_NATIVE,
        ),
        (
            "transitivity{1} { y <@ NativeStateCallee.bump(x); } "
            "(={arg} ==> ={res}) (={arg} ==> ={res}).",
            "proc_history.ec",
            EQUIV_STATEMENT_GOAL,
        ),
    ),
)
def test_native_phl_same_form_does_not_emit_boundary_descriptor(
    tactic: str,
    history: str,
    goal: str,
) -> None:
    context = FIXTURES / "equiv_statement_goal.ec"
    request = _diagnostic_request(
        request_id="attempt-phl-same-form-" + hashlib.sha256(
            tactic.encode("utf-8")
        ).hexdigest()[:8],
        context_file=context,
        history_file=FIXTURES / history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(goal),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    if result.status == "rejected":
        assert result.descriptor == {}
    else:
        assert _realized(result.descriptor, "phl_transitivity_boundary_repair.boundary") is None


def test_native_phl_transitivity_abstains_on_non_phl_goal() -> None:
    context = FIXTURES / "true_goal.ec"
    tactic = (
        "transitivity NativeStateCallee.bump "
        "(={arg} ==> ={res}) (={arg} ==> ={res})."
    )
    request = _diagnostic_request(
        request_id="attempt-phl-on-formula-goal",
        context_file=context,
        history_file=FIXTURES / "empty_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "rejected"
    assert result.descriptor == {}
    assert result.structured_error


@pytest.mark.parametrize(
    "tactic",
    (
        "change (0%r < y).",
        "change (0%r <= x).",
        "transitivity true.",
    ),
)
def test_native_relation_realization_abstains_outside_registered_real_le_row(
    tactic: str,
) -> None:
    context = FIXTURES / "real_relation_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _diagnostic_request(
        request_id="attempt-real-bridge-abstain-" + hashlib.sha256(
            tactic.encode("utf-8")
        ).hexdigest()[:8],
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(REAL_RELATION_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    if result.status == "accepted":
        assert _realized(result.descriptor, "relation_bridge_realization.bridge") is None
        assert _realized(result.descriptor, "relation_bridge_realization.choice") is None
    else:
        assert result.structured_error


def test_native_no_progress_can_retain_a_typed_execution_blocker() -> None:
    context = FIXTURES / "true_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _diagnostic_request(
        request_id="attempt-no-progress-native-blocker",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="apply (trueI _).",
        observed_outcome_kind="no_progress",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["attempt_outcome"] == "no_progress"
    assert descriptor["native_diagnostic_status"] == "blocker"
    assert descriptor["native_failure_kind"] == "not_functional"
    assert descriptor["native_error_message"] == "too many arguments"
    assert descriptor["application_head"]["resolved_head"]["identity"].endswith(
        ".trueI"
    )


def test_native_attempt_head_survives_unconcretized_module_and_proof_slots() -> None:
    context = FIXTURES / "proof_term_descriptor_goal.ec"
    history = FIXTURES / "proof_term_descriptor_history.ec"
    request = _diagnostic_request(
        request_id="attempt-head-module-proof",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="apply native_descriptor_certificate.",
        observed_outcome_kind="no_progress",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["attempt_outcome"] == "no_progress"
    assert descriptor["native_diagnostic_status"] == "blocker"
    assert descriptor["native_failure_kind"] == "cannot_infer_module"
    assert descriptor["proof_term"] is not None
    head = descriptor["application_head"]
    assert head["resolved_head"]["identity"].endswith(
        ".native_descriptor_certificate"
    )
    assert [slot["kind"] for slot in head["slots"]] == ["module", "proof"]
    assert head["slots"][0]["type"] == "NativeDescriptorOracle"
    assert (
        head["slots"][1].get("type")
        or head["slots"][1].get("formula", {}).get("type")
    ) == "bool"


def test_native_attempt_head_preserves_formula_and_proof_slots() -> None:
    context = FIXTURES / "proof_term_descriptor_goal.ec"
    history = FIXTURES / "proof_term_descriptor_history.ec"
    request = _diagnostic_request(
        request_id="attempt-head-formula-proof",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="apply native_formula_head.",
        observed_outcome_kind="no_progress",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["attempt_outcome"] == "no_progress"
    assert result.descriptor["native_diagnostic_status"] == "no_blocker"
    assert result.descriptor["native_failure_kind"] == ""
    head = result.descriptor["application_head"]
    assert head["resolved_head"]["identity"].endswith(".native_formula_head")
    assert [slot["kind"] for slot in head["slots"]] == ["formula", "proof"]
    assert head["slots"][0]["type"] == "bool"
    assert head["slots"][1]["formula"]["kind"] == "formula"
    assert head["slots"][1]["formula"]["text"] == "b"


def test_native_attempt_head_resolves_local_hypothesis() -> None:
    context = FIXTURES / "local_head_goal.ec"
    history = FIXTURES / "local_head_history.ec"
    request = _diagnostic_request(
        request_id="attempt-local-head",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="apply H.",
        observed_outcome_kind="no_progress",
        expected_goal_identity=active_goal_hash_from_raw(LOCAL_HEAD_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    head = result.descriptor["application_head"]
    assert head["resolved_head"] == {
        "kind": "local",
        "identity": "H",
        "type_arguments": [],
    }
    assert head["slots"] == []
    assert head["result"]["kind"] == "true"


def test_native_attempt_lookup_failure_never_fabricates_head_shape() -> None:
    context = FIXTURES / "true_goal.ec"
    history = FIXTURES / "empty_history.ec"
    request = _diagnostic_request(
        request_id="attempt-missing-head",
        context_file=context,
        history_file=history,
        query_kind="attempt_diagnostic",
        rejected_tactic="apply DoesNotExist.",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["application_head"] is None
    assert result.descriptor["native_diagnostic_status"] == "blocker"
    assert result.descriptor["native_failure_kind"] in {
        "native_user_error",
        "proof_term_lookup_failure",
        "proof_term_native_user_error",
    }


def test_native_companion_frame_ignores_unframed_easycrypt_output() -> None:
    value = parse_companion_result_frame(
        "* In [theories]:\nprinted declaration\n"
        + NATIVE_SEMANTIC_FRAME_PREFIX
        + '{"status":"accepted"}\n',
        prefix=NATIVE_SEMANTIC_FRAME_PREFIX,
    )

    assert value == {"status": "accepted"}


@pytest.mark.parametrize(
    "stdout",
    [
        "ordinary EasyCrypt output only\n",
        NATIVE_SEMANTIC_FRAME_PREFIX + "{}\n"
        + NATIVE_SEMANTIC_FRAME_PREFIX + "{}\n",
    ],
)
def test_native_companion_frame_requires_one_authoritative_occurrence(
    stdout: str,
) -> None:
    with pytest.raises(RuntimeError, match="exactly one result frame"):
        parse_companion_result_frame(
            stdout,
            prefix=NATIVE_SEMANTIC_FRAME_PREFIX,
        )


NAMESPACE_GOAL = """Current goal

Type variables: <none>

x: real
y: real
z: real
hxy: x <= y
hyz: y <= z
------------------------------------------------------------------------
x <= z
"""


def _namespace_spelling_payload(written_name: str, arguments: str) -> dict:
    return {
        "operation": "apply",
        "arguments": arguments,
        "written_name": written_name,
    }


def _namespace_spelling_request(
    *,
    request_id: str,
    written_name: str,
    arguments: str,
    fixture: str = "namespace",
    goal: str = NAMESPACE_GOAL,
    history_name: str | None = None,
) -> NativeSemanticBatchRequest:
    context = FIXTURES / f"{fixture}_goal.ec"
    history = FIXTURES / (history_name or f"{fixture}_history.ec")
    return NativeSemanticBatchRequest(
        batch_id=f"batch-{request_id}",
        context_file=context,
        history_file=history,
        include_dirs=(),
        queries=(NativeSemanticQuery(
            request_id=request_id,
            query_kind="namespace_spelling_set",
            payload=_namespace_spelling_payload(written_name, arguments),
        ),),
        expected_goal_identity=active_goal_hash_from_raw(goal),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )


@pytest.mark.parametrize(
    "written_name",
    ("ler_trans", "RealOrder.ler_trans", "Wrong.ler_trans"),
)
def test_native_namespace_spelling_set_finds_unimported_theory_member(
    written_name: str,
) -> None:
    # StdOrder is required but not imported: EasyCrypt enumerates every
    # loaded same-basename lemma and only the real-typed one fits the goal.
    result = run_native_semantic_batch(
        _namespace_spelling_request(
            request_id="native-namespace-" + written_name.replace(".", "-"),
            written_name=written_name,
            arguments="y",
        ),
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    descriptor = result.descriptor
    assert descriptor["written_name_resolves"] is False
    assert descriptor["population_complete"] is True
    spellings = descriptor["spellings"]
    assert descriptor["population_count"] == len(spellings) >= 2
    assert all(
        item["candidate_head"].rsplit(".", 1)[-1] == "ler_trans"
        for item in spellings
    )
    accepted = [
        item for item in spellings
        if item["tactic_effect"] == "accepted_changed"
    ]
    assert [item["candidate_head"] for item in accepted] == [
        "StdOrder.RealOrder.ler_trans"
    ]
    assert accepted[0]["candidate_tactic"] == (
        "apply (StdOrder.RealOrder.ler_trans y)."
    )
    by_head = {item["candidate_head"]: item for item in spellings}
    assert by_head["StdOrder.IntOrder.ler_trans"]["tactic_effect"] == "rejected"


@pytest.mark.parametrize("written_name", ("hxy", "native_namespace_helper"))
def test_native_namespace_spelling_set_ignores_names_that_resolve(
    written_name: str,
) -> None:
    result = run_native_semantic_batch(
        _namespace_spelling_request(
            request_id="native-namespace-resolves-" + written_name,
            written_name=written_name,
            arguments="",
        ),
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["written_name_resolves"] is True
    assert result.descriptor["population_count"] == 0
    assert result.descriptor["spellings"] == []


def _namespace_spelling_descriptor(**overrides) -> dict:
    value = {
        "operation": "apply",
        "arguments": "y",
        "written_name": "ler_trans",
        "written_name_resolves": False,
        "population_count": 2,
        "population_complete": True,
        "spellings": [
            {
                "candidate_head": "StdOrder.IntOrder.ler_trans",
                "resolved_identity": "StdOrder.IntOrder.ler_trans",
                "application_term": "StdOrder.IntOrder.ler_trans y",
                "candidate_tactic": "apply (StdOrder.IntOrder.ler_trans y).",
                "tactic_effect": "rejected",
            },
            {
                "candidate_head": "StdOrder.RealOrder.ler_trans",
                "resolved_identity": "StdOrder.RealOrder.ler_trans",
                "application_term": "StdOrder.RealOrder.ler_trans y",
                "candidate_tactic": "apply (StdOrder.RealOrder.ler_trans y).",
                "tactic_effect": "accepted_changed",
            },
        ],
    }
    value.update(overrides)
    return value


def test_namespace_spelling_set_payload_and_descriptor_round_trip() -> None:
    from core.easycrypt.native_semantics import (
        validate_namespace_spelling_set_descriptor,
        validate_native_query_payload,
    )
    from workflow.proof_state_compiler.input_gateway import (
        _native_namespace_spelling_set_descriptor,
    )

    payload = _namespace_spelling_payload("ler_trans", "y")
    validate_native_query_payload("namespace_spelling_set", payload)
    query = NativeSemanticQuery(
        request_id="round-trip",
        query_kind="namespace_spelling_set",
        payload=payload,
    )
    value = _namespace_spelling_descriptor()
    validate_namespace_spelling_set_descriptor(value, query=query)
    typed = _native_namespace_spelling_set_descriptor(value)
    assert typed.to_payload() == value

    first, second = value["spellings"]
    invalid = (
        # A complete population must carry every verdict.
        _namespace_spelling_descriptor(population_count=3),
        # An over-bound population must carry none.
        _namespace_spelling_descriptor(
            population_count=17, population_complete=False
        ),
        # A written name that resolves carries no population.
        _namespace_spelling_descriptor(written_name_resolves=True),
        # A spelling must keep the written basename and the agent's tactic.
        _namespace_spelling_descriptor(spellings=[
            first,
            {**second, "resolved_identity": "StdOrder.RealOrder.ler_add"},
        ]),
        _namespace_spelling_descriptor(spellings=[
            first,
            {**second, "candidate_tactic": "apply (StdOrder.RealOrder.ler_trans z)."},
        ]),
        # One declaration is reported once, in canonical order.
        _namespace_spelling_descriptor(spellings=[
            first,
            {**second, "resolved_identity": first["resolved_identity"]},
        ]),
        _namespace_spelling_descriptor(spellings=[second, first]),
    )
    for bad in invalid:
        with pytest.raises(RuntimeError):
            validate_namespace_spelling_set_descriptor(bad, query=query)
    with pytest.raises(ValueError):
        validate_native_query_payload(
            "namespace_spelling_set",
            {**payload, "candidate_heads": ["StdOrder.RealOrder.ler_trans"]},
        )


NAMESPACE_SHADOW_GOAL = """Current goal

Type variables: <none>

x: real
y: real
z: real
ler_trans: x <= y
hyz: y <= z
------------------------------------------------------------------------
x <= z
"""


def test_native_namespace_spelling_never_uses_a_hypothesis_name() -> None:
    # `RealOrder` is imported, so bare `ler_trans` would name the lemma, but
    # the goal has a hypothesis `ler_trans`, which a proof-term head resolves
    # first. The spelling must stay qualified.
    result = run_native_semantic_batch(
        _namespace_spelling_request(
            request_id="native-namespace-shadow",
            written_name="Wrong.ler_trans",
            arguments="y",
            fixture="namespace_shadow",
            goal=NAMESPACE_SHADOW_GOAL,
        ),
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    spellings = result.descriptor["spellings"]
    assert "ler_trans" not in {item["candidate_head"] for item in spellings}
    accepted = [
        item for item in spellings
        if item["tactic_effect"] == "accepted_changed"
    ]
    assert [item["candidate_head"] for item in accepted] == [
        "RealOrder.ler_trans"
    ]
    assert accepted[0]["resolved_identity"].endswith("RealOrder.ler_trans")


def test_native_namespace_spelling_set_reports_overflow_without_verdicts(
) -> None:
    result = run_native_semantic_batch(
        _namespace_spelling_request(
            request_id="native-namespace-overflow",
            written_name="Wrong.many_same",
            arguments="",
            fixture="namespace_bound",
            goal=TRUE_GOAL,
            history_name="empty_history.ec",
        ),
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["population_count"] == 17
    assert result.descriptor["population_complete"] is False
    assert result.descriptor["spellings"] == []


LOSSLESS_PREMISE_GOAL = (
    "Current goal\n\nType variables: <none>\n\n"
    "O : NativeLosslessOracle{-A}\n"
    "------------------------------------------------------------------------\n"
    "islossless O.f => islossless A(O).run\n"
)
LOSSLESS_INTRODUCED_GOAL = (
    "Current goal\n\nType variables: <none>\n\n"
    "O : NativeLosslessOracle{-A}\nO_ll: islossless O.f\n"
    "------------------------------------------------------------------------\n"
    "pre = true\n\n    A(O).run \n    [=] 1%r\n\npost = true\n"
)


@pytest.mark.parametrize(
    ("history", "goal", "expected"),
    (
        # The goal still carries the premise: `apply` must match before the
        # premise is consumed.
        ("empty_history.ec", LOSSLESS_PREMISE_GOAL, "native_A_ll (<: O)"),
        # The premise was introduced: the premise becomes a hole.
        (
            "lossless_premise_history.ec",
            LOSSLESS_INTRODUCED_GOAL,
            "native_A_ll (<: O) _",
        ),
    ),
)
def test_native_selected_binding_set_checks_every_premise_depth(
    history: str,
    goal: str,
    expected: str,
) -> None:
    context = FIXTURES / "lossless_premise_goal.ec"
    history_file = FIXTURES / history
    request = NativeSemanticBatchRequest(
        batch_id="batch-native-binding-depth-" + history.split("_")[0],
        context_file=context,
        history_file=history_file,
        include_dirs=(),
        queries=(NativeSemanticQuery(
            request_id="native-binding-depth-" + history.split("_")[0],
            query_kind="selected_application_binding_set",
            payload={
                "operation": "apply",
                "selected_resource": "native_A_ll",
                # `O` is a lemma parameter: a goal module binder.
                "module_candidates": ["A", "O"],
            },
        ),),
        expected_goal_identity=active_goal_hash_from_raw(goal),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history_file),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["population_complete"] is True
    assert [
        item["application_term"]
        for item in result.descriptor["checked_completions"]
    ] == [expected]


def test_native_attempt_diagnostic_reports_typing_errors_as_blockers() -> None:
    # A hypothesis name in a module slot raises EcTyping.TyError, which must
    # be one member's typed blocker rather than a failed batch.
    request = _diagnostic_request(
        request_id="native-attempt-typing-error",
        context_file=FIXTURES / "lossless_premise_goal.ec",
        history_file=FIXTURES / "lossless_premise_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic="apply (native_A_ll O_ll).",
        expected_goal_identity=active_goal_hash_from_raw(
            LOSSLESS_INTRODUCED_GOAL
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["native_diagnostic_status"] == "blocker"
    assert result.descriptor["native_failure_kind"] == "typing_error"


@pytest.mark.parametrize(
    ("tactic", "failure_kind", "expected"),
    (
        # `NativeKindO1` is formula syntax EasyCrypt accepts as a module;
        # only `m`, where a memory is required, is rejected for its kind.
        (
            "apply (native_kind_mem NativeKindO1 m).",
            "wrong_argument_kind",
            [False, True],
        ),
        # A kind error inside a nested proof term marks no top-level input.
        (
            "apply (native_kind_nest (native_kind_mem NativeKindO1 m)).",
            "wrong_argument_kind",
            [False],
        ),
        # No product is left for the second argument.
        (
            "apply (native_kind_nest trueI trueI).",
            "not_functional",
            [False, True],
        ),
        # EasyCrypt unfolds `native_unfold_q` to accept `2`; the head lists
        # only `x`, so it reports that the result unfolds to more slots.
        (
            "apply (native_unfold_lq 1 2 3).",
            "not_functional",
            [False, False, True],
        ),
    ),
)
def test_native_attempt_marks_only_the_argument_easycrypt_rejected(
    tactic: str,
    failure_kind: str,
    expected: list[bool],
) -> None:
    request = _diagnostic_request(
        request_id="native-attempt-kind-rejected",
        context_file=FIXTURES / "argument_kind_goal.ec",
        history_file=FIXTURES / "empty_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic=tactic,
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    assert result.descriptor["native_failure_kind"] == failure_kind
    head = result.descriptor["application_head"]
    assert [item["rejected"] for item in head["input_arguments"]] == expected
    assert head["implicits_enabled"] is False
    assert head["unfolds_to_more_slots"] is ("native_unfold_lq" in tactic)


IMPLICIT_ARGUMENTS_GOAL = (
    "Current goal\n\nType variables: <none>\n\ny: int\n"
    "------------------------------------------------------------------------\n"
    "0 <= y => y <= y\n"
)


def test_native_attempt_head_reports_enabled_implicit_arguments() -> None:
    # With `pragma +implicits` EasyCrypt infers `x` and the written `y` lands
    # in the premise slot, so written positions are not slot positions.
    request = _diagnostic_request(
        request_id="native-attempt-implicits",
        context_file=FIXTURES / "implicit_arguments_goal.ec",
        history_file=FIXTURES / "empty_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic="apply (native_implicit_le y).",
        expected_goal_identity=active_goal_hash_from_raw(
            IMPLICIT_ARGUMENTS_GOAL
        ),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "accepted"
    head = result.descriptor["application_head"]
    assert head["input_mode"] == "implicit"
    assert head["implicits_enabled"] is True


MODULE_BOUNDARY_GOAL = (
    "Current goal\n\nType variables: <none>\n\n"
    "------------------------------------------------------------------------\n"
    "forall (O <: NativeBoundaryOracle),\n"
    "  islossless NativeBoundaryO1.f => islossless O.f\n"
)

BOUNDARY_BOUND_GOAL = (
    "Current goal\n\nType variables: <none>\n\n"
    "------------------------------------------------------------------------\n"
    "pre = true\n\n    NativeBoundO7.f \n    [=] 1%r\n\npost = true\n"
)


def _binding_set_result(
    context: Path,
    goal: str,
    selected_resource: str,
    module_candidates: list[str],
):
    history = FIXTURES / "empty_history.ec"
    request = NativeSemanticBatchRequest(
        batch_id="batch-" + selected_resource,
        context_file=context,
        history_file=history,
        include_dirs=(),
        queries=(NativeSemanticQuery(
            request_id=selected_resource,
            query_kind="selected_application_binding_set",
            payload={
                "operation": "apply",
                "selected_resource": selected_resource,
                "module_candidates": module_candidates,
            },
        ),),
        expected_goal_identity=active_goal_hash_from_raw(goal),
        expected_context_sha256=_sha256(context),
        expected_history_sha256=_sha256(history),
    )
    return run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=60,
    ).results[0]


def test_native_selected_binding_set_checks_forms_before_a_module_binder(
) -> None:
    # The goal still quantifies the second module, so `apply` must match
    # before that binder is consumed.
    result = _binding_set_result(
        FIXTURES / "module_boundary_goal.ec",
        MODULE_BOUNDARY_GOAL,
        "native_boundary",
        ["NativeBoundaryO1", "NativeBoundaryO2"],
    )

    assert result.status == "accepted"
    assert result.descriptor["population_complete"] is True
    assert [
        item["application_term"]
        for item in result.descriptor["checked_completions"]
    ] == ["native_boundary (<: NativeBoundaryO1)"]


def test_native_selected_binding_bound_counts_only_goal_matching_forms(
) -> None:
    # 22 candidates with three depth forms each would exceed the 64-binding
    # bound; forms that cannot match the goal must not use it up.
    result = _binding_set_result(
        FIXTURES / "boundary_bound_goal.ec",
        BOUNDARY_BOUND_GOAL,
        "native_bound_depths",
        sorted(f"NativeBoundO{index}" for index in range(1, 23)),
    )

    assert result.status == "accepted"
    assert result.descriptor["population_complete"] is True
    assert [
        item["application_term"]
        for item in result.descriptor["checked_completions"]
    ] == ["native_bound_depths (<: NativeBoundO7) _ _"]


def test_native_lexical_error_rejects_only_its_own_query() -> None:
    # An illegal character raises EasyCrypt's lexer exception, which must be
    # this query's parse error rather than a failed batch.
    request = _diagnostic_request(
        request_id="native-attempt-lexical-error",
        context_file=FIXTURES / "true_goal.ec",
        history_file=FIXTURES / "empty_history.ec",
        query_kind="attempt_diagnostic",
        rejected_tactic="move=> ∀ x.",
        expected_goal_identity=active_goal_hash_from_raw(TRUE_GOAL),
    )

    result = run_native_semantic_batch(
        request,
        runtime_identity=discover_easycrypt_runtime_identity(),
        timeout=30,
    ).results[0]

    assert result.status == "rejected"
    assert result.structured_error["code"] == "parse_error"


@pytest.mark.parametrize(
    ("fixture", "goal", "resource"),
    (
        # `apply` unfolds `injective` into the goal's implication.
        (
            "binding_unfold_goal.ec",
            "native_view_f 1 = native_view_f 2 => 1 = 2",
            "native_view_inj",
        ),
        # `apply` uses the iff view to reduce the goal to `native_view_p 3`.
        ("binding_view_goal.ec", "native_view_q 3", "native_view_iff"),
    ),
)
def test_native_binding_set_makes_no_claim_when_apply_accepts_another_form(
    fixture: str,
    goal: str,
    resource: str,
) -> None:
    # The depth forms match the goal syntactically, while `apply` also
    # unfolds and tries views, so an accepted shortest form that the search
    # did not complete leaves the set incomplete: no zero or unique claim.
    result = _binding_set_result(
        FIXTURES / fixture,
        "Current goal\n\nType variables: <none>\n\n"
        "------------------------------------------------------------------------\n"
        + goal + "\n",
        resource,
        ["NativeViewO1"],
    )

    assert result.status == "accepted"
    assert result.descriptor["population_complete"] is False
    assert result.descriptor["reason"] == "native_apply_accepts_unsearched_form"
    assert result.descriptor["checked_completions"] == []
