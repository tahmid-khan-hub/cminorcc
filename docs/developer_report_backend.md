# Developer Report: Backend (IR, QBE lowering, driver)

Owner: Md Sajid Mahmud. Covers: student IR, AST-to-IR generation, IR-to-QBE lowering,
backend integration, and the command-line driver.

## 1. Pipeline position

```
source -> tokens -> AST -> symbols/diagnostics        (front end: lexer.py, parser.py, semantic.py)
       -> student IR -> QBE IL (.ssa) -> .s -> .o -> executable
          irgen.py       qbegen.py      backend.py   gcc -c   gcc -no-pie
```

The back end receives an AST that semantic analysis has fully annotated: every expression has
`type` ("int" or "void"), every `Identifier`, `VarDecl`, `Param` and `Call` has a `symbol`, and
every declaration has a program-wide unique `uid` (`cminor/symbols.py`, `SymbolTable.new_uid`).
The back end never runs on an AST that produced a diagnostic.

## 2. Student IR (`cminor/ir.py`)

The IR is a three-address code organised into basic blocks. It is deliberately different from
QBE: variables are plain names (no memory slots, no `alloc`/`load`/`store`), and labels are
`B0, B1, ...`.

**Operands**

| Class | Prints as | Meaning |
|---|---|---|
| `Const` | `5` | integer constant |
| `Var` | `sum.3` | source variable; name plus the declaration's unique `uid`, so shadowed names never collide |
| `Temp` | `t7` | compiler temporary, assigned exactly once |

**Instructions**

| Class | Prints as |
|---|---|
| `Assign` | `x.1 = t3` (destination is a `Var`, or a `Temp` for a snapshot copy) |
| `BinOp` | `t1 = add a.1, 2` (`add sub mul div rem`) |
| `Cmp` | `t2 = le n.1, 1` (`lt le gt ge eq ne`, result is 0 or 1) |
| `UnOp` | `t3 = neg a.1` (`neg not`) |
| `Call` | `t4 = call fact(t3)`, or `call noop()` for a void function |
| `Br` | `br t2, B1, B2` (nonzero goes to the first label) |
| `Jmp` | `jmp B3` |
| `Ret` | `ret t4` or `ret` |

**Structure.** A `Block` is a label plus instructions and must end with exactly one terminator
(`Br`, `Jmp` or `Ret`; see `TERMINATORS` and `Block.terminated`). A `Function` has a name, return
type, parameters and an ordered block list; `IRProgram` holds the functions.

**Dump.** `format_function` / `format_program` produce `--dump-ir`. The output is deterministic:
temporaries are numbered per function in creation order and labels are renumbered in block order.

## 3. AST to IR (`cminor/irgen.py`)

`generate(program)` builds one `ir.Function` per `FuncDef` through `FunctionBuilder`.
Prototypes (`FuncDecl`) produce no IR.

| Source construct | How it is lowered | Where |
|---|---|---|
| Expressions | `expr()` returns the operand holding the result; operands are evaluated left to right, and call arguments left to right | `FunctionBuilder.expr` |
| `x = e` | right side first, then `Assign`; the expression's value is the assigned variable | `expr` (`Assign` case) |
| Read-before-assign rule | if the right operand contains an assignment, the left operand's variable is first copied into a temp, so `x + (x = 5)` reads the old `x` | `snapshot`, `has_assign` |
| `if`, `if/else` | `cond()` jumps to then/else/end blocks | `stmt` (`IfStmt`) |
| `while` | blocks: condition, body, end; `continue` jumps to the condition | `stmt` (`WhileStmt`) |
| `for` | blocks: condition, body, update, end; `continue` jumps to the update block; a missing condition is always true | `stmt` (`ForStmt`) |
| `break` / `continue` | `self.loops` is a stack of `(break_label, continue_label)` | `stmt` |
| `&&`, `\|\|` in a condition | `cond()` tests the left side and jumps past the right side when the result is already decided (short-circuit) | `cond` |
| `&&`, `\|\|` as a value | a compiler variable `sc.<100000+n>` is set to 1 or 0 on separate paths | `logical_value` |
| `!e` in a condition | swaps the true and false labels | `cond` |
| Constant condition | becomes a plain `jmp` | `cond` |
| Code after `return`/`break`/`continue` | `emit()` starts a fresh (unreachable) block, so every block still ends with a terminator | `emit` |
| End of function | a missing final `ret` is added; `finish()` asserts every block is terminated and renumbers labels | `finish`, `renumber` |

## 4. IR to QBE (`cminor/qbegen.py`)

`generate(ir_program)` returns the QBE IL text. **Every source variable and parameter lives in a
stack slot** (`alloc4`) created in the first block, so no phi nodes are needed (allowed by the SRS).
Reading a variable emits a `loadw` into a fresh `%lN`; assigning emits `storew`.

| IR | QBE emitted |
|---|---|
| function header | `export function w $main()` for `main`; `function w $f(w %p.n.2)` or `function $f(...)` for others |
| first block | `%v.n.2 =l alloc4 4` for each variable, then `storew %p.n.2, %v.n.2` for each parameter |
| `Assign` to a variable | `storew <value>, %v.name.uid` |
| `Assign` to a temp | `%tN =w copy <value>` |
| variable used as an operand | `%lN =w loadw %v.name.uid` first |
| `BinOp` | `%tN =w add/sub/mul/div/rem a, b` (`div`/`rem` are signed) |
| `Cmp` | `%tN =w csltw / cslew / csgtw / csgew / ceqw / cnew a, b` |
| `UnOp neg` | `%tN =w sub 0, a` |
| `UnOp not` | `%tN =w ceqw a, 0` |
| `Call` | `%tN =w call $f(w a, w b)`, or `call $f(...)` for void |
| `Br` | `jnz c, @Bi, @Bj` |
| `Jmp` | `jmp @Bk` |
| `Ret` | `ret v` or `ret` |

Names never collide: temporaries are `%tN`, loads `%lN`, variable slots `%v.name.uid`, incoming
parameters `%p.name.uid`. Only `main` is exported.

## 5. Backend integration (`cminor/backend.py`)

`emit_assembly(qbe_text, out_path, diags)` is the only place that runs an external tool on the
generated IL.

1. Write the IL to a temporary `.ssa` file and create a temporary `.s` file, both in the output
   directory (so the final rename is atomic).
2. Run `["qbe", "-t", "amd64_sysv", "-o", tmp_s, tmp_ssa]` with `subprocess.run` and an argument
   list. `shell=True` is never used and file names are never put into a command string.
3. Only if `qbe` succeeded and produced non-empty output, `os.replace(tmp_s, out_path)`.
4. In a `finally` block, delete whatever temporary files remain.

Result: a failure never touches an existing `.s`, and no temporary file is left behind.

| Situation | Diagnostic |
|---|---|
| `qbe` not installed | `BACKEND_ERROR` naming the executable and the attempted command |
| `qbe` rejects the IL | `BACKEND_ERROR` with the command, exit status and `qbe`'s message |
| `qbe` exceeds 20 s | `BACKEND_ERROR` (timeout) |
| output directory missing or read-only | `IO_ERROR` |

`qbe` has no `--version` flag, so `--capabilities` reports the tested release (1.3) and whether
`qbe` is found on `PATH`. The assembler and linker (`gcc -c`, `gcc -no-pie`) are run outside the
compiler and only ever receive `.s` and `.o` files, never C Minor source.

## 6. Command line (`cminor/cli.py`)

`main()` validates the arguments, then `run()` executes the stages in order and stops at the first
stage that reports an error. Wrapper script `cminorcc` runs `python3 -m cminor.cli`.

| Flag | Stops after |
|---|---|
| `--dump-tokens` | lexer |
| `--dump-ast` | parser |
| `--dump-symbols`, `--check` | semantic analysis |
| `--dump-ir` | IR generation |
| `--emit-backend-ir` | QBE lowering (stdout, or `-o path`) |
| none | assembly (`-o path`, default `<input>.s`) |

Exit codes: 0 success, 1 source / file / backend error, 2 invalid command line. Diagnostics go to
stderr, dumps and backend IL to stdout. `--backend=llvm` is rejected with exit 2. Any unexpected
Python exception is reported as an internal compiler error with exit 1, never a traceback.
The input file is checked first: if it is larger than 32768 bytes, `run()` reports `LIMIT_ERROR` and stops before reading it.

## 7. Key design decisions

- **Stack slots instead of SSA.** Simpler to generate and to check by hand; QBE's own passes
  clean up the result. The cost is extra loads and stores, which does not matter here.
- **Unique variable ids from the front end.** Shadowing is solved once, in semantic analysis, so
  the back end only has to print `name.uid`.
- **Snapshot rule.** Reading a variable before a later assignment in the same expression must see
  the old value (left-to-right evaluation). The copy is only emitted when the right side really
  contains an assignment, which keeps normal output clean.
- **Conditions as jumps.** Short-circuiting falls out of the control flow, so the right operand is
  never evaluated when it must not be.
- **Fresh block after a terminator.** Dead code still produces valid blocks, which QBE requires.

## 8. Tests and evidence

| What | Where |
|---|---|
| IR and QBE for hand-built ASTs, run end to end; determinism; block well-formedness | `tests/test_e2e.py` |
| Real `.cm` programs through `./cminorcc`, error cases, `.s` preserved on failure, deterministic dumps, CRLF | `tests/test_real_programs.py` |
| Backend failures (invalid IL, missing `qbe`, missing or read-only directory) and the CLI rules | `tests/test_backend_cli.py` |
| 32 KiB input limit: exactly 32768 bytes accepted, 32769 rejected with `LIMIT_ERROR` | `tests/test_limits.py` |
| SRS Appendix B examples B.1 to B.5 (4 positive programs run to exit 0, 20 negative cases with category and location) | `tests/test_srs_examples.py` |
| SRS minimum limits end to end (32 functions, 6 parameters, 64 locals, 16 nesting levels, 2048-character lines, 4000 tokens) and just-above-limit behaviour | `tests/test_limits_srs.py` |
| 117 malformed or mutated inputs, 5 s timeout each, no crash | `tests/test_mutations.py` |
| Full pipeline trace and one failing example per error category | `scripts/make_evidence.py`, output in `docs/evidence/` (for example `04_student_ir.txt`, `05_backend_il.ssa`) |

Run everything with `make test`, or `python3 -m unittest discover -s tests`.

## 9. Known limitations

- Input larger than 32768 bytes is rejected with `LIMIT_ERROR` in `cli.py` (`MAX_INPUT_BYTES`, checked at the start of `run()` before the file is read). Token-count and nesting limits are handled by the front end (see the front-end report).
- The target is fixed to `amd64_sysv`; there is no LLVM backend.
- `qbe` has no version flag, so the reported version is the release we built and tested.
- The backend does no optimization (see section 10).

## 10. Optimization

The compiler performs no student-developed optimization (OPT-IR-001 is not claimed). The student IR is lowered exactly as generated: there is no constant folding, constant propagation or dead-code elimination. Any optimization visible in the generated assembly comes from QBE's own internal passes, which earn no student credit (EXT-005, CM-CG-006). `./cminorcc --capabilities` reports `extensions: none`.