"""Runtime declaration-loader contract tests."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.easycrypt.compiler_resource_loader import (
    load_requested_declarations,
    parse_runtime_declaration_requests,
)
from core.easycrypt.compiler_namespace_adapter import _run_easycrypt, _write_probe
from core.easycrypt.proof_state_compiler.frontend.resource_syntax import (
    declarations,
    normalized_declaration,
)


def _request() -> list[dict[str, object]]:
    return [{
        "request_id": "scope-members:test",
        "producer_id": "test.scope_members",
        "query_kind": "scope_member_declarations",
        "scope": "CCA_UFCMA",
        "declaration_kinds": ["lemma", "axiom"],
        "member_name_terms": ["cpa"],
        "max_results": 40,
    }]


def _symbol_request() -> list[dict[str, object]]:
    return [{
        "request_id": "symbols:test",
        "producer_id": "test.symbols",
        "query_kind": "symbol_declarations",
        "declaration_kinds": ["lemma", "axiom"],
        "symbols": ["Wrong.dkey_ll", "dkey_ll"],
        "max_results": 2,
    }]


def test_runtime_loader_resolves_bounded_scope_members(monkeypatch, tmp_path: Path) -> None:
    declaration = "lemma CCA_CPA_UFCMA : forall &m, Pr[G.main() @ &m : res] <= 1%r."

    def fake_members(scope, context_file, include_dirs):
        assert scope == "CCA_UFCMA"
        return {
            "status": "ok",
            "by_kind": {
                "lemma": ["CCA_CPA_UFCMA", "other"],
                "op": ["hidden_from_request"],
            },
        }

    def fake_declarations(names, context_file, include_dirs):
        assert names == ["CCA_UFCMA.CCA_CPA_UFCMA"]
        return {
            names[0]: {
                "status": "resolved",
                "resolved": names[0],
                "kind": "equiv",
                "body": declaration,
            },
        }

    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.list_theory_members",
        fake_members,
    )
    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.load_exact_declarations",
        fake_declarations,
    )
    context = tmp_path / "context.ec"
    context.write_text("clone CCA_CPA_UFCMA as CCA_UFCMA.\n", encoding="utf-8")

    result = load_requested_declarations(
        parse_runtime_declaration_requests(_request()),
        context_file=context,
        include_dirs=(),
    )

    assert len(result.declarations) == 1
    loaded = result.declarations[0]
    assert loaded["symbol"] == "CCA_UFCMA.CCA_CPA_UFCMA"
    assert loaded["declaration"] == declaration
    assert loaded["declaration_sha256"] == hashlib.sha256(
        declaration.encode()
    ).hexdigest()
    assert result.report[0]["loaded_count"] == 1
    assert result.report[0]["member_count"] == 2
    assert result.report[0]["matched_name_count"] == 1
    assert result.report[0]["requested_count"] == 1
    assert result.report[0]["member_name_terms"] == ["cpa"]


def test_runtime_loader_rejects_unbounded_or_unknown_requests() -> None:
    invalid = _request()
    invalid[0]["max_results"] = 101
    with pytest.raises(ValueError, match="max_results"):
        parse_runtime_declaration_requests(invalid)


def test_runtime_loader_resolves_only_exact_bounded_symbols(
    monkeypatch, tmp_path: Path
) -> None:
    declaration = "lemma dkey_ll : true."

    def fake_declarations(names, context_file, include_dirs):
        assert names == ["Wrong.dkey_ll", "dkey_ll"]
        return {
            "Wrong.dkey_ll": {"status": "miss"},
            "dkey_ll": {
                "status": "resolved",
                "resolved": "dkey_ll",
                "kind": "lemma",
                "body": declaration,
            },
        }

    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.load_exact_declarations",
        fake_declarations,
    )
    context = tmp_path / "context.ec"
    context.write_text("lemma dkey_ll : true.\n", encoding="utf-8")

    result = load_requested_declarations(
        parse_runtime_declaration_requests(_symbol_request()),
        context_file=context,
        include_dirs=(),
    )

    assert tuple(item["symbol"] for item in result.declarations) == (
        "dkey_ll",
    )
    assert result.report == ({
        "request_id": "symbols:test",
        "producer_id": "test.symbols",
        "query_kind": "symbol_declarations",
        "status": "ok",
        "requested_count": 2,
        "loaded_count": 1,
        "truncated": False,
        "elapsed_ms": result.report[0]["elapsed_ms"],
        "symbols": ["Wrong.dkey_ll", "dkey_ll"],
    },)


def test_runtime_loader_marks_exact_symbol_miss_without_fallback(
    monkeypatch, tmp_path: Path
) -> None:
    def fake_declarations(names, context_file, include_dirs):
        assert names == ["Wrong.dkey_ll", "dkey_ll"]
        return {name: {"status": "miss"} for name in names}

    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.load_exact_declarations",
        fake_declarations,
    )
    context = tmp_path / "context.ec"
    context.write_text("lemma unrelated : true.\n", encoding="utf-8")

    result = load_requested_declarations(
        parse_runtime_declaration_requests(_symbol_request()),
        context_file=context,
        include_dirs=(),
    )

    assert result.declarations == ()
    assert result.report[0]["status"] == "miss"
    assert result.report[0]["loaded_count"] == 0


@pytest.mark.parametrize("query_kind", ["symbol_declarations", "scope_member_declarations"])
@pytest.mark.parametrize("failure", [
    {"status": "error", "error": "temporary backend failure"},
    None,
    {"status": "resolved", "resolved": "External.bad", "body": ""},
])
@pytest.mark.parametrize("partial", [False, True])
def test_runtime_loader_preserves_failed_and_partial_loads(
    monkeypatch, tmp_path: Path, query_kind: str, failure, partial: bool,
) -> None:
    names = ["External.bad", "External.good"] if partial else ["External.bad"]
    request = {
        "request_id": "resources", "producer_id": "test.resources",
        "query_kind": query_kind, "declaration_kinds": ["lemma"],
        "max_results": 2,
    }
    if query_kind == "symbol_declarations":
        request["symbols"] = names
    else:
        request.update(scope="External", member_name_terms=["bad", "good"])
    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.list_theory_members",
        lambda *_args: {"status": "ok", "by_kind": {
            "lemma": [name.split(".")[-1] for name in names],
        }},
    )
    results = {"External.bad": failure} if failure is not None else {}
    if partial:
        results["External.good"] = {
            "status": "resolved", "resolved": "External.good",
            "body": "lemma good : true.",
        }
    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.load_exact_declarations",
        lambda *_args: results,
    )

    result = load_requested_declarations(
        parse_runtime_declaration_requests([request]),
        context_file=tmp_path / "context.ec", include_dirs=(),
    )

    assert result.report[0]["status"] == "error"
    assert result.report[0]["loaded_count"] == int(partial)
    assert [item["symbol"] for item in result.declarations] == (
        ["External.good"] if partial else []
    )


def test_runtime_loader_rejects_mixed_scope_and_symbol_request() -> None:
    invalid = _symbol_request()
    invalid[0]["scope"] = "Wrong"
    with pytest.raises(ValueError, match="cannot carry a scope"):
        parse_runtime_declaration_requests(invalid)


def test_verifier_display_header_is_not_part_of_declaration_syntax() -> None:
    displayed = (
        "* In [lemmas or axioms]:\n\n"
        "lemma L : forall &m, Pr[G.main() @ &m : res] <= 1%r."
    )
    assert normalized_declaration(displayed).startswith("lemma L :")

    invalid = _request()
    invalid[0]["query_kind"] = "symbol_regex"
    with pytest.raises(ValueError, match="unsupported"):
        parse_runtime_declaration_requests(invalid)


def test_source_declaration_ends_at_its_period_before_a_comment() -> None:
    # Shape of EasyCrypt's own theories/tactics/AlgTactic.ec.
    source = (
        "axiom ofint1: ofint 1 = rone. (* consequence of ofint0, ofintS *)\n"
        "axiom ofintS:\n"
        "  forall (n : int), 0 <= n => ofint (n+1) = add rone (ofint n).\n"
        "lemma noted : (* a remark ending in a period. *)\n"
        "  true. (* spans\n"
        "  lines *)\n"
        "lemma last : false.\n"
    )

    assert declarations(source) == (
        ("ofint1", "axiom ofint1: ofint 1 = rone."),
        (
            "ofintS",
            "axiom ofintS: forall (n : int), 0 <= n => "
            "ofint (n+1) = add rone (ofint n).",
        ),
        ("noted", "lemma noted : (* a remark ending in a period. *) true."),
        ("last", "lemma last : false."),
    )


def test_source_declarations_read_comments_and_strings_as_easycrypt_does() -> None:
    # `(*)` is the multiplication operator, not a comment opener; a comment
    # opener inside a string opens nothing; a commented-out lemma is not one.
    source = (
        "lemma foo : (*) = (*) by smt.\n"
        "lemma bar : true.\n"
        "(*\n"
        "lemma ghost : false.\n"
        "*)\n"
        'lemma quoted : f "(*" = x.\n'
        "lemma last : false.\n"
    )

    assert declarations(source) == (
        ("foo", "lemma foo : (*) = (*) by smt."),
        ("bar", "lemma bar : true."),
        ("quoted", 'lemma quoted : f "(*" = x.'),
        ("last", "lemma last : false."),
    )


def test_native_namespace_probe_queries_after_complete_source_without_abort(
    tmp_path: Path,
) -> None:
    context = tmp_path / "context.ec"
    context.write_text(
        "lemma local_helper : true.\nproof. trivial. qed.\n",
        encoding="utf-8",
    )

    probe = _write_probe(context, ["print local_helper."])
    try:
        text = probe.read_text(encoding="utf-8")
    finally:
        probe.unlink()

    assert "proof. trivial. qed.\nprint local_helper.\n" in text
    assert "abort." not in text


def test_native_namespace_query_reports_process_failure_instead_of_false_miss(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probe = tmp_path / "probe.ec"
    probe.write_text("print missing.\n", encoding="utf-8")
    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.get_ec_env",
        lambda: {},
    )
    monkeypatch.setattr(
        "core.easycrypt.compiler_namespace_adapter.subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="cannot start why3server",
        ),
    )

    with pytest.raises(OSError, match="cannot start why3server"):
        _run_easycrypt(probe, (), timeout=1, emacs=False)
