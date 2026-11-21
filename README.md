# cminorcc

A compiler for **C Minor** (course SRS v1.0), written in Python 3. It reads one `.cm` file and produces x86-64 assembly for Linux through the QBE backend:

```
source -> tokens -> AST -> symbols/diagnostics -> student IR -> QBE IL (.ssa) -> qbe -> .s
```

`gcc` only assembles and links the `.s`. The program's only output is the exit status of `main`.

## 1. Dependencies

| Tool | Version tested | Source |
|---|---|---|
| Linux x86-64 | Ubuntu 24.04 and 26.04 (WSL2) | https://ubuntu.com |
| Python 3 (standard library only) | 3.12.3 (Ubuntu 24.04); 3.14.4 (Ubuntu 26.04) | `apt install python3` |
| QBE | 1.3 | https://c9x.me/compile/release/qbe-1.3.tar.xz |
| GCC | 13.3.0 (Ubuntu 24.04); 15.2.0 (Ubuntu 26.04) | `apt install build-essential` |
| GNU as (binutils) | 2.42 (Ubuntu 24.04); 2.46 (Ubuntu 26.04) | `apt install build-essential` |
| make, git | any | `apt install make git` |

## 2. Install (once, needs internet)

```bash
sudo apt update
sudo apt install -y build-essential python3 make git curl xz-utils
curl -LO https://c9x.me/compile/release/qbe-1.3.tar.xz
tar xf qbe-1.3.tar.xz
cd qbe-1.3 && make && sudo make install && cd ..
qbe -h
```

## 3. Build

```bash
git clone https://github.com/tahmid-khan-hub/cminorcc.git
cd cminorcc
make          # checks tools
make smoke    # QBE smoke test, expect exit status 0
```

## 4. Run

```bash
./cminorcc prog.cm -o prog.s
gcc -c prog.s -o prog.o
gcc -no-pie prog.o -o prog
./prog; echo $?
```

Other commands:

```bash
./cminorcc --check prog.cm
./cminorcc --dump-tokens prog.cm     # also --dump-ast, --dump-symbols, --dump-ir
./cminorcc --emit-backend-ir prog.cm -o prog.ssa
./cminorcc --capabilities
./cminorcc --help
./cminorcc --version
```

Exit codes: `0` success, `1` source/file/backend error, `2` bad command line.

## 5. Test

```bash
make test        # all tests
make mutations   # 100+ mutated inputs
make evidence    # regenerate docs/evidence/
```

## 6. Documentation

- docs/user_guide.md
- docs/developer_report.md (frontend)
- docs/developer_report_backend.md (backend)
- docs/traceability.csv
- docs/evidence/

### Declaration: Tahmid Khan (frontend)

- **Components:** lexer (`cminor/lexer.py`, `cminor/tokens.py`), parser and AST
  (`cminor/parser.py`, `cminor/ast_nodes.py`, `cminor/ast_dump.py`), semantic analysis
  (`cminor/semantic.py`, `cminor/symbols.py`, `cminor/symbols_dump.py`),
  `cminor/frontend.py`, diagnostics, the frontend tests and the frontend part of the
  developer report.
- **Libraries and tools:** Python standard library only. No lexer or parser generator
  (Flex, Bison, ANTLR or similar) and no third-party compiler code were used. The lexer
  and parser are handwritten recursive-descent code.
- **AI assistance:** I used an AI assistant (Claude) to help with the difficult parts of the
  project, including designing and writing parts of the code, writing tests and
  explaining errors. I reviewed, tested and integrated all AI-assisted code myself.

### Declaration: Rahat (testing)

- **Work done:** set up the reference environment on a laptop (Ubuntu 26.04.1 on WSL2,
  Python 3.14.4, gcc 15.2.0, GNU as 2.46, QBE 1.3), ran the clean-clone check, ran the full
  test suite, saved the results (`docs/evidence/test_results.txt`), wrote
  `docs/test_report.md`, and updated `docs/traceability.csv`.
- **Libraries and tools:** Python standard library only; QBE 1.3, gcc and GNU as.
- **AI assistance:** I used an AI assistant (Claude), through Tahmid, for step-by-step setup
  and testing instructions and for the script that updated the ledger rows.

### Declaration: Md Sajid Mahmud (backend)

- **Components:** student IR (`cminor/ir.py`), AST-to-IR lowering (`cminor/irgen.py`),
  IR-to-QBE lowering (`cminor/qbegen.py`), backend driver (`cminor/backend.py`), command-line
  driver (`cminor/cli.py`, `cminorcc`), the backend and end-to-end tests (`tests/test_e2e.py`,
  `tests/test_backend_cli.py`, `tests/test_real_programs.py`, `tests/test_limits.py`,
  `tests/test_srs_examples.py`, `tests/test_limits_srs.py`, `tests/test_mutations.py`),
  the evidence script (`scripts/make_evidence.py`), the user guide, the backend part of the
  developer report and the backend rows of the traceability ledger.
- **Libraries and tools:** Python standard library only; QBE 1.3, gcc and GNU as. No
  third-party code translates source or IR.
- **AI assistance:** I used an AI assistant (Claude) throughout the backend work: for
  step-by-step explanations of compiler construction, drafts of the code, tests and
  documentation, and for reviewing results. I ran every command and test, read and adjusted
  the code.
