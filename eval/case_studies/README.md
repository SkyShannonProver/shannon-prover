# Case studies

Four recorded runs in which Shannon Prover completed a security proof. The
[proof browser](https://skyshannonprover.github.io/shannon-prover/) shows these
files and how each run proceeded.

| Case | What was proved | Run | Agents (outer / inner) | Time |
|---|---|---|---|---|
| [ML-KEM](mlkem/) | CCA security reduction for the supplied ML-KEM formalization | Interleaved, 6 Sep 2026 | GPT-6 Astra / GPT-6 Astra | 9h 50m 57s through final certification |
| [Dilithium](dilithium/) | Security reduction for the supplied simplified Dilithium formalization | Interleaved, 10 Sep 2026 | GPT-6 Astra / GPT-6 Astra | 7h 17m 08s through terminal harness certification |
| [ChaChaPoly](chacha/) | The supplied authenticated-encryption security bound | Interleaved, 26 Aug 2026 | Claude Opus 5 / GPT-5.6 Sol | 5h 07m 05s, recorded end-to-end wall time |
| [MEE-CBC](mee/) | Confidentiality, plaintext integrity and functional correctness | Historical staged campaign, 20–21 Aug 2026 | Claude Opus 5 / Claude Opus 5 | 23–41 min per target, 3 theorems |

Each case is a single recorded run. The run logs, traces and timings come from
the maintainers' recorded runs, which are not part of this repository. The
MEE-CBC campaign predates the current interleaved protocol, and its deep CBC
argument comes from a pre-existing verified library.

## Check the proofs yourself

The runs used EasyCrypt r2026.06. The files here are ported to the release
this repository pins, r2026.10, so that they check with the installed
toolchain. Each case's `PORTING.md` lists every change and why it was needed;
no theorem statement changed, no file contains `admit`, and every declaration
stays on its recorded line. `case.json` gives the recorded SHA-256 of every
file, so the recorded versions can be compared.

After the installation in the [README](../../README.md#install), and with no
model or account login:

```bash
uv run python eval/case_studies/check.py
```

It runs EasyCrypt on each case's final files with the provers and timeout of
Shannon's final verification and prints `PASS` or `FAIL` per file; the four
cases take a few minutes in total. `uv run python eval/case_studies/check.py mlkem`
checks one case.
