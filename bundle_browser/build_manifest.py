#!/usr/bin/env python3
"""Scan agent_view_runs/ -> manifest.json for the bundle browser.

Every prover run bundle (agent_view_runs/<lemma>/<timestamp>__<commit>/) carries a
run_meta.json; this collects them into one manifest the static browser loads to
render the filterable list. Per-step artifacts are NOT indexed here — the browser
reads each bundle's own timeline_report.json on demand.

TIER (public vs private) is FAIL-CLOSED: a bundle is `public` ONLY when its source
file is on the PUBLIC_SOURCE allowlist below; everything else -> `private` (the
private held-out corpus, the private benchmark repo, absolute paths,
unknown/empty source). When the scanned root carries the website export policy
(bundle_browser/export_policy.json, in a development checkout), a bundle must
also be one of its curated `public_bundles`; an export omits that file and
holds only curated bundles. `--public` drops private bundles entirely so a
hosted build can never leak them. Locally (no flag) private bundles are kept
and the browser badges them with a lock. REVIEW the allowlist before any
public/hosted build.

  python3 bundle_browser/build_manifest.py            # local: all bundles
  python3 bundle_browser/build_manifest.py --public   # hosted: public tier-A only

When ``--out`` ends in ``.js``, the same data is emitted as
``window.SHANNON_MANIFEST = ...`` for direct-file previews where browsers block
``fetch(file://.../manifest.json)``.
"""
from __future__ import annotations
import argparse
import glob
import json
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS_DIR = "agent_view_runs"

# --- TIER CONFIG (edit me) ---------------------------------------------------
# A bundle is PUBLIC only when its source_file contains one of these substrings.
# Only the private held-out corpus is contamination tier-C; ChaChaPoly / MEE-CBC
# are public tier-A corpus (owner confirmed 2026-07-08). Absolute-path / unknown sources
# still fail closed to private. Locally everything shows regardless (with a
# lock badge).
PUBLIC_SOURCE = (
    "eval/examples/PIR.ec",
    "eval/examples/br93.ec",
    "eval/examples/elgamal.ec",
    "eval/examples/Pedersen.ec",
    "eval/examples/SchnorrPK.ec",
    "eval/examples/PRG.ec",
    "eval/examples/Dice4_6.ec",
    "eval/examples/cramer-shoup/",
    "eval/examples/ChaChaPoly/",
    "eval/examples/MEE-CBC/",
)


def tier_of(source_file: str) -> str:
    s = source_file or ""
    return "public" if any(p in s for p in PUBLIC_SOURCE) else "private"
# ----------------------------------------------------------------------------

EXPORT_POLICY = os.path.join("bundle_browser", "export_policy.json")


def curated_bundles(root: str) -> frozenset[str] | None:
    """The export policy's curated bundle dirs under ``root``, or None without one."""
    path = os.path.join(root, EXPORT_POLICY)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return frozenset(json.load(fh)["public_bundles"])


PROFILE = {
    "l1_goal_projection": "L1",
    "l4_proof_state_compiler_v2_operation_readiness_audit": "L4-audit",
    "l4_proof_state_compiler_v2_contract_retention_audit": "L4-audit",
    "l4_proof_state_compiler_v2_operation_binding_repair_audit": "L4-audit",
    "l4_proof_state_compiler_v2_operation_binding_repair": "L4",
    "l4_proof_state_compiler_v2_compound_tactic_prefix_recovery_audit": "L4-audit",
    "l4_proof_state_compiler_v2_compound_tactic_prefix_recovery": "L4",
    # Frozen historical bundle labels; not runnable current profiles.
    "l2_semantic_ir": "L2",
    "l3_flow_navigation": "L3",
    "l4_checked_action_surface": "L4",
    "adaptive": "adaptive",
    "": "?",
}
OUTCOME = {
    "proved": "proved",
    "incomplete (timeout/open)": "open",
    "proved_in_session (final verification failed)": "verify_failed",
}


def date_of(ts: str) -> str:
    parts = (ts or "").split("_")
    d = parts[0] if parts else ""
    hm = parts[1] if len(parts) > 1 and parts[1].isdigit() and len(parts[1]) == 4 else ""
    return f"{d} {hm[:2]}:{hm[2:]}" if hm else d


def view_roots(bundle_abs: str) -> list[str]:
    """Candidate sub-dirs under views/ that nest the trees (e.g. ["c0", "c2"] for
    an aggregated multi-candidate bundle). Empty for the common flat layout
    (views/Tree_x/...). The browser tries the flat path first, then these, so a
    file stored at views/<cand>/Tree_x/... is still reachable."""
    vdir = os.path.join(bundle_abs, "views")
    roots: list[str] = []
    if not os.path.isdir(vdir):
        return roots
    for nm in sorted(os.listdir(vdir)):
        if nm == "_bootstrap" or nm.startswith("Tree"):
            continue
        sub = os.path.join(vdir, nm)
        if os.path.isdir(sub) and any(c.startswith("Tree") for c in os.listdir(sub)):
            roots.append(nm)
    return roots


# --- committed proof replay --------------------------------------------------
# A bundle's run_meta.json `committed_proofs` was written from the raw list of
# `ok: true` commits. That list is not the proof EasyCrypt accepted: `ok` is
# true for rejected and no-progress commits, undone or rewound tactics stay in
# it, a fresh restart does not clear it, and a respawned tree's bootstrap
# replay prefix is missing. The captured per-turn records under views/ hold
# what EasyCrypt did, so the manifest replays them instead and leaves the
# immutable bundle files untouched.

ACCEPTED_COMMIT = "EasyCrypt accepted the committed tactic."
UNDO_DONE = "The manager completed this proof-level request."
REWIND_DONE = "The manager rewound this branch to the selected checkpoint."
RESTART_DONE = "EasyCrypt restarted this node from the target lemma"
_PROMPT = re.compile(r"^\[\d+\|\w+\]>\s*$")


def _load_json(path: str):
    try:
        if os.path.getsize(path) == 0:
            return None
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _goal_text(view) -> str:
    lines = ((view or {}).get("current_goal") or {}).get("lines") or []
    return "\n".join(line for line in lines if not _PROMPT.match(line.strip()))


def tree_view_dir(bundle_abs: str, tree: str) -> tuple[str, str] | None:
    """(views root, tree dir) holding ``tree``: the flat layout, else the last
    candidate root (an aggregated bundle's final chunk) that has it."""
    vdir = os.path.join(bundle_abs, "views")
    for root in [vdir] + [os.path.join(vdir, r) for r in reversed(view_roots(bundle_abs))]:
        tdir = os.path.join(root, tree)
        if os.path.isdir(tdir):
            return root, tdir
    return None


def _bootstrap_prefix(views_root: str, tree: str) -> list[str]:
    path = os.path.join(views_root, "_bootstrap",
                        f"manager_bootstrap_{tree.replace('Tree_', '', 1)}.json")
    data = _load_json(path) or {}
    prefix = []
    for action in data.get("manager_actions") or []:
        obs = action.get("agent_observation") or {}
        if str(obs.get("manager_action") or "").startswith("replay_prefix") \
                and action.get("exit_code") == 0 and obs.get("tactic"):
            prefix.append(str(obs["tactic"]).strip())
    return prefix


def _turn_events(tree_dir: str):
    """(intent, payload, outcome texts, goal after the turn) per recorded turn.

    The manager result is the primary record. A result without a handled
    intent (a bootstrap or a message the manager could not parse) is no
    action, even though its view still shows the previous ``last_result``.
    Only when the result file is missing or empty does the turn view's
    ``last_result`` stand in for it, and a ``last_result`` repeated with an
    unchanged goal is that stale copy, not a second action. Turn N's view
    shows the state after action N."""
    turns = set()
    for sub in ("", "manager_results"):
        d = os.path.join(tree_dir, sub)
        if os.path.isdir(d):
            turns.update(n for n in os.listdir(d) if re.fullmatch(r"turn_\d+\.json", n))
    previous = (None, None)
    for name in sorted(turns, key=lambda n: int(n[5:-5])):
        result = _load_json(os.path.join(tree_dir, "manager_results", name))
        view = _load_json(os.path.join(tree_dir, name)) or {}
        goal = _goal_text(view) if view else None
        last = view.get("last_result") or {}
        if result:
            intent = result.get("handled_intent") or {}
            outcomes = [str(a.get("outcome") or "") for a in result.get("manager_actions") or []]
        elif last and (last, goal) != previous:
            intent, outcomes = last, [str(last.get("result") or "")]
        else:
            intent, outcomes = {}, []
        previous = (last, goal)
        yield intent.get("intent"), intent.get("payload") or {}, outcomes, goal


def replay_committed_tactics(bundle_abs: str, tree: str) -> tuple[list[str], bool] | None:
    """The tactics EasyCrypt accepted for ``tree``, and whether any step could
    not be resolved exactly. None when the bundle has no turn records for it."""
    found = tree_view_dir(bundle_abs, tree)
    if found is None:
        return None
    views_root, tdir = found
    prefix = _bootstrap_prefix(views_root, tree)
    stack = list(prefix)
    approximate = False
    seen: list[tuple[str, int]] = []   # (goal after a turn, committed depth)
    events = 0
    for intent, payload, outcomes, goal in _turn_events(tdir):
        events += 1
        if intent == "commit_tactic":
            tactic = str(payload.get("tactic") or "").strip()
            if tactic and any(o.startswith(ACCEPTED_COMMIT) for o in outcomes):
                stack.append(tactic)
        elif intent == "undo_last_step":
            if any(o.startswith(UNDO_DONE) for o in outcomes) and stack:
                stack.pop()
            elif not any(outcomes):
                approximate = True
        elif intent == "undo_to_checkpoint":
            # A rewind runs only when its outcome says so; an older record
            # without an outcome ran when the goal changed (else it only
            # showed the checkpoint menu). The branch returns to the latest
            # earlier depth showing the same goal, else to just before commit
            # N of checkpoint `cp_N` (both agree wherever both resolve).
            done = any(o.startswith(REWIND_DONE) for o in outcomes)
            if not any(outcomes) and seen and goal and goal != seen[-1][0]:
                done = True
            if done:
                depth = next((d for g, d in reversed(seen)
                              if goal and g == goal and d <= len(stack)), None)
                match = re.match(r"cp_(\d+)_", str(payload.get("checkpoint_id") or ""))
                if depth is None and match:
                    depth = int(match.group(1)) - 1
                if depth is not None and 0 <= depth <= len(stack):
                    del stack[depth:]
                else:
                    approximate = True
        elif intent in ("fresh_restart", "request_restart"):
            if any(RESTART_DONE in o for o in outcomes):
                stack = list(prefix)
        if goal:
            seen.append((goal, len(stack)))
    if events == 0:
        return None
    return stack, approximate


def committed_trees(meta: dict, bundle_abs: str) -> list[dict]:
    """Per-tree committed proofs for the browser, replayed from the turn records.

    Proved/open flags stay as the run recorded them; only the tactic text is
    derived. A tree without exact turn records keeps run_meta's tactics."""
    cps = meta.get("committed_proofs") or []
    if not cps and meta.get("committed_proof_tree"):
        cps = [{"tree": meta["committed_proof_tree"], "tactics": [],
                "proved": meta.get("outcome") == "proved"}]
    trees = []
    for c in cps:
        tree = str(c.get("tree") or "")
        replayed = replay_committed_tactics(bundle_abs, tree) if tree else None
        if replayed is not None and not replayed[1]:
            tactics, source = replayed[0], "replay"
        else:
            tactics, source = c.get("tactics") or [], "run_meta"
        trees.append({"tree": c.get("tree"), "proved": bool(c.get("proved")),
                      "tactics": tactics, "tactics_source": source})
    return trees
# ----------------------------------------------------------------------------


def record(meta: dict, bundle_dir: str, bundle_abs: str,
           curated: frozenset[str] | None = None) -> dict:
    cps = meta.get("committed_proofs") or []
    src = meta.get("source_file") or ""
    prof = meta.get("surface_profile") or ""
    out = meta.get("outcome") or ""
    tier = tier_of(src)
    if curated is not None and bundle_dir.replace(os.sep, "/") not in curated:
        tier = "private"
    return {
        "id": bundle_dir.replace("/", "__"),
        "dir": bundle_dir,                       # relative to agent_view_runs/
        "lemma": meta.get("lemma") or "?",
        "source": os.path.basename(src) or "?",  # basename only — never leak an absolute private path
        "profile": PROFILE.get(prof, prof or "?"),
        "model": meta.get("model") or "?",
        "outcome": OUTCOME.get(out, out or "?"),
        "turns": meta.get("turn_count") or 0,
        "trees": meta.get("trees") or len(cps) or 1,
        "date": date_of(meta.get("timestamp") or os.path.basename(bundle_dir)),
        "timestamp": meta.get("timestamp") or "",
        "commit": meta.get("commit") or "",
        "eval_mode": bool(meta.get("eval_mode")),
        "tier": tier,
        "proved": out == "proved",
        "view_roots": view_roots(bundle_abs),
        "per_tree": committed_trees(meta, bundle_abs),
    }


def build(root: str, public_only: bool) -> dict:
    recs: list[dict] = []
    curated = curated_bundles(root)
    pattern = os.path.join(root, RUNS_DIR, "*", "*", "run_meta.json")
    for mp in sorted(glob.glob(pattern)):
        try:
            meta = json.load(open(mp))
        except Exception as exc:  # noqa: BLE001
            print(f"skip {mp}: {exc}", file=sys.stderr)
            continue
        bundle_abs = os.path.dirname(mp)
        bundle_dir = os.path.relpath(bundle_abs, os.path.join(root, RUNS_DIR))
        recs.append(record(meta, bundle_dir, bundle_abs, curated))
    if public_only:
        recs = [r for r in recs if r["tier"] == "public"]
    recs.sort(key=lambda r: r["timestamp"], reverse=True)
    return {
        "generated_for": "public" if public_only else "local",
        "runs_base": RUNS_DIR,
        "count": len(recs),
        "bundles": recs,
    }


def build_multi(roots: list, public_only: bool) -> dict:
    """Merge bundles from several repo roots (each scanned at <root>/agent_view_runs/).

    `roots` is a list of (base_url, root) pairs. A bundle's artifacts are fetched
    from `base_url + dir + ...` so the browser reaches the right worktree mount; an
    empty base_url means the default served mount (../agent_view_runs/). The SAME
    committed bundle exists in every worktree, so dedup by id and let the FIRST root
    win — list the primary/served root first. Dedup happens BEFORE reading run_meta,
    so scanning many worktrees only reads each unique bundle once.
    """
    seen: set[str] = set()
    merged: list[dict] = []
    for base_url, root in roots:
        curated = curated_bundles(root)
        pattern = os.path.join(root, RUNS_DIR, "*", "*", "run_meta.json")
        for mp in sorted(glob.glob(pattern)):
            bundle_abs = os.path.dirname(mp)
            bundle_dir = os.path.relpath(bundle_abs, os.path.join(root, RUNS_DIR))
            bid = bundle_dir.replace("/", "__")
            if bid in seen:
                continue
            try:
                meta = json.load(open(mp))
            except Exception as exc:  # noqa: BLE001
                print(f"skip {mp}: {exc}", file=sys.stderr)
                continue
            seen.add(bid)
            rec = record(meta, bundle_dir, bundle_abs, curated)
            rec["base"] = base_url
            merged.append(rec)
    if public_only:
        merged = [r for r in merged if r["tier"] == "public"]
    merged.sort(key=lambda r: r["timestamp"], reverse=True)
    return {
        "generated_for": "public" if public_only else "local",
        "runs_base": RUNS_DIR,
        "count": len(merged),
        "bundles": merged,
    }


def write_timeline_scripts(root: str, data: dict) -> int:
    """Write on-demand JS sidecars for direct-file benchmark previews.

    Besides the timeline, each sidecar carries the bundle's recorded per-turn
    views.  Browsers block ``fetch(file://...)`` even though they allow a local
    script to load, so the benchmark can use this map when opened directly.
    """
    written = 0
    for rec in data.get("bundles") or []:
        bundle_dir = str(rec.get("dir") or "")
        if not bundle_dir:
            continue
        timeline_json = os.path.join(root, RUNS_DIR, bundle_dir, "timeline_report.json")
        if not os.path.isfile(timeline_json):
            continue
        try:
            with open(timeline_json) as fh:
                timeline = json.load(fh)
        except Exception as exc:  # noqa: BLE001
            print(f"skip {timeline_json}: {exc}", file=sys.stderr)
            continue
        timeline_js = os.path.splitext(timeline_json)[0] + ".js"
        artifacts = {}
        views_dir = os.path.join(os.path.dirname(timeline_json), "views")
        if os.path.isdir(views_dir):
            for dirpath, _, filenames in os.walk(views_dir):
                for filename in filenames:
                    if not filename.endswith((".json", ".md")):
                        continue
                    artifact_path = os.path.join(dirpath, filename)
                    if os.path.getsize(artifact_path) == 0:
                        continue
                    rel_path = os.path.relpath(
                        artifact_path, os.path.dirname(timeline_json)
                    ).replace(os.sep, "/")
                    try:
                        if filename.endswith(".json"):
                            with open(artifact_path) as fh:
                                artifacts[rel_path] = json.load(fh)
                        else:
                            with open(artifact_path) as fh:
                                artifacts[rel_path] = fh.read()
                    except Exception as exc:  # noqa: BLE001
                        print(f"skip {artifact_path}: {exc}", file=sys.stderr)
        with open(timeline_js, "w") as fh:
            fh.write("window.SHANNON_TIMELINES=window.SHANNON_TIMELINES||{};")
            fh.write("window.SHANNON_TIMELINES[")
            json.dump(bundle_dir, fh)
            fh.write("]=")
            json.dump(timeline, fh, separators=(",", ":"))
            fh.write(";\nwindow.SHANNON_BUNDLE_ARTIFACTS=window.SHANNON_BUNDLE_ARTIFACTS||{};")
            fh.write("window.SHANNON_BUNDLE_ARTIFACTS[")
            json.dump(bundle_dir, fh)
            fh.write("]=")
            json.dump(artifacts, fh, separators=(",", ":"))
            fh.write(";\n")
        written += 1
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--public", action="store_true", help="drop private (tier-C) bundles")
    ap.add_argument(
        "--timeline-js",
        action="store_true",
        help="also write timeline/artifact JS sidecars for direct-file previews",
    )
    ap.add_argument("--root", default=REPO_ROOT, help="repo root (default: parent of bundle_browser/)")
    ap.add_argument(
        "--out",
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifest.json"),
    )
    args = ap.parse_args()
    data = build(args.root, args.public)
    with open(args.out, "w") as fh:
        if args.out.endswith(".js"):
            fh.write("window.SHANNON_MANIFEST = ")
            json.dump(data, fh, separators=(",", ":"))
            fh.write(";\n")
        else:
            json.dump(data, fh, indent=2)
    pub = sum(1 for r in data["bundles"] if r["tier"] == "public")
    priv = data["count"] - pub
    print(f"wrote {args.out}: {data['count']} bundles ({pub} public, {priv} private)")
    if args.timeline_js:
        count = write_timeline_scripts(args.root, data)
        print(f"wrote {count} timeline JS sidecars")


if __name__ == "__main__":
    main()
