# cminorcc

A compiler for **C Minor** (course SRS v1.0), written in Python 3. It reads one `.cm` file and produces x86-64 assembly for Linux through the QBE backend:

```
source -> tokens -> AST -> symbols/diagnostics -> student IR -> QBE IL (.ssa) -> qbe -> .s
```

`gcc` only assembles and links the `.s`. The program's only output is the exit status of `main`.

## 1. Dependencies

| Tool | Version tested | Source |
|---|---|---|
| Linux x86-64 | Ubuntu (WSL2) | https://ubuntu.com |
| Python 3 (standard library only) | FILL IN: `python3 --version` | `apt install python3` |
| QBE | 1.3 | https://c9x.me/compile/release/qbe-1.3.tar.xz |
| GCC | FILL IN: `gcc --version` | `apt install build-essential` |
| GNU as (binutils) | FILL IN: `as --version` | `apt install build-essential` |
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

