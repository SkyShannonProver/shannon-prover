"""A timed-out backend call must not leave its tool record open.

``session_cli`` writes ``tool.called`` before an action and ``tool.result``
after it. The manager stops a call that runs past its timeout, so the result
is never written, and one open call made every later snapshot of the session
invalid: a run whose agent committed ``qed.`` ended without a proof. The
manager now closes a stopped read-only call's record itself.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from core.easycrypt.session.session_events import (
    append_event,
    close_interrupted_tool_call,
    events_path,
    read_events,
    session_action_lock,
    validate_event_stream,
)
from workflow.proof_management.backend_request import BackendRequest
from workflow.proof_management.repl_session import (
    ReplBackendTimeout,
    ReplSessionManager,
    session_dir_path,
)

_STARTED = {
    "file": "x.ec",
    "lemma": "l",
    "include_dirs": [],
    "discarded_tactic_count": 0,
    "restart_count": 0,
}


def _tool(name: str, session_dir: Path) -> dict:
    return {
        "name": name,
        "mutates_proof_state": False,
        "session_dir": str(session_dir.resolve()),
        "file": None,
        "lemma": None,
        "from_file": None,
        "has_command": False,
    }


def _stream_codes(session_dir: Path) -> list[str]:
    return [
        issue.code
        for issue in validate_event_stream(read_events(session_dir)).errors
    ]


def _size(session_dir: Path) -> int:
    return events_path(session_dir).stat().st_size


def test_open_call_after_the_offset_is_closed(tmp_path: Path) -> None:
    session = tmp_path / "s"
    append_event(session, "session.started", _STARTED)
    offset = _size(session)
    append_event(session, "tool.called", _tool("native-state-projection", session))

    assert close_interrupted_tool_call(
        session, since_offset=offset, status="timed_out", exit_code=124,
        source="test",
    )
    append_event(session, "tool.called", _tool("commit", session))
    append_event(
        session, "tool.result",
        {**_tool("commit", session), "exit_code": 0, "status": "ok"},
    )

    closing = read_events(session)[2]
    assert closing["type"] == "tool.result"
    assert closing["source"] == "test"
    assert closing["payload"]["name"] == "native-state-projection"
    assert closing["payload"]["status"] == "timed_out"
    assert closing["payload"]["exit_code"] == 124
    assert _stream_codes(session) == []


def test_without_the_close_the_next_call_is_nested(tmp_path: Path) -> None:
    session = tmp_path / "s"
    append_event(session, "session.started", _STARTED)
    append_event(session, "tool.called", _tool("native-state-projection", session))
    append_event(session, "tool.called", _tool("commit", session))

    assert "stream.tool.nested" in _stream_codes(session)


def test_nothing_is_written_when_no_call_is_open(tmp_path: Path) -> None:
    session = tmp_path / "s"
    append_event(session, "session.started", _STARTED)
    append_event(session, "tool.called", _tool("managed-goal-view", session))
    offset = _size(session)
    # The call stopped before it wrote anything: the open call before the
    # offset belongs to someone else and is left alone.
    assert not close_interrupted_tool_call(
        session, since_offset=offset, status="timed_out", exit_code=124,
        source="test",
    )
    append_event(
        session, "tool.result",
        {**_tool("managed-goal-view", session), "exit_code": 0, "status": "ok"},
    )
    offset = _size(session)
    append_event(session, "tool.called", _tool("compiler-input-v2", session))
    append_event(
        session, "tool.result",
        {**_tool("compiler-input-v2", session), "exit_code": 0, "status": "ok"},
    )
    size = _size(session)
    assert not close_interrupted_tool_call(
        session, since_offset=offset, status="timed_out", exit_code=124,
        source="test",
    )
    assert _size(session) == size
    assert not close_interrupted_tool_call(
        tmp_path / "missing", since_offset=0, status="timed_out",
        exit_code=124, source="test",
    )


def test_a_line_cut_short_is_ended_before_the_result(tmp_path: Path) -> None:
    session = tmp_path / "s"
    append_event(session, "session.started", _STARTED)
    offset = _size(session)
    append_event(session, "tool.called", _tool("native-state-projection", session))
    with events_path(session).open("a", encoding="utf-8") as stream:
        stream.write('{"type": "native.state.prod')

    assert close_interrupted_tool_call(
        session, since_offset=offset, status="timed_out", exit_code=124,
        source="test",
    )
    events = read_events(session)
    assert [event["type"] for event in events] == [
        "session.started", "tool.called", "tool.result",
    ]


def test_a_held_lock_is_given_up(tmp_path: Path) -> None:
    session = tmp_path / "s"
    append_event(session, "session.started", _STARTED)
    offset = _size(session)
    append_event(session, "tool.called", _tool("native-state-projection", session))
    with session_action_lock(session):
        assert not close_interrupted_tool_call(
            session, since_offset=offset, status="timed_out", exit_code=124,
            source="test", lock_timeout=0.2,
        )


def _repl(tmp_path: Path, monkeypatch) -> ReplSessionManager:
    repl = ReplSessionManager(
        file_path="eval/examples/SchnorrPK.ec",
        lemma_name="dummy",
        include_dir="easycrypt-src/theories",
        session_tag="timed_out_call_record",
        node_id="Tree-timeout",
        project_root=tmp_path,
    )
    monkeypatch.setattr(ReplSessionManager, "_env", lambda self: {})
    return repl


@pytest.mark.parametrize(
    ("request_", "tool_name", "closed"),
    [
        (
            BackendRequest.native_state_projection(3, {"request_id": "r"}),
            "native-state-projection",
            True,
        ),
        (BackendRequest.commit("commit_tactic", "auto."), "commit", False),
    ],
)
def test_run_backend_closes_a_timed_out_read_only_call(
    tmp_path: Path, monkeypatch, request_, tool_name, closed,
) -> None:
    repl = _repl(tmp_path, monkeypatch)
    session = session_dir_path(repl.session_dir, repl.project_root)
    append_event(session, "session.started", _STARTED)

    def stopped_after_the_call_began(cmd, **kwargs):
        append_event(session, "tool.called", _tool(tool_name, session))
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])

    monkeypatch.setattr(
        "workflow.proof_management.repl_session.run_in_process_group",
        stopped_after_the_call_began,
    )
    actions: list[dict] = []
    with pytest.raises(ReplBackendTimeout):
        repl._run_backend(request_, actions=actions, timeout=30)

    types = [event["type"] for event in read_events(session)]
    if closed:
        assert actions[-1]["open_tool_call_closed"] is True
        assert types[-1] == "tool.result"
    else:
        # A stopped mutating call's effect is unknown; its record stays open.
        assert "open_tool_call_closed" not in actions[-1]
        assert types[-1] == "tool.called"
