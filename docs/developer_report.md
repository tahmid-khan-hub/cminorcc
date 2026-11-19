# Developer Report

## 1. Lexer and token model (Frontend)

### 1.1 Overview

The lexer is handwritten (`cminor/lexer.py`, class `Lexer`). It turns the source text into a list of `Token` objects (`cminor/tokens.py`) and reports problems to a shared `DiagnosticBag` (`cminor/diagnostics.py`). Entry point: `Lexer.tokenize()`. Output for `--dump-tokens`: `format_tokens()`.

### 1.2 Token model (`cminor/tokens.py`)

- `TokenKind` is an enum with the 9 keywords (`KW_INT`, `KW_VOID`, `KW_IF`, `KW_ELSE`, `KW_WHILE`, `KW_FOR`, `KW_BREAK`, `KW_CONTINUE`, `KW_RETURN`), `IDENT`, `INT_LITERAL`, the punctuation `( ) { } ; ,`, the operators `+ - * / % < <= > >= == != ! && || =`, and `EOF`.
- `KEYWORDS` maps keyword text to its `TokenKind`.
- `Token` is a frozen dataclass: `kind`, `text`, `file`, `line` (1-based), `col` (1-based). Every token carries its position (CM-LEX-001).
- Unary minus is not part of a literal. `-` is always its own token (CM-LEX-002).

### 1.3 Source reading and positions

- `read_source()` opens the file with `newline=""`, so `\r\n` is not translated and the lexer sees the real line endings. Invalid UTF-8 is replaced and later reported as a non-ASCII character.
- `advance()` is the only function that moves `pos`. It treats `\n` and `\r\n` each as one line break, resets `col` to 1 and increments `line`. All token positions come from `line` and `col` at the first character of the token (CM-LEX-006).
- `peek(offset)` looks ahead without consuming and returns `""` at the end of input.

### 1.4 Scanning order (`tokenize()`)

Each loop iteration calls `skip_trivia()` and then tries these scanners in order. The first one that consumes input wins:

1. `scan_hash()`: `#` and `%:`, before operators so that `%:` is not split into `%` and `:`.
2. `scan_operator()`: longest match first (3 characters, then 2, then 1).
3. `scan_word()`: identifiers and keywords.
4. `scan_number()`: integer literals and malformed numbers.
5. `scan_quoted()`: string and character literals.
6. `scan_backslash()`: backslash.
7. `scan_unknown()`: anything else.

### 1.5 Rules and where they are implemented

| Requirement | Rule | Code |
|---|---|---|
| CM-LEX-001 | Identifiers: ASCII letter or `_`, then letters, digits, `_`. Only 9 keywords. Other C23 reserved words are rejected, not used as identifiers. | `is_ident_start`, `is_ident_part`, `scan_word`, `RESERVED_UNSUPPORTED` |
| CM-LEX-002 | Literal is `0` or `[1-9][0-9]*`, at most 2147483647. | `scan_number` |
| CM-LEX-003 | Whitespace and both comment forms are skipped. A comment separates tokens. Unterminated `/*` is an error reported at the start of the comment. | `skip_trivia` |
| CM-LEX-004 | Operators use longest match. Recognized unsupported operators are reported, not split. | `scan_operator`, `OPS_2`, `OPS_1`, `UNSUPPORTED_1/2/3` |
| CM-LEX-005 | `#` or `%:` is a directive only when it is the first item on its line. Elsewhere it is a lexical error. | `scan_hash`, `item_line`, `first_on_line` in `tokenize` |
| CM-LEX-006 | Backslash-newline is `UNSUPPORTED_LINE_SPLICING` and no lines are joined. Non-ASCII characters are diagnosed. | `scan_backslash`, `scan_unknown` |
| CM-LEX-007 | Unknown characters, string/character literals, invalid literals and unterminated tokens give controlled errors. No character is dropped silently. | `scan_quoted`, `scan_unknown`, `scan_number` |

### 1.6 Design decisions

- **Malformed numbers are one lexeme.** `scan_number` first reads the whole number-like run (letters, digits, `.`, and an exponent sign), then classifies it. So `0x10`, `012`, `4u`, `1.0`, `0b10` and `2147483648` each give exactly one error and are never split into several valid tokens.
- **Directive detection.** A directive is recognized when the line of the item differs from the line of the last item scanned (`first_on_line = item_line != line`). Comments are skipped before this check, so a comment before `#` on the same line does not count as an item. After a directive the rest of the line is skipped, so one directive gives one error.
- **String and character literals give `UNSUPPORTED_FEATURE`.** They are read as a whole (with escape handling) and reported once, because they are recognizable C constructs outside C Minor. An unterminated one is a `LEXICAL_ERROR`.
- **Reserved words.** Words like `char`, `float` or `struct` give `UNSUPPORTED_FEATURE` at the word. They are not emitted as identifiers.
- **A lone `\r` is not whitespace.** Only `\n` and `\r\n` count as line ends (CM-LEX-003), so a `\r` that is not followed by `\n` gives a `LEXICAL_ERROR`.
- **Recovery.** After an error the lexer continues, so independent later errors are found. The `DiagnosticBag` stops recording after 20 errors to avoid cascades.
- **The lexer stops the pipeline.** If the lexer reports any error, `run_frontend()` (`cminor/frontend.py`) returns before the parser runs. A bad token therefore never causes misleading parser errors.

### 1.7 Tests

- `tests/test_frontend_negative.py`: every lexical case from SRS B.5 with expected code, line and column.
- `tests/test_frontend_positive.py`: comments as separators (`int/**/b`), CRLF input, whitespace forms and literal boundaries.
- `tests/test_frontend_limits.py`: 32 KiB input, 4,000 tokens, 2,048-character line.

## 2. Grammar, parser and AST (Frontend)

### 2.1 Overview

The parser is handwritten recursive descent (`cminor/parser.py`, class `Parser`). Each Appendix A production has one method, so the grammar in the SRS and the code can be compared line by line. Entry point: `Parser.parse_program()`. The AST node classes are in `cminor/ast_nodes.py`. The parser only runs if the lexer reported no errors (`run_frontend` in `cminor/frontend.py`).

### 2.2 Grammar to code mapping (SRS Appendix A)

| Production | Method | Notes |
|---|---|---|
| program, external | `parse_program`, `external` | file-level loop, one function per iteration |
| function_decl, function_def | `external` | `;` gives `FuncDecl`, `{` gives `FuncDef` |
| prototype_params, definition_params, definition_param | `params`, `param` | `(void)` gives an empty list; the name is optional in prototypes |
| local_decl | `local_decl` | one name per declaration, optional initializer |
| block, block_item | `block`, `block_item` | declaration or statement |
| statement | `statement` | dispatches on the first token |
| expr_stmt | `statement` (last branch) | also the null statement `;` |
| if_stmt, while_stmt, for_stmt | `if_stmt`, `while_stmt`, `for_stmt` | |
| assignment_expr | `assignment_expr` | right associative (recursion) |
| logical_or ... multiplicative | `logical_or`, `logical_and`, `equality`, `relational`, `additive`, `multiplicative` | each calls `binary_level` with the next level and its operator kinds |
| unary | `unary` | recursion on itself |
| primary, arg_list | `primary` | literal, identifier, call, parenthesized expression |

### 2.3 Precedence and associativity

- Precedence comes from the call chain `assignment_expr -> logical_or -> logical_and -> equality -> relational -> additive -> multiplicative -> unary -> primary`. A lower-precedence rule calls the next higher one for its operands.
- Binary levels are left associative: `binary_level` loops while the next token is an operator of that level, so `a - b - c` becomes `(a - b) - c`.
- Assignment is right associative: after `=` it calls `assignment_expr` again, so `a = b = 3` becomes `a = (b = 3)`.
- Parentheses are not AST nodes. The shape of the tree shows the grouping, and `(x) = 1` still has an `Identifier` as its target (CM-EXP-002).

### 2.4 AST (`cminor/ast_nodes.py`)

- Every node has a `Span` (file, start line and column, end line and column; end column is just past the last character). `span_from(first)` builds it from the first token of the construct to the last token consumed (CM-SYN-003).
- Expressions: `IntLiteral`, `Identifier`, `Call`, `Unary`, `Binary`, `Assign`.
- Statements: `VarDecl`, `ExprStmt`, `NullStmt`, `Block`, `IfStmt`, `WhileStmt`, `ForStmt`, `BreakStmt`, `ContinueStmt`, `ReturnStmt`.
- Top level: `Param`, `FuncDecl`, `FuncDef`, `Program`.
- `VarDecl`, `Param`, `FuncDecl` and `FuncDef` also have `name_span`, the position of the name token, so declaration errors point at the name.
- Fields filled later by semantic analysis (they are `None` or `False` after parsing): `Expr.type` (`"int"` or `"void"`), `Expr.is_lvalue`, and `symbol` on `Identifier`, `Call`, `VarDecl` and `Param`.
- Nodes use `eq=False`, so they compare by identity and can be dictionary keys in later stages.
- `--dump-ast`: `format_ast()` prints one node per line, indented, in a stable order.

### 2.5 Syntax rules enforced

- **Declarations** are only accepted as a block item or as a `for` initializer. In `statement()`, an `int` where a statement is expected gives a `SYNTAX_ERROR` ("a declaration is not allowed here"), for example `if (1) int x = 2;` (CM-SYN-004).
- **Dangling else:** `if_stmt` parses the then-statement, then greedily matches an `else`, so `else` binds to the closest unmatched `if`.
- **Function parameters:** zero arguments are written `f(void)` in declarations and definitions, and `f()` when calling. `int f();` is a `SYNTAX_ERROR` because that spelling is not in the course grammar. A definition must name every parameter; a missing name is reported but parsing continues.
- **Unsupported constructs** that are recognizable get `UNSUPPORTED_FEATURE` and not a generic syntax error: pointers (`int *p`) and global variables (`int x;` or `int x = 1;` at file level). They are reported by `unsupported_here()`. Arrays and floating-point types are already rejected by the lexer.
- **`for`:** the initializer is a `local_decl`, an expression followed by `;`, or just `;`. The condition and update may each be missing (`None` in the AST means "always true" for the condition).

### 2.6 Error recovery (CM-SYN-005, CM-DIA-004)

1. A syntax error raises `ParseError` after reporting one diagnostic (`error_here` or `unsupported_here`).
2. `last_error_pos` allows at most one diagnostic per token position, which avoids repeated reports about the same token.
3. Inside a block, `block()` catches `ParseError` and calls `synchronize()`, which skips to just after the next `;` or stops before `}`. Later statements in the same block are still parsed, so independent errors are found.
4. At file level, `parse_program()` catches `ParseError` and calls `synchronize_top()`, which skips past the next `;` or `}`. If a loop iteration consumed no tokens, `parse_program` advances one token, so the parser can never loop forever.
5. `DiagnosticBag` stops recording after 20 errors, so one mistake cannot cause an unbounded cascade.
6. If any error was reported, `run_frontend` returns before semantic analysis, so no `.s` can be produced from invalid input.

### 2.7 Deep nesting

Recursive descent uses Python recursion, about 10 frames per nesting level of an expression. `run_frontend` raises the recursion limit to 10000 and catches `RecursionError`, reporting `LIMIT_ERROR`. Measured limits are in section 4.

### 2.8 Tests

- `tests/test_frontend_positive.py`: SRS B.1 to B.4 and cases for precedence, associativity, dangling else, `for` forms, scopes and calls.
- `tests/test_frontend_negative.py`: syntax cases (stray `}`, declaration as `if` body) with expected line and column.
- `tests/test_frontend_limits.py`: nesting of blocks, parentheses, unary operators, calls and loops, up to depths well beyond 16.

## 3. Scopes and semantic analysis (Frontend)

### 3.1 Overview

Semantic analysis is `SemanticAnalyzer` in `cminor/semantic.py`, with the symbol table in `cminor/symbols.py`. Entry point: `SemanticAnalyzer.analyze(program)`, which returns the `SymbolTable`. It runs only if lexing and parsing reported no errors. It does not stop at the first error: it collects independent errors, and `run_frontend` treats any error as failure, so no backend IL or `.s` can be produced (CM-SEM-005).

### 3.2 Symbol table (`cminor/symbols.py`)

- `Symbol`: `name`, `kind` (`param`, `local` or `function`), `uid`, and the declaration position (`line`, `col`, the position of the name). Functions also have `ret_type`, `param_count` and `defined`. Variables also have `scope_id` and `depth` (0 = function level).
- `uid` is unique per declaration, so two variables with the same name in different scopes are different symbols. The IR generator uses it as the variable identity, which makes shadowing trivial downstream.
- `SymbolTable` holds:
  - `functions`: the file-level function table (name to `Symbol`).
  - `scopes`: a stack of dictionaries for variables, searched innermost first (`lookup_var`), which gives shadowing.
  - `all_vars`: every declared parameter and local, in declaration order.
  - `uses`: every resolved `Identifier` and `Call` node, in visit order. These feed `--dump-symbols`.
- `declare_var` returns `None` if the name already exists in the current scope. The caller then reports the error, so the table never reports errors itself.

### 3.3 Scope rules (CM-SEM-001, CM-LANG-004)

| Construct | Scope behavior | Code |
|---|---|---|
| File level | One function table, processed in source order, so a call needs an earlier definition or prototype. | `analyze`, `visit_function` |
| Parameters and the function body's top-level items | One shared scope. `int f(int a) { int a; }` is a redeclaration error. | `visit_body` |
| Nested block `{ ... }` | New scope. Shadowing an outer name is legal. | `visit_stmt` (Block) |
| `for (int i ...)` | New scope holding `i` for the init, condition, update and body. `i` is invisible after the loop. | `visit_stmt` (ForStmt) |
| Loop body that is a block | Its own nested scope, so a body-level `int i` may shadow the loop variable, as in C. | `visit_stmt` |

Initializer rule: `visit_vardecl` resolves the initializer first and declares the name after it. In `int x = x + 1;` the `x` on the right is undeclared (`NAME_ERROR`), and in an inner block it refers to the outer `x`.

### 3.4 Checks and error codes

| Check | Code | Method |
|---|---|---|
| Use of an undeclared variable | `NAME_ERROR` | `visit_expr` (Identifier) |
| Call to an undeclared function | `NAME_ERROR` | `visit_expr` (Call) |
| Variable used as a function | `NAME_ERROR` | `visit_expr` (Call) |
| Function name used as a variable | `TYPE_ERROR` | `visit_expr` (Identifier) |
| Redeclaration in the same scope | `NAME_ERROR` | `visit_vardecl` |
| Duplicate parameter | `NAME_ERROR` | `visit_body` |
| Redefinition of a function | `NAME_ERROR` | `visit_function` |
| Function declared but never defined | `NAME_ERROR` | `finish` |
| No definition of `main` | `NAME_ERROR` | `finish` |
| Prototype and definition disagree (return type or parameter count) | `TYPE_ERROR` | `visit_function` |
| `main` is not exactly `int main(void)` | `TYPE_ERROR` | `visit_function` |
| More than 6 parameters | `CALL_ERROR` | `visit_function` |
| Wrong number of call arguments | `CALL_ERROR` | `visit_expr` (Call) |
| Void value used as an operand, argument, condition or initializer | `TYPE_ERROR` | `need_int` |
| Assignment target is not a modifiable variable | `TYPE_ERROR` | `visit_expr` (Assign) |
| `break` or `continue` outside a loop | `CONTROL_FLOW_ERROR` | `visit_stmt` (`loop_depth`) |
| `return;` in an int function, `return expr;` in a void function, void value returned | `RETURN_ERROR` | `visit_return` |
| Int function does not end with `return <expr>;` as its last top-level item | `RETURN_ERROR` | `visit_body` |

### 3.5 Expression annotation (CM-SEM-003)

`visit_expr` sets `type` (`"int"` or `"void"`) and `is_lvalue` on every expression and returns the type. Only a call to a void function has type `void`. Identifiers are lvalues when they resolve to a variable. Parentheses are not AST nodes, so `(x) = 1` has an `Identifier` target and is valid, while `f() = 1`, `1 = x`, `(x + 1) = 2` and `(x = 1) = 2` are rejected. A void call is allowed as an expression statement and as a `for` initializer or update, but not where a value is needed.

### 3.6 Design decisions

- **Source-order processing.** Functions are declared in file order, so declaration-before-use follows from the order of the loop in `analyze`. A function is declared before its body is analyzed, so direct recursion works, and a forward prototype makes mutual recursion work.
- **No cascades.** An expression with an error still gets type `int`, and an assignment whose target did not resolve reports no second error, so one mistake gives one diagnostic.
- **Parameter count over 6** is reported as `CALL_ERROR` (the SRS lists only the 0 to 6 limit and no dedicated category).
- **Function used as a variable** is a `TYPE_ERROR`, and **variable used as a function** is a `NAME_ERROR`. The SRS allows either for these two.
- **Initializer scope** as described in section 3.3. The SRS does not specify it. Reading an uninitialized int is undefined (CM-EXP-004), so a valid program cannot depend on it.
- **Related notes.** Redeclarations, redefinitions and argument-count errors carry a `Related` note ("first declared here", "declared here") pointing at the name of the earlier declaration (CM-DIA-001).
- **Not checked, by design (CM-SEM-007):** definite initialization, termination, division by zero and overflow. Runtime tests avoid these cases.

### 3.7 `--dump-symbols` (CM-SEM-006)

`format_symbols()` prints from `all_vars` (name, kind, scope id, nesting depth, declaration position), `functions` (signature and whether it is defined) and `uses` (which declaration each identifier and call resolved to). The order is the order of visiting, so the output is reproducible for a fixed input.

### 3.8 Tests

Rows in `tests/test_frontend_negative.py` with expected code, line and column: duplicate declaration, duplicate parameter, function redefinition, prototype without definition, void used as a value, wrong argument count, `break` outside a loop, missing final return, `return;` in an int function, return value in a void function, initializer using its own variable. Positive cases for shadowing, scopes and calls are in `tests/test_frontend_positive.py`.

