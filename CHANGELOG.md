# Changelog

Notable changes to Shannon Prover, newest first. Each public release from
0.2.0 on is tagged `vX.Y.Z`. Earlier releases are listed by date and tagged
together as `v0.1.0`.

## Unreleased

## 0.4.0 (2026-11-28)

- Upgrade the managed EasyCrypt toolchain and vendored source from r2026.06
  to r2026.10, which fixes several soundness bugs (among them clone
  overrides of subtypes and negative probability bounds in pHL). The build
  requires MPFR, and the toolchain is installed under
  `.toolchains/opam-r2026.10`; an old `.toolchains/opam-r2026.06` can be
  removed. Declaration queries read the new `print` output, and names that
  end in a quote (`x'`) now resolve. The PRG and Cramér–Shoup examples
  discharge the non-negativity obligations this version adds.
- The four case studies of the proof browser (ML-KEM, Dilithium, ChaChaPoly,
  MEE-CBC) are in `eval/case_studies/`, ported to EasyCrypt r2026.10, and
  `uv run python eval/case_studies/check.py` checks them without a model.
  Each `PORTING.md` lists the changes: proof steps that now discharge the
  non-negativity of a probability bound, one unfolding of `\o`, and, in the
  Dilithium formalization, two clones that overrode a subtype with an abstract
  type, which r2026.07 rejects as a soundness fix. No theorem statement
  changed. README opens with these results.
- A read-only manager call that times out no longer voids the run. The
  stopped call never recorded its result, so every later state of the
  session read as invalid, and a node that had committed `qed.` ended without
  a proof. The manager now records the stopped call as timed out.
- `LICENSE` holds only the MIT text, so GitHub recognises it; the notice for
  the vendored EasyCrypt source is in `licenses/README.md`.
- The `Dice4_6` and `br93` examples check again: three proofs written by
  agent runs, which EasyCrypt rejected, are replaced by upstream's.
- Failed or partial compiler resource loads remain retryable. The compiler
  service retains declaration and tactic-certification caches, rebuilds each
  compilation with fresh provenance, and no longer emits whole-result cache
  metrics for current runs; historical metric records remain readable.
- Declaration lookup rejects changes to the prepared target or dependencies
  before or during native resolution, including added shadowing source files.
- Clarify installation order, native dependencies, the managed EasyCrypt/SMT
  check, and MPFR/linker troubleshooting in the setup and contributor guides.
- Configure managed source navigation with `source_manifest` in run config or
  `--source-manifest` on the orchestrator CLI. Eval and interleaved runners
  pass their prepared manifests explicitly; an inherited environment variable
  alone no longer enables source tools. Task prompts defer to the actual
  runtime tool contract. Unknown run config fields now fail early instead of
  silently taking defaults. Run configs saved by earlier releases still
  load: their retired fields are dropped, except in a config that asked for
  the removed planner, proof bank or human proofs, which is refused.
- Eval metrics and interleaved handbacks share strict validation of summary
  identity, status, and boolean success against the canonical prover result.
  Compiler telemetry derives profile settings from the existing assembly.

## 0.3.4 (2026-11-14)

- Proof search defaults to one proof node: `tree_initial_provers` and
  `tree_max_concurrent` default to 1 (they were 2 and 4). `$prove`, `/prove`,
  the interleaved inner nodes and the bundled suites already passed 1. The
  change reaches `project_driver`, a bare `python -m workflow.orchestrator`
  and a `--config` without tree fields, which now start one node; resume runs
  size the search to their capsule count instead of at least 4, and outer
  handoff runs use one slot instead of 4. Pass
  `--tree-initial-provers N --tree-max-concurrent N` (up to 4) for a
  multi-node search. With room for one node, the supervisor no longer
  replaces a stuck node or a node that undid a structural step: it used to
  kill the node first and restart from the same position with a fresh agent,
  and nodes in that state recovered on their own in about 94% of recorded
  cases. Crash respawn is unchanged. The default prover timeout is 30 minutes
  (was 20) and the tree depth cap 8 (was 6), since each crash respawn uses a
  level.
- The native EasyCrypt companion now runs `smt` with the scope's provers and
  with the hints written in `smt(L1 L2)`. It used to run no prover at all,
  so every native check containing `smt` failed with "cannot prove goal",
  and an unknown hint was not reported as EasyCrypt's "cannot find lemma".
- The compound-tactic diagnostic ("EasyCrypt can execute the first N
  stages … The next stage fails …") no longer contradicts EasyCrypt. In a
  recorded step4_1 run 15 of its 17 diagnostics did. It no longer reads a
  commit of several sentences as one compound (11 of the 15 reported
  "request did not parse as one global action", a companion error, as
  EasyCrypt's verdict). When the manager names the rejected sentence (next
  item) and that sentence is a compound, the diagnostic covers that sentence
  alone, checked after the sentences before it ("Sentence 2 of your
  3-sentence commit failed ... In sentence 2, after the sentence before it,
  EasyCrypt can execute the first 2 stages"); a multi-sentence commit with
  no sentence index, as in a batch replay, gets none. It never cuts inside a
  `by`, `first`, `last` or `expect` body, which takes the rest of the
  tactic; and it is shown only when the failing stage's error is the error
  EasyCrypt reported.
- When EasyCrypt rejects one sentence of a multi-sentence commit, the
  manager says which: "EasyCrypt rejected the committed tactic at sentence
  2 of 3: `inline A B.` Sentence 1 ran before it; the whole commit was
  rolled back, so nothing was committed." It used to say only that the
  commit was rejected. Every arm sees this, the L1 control included. The
  `EasyCrypt error:` line is unchanged, and a batch replay (daemon
  unavailable) reports no index. In a recorded step4_1 run, 41 of 47
  rejections were multi-sentence commits.
- `EC_DAEMON_DISABLE` set after the first EasyCrypt call now takes effect:
  the cached toolchain environment kept the first caller's value, so a
  test's batch variant ran on the daemon after a daemon case.
- Every EasyCrypt check runs one smt portfolio: Z3, CVC5 and Alt-Ergo, those
  the managed Why3 configuration registers, all at once (`-p ... -max-provers
  N`). EasyCrypt's default prover list lacks CVC5, so with this toolchain the
  manager's session, the native companion and the final verification ran Z3
  alone. On the 14 smt failures of a recorded step4_1 run and 13 failing smt
  calls in four verified proofs, Z3+CVC5 proved 6 and 9 (in 0.1-0.4 s) while
  raising the timeout to 5, 10 or 30 s proved none; with Alt-Ergo, 8 and 13.
  Accepted proofs ran no slower. The session keeps a 3 s timeout and the
  final verification 30 s, with the same provers, so a step that only CVC5
  proves in the session is not rejected at verification (the Z3-only
  verification rejected 6 of 7 such proofs). `resolve_easycrypt_declaration`
  and the compiler's declaration loading replay the proofs before the target
  with the session's provers and timeout too; without them a proof that
  needs CVC5 stopped the query with an error for every requested name, and
  a theory listing left out each lemma whose proof failed. Alt-Ergo, part of
  the README install, is used once it is installed in the managed switch.
- Two new candidate compiler slices, in treatment in `proof_state_compiler`:
  - `hypothesis_scope_diagnosis`: after a rejected `smt(...)` or
    `rewrite ... in H` (also under a closing `by`, or as a compound's failing
    stage), the compiler says when the name EasyCrypt could not find is a
    hypothesis of the goal: an `smt` hint is looked up only among global
    lemmas, axioms and theories, and the goal's hypotheses already go to smt;
    `rewrite ... in H` resolves names only in the context before `H`. For
    `smt` it offers, as `Do you mean?`, the same call without that hint when
    EasyCrypt accepts it (`move: H18; rewrite mem_set /=; smt().`). In a
    recorded step4_1 run 3 of 9 name failures were of this kind.
  - `smt_failure_localization`: when a commit fails because an smt call
    cannot prove a goal, the companion reruns the exact tactic in
    EasyCrypt's report and strict modes, and the compiler reports, as facts
    only, which smt call failed first, on how many goals, and whether the
    first failed goal is a program judgment (which smt treats as an opaque
    proposition) or a formula. It stays silent unless the strict run stops at
    the same call with the error EasyCrypt reported, and for a lone smt call.
- Probe cases run through the real manager and compiler, and independent
  audits of every output against EasyCrypt, found and fixed:
  - the native companion ignored a file's `prover [...]` settings and could
    report that a prefix EasyCrypt rejects executes;
  - a prefix that EasyCrypt prints unchanged (`move=> x; move: x`) was said
    to change the goal;
  - a "Do you mean?" for a failing stage dropped the stages after it
    (`; done`), and a prefix written over several lines produced nothing;
  - intro repairs of `move=> [...]` were dropped (only `move => [...]` was
    shown);
  - relation-bridge text claimed a formula-level, equality-only
    `transitivity`, which EasyCrypt does not have; its choice list gave
    premises in the opposite order to the goals `first last` leaves;
  - a valid tactic ending in a comment after its final dot was rejected, the
    manager having appended a `.` after the comment;
  - output containing `[error]` (for example `idtac "[error] x"`) counted as a
    rejection;
  - the goal block ended with EasyCrypt's `[N|check]>` prompt;
  - the EasyCrypt error line was cut at 280 characters (now 1200);
  - an unterminated compound got no compound diagnosis;
  - a compound that does not parse was described as if its stages ran.
- resolve_easycrypt_declaration and the compiler's declaration loading now
  resolve operators, types and labelled axioms (they missed every one), keep
  a batch in order, and resolve where the target's proof is open
  (section-local names were missed, later declarations found). The tool is
  described as the way to reach names that clones generate, which literal
  search cannot find.
- The compound-tactic diagnostic ends with EasyCrypt's report. It no longer
  closes with "submit them alone, or fix the failing suffix and resubmit the
  compound. The compiler does not choose between these options.", which
  agents never acted on (0 of 17 in the step4_1 run).

## 0.3.3 (2026-11-12)

- Managed Codex proof nodes no longer pass `--disable` for features that
  `codex features list` marks removed. codex-cli 0.166 answers that flag for
  `unified_exec_zsh_fork` with a notice before the turn starts, which the
  provider event guard rejects, so every Codex proof node stopped before its
  first turn.
- In eval mode, an agent read of a manager or proof-tool bridge module
  (for example `workflow/node/node_memory.py`) is denied again. The check
  matched only the flat `workflow/<name>` layout that the 2026-08
  restructure replaced with layer subpackages, so such reads were recorded
  as allowed sources.
- EasyCrypt comments are read with EasyCrypt's own rules (nesting, strings,
  the `(*)` operator) everywhere a proof or declaration is located: an
  admit-only proof hidden by a nested comment is detected, and a lemma
  inside a comment or after a `(*)` operator is no longer taken for a
  declaration or swallowed.
- The run report attaches Claude transcripts found by time only for nodes
  that predate session registration. Before, a crashed Claude session in a
  current run could attach unrelated Claude sessions of the same user.
- The `SHANNON_*` settings registry matches the code: real settings such as
  `SHANNON_WHY3_CONFIG` no longer draw an unknown-setting warning, and seven
  settings nothing reads now do.
- `session_cli -verify` is removed. Nothing in the runtime called it, and it
  was a second implementation of single-lemma verification that wrote the
  same `verification.completed` event as the authoritative offline
  verification in `workflow/agents/prover_writeback.py`; readers take the
  latest such event, so a manual `-verify` could change a session's reported
  verification status. Use the prover's offline verification instead.
- `session_cli -deltas-only` is removed; nothing passed it.
- `orchestrator --max-iterations` and `--prover-mode` are removed; neither
  changed a run. A saved `config.json` that still carries `max_iterations` or
  `prover.mode` loads as before.
- Package `__init__` modules re-export only the names imported through
  them, so importing a small module such as
  `workflow.proof_state_compiler.profile_ids` no longer loads the compiler
  service. Import other names from their defining submodules.
- The interleaved runner, its inner job workers and the inner runner stop
  their children through one shared signal ladder with unchanged signals and
  grace periods; a runner that finds its child's process group already gone
  now reaps the exited child.
- A flaky test can be quarantined in `tests/quarantine.json` with a reason, an
  issue and an expiry date; normal runs skip it, and an expired or incomplete
  entry fails the suite.
- Repository tests lock the interleaved product's boundaries: nothing outside
  `workflow/interleaved/` imports it, and it uses only a declared set of
  runtime modules and no private names. `ec_services.shutdown_ec_daemon`
  replaces the private `_shutdown_ec_daemon`, and the warm handoff splits and
  strips EasyCrypt text with the shared `proof_text` layer.
- Documentation: `docs/ARCHITECTURE.md` is the single architecture map and
  now describes the proof-node turn and the change rules; README#install is
  the only installation guide; public files no longer link documents the
  public tree leaves out.

## 0.3.2 (2026-11-01)

- LICENSE and README now say that the vendored EasyCrypt's inifiles library
  is licensed under the LGPL 2.1, whose text ships in `licenses/`.
- Tests are grouped by subsystem under `tests/public/` (`core`, `compiler`,
  `workflow`, `eval`, `repo`), with shared builders and fakes in
  `tests/helpers/`. Run a test through pytest; test modules no longer set
  up `sys.path` themselves. CONTRIBUTING.md says where a new test goes.
  Tests that need the EasyCrypt toolchain carry the `easycrypt` marker, so
  `pytest -m "not easycrypt"` runs the rest without the toolchain.
- Test fixtures, helpers and comments use synthetic identifiers, and a
  ChaChaPoly fixture keeps only the fields its test reads.
- `$prove` and `/prove` no longer replace an existing proof that fails to
  verify with `admit`. The source file changes only when a verified proof
  is written back. Write-back now checks a hidden copy next to the file and
  moves it into place only after it passes, so an interrupted run never
  leaves an unverified proof behind, and an edit made during the check is
  kept.
- The single-lemma precheck runs once the run's why3server is up and
  ignores declarations in comments and strings. When EasyCrypt gives no
  verdict on an existing proof (a why3server failure or a timeout), the run
  stops as `infrastructure_invalid` instead of searching for a lemma that
  may already be proved. A missing lemma or file is reported without
  starting a search, `equiv`, `hoare` and `phoare` targets are recognised,
  and a target without its own `qed.` is no longer reported as verified on
  the strength of the next lemma's proof.
- Tactics are committed exactly as submitted. A clean-up meant for shell
  output cut `elim: s => [|head tail ih].` down to `elim: s => [.` and
  turned `/\!` into `!`.
- After a daemon timeout, an EasyCrypt exit or an out-of-step pipe, the
  session is replaced and replayed from its committed history. Every later
  reply used to arrive one command late, so the agent could see a goal that
  did not match its history, or have a valid tactic rejected. A failed
  session open, a close during a running request, and a failed rollback
  after a rejection no longer leave a session inconsistent.
- Batch EasyCrypt runs stop after 600 s, and an EasyCrypt process the
  manager timed out can no longer overwrite the session's output files.
- A compound tactic with a space before `;` (`wp ; transitivity y.`) no
  longer silences the compiler for that turn.
- A node whose compiler changes the proof session stops as
  `compiler_read_only_violation` instead of serving inconsistent state.
- A node restored from a resume capsule gets its route history back, and
  for the same node id its pre-rewind restore point. Both were silently
  dropped, so capsule history shrank with each generation.
- Restart, rewind, restore and amend turns report `accepted` and
  `changed`; a replay that stops part way reports `partial_success` and the
  step where it stopped.
- `finish` while goals are open is accepted as a give-up even after an
  `admit.` was committed. `qed`, and `finish` once the goals are closed, are
  still refused while an `admit.` remains.
- Tree search: a child branch that fails to start no longer ends the whole
  run. A failed or interrupted start, or an error in the supervisor loop,
  reaps the workers already started and still archives the session
  directories, resume capsules and partial prefix. A healthy node is no
  longer killed to make room at capacity, a node that just exited no
  longer makes the capacity loop spin, a failed Layer-3 capsule selection
  is not retried every second, the winner's final output is no longer
  truncated, no worker is left running at the end, and worker output lines
  that arrive together are handled in one poll.
- A worker that receives SIGTERM or SIGINT no longer deadlocks before
  writing its safe-stop checkpoint.
- Two runs of the same lemma started in the same minute get separate run
  directories and no longer shut down each other's EasyCrypt daemon.
- Eval metrics no longer count a reverted no-op commit, a premature `qed.`
  the manager never ran, or a commit without an execution result as an
  accepted commit. Recorded no-op commits already carried an error, which
  earlier versions counted as a failure, so accepted-commit counts and
  rejection rates computed from recorded runs do not change. Blind-retry
  runs are counted per node, and `final_proof_length` is now the tactic
  count of the verified proof, including a prefix replayed from a resume
  capsule; for resumed runs it is larger than before.
- An interrupted or failed eval suite marks its manifest `interrupted` or
  `failed`, and an `output_dir` outside the working directory no longer
  stops the suite.
- `-verify` recognises a session proof that ends with `TAC. qed.`, and
  `commit_chain` reports the EasyCrypt error of the step that failed.
- `orchestrator --human-proof-dir` is removed; `--max-iterations` is kept
  for compatibility and documented as ignored.
- One EasyCrypt text layer now splits sentences, masks comments and strings,
  reads prompts and finds a lemma's declaration and proof for every caller.
  The copies it replaced disagreed. As a result:
  - `[1 .. 2]` is no longer cut at `..`.
  - Write-back can no longer overwrite the `equiv` declaration that follows
    the target.
  - A commented-out lemma or a clone override is no longer taken for the
    target.
  - Opening a target proved by a one-line `by` no longer produces a file
    EasyCrypt rejects.
  - The extracted-lemma check no longer admits the target's own `by smt(...)`,
    which let the precheck report a lemma as verified without running its
    proof; it also refuses a target whose proof is never closed.
- A tactic whose text looks like a backend flag is no longer misread as one
  when the manager classifies its own backend calls.
- A rewind, restore or amend late in a long proof no longer makes the node
  unhealthy. The turn budget was fixed at launch from the starting history,
  while such a turn replays the whole current history. The budget now
  covers the longest history a node can reach, and Claude receives the same
  tool timeout as Codex instead of its 30-minute default. Setting
  `SHANNON_REPLAY_AGG_BUDGET` to 0 or less no longer shrinks every turn to
  600 s.
- A proof node now watches its own manager. A turn that spends 300 s
  outside any EasyCrypt call, a call that runs 30 s past its own timeout,
  or a dead tool endpoint is recorded as `manager_turn.stalled`, with thread
  stacks, in the manager audit log. `SHANNON_MANAGER_STALL_WATCHDOG` selects
  `report` (the default: record only), `enforce` (the node exits with code
  75 and the tree search respawns it from its last checkpoint) or `off`.
  Such a hang used to keep the node blocked until the run ended.
- Rewind, restore and amend no longer restart EasyCrypt and replay the
  whole kept history: the persistent daemon backtracks with EasyCrypt's
  `undo`, and restore and amend replay only the part that differs. A
  rejected or no-progress commit and `undo_last_step` also keep the daemon
  session instead of rebuilding it. Rewinding a 90-command proof by a few
  steps takes about 0.2 s instead of 10 s, and a commit after a rejection
  about 0.2 s instead of 3 s. A history containing a `pragma`, a rewind into
  a multi-command commit or onto a closed proof, and any mismatch fall back
  to the old restart and replay. The kept prefix is no longer re-checked,
  rewinds no longer emit per-step `replay_prefix_step_*` actions, and the
  tree search now counts a rewind like an undo when it measures progress.
- A tactic that EasyCrypt needs more than 60 s for no longer gets stuck.
  The daemon gave each committed or replayed transaction 60 s, while the
  manager gives a commit call 180 s; past 60 s the commit fell back to batch,
  which ran the slow tactic twice, and once it was in the history every
  later commit ran past 180 s. The daemon's limit is now the manager's
  budget less 10 s (170 s, `SHANNON_EC_STEP_TIMEOUT`), for replays too, and
  a transaction that runs past it is rejected on the daemon with
  `EasyCrypt did not finish this transaction within 170 s` instead of
  falling back to batch. A daemon started by an older version ignores the
  new limit and falls back as before.
- A daemon attempt that is known to fail is no longer repeated on every
  commit. When the daemon cannot be spawned (each attempt waited 10 s), the
  session does not try again for 5 minutes. When a committed transaction
  does not replay on the daemon, the session skips the daemon for 10 minutes
  while the history still starts with that transaction; when EasyCrypt
  rejects the lemma's context, for 10 minutes while the source file is
  unchanged. Those
  commits run in batch as before, with `negative cache: <reason>` in the
  `ec.routing` detail; each new entry is recorded once as an
  `ec.daemon_unavailable` event, and `-start` clears them.
- A commit that runs in batch runs EasyCrypt once instead of twice. The
  first run only rebuilt the state before the commit, which the session
  already keeps; goal counts and no-op detection now read that state, as
  daemon commits always did, with the same results. A reverted no-op in
  batch now leaves the compressed state in `current.out`, as on the daemon,
  instead of the whole replay.
- A manager backend call that times out no longer leaves EasyCrypt running.
  Only `session_cli` itself was killed, and the `easycrypt` it had started
  for a batch commit kept the CPU until it finished. `session_cli` now runs
  in a process group of its own, which is stopped as a whole on a timeout or
  an interrupt; the daemon, which detaches, is not affected.
- A supervisor that has to SIGKILL an orchestrator now also stops the run's
  EasyCrypt daemon. The daemon runs in a session of its own, so reaping the
  recorded process groups missed it; the orchestrator now names the run's
  daemon socket in the worker manifest, and reaping stops the daemon that
  still serves it.
- Project-level runs:
  - Cross-run `--resume-job` works for projects whose `artifact_root` is
    not the ChaChaPoly reference's, and a broken continuation chain no
    longer crashes the runner.
  - The runner handles SIGTERM and SIGHUP like Ctrl-C: it stops the
    overall agent, cancels jobs, runs the final check and writes the
    verdict.
  - Each run directory has a manifest from the start (`preflight_running`,
    `running`, `preflight_failed`, `runner_failed`). A missing or signed-out
    provider is reported before the EasyCrypt source preflight, and the
    Claude preflight checks that the CLI accepts `--max-turns`.
  - `proved` is refused when a job ran from a commit that differs from the
    starting commit outside the target.
  - Killed or crashed jobs end as `infrastructure_invalid`, and their lanes
    (worktree and EasyCrypt daemon) are removed. A reused process id is no
    longer mistaken for a worker, and worker heartbeats continue while
    results are collected.
  - Sessions receive the library include directory, resources resolve
    against every include directory, and lanes check them out. A project
    with more than one library include directory is rejected for now.
  - Auxiliary jobs of the ChaChaPoly reference project start again. Their
    lanes did not check out the project file, so every job failed at start.
  - The project is passed explicitly from each entry point instead of being
    read from an environment variable when modules are imported, job states
    follow an explicit transition table, a closed job is no longer rewritten
    by its worker, and a cancel request is no longer lost.

## 0.3.1 (2026-10-28)

- Installing Shannon Prover no longer installs litellm, anthropic, openai
  and pexpect. Nothing imported them: the agents run through the Codex and
  Claude command-line tools. The locked environment is now pytest and its
  dependencies, about 7 MB instead of about 120 MB.
- A single-lemma proof is no longer reported verified when EasyCrypt accepts
  it without checking a goal. The guard used to match only a literal
  `admit.`, so `admit; trivial.`, `by (admit).`, `try admit; done.`, the
  `admitted` proof end, `exit.`, `abort.` or `pragma reset.` followed by a
  restated lemma, and `pragma Proofs:weak` or `Proofs:report` followed by
  `smt()` all passed with a "proof" of `false`. The guard now reads text as
  EasyCrypt's lexer does, so comments, string literals and operators such
  as `(*)` cannot hide these. Write-back rejects each of them, a file with
  `exit` or such a pragma stops the run with an explanation, a proof left
  open at the end of a file no longer counts as already proved, and
  verification deletes a `.eco` cache next to the checked file, since
  EasyCrypt skips checking a file whose cache it accepts.
- A project-level run is no longer reported `proved` when the target uses
  one of those constructs. Its final check matched only a literal `admit.`;
  it now rejects every form above anywhere in the target, and auxiliary
  lemma imports and finished auxiliary jobs apply the same rule.
- A project-level run is no longer reported `proved` when, by its end, a
  tracked file other than the target differs from the starting commit, a new
  unignored file exists outside the run artifacts, or the managed EasyCrypt
  toolchain changed. The overall agent can write the whole checkout, so the
  final check could otherwise run a modified verifier or dependency. The
  manifest lists such changes as `checkout_integrity_violations`.
- Proof verification and why3server reuse now accept only a why3server
  socket owned by your own account. The sockets live at predictable `/tmp`
  paths, so on a shared machine another account could have answered every
  SMT call as proved.
- The backend `session_cli -verify` check now fails when EasyCrypt exits
  with an error, is killed, runs past ten minutes, or leaves the proof open.
  It used to pass whenever the output contained no `[error` line.
- SECURITY.md now states what each agent can do on your machine. It used to
  say that the agent tools' own configuration and sandbox settings govern
  their access, but Shannon ignores your Codex configuration and rules,
  never asks for approval, and runs the project-level overall agent without
  a sandbox.
- A single-lemma run or the demo suite no longer blocks a later
  project-level run. Both wrote run bundles to a new, untracked
  `agent_view_runs/` directory, and a project-level run refuses a checkout
  with untracked files. Shannon now marks a bundle directory it creates as
  ignored by Git.
- The suite example in `eval_suite/README.md` now runs; it lacked the
  target `id` and named the output key `output_root` instead of
  `output_dir`.
- The public tree no longer includes a research campaign suite that named
  unreleased profiles and stopped with `ModuleNotFoundError`, or the
  scheduler that only that suite used. A missing research package now
  reports an unknown profile.
- The documented first run now works. The bundled examples already contain
  their proofs, so `$prove PIR_correct` only reports that the lemma is
  verified; the README and the `$prove` skill now point a first run at the
  PIR demo suite, which proves a proof-stripped copy, and the skip message
  says how to try the prover on a proved lemma.
- Choosing another model, corrected from the 0.3.0 note: `$prove` and
  `/prove` take only a lemma name, so run the orchestrator command they use
  with a different `--prover-model`. `/prove` uses `claude-opus-4-8` unless
  a model is named. Project-level models are set in
  `workflow/interleaved/agent_profiles.json`.
- The README and the project-level guide now give the sign-in steps, say
  that project-level runs accept only a ChatGPT or Claude account login,
  describe what the overall agent can access, and say that the bootstrap
  needs network access and a Git clone. They also give rough durations.
- The public compiler design document no longer points at a tag that
  exists only in the private repository, and the public export now rejects
  such tag names.

## 0.3.0 (2026-10-27)

- Concurrent proof nodes in one checkout no longer lose compiler help at
  random. Every native EasyCrypt query first runs `dune build` in the shared
  companion directory, and dune refuses to start while another instance is
  running there, so the query failed and the compiler silently skipped that
  turn. Companion builds now take turns through a file lock.
- The compiler no longer fails when the agent submits a tactic after the
  proof is already closed. A failed tactic there still made recovery
  features ask EasyCrypt for a diagnosis, which EasyCrypt refuses without an
  open goal; the planner now records a typed abstention instead. The agent
  sees the same turn as before.
- Compound-tactic diagnosis no longer fails when the agent's tactic clashes
  with an existing name (`move=> H` when `H` exists) or clears a hypothesis
  that is still used. EasyCrypt reports these outside its ordinary tactic
  errors; they escaped the native adapter and failed the whole native batch.
  They are now diagnosed with EasyCrypt's own message. The same holds for
  the intro-pattern, PHL-transitivity and eager-while recognizers, which run
  the agent's tactic themselves: a nested `move=> [H [a b]]` whose `H`
  already existed, or an `eager while` invariant that does not type, failed
  the batch there too.
- Native diagnoses now carry EasyCrypt's message for typing errors, alias
  clashes and failed `apply` instances instead of the OCaml exception name,
  such as `EcLib.EcTyping.TyError(_, _, _)`. A compound-tactic diagnosis
  quotes this message to the agent when part of the tactic succeeded.
- An attempted `call` whose native diagnosis ends in an internal EasyCrypt
  assertion is reported as undiagnosed. It used to be labelled a
  call-applicability failure, which the transport rejects, so the whole
  native batch failed and the compiler skipped that turn.
- The typed-state projection accepts `() <- e`, the empty tuple target that
  `inline *` produces when a unit argument meets a procedure declared
  without parameters. Such states used to lose their native projection.
- Native semantic protocol schema 20. Each compiler feature that explains a
  failed tactic now brings its own EasyCrypt realizer, and the compiler asks
  EasyCrypt to run only the realizers of the features it enables, so a disabled
  feature does no native work. What the agent sees is unchanged.
- Compound-tactic diagnoses quote the accepted prefix once in their
  explanation instead of up to five times. Long compound tactics, as Opus
  5.5 writes them, pushed 15 of 50 recorded diagnoses past the 700-byte
  delivery budget, so the agent never saw them; now only those with the
  longest prefixes still exceed it.
- Arms that never show compiler output (L1 and hidden audits) get a prompt
  that does not mention a compiler, and a suite can give each arm's output
  directory a neutral name, since the agent sees paths under it. The
  production treatment's prompt is unchanged.
- Eval suites can give every arm the manager-owned source navigation tools
  (`source_navigation: true`); each arm is bound to its own proof-stripped
  source copy before any model starts. Suites previously never enabled them.
- Claude workers survive a safety-classifier retry. The note the CLI
  injects before retrying counted as a protocol violation, which killed the
  worker and restarted it with a fresh context.
- Claude eval workers run without built-in tools or slash commands; with
  CLI 2.1.311, calling one was a capability violation that killed the worker.
  Models with a 1M-token context window swap context at 400k tokens instead
  of 140k, and a worker that exits with an error writes the reason to its
  stderr log.
- The Codex backend now defaults to `gpt-6-astra` instead of `gpt-5.6-sol`,
  still with high reasoning effort. Runs that name a model are unchanged; if
  your account cannot use GPT-6, select an available model with
  `--prover-model` or the suite `model` setting.

## 0.2.0 (2026-09-30)

- Keep Why3 solver configuration inside the managed toolchain. Runtime checks
  are read-only, and `--configure-solvers` refreshes configuration without
  rebuilding EasyCrypt or replacing the user's global settings.
- Make production runtime and compiler feature tests runnable in the public
  source tree; retain research configuration and campaign tests privately.
- Document system build dependencies, solver installation and migration for
  existing installations; refresh solver configuration explicitly in CI.
- Clarify that both project-level agents default to Codex, and add a reading
  guide to the compiler design.
- Install the pinned SMT solvers in CI through one shared action, and rebuild
  the cached EasyCrypt toolchain whenever the bootstrap script changes.

## 2026-09-29

- Serve the website from the `gh-pages` branch. The recorded run bundles it
  displays no longer live in the main branch, which shrinks a checkout from
  about 17,000 files to about 1,000.
- Publish the test suite and add continuous integration; document the SMT
  solvers EasyCrypt needs.
- Add contribution guidelines, a security policy, a code of conduct, and this
  changelog.

## 2026-09-28

- Unknown lemma names: when a lemma name written by the agent does not
  resolve, EasyCrypt looks for declarations with the same last name
  component and checks them at the current goal. If exactly one of them makes
  progress, the agent gets a checked "Do you mean?" suggestion.
- Operation-binding feedback no longer states facts EasyCrypt has not
  established. This covers the argument-layout diagnostic, the "no completed
  instance" diagnostic, implicit arguments, and definitions that unfold into
  further arguments.
- Native semantic protocol schema 19.
- Claude Code system notices are accepted at any point of a turn.

## 2026-09-10

- Dilithium and ChaChaPoly proof narratives on the website.
- Fixes to the shared handoff between the overall and auxiliary-lemma agents.

## 2026-09-09

- Proof case studies on the website.
- OpenAI Codex with `gpt-6-astra` as the default for both project-level
  roles.

## 2026-09-05

- Project-level (interleaved) proving: Shannon proposes and revises the proof
  decomposition as well as proving the individual lemmas.
- Updated website and auxiliary-lemma agent workflow.

## 2026-08-19

- Lighter runtime structure, a production boundary that ships only the
  treatment configuration, and a live-verified public demo.

## 2026-08-16

- Proof-state compiler v2.

## 2026-07-09 – 2026-07-20

- Initial public release (0.1.0), benchmark browser, and project website.
