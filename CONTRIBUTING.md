# Contributing to Shannon Prover

Thank you for your interest in Shannon Prover. Bug reports, questions,
documentation fixes, EasyCrypt compatibility reports, and code contributions
are all welcome.

## Ways to contribute

- **Report a bug or ask a question.** Open a GitHub issue. Please include your
  operating system, the command you ran, the EasyCrypt receipt printed by
  `uv run python tools/bootstrap_easycrypt.py --verify-only`, and the relevant
  output. Remove API keys, tokens, and private file paths before posting.
- **Improve the documentation.** Small fixes can go straight into a pull
  request.
- **Change the code.** For anything beyond a small fix, please open an issue
  first so that we can agree on the approach before you invest time in it.

Security problems should not be reported in public issues; see
[SECURITY.md](SECURITY.md).

## How pull requests are merged

This repository is published from the maintainers' development repository,
which also holds unpublished benchmarks and experiments. Each public commit is
a release snapshot, so pull requests are not merged here directly:

1. A maintainer reviews your pull request here.
2. An accepted change is applied in the development repository, keeping you
   as a co-author (`Co-authored-by:` trailer).
3. The change appears in the next public release, and the pull request is
   closed with a link to that release.

## Development setup

Follow [Install](README.md#install), including the native/SMT installation
check, before running the checks below. Run commands from the repository root.

Before opening a pull request, run the test suite, check that the demo still
plans correctly without calling a model, and check for whitespace errors:

```bash
uv run python -m pytest -q tests
uv run python -m eval_suite.run --suite eval_suite/suites/demo_pir.json --dry-run
git diff --check
```

CI runs the first two on every pull request. A few tests that depend on
unpublished research material run only in the maintainers' repository, and
maintainers run them before accepting a change.

Tests live under `tests/public/<area>/`, where the area follows the code under
test: `core/` (EasyCrypt runtime and sessions), `compiler/` (proof-state
compiler), `workflow/` (orchestrator, proof-node manager, agents, providers),
`eval/` (benchmark runner, metrics, reports), `interleaved/` (project-level
runs) and `repo/` (repository-wide contracts). Shared builders and fakes
belong in `tests/helpers/`, and fixtures in `tests/public/fixtures/`. Name a
test after the behaviour it guarantees, not the incident that motivated it;
that history belongs in the commit message.

A test that fails intermittently can be quarantined in `tests/quarantine.json`
with a reason, an issue and an expiry date; normal runs skip it until it
expires, and an expired entry fails the suite.

A test that needs the EasyCrypt toolchain carries `@pytest.mark.easycrypt`
(or a module `pytestmark`). Without the toolchain, `uv run python -m pytest -q -m "not
easycrypt" tests` runs the rest; CI runs everything.

## Environment maintenance

Use these commands from the repository root after the initial installation:

| Change or task | Command |
|---|---|
| Python dependencies changed | `uv sync --frozen` |
| EasyCrypt lock or managed opam packages changed | `uv run python tools/bootstrap_easycrypt.py` |
| Solver installed, moved, or updated on `PATH` | `uv run python tools/bootstrap_easycrypt.py --configure-solvers` |
| Check recorded executable, library, lock, and configuration | `uv run python tools/bootstrap_easycrypt.py --verify-only` |

Repeat the [installation check](README.md#4-check-the-installation) after
environment changes. Worktrees share the repository's managed opam root,
switch, and solver configuration; independent clones have their own.
Verification is read-only. Solver configuration is repository-local and
does not overwrite your global Why3 configuration.

For a developer command that calls `easycrypt` directly, use a subshell to
select the managed binaries and pass the solver configuration explicitly:

```bash
(
  shannon_ec_env="$(uv run python tools/bootstrap_easycrypt.py --print-env)" || exit 1
  eval "$shannon_ec_env"
  easycrypt -why3 "$SHANNON_WHY3_CONFIG" config
)
```

## Troubleshooting

**`native companion build failed`.** Show the underlying compiler/linker
error with a direct build:

```bash
(
  shannon_ec_env="$(uv run python tools/bootstrap_easycrypt.py --print-env)" || exit 1
  eval "$shannon_ec_env"
  cd core/easycrypt/native_semantics || exit 1
  dune build ./native_semantic_adapter.exe ./native_state_projection_adapter.exe
)
```

If the linker reports `library 'mpfr' not found` or `cannot find -lmpfr`,
install the MPFR development package from [step 1](README.md#1-system-dependencies-and-solvers).
If MPFR is already installed outside the linker's search paths, expose its
library directory before both installation checks and proof runs. For
Homebrew libraries:

```bash
export LIBRARY_PATH="$(brew --prefix mpfr)/lib:$(brew --prefix gmp)/lib${LIBRARY_PATH:+:$LIBRARY_PATH}"
```

For a custom installation, substitute its actual library directory. Keep the
setting in the shell or launcher used for Shannon; bootstrap does not save it.
A cached native executable can hide a missing link path. To check a fresh
build, run `dune clean` immediately before `dune build` in the subshell above;
this removes only generated native build output. Then rerun the installation
check.

**`uv` disappears during synchronization.** Reinstall a user/system `uv`
outside `.venv` using the [installation guide](README.md#install), then
rerun `uv sync --frozen`.

**Why3 reports a denied socket or `nice()` operation.** Run the bounded check
with the required OS or agent-sandbox permission. Changing solvers or skipping
the check does not fix that permission failure.

**Preflight rejects the agent CLI or login.** Follow
[Agent login](README.md#agent-login). Update the executable selected by
`command -v codex` (or `command -v claude`), then rerun project preflight.
An app update does not ensure the executable on your shell's `PATH` changed.

## Design principles

A few rules shape almost every change; [AGENTS.md](AGENTS.md) and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) describe them in detail.

- **EasyCrypt is the authority on proof semantics.** A proof counts only after
  a fresh EasyCrypt check. Do not re-implement EasyCrypt reasoning in Python.
- **Feedback to the agent must be true.** A compiler feature that cannot
  establish a fact stays silent rather than guessing.
- **Fail closed.** Missing, incomplete, or inconsistent evidence leads to no
  action, not to a best-effort one.

## License

By contributing, you agree that your contributions are licensed under the
[MIT License](LICENSE), the same license as the project.
