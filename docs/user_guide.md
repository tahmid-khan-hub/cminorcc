# cminorcc User Guide

`cminorcc` compiles a C Minor source file (`.cm` or `.c`) to x86-64 GNU assembly (`.s`) for Linux. It follows the course SRS v1.0 (9 October 2026). The backend is QBE 1.3.

C Minor is a small teaching subset of C. It is **not** ISO C23.

## 1. Quick start

```bash
./cminorcc prog.cm -o prog.s          # compile to assembly
gcc -c prog.s -o prog.o               # assemble
gcc -no-pie prog.o -o prog            # link
./prog; echo $?                       # the exit status of main is the program's only output
```

Without `-o`, the output is the input path with `.s` (for example `prog.cm` gives `prog.s`).

## 2. Reference environment

| Item | Version used |
|---|---|
| Operating system | Ubuntu 24.04 (WSL2) on Linux x86-64, System V AMD64 ABI, ELF |
| Python | 3.12.3 |
| GCC (assembler and linker driver) | 13.3 |
| QBE | 1.3 (built from the release tarball) |

Install the dependencies once (internet needed only for this step; afterwards everything runs offline):

```bash
sudo apt update
sudo apt install -y build-essential python3 git
# QBE 1.3: download the release tarball from https://c9x.me/compile/releases.html, then
tar xf qbe-1.3.tar.xz && cd qbe-1.3 && make && sudo make install
qbe -h        # should print usage; qbe has no --version flag
```

## 3. Command line

```
cminorcc [options] input.cm
```

| Option | Meaning |
|---|---|
| `-o PATH` | Output path: the `.s` file, or the backend IL with `--emit-backend-ir` |
| `--check` | Run through semantic analysis only; print nothing on success |
| `--dump-tokens` | Print the token list on stdout |
| `--dump-ast` | Print the abstract syntax tree on stdout |
| `--dump-symbols` | Print scopes, symbols and name resolution on stdout |
| `--dump-ir` | Print the student intermediate representation on stdout |
| `--emit-backend-ir` | Write the QBE IL (`.ssa`) to `-o PATH`, or to stdout without `-o` |
| `--backend qbe` | Select the backend (`qbe` is the only supported one; `llvm` is rejected) |
| `--capabilities` | Print language, target, backend, limits and extensions |
| `--version` | Print the compiler version |
| `--help` | Show usage |

Rules:
- Exactly one input file with extension `.cm` or `.c`.
- The action options (`--check`, `--dump-*`, `--emit-backend-ir`) are mutually exclusive.
- `--version` and `--capabilities` cannot be combined with a file or another action.
- `-o` can be used only when compiling or with `--emit-backend-ir`, and may not equal the input path.
- Dumps go to stdout and never create a `.s` file. Diagnostics always go to stderr.
- The output `.s` is replaced atomically and only after a successful compile. If compilation fails, an existing `.s` file is left unchanged and no temporary files remain.

Examples:

```bash
./cminorcc --check sample.cm
./cminorcc --dump-tokens sample.cm
./cminorcc --dump-ir sample.cm
./cminorcc --emit-backend-ir sample.cm -o sample.ssa
qbe -t amd64_sysv -o sample.s sample.ssa      # what the driver does internally
./cminorcc --capabilities
```

## 4. Exit codes

| Code | Meaning |
|---|---|
| 0 | The requested action succeeded |
| 1 | Source error, file error, unsupported feature, limit exceeded, or backend/tool failure |
| 2 | Invalid command line |

A failed compilation never exits 0.

## 5. Diagnostics

Each error is printed on stderr with its category, file path, 1-based line and column, and a short explanation. Categories:

| Category | When |
|---|---|
| `LEXICAL_ERROR` | Unknown character, unterminated comment, malformed token |
| `SYNTAX_ERROR` | The text does not match the grammar |
| `NAME_ERROR` | Undeclared or duplicate name, undefined function |
| `TYPE_ERROR` | Wrong use of values (for example `void` used as a value, assignment to a non-lvalue) |
| `CALL_ERROR` | Wrong argument count, or calling something that is not a function |
| `RETURN_ERROR` | Wrong `return` form, or a missing final `return` |
| `CONTROL_FLOW_ERROR` | `break` or `continue` outside a loop |
| `UNSUPPORTED_FEATURE` | Recognised C syntax that C Minor excludes (`float`, `*`, `[ ]`, `++`, hex literals, and so on) |
| `UNSUPPORTED_PREPROCESSING_DIRECTIVE` | `#...` or `%:` at the start of a line |
| `UNSUPPORTED_LINE_SPLICING` | A backslash immediately before a newline |
| `LIMIT_ERROR` | Input larger than the documented limit |
| `IO_ERROR` | A file cannot be read or written |
| `BACKEND_ERROR` | QBE is missing or fails |
| `COMMAND_ERROR` | Invalid command-line usage |

## 6. The language

### Accepted

- Type: signed 32-bit `int` only. `void` is allowed only as a function return type or as the sole `(void)` parameter list.
- Integer literals: decimal `0` to `2147483647`. Unary minus is a separate operator.
- Operators: `+ - * / %`, `< <= > >= == !=`, `! && ||`, `=`, function calls, parentheses. `&&` and `||` short-circuit. Operands and call arguments are evaluated left to right.
- Statements: blocks, local declarations (one name each, optional initializer), expression statements, empty statement, `if`/`else`, `while`, `for`, `break`, `continue`, `return`.
- Functions: prototypes and definitions with 0 to 6 `int` parameters, recursion and mutual recursion. The program must contain exactly one `int main(void)`. Every `int` function, including `main`, must end with an explicit top-level `return <expression>;`.
- Scopes: an inner block may shadow an outer name. The same name cannot be declared twice in one scope. A `for`-declared variable is visible only in that loop.
- Comments: `//` to end of line and non-nested `/* ... */`. Comments may contain `#` and `%:`.
- Whitespace: space, tab, vertical tab, form feed, LF and CRLF.

### Excluded (reported as errors, never silently ignored)

Global variables, `char`, `bool`, `unsigned`, `float`/`double`, pointers, arrays, structs, hex/octal/binary/suffixed/floating literals, string and character literals, `++ --`, compound assignment, bitwise operators, shifts, `?:`, casts, the comma operator, `do-while`, `switch`, `goto`, labels, variadic functions, function pointers, multiple translation units, library calls, preprocessing directives and backslash-newline splicing. Calling a function with `f()` in a declaration is not allowed: write `f(void)` in declarations and definitions and `f()` when calling.

### Run-time behaviour

The only output of a program is the exit status of `main` (0 to 255 on Linux). Division truncates toward zero. Test programs should not rely on signed overflow, division by zero, `INT_MIN / -1`, or reading uninitialised variables, because their behaviour is undefined.

### Grammar (SRS Appendix A)

```
program            = { external } ;
external           = function_decl | function_def ;
return_type        = "int" | "void" ;
function_decl      = return_type identifier "(" prototype_params ")" ";" ;
function_def       = return_type identifier "(" definition_params ")" block ;
prototype_params   = "void" | prototype_param { "," prototype_param } ;
prototype_param    = "int" [ identifier ] ;
definition_params  = "void" | definition_param { "," definition_param } ;
definition_param   = "int" identifier ;
local_decl         = "int" identifier [ "=" assignment_expr ] ";" ;
block              = "{" { block_item } "}" ;
block_item         = local_decl | statement ;
statement          = block | expr_stmt | if_stmt | while_stmt | for_stmt
                   | "break" ";" | "continue" ";" | "return" [ assignment_expr ] ";" ;
expr_stmt          = [ assignment_expr ] ";" ;
if_stmt            = "if" "(" assignment_expr ")" statement [ "else" statement ] ;
while_stmt         = "while" "(" assignment_expr ")" statement ;
for_stmt           = "for" "(" for_init [ assignment_expr ] ";" [ assignment_expr ] ")" statement ;
for_init           = local_decl | [ assignment_expr ] ";" ;
assignment_expr    = logical_or [ "=" assignment_expr ] ;
logical_or         = logical_and { "||" logical_and } ;
logical_and        = equality { "&&" equality } ;
equality           = relational { ( "==" | "!=" ) relational } ;
relational         = additive { ( "<" | "<=" | ">" | ">=" ) additive } ;
additive           = multiplicative { ( "+" | "-" ) multiplicative } ;
multiplicative     = unary { ( "*" | "/" | "%" ) unary } ;
unary              = ( "+" | "-" | "!" ) unary | primary ;
primary            = integer_literal | identifier [ "(" [ arg_list ] ")" ] | "(" assignment_expr ")" ;
arg_list           = assignment_expr { "," assignment_expr } ;
identifier         = (ASCII letter | "_") {ASCII letter | digit | "_"} ;
integer_literal    = "0" | ("1" ... "9") {"0" ... "9"} ;
```

An assignment is semantically valid only when its left side is a modifiable `int` variable or parameter (parentheses do not change that).

## 7. Limits

All of these minimums are supported and tested. Larger inputs are either accepted or rejected with a controlled `LIMIT_ERROR`; they never crash the compiler.

| Item | Supported minimum |
|---|---|
| Input size | 32 KiB (32768 bytes; larger files get `LIMIT_ERROR`) |
| Tokens | 4,000 |
| Block nesting | 16 levels |
| Expression nesting | 16 levels |
| Functions | 32, each with up to 6 parameters |
| Locals | 64 declarations in one block |
| Line length | 2,048 characters |
| Compile time per input | 5 seconds in the mutation tests |

## 8. Pipeline and outputs

```
source -> tokens -> AST -> symbols/semantic checks -> student IR -> QBE IL (.ssa)
       -> qbe -t amd64_sysv -> .s -> gcc -c -> .o -> gcc -no-pie -> executable
```

Use `--dump-tokens`, `--dump-ast`, `--dump-symbols`, `--dump-ir` and `--emit-backend-ir` to look at each stage. All dumps are deterministic: the same source always gives the same text. A complete worked example is in `docs/evidence/`.

## 9. Backend and optional extensions

- Backend: QBE 1.3 with target `amd64_sysv`. LLVM is not supported.
- Optional extensions: none. The compiler does not optimize the student IR; any optimization seen in the `.s` comes from QBE itself.

## 10. Running the tests

```bash
python3 -m unittest discover -s tests          # all tests
python3 scripts/make_evidence.py               # regenerate docs/evidence/
python3 -m unittest tests.test_mutations -v    # 117 malformed/mutated inputs
```

Set `CMINORCC_DEBUG=1` to see Python tracebacks instead of the short "internal compiler error" message.
