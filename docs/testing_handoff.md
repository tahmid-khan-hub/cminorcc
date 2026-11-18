# Testing hand-off (backend owner → tester)

Project: C Minor compiler `cminorcc`, SRS v1.0 (9 Oct 2026). Branch `backend/ir` has the full pipeline working end to end. This file says what already exists, what the SRS requires from testing, and what is still missing.

## 1. How to run what exists

```bash
cd ~/projects/cminorcc
python3 -m unittest discover -s tests -v     # 14 tests (end-to-end, backend failures, CLI table, real programs)
python3 tests/test_frontend_negative.py       # 33 frontend negative cases (plain script, not unittest yet)
python3 scripts/make_evidence.py              # regenerates docs/evidence/* (26 checks)
./cminorcc prog.cm -o prog.s && gcc -c prog.s -o prog.o && gcc -no-pie prog.o -o prog && ./prog; echo $?
```

Useful flags: `--check`, `--dump-tokens`, `--dump-ast`, `--dump-symbols`, `--dump-ir`, `--emit-backend-ir -o x.ssa`, `--capabilities`, `--version`.
Exit codes: 0 success, 1 source/file/backend error, 2 bad command line. Diagnostics go to stderr, dumps to stdout.
Set `CMINORCC_DEBUG=1` to see Python tracebacks instead of "internal compiler error".

## 2. What the SRS requires from testing (exact IDs)

| ID | Requirement | Status |
|---|---|---|
| CM-VER-001 | Every COMPULSORY requirement ID has a traceability record: test/inspection, expected, observed, evidence. No untested requirement may be marked complete. | **Not started** (ledger CSV) |
| CM-VER-002 | At least 50 distinct positive/negative cases covering grammar, precedence, comments, rejected directives, scopes, function signatures, control flow, short-circuit, calls, recursion, int behavior, diagnostics, output preservation | ~30 exist, need 50+ with a case list |
| CM-VER-003 | Execution tests run through our own pipeline, compare `main` exit status. No original C is ever given to GCC/Clang | Done for 11 programs; extend |
| CM-VER-004 | Reproducible build/test commands, tool versions and exit statuses recorded | Partly (`07_toolchain_log.txt`) |
| CM-VER-005 | Execution cases must avoid undefined behavior (overflow, divide by zero, INT_MIN/-1, uninitialized reads). Negative tests check nonzero exit and a meaningful location | Rule for test authors |
| CM-NFR-002 | Minimum limits must work (table below) | **Not tested** |
| CM-NFR-003 | 100 distinct malformed/mutated inputs, 5 s timeout each, no crash/hang; unknown outcome = fail | **Not started** |
| CM-CHG-003 | Every corrected defect gets an automated regression test | Rule for the whole team |
| CM-DEL-004/005 | Evidence (tokens, AST, symbols, IR, IL, .s, .o, exe, one loop + call trace, failure diagnostics) and test results + ledger | Evidence done; ledger/results pending |

Minimum limits that must compile and run (CM-NFR-002 / section 12):

| Dimension | Minimum |
|---|---|
| Input size | 32 KiB valid input, 4,000 tokens |
| Nesting | 16 block levels and 16 expression levels |
| Definitions | 32 user functions, 6 parameters each |
| Locals | 64 declarations in one block |
| Line length | 2,048 characters |

Write a generator script for these (one program per row, plus one just over the limit where we claim a `LIMIT_ERROR`).

## 3. The normative examples to turn into tests

- Appendix B.1–B.4 (four positive programs) must exit 0. B.3 is the key one (for-continue, shadowing, short-circuit skipped assignments).
- Appendix B.5 has 19 negative/boundary rows. Each needs one test with the expected category:
  `#include` at line start, `%:define X 5` (both UNSUPPORTED_PREPROCESSING_DIRECTIVE); `// #include` and `int/**/name = 1;` must be valid; unterminated comment (LEXICAL_ERROR); `0x10`, `2147483648`, `012` (UNSUPPORTED_FEATURE); duplicate declaration (NAME_ERROR); `int x[2];`, `float x;`, `int *p;` (UNSUPPORTED_FEATURE); `int f(void);` with no definition (NAME_ERROR); `break;` outside loop (CONTROL_FLOW_ERROR); missing top-level final return, `return;` in `int main`, `return 1;` in void function (RETURN_ERROR); `x++` (UNSUPPORTED_FEATURE); nonexistent backend executable (BACKEND_ERROR, existing .s preserved); unwritable output directory (IO_ERROR, existing .s preserved).
  Backend rows (the last two) are already covered by `docs/evidence/errors/` and `tests/test_backend_cli.py`; the rest should be checked against the frontend.
- Wrap negative snippets in an otherwise valid program when needed, and check the reported line/column points at the real offending input.

## 4. Mutation / malformed input plan (100 inputs)

Start from the 11 valid programs in `tests/test_real_programs.py` and B.1–B.4, then generate by script (deterministic seed) and run each with a 5 s timeout, asserting: exit code is 0, 1 or 2 (never a traceback/signal), no output `.s` on error, finished under 5 s. Suggested mutation kinds: delete/duplicate/swap a token, truncate the file at random points, insert stray characters (`@ $ ` \ " '`), unbalanced braces/parentheses, replace keywords, huge literals, non-ASCII bytes, NUL bytes, CRLF mixes, very long identifiers, deeply nested parentheses/blocks (go past 16 on purpose), empty file, file with only comments. Keep each mutated input as a file so failures are reproducible.

## 5. Known gaps and risks (please test these first)

1. **`LIMIT_ERROR` is not implemented anywhere.** The SRS allows rejecting oversized input with a controlled LIMIT_ERROR, but only above the stated minima. Input-size check will be added in `cli.py` (backend owner). Token-count and nesting limits belong to the frontend.
2. **Deep nesting may crash the parser** (recursive descent with `sys.setrecursionlimit(10000)`). Must produce a controlled error or work; never a Python traceback or segfault. Test 16 levels (must work) and e.g. 5,000 levels (must not crash).
3. **`int x = x + 1;`**: the semantic analyzer treats the name as not yet declared in its own initializer. The SRS is silent; confirm with the teacher and record the decision.
4. `tests/test_frontend_negative.py` is a plain script, not a unittest, so `unittest discover` does not run it. Ask the frontend owner to wrap it, or call it from a unittest.
5. `run_frontend` in `frontend.py` needed `return result` at the end. Check it is in `main`.
6. The BACKEND_ERROR message for a missing `qbe` does not print the attempted command. CM-DIA-001 says external-tool errors should identify the tool, command and exit status; check and report.
7. The only observable output is `main`'s exit status (0–255 on Linux). Do not write tests that return values above 255 or negative values and expect them literally.

## 6. Traceability ledger (CM-VER-001)

Create `docs/traceability.csv` with columns: `Req ID, Description, Test / inspection, Expected, Observed, Evidence file, Status`. One row per COMPULSORY ID. IDs in the SRS:
CM-SCP-001..007, EXT-001..010, CM-LANG-001..006, CM-LEX-001..007, CM-SYN-001..005, CM-SEM-001..007, CM-EXP-001..008, CM-STM-001..006, CM-IR-001..004, CM-CG-001..009, CM-CLI-001..005, CM-DIA-001..004, CM-NFR-001..005, CM-VER-001..006, CM-DEL-001..006, CM-CHG-001..003 (OPT-* are optional; list them as "not claimed").
Process/documentation IDs (EXT-*, CM-DEL-*, CM-SCP-007) are "inspection" rows pointing to a file or document, not a test. Backend owner will fill rows for CM-IR, CM-CG, CM-CLI and the backend parts of CM-DIA/CM-NFR; tester fills the rest. A row is "Pass" only with observed result and evidence file filled in.

## 7. Rules for the whole team

- No test may compile C Minor source with GCC/Clang (EXT-006, CM-VER-003). GCC is only for `.s` → `.o` → executable.
- Every bug fixed gets a regression test (CM-CHG-003).
- Record tool versions: Python 3.12.3, gcc 13.3, QBE 1.3, Ubuntu 24.04 (WSL2).
- Declare AI assistance per course rules (EXT-009, CM-DEL-005).
