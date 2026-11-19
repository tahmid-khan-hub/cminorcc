import sys
import time
sys.path.insert(0, ".")
from cminor.frontend import run_frontend, MAX_INPUT_CHARS

def main_with(body: str, funcs: str = "") -> str:
    return f"{funcs}int main(void) {{\n{body}\n}}\n"

# generators

def nested_blocks(n):
    return main_with(" " + "{" * n + " ; " + "}" * n + "\n return 0;")

def nested_parens(n):
    return main_with(" return " + "(" * n + "1" + ")" * n + ";")

def nested_unary(n):
    return main_with(" return " + "! " * n + "1;")

def nested_calls(n):
    return main_with(" return " + "id(" * n + "1" + ")" * n + ";", "int id(int x) { return x; }\n")

def nested_loops(n):
    return main_with(" " + "while (1) { " * n + "break; " + "} " * n + "\n return 0;")

def long_chain(n):
    return main_with(" return 1" + " + 1" * n + ";")

def many_functions(n):
    funcs = "".join(f"int f{i}(void) {{ return {i}; }}\n" for i in range(n))
    return main_with(f" return f{n - 1}() - {n - 1};", funcs)

def many_functions_6params(n):
    funcs = "".join(
        f"int f{i}(int p1, int p2, int p3, int p4, int p5, int p6) "
        f"{{ return p1 + p2 + p3 + p4 + p5 + p6 + {i}; }}\n"
        for i in range(n)
    )
    return main_with(f" return f{n - 1}(1, 2, 3, 4, 5, 6) - {21 + n - 1};", funcs)

def many_locals(n):
    body = "".join(f" int v{i} = {i};\n" for i in range(n))
    return main_with(body + f" return v{n - 1} - {n - 1};")

def exact_long_line(length):
    s = "int main(void) { return 0;"
    line = s + " " * (length - len(s) - 1) + "}"
    assert len(line) == length
    return line + "\n"

def long_expression_line():
    return "int main(void) { return 1" + " + 1" * 500 + "; }\n"

def big_comment(chars):
    return "/* " + "x" * chars + " */\nint main(void) { return 0; }\n"

def big_code(min_chars):
    line = " x = x + 1;\n"
    n = min_chars // len(line) + 1
    return "int main(void) {\n int x = 0;\n" + line * n + " return 0;\n}\n"

def many_tokens(min_tokens):
    n = min_tokens // 6 + 10 # 'x = x + 1;' is 6 tokens
    return "int main(void) {\n int x = 0;\n" + " x = x + 1;\n" * n + " return 0;\n}\n"

# (name, source, expected code or None for "accepted", minimum token count or 0)
CASES = [
    ("32 KiB input (large comment)", big_comment(32768), None, 0),
    ("32 KiB input (real code)", big_code(32768), None, 0),
    ("4,000 tokens", many_tokens(4000), None, 4000),
    ("16 nested blocks", nested_blocks(16), None, 0),
    ("16 nested parentheses", nested_parens(16), None, 0),
    ("16 nested unary operators", nested_unary(16), None, 0),
    ("16 nested calls", nested_calls(16), None, 0),
    ("16 nested loops", nested_loops(16), None, 0),
    ("32 functions", many_functions(32), None, 0),
    ("32 functions with 6 parameters", many_functions_6params(32), None, 0),
    ("64 locals in one block", many_locals(64), None, 0),
    ("2048-character line", exact_long_line(2048), None, 0),
    ("100 nested blocks", nested_blocks(100), None, 0),
    ("200 nested parentheses", nested_parens(200), None, 0),
    ("100 nested calls", nested_calls(100), None, 0),
    ("100 nested loops", nested_loops(100), None, 0),
    ("500-term operator chain", long_chain(500), None, 0),
    ("1,000 functions", many_functions(1000), None, 0),
    ("500 locals in one block", many_locals(500), None, 0),
    ("4096-character line", exact_long_line(4096), None, 0),
    ("long expression line (about 2000 chars)", long_expression_line(), None, 0),
    ("input over the size limit", big_comment(MAX_INPUT_CHARS), "LIMIT_ERROR", 0),
    ("5000 nested parentheses", nested_parens(5000), "LIMIT_ERROR", 0),
    ("5000 nested blocks", nested_blocks(5000), "LIMIT_ERROR", 0),
]

def main() -> int:
    failed = 0
    for name, src, expect, min_tokens in CASES:
        start = time.perf_counter()
        try:
            r = run_frontend(src, "<test>")
            crashed = None
        except Exception as e: # any escaped exception is a failure
            r, crashed = None, e
        elapsed = time.perf_counter() - start

        if crashed is not None:
            good, got = False, f"CRASH {type(crashed).__name__}"
        else:
            codes = [d.code.value for d in r.diags.items]
            if expect is None:
                good = r.ok and len(r.tokens or []) >= min_tokens
                got = "accepted" if r.ok else codes[0]
            else:
                good = expect in codes
                got = ", ".join(sorted(set(codes))) or "accepted (no error)"
        if elapsed >= 5.0:
            good, got = False, got + f" (too slow, {elapsed:.1f}s)"

        want = "accepted" if expect is None else expect
        if not good:
            failed += 1
        print(f"{'PASS' if good else 'FAIL'}  {name:42} want {want:12} got {got:14} {elapsed:5.2f}s")

    print(f"\n{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())