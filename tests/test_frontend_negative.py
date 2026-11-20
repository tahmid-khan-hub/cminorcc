import sys
import unittest
sys.path.insert(0, ".")
from cminor.frontend import run_frontend

# (name, source, expected_code or None for "must be accepted", expected_line)
CASES = [
    ("include directive",
     "#include <stdio.h>\nint main(void) { return 0; }",
     "UNSUPPORTED_PREPROCESSING_DIRECTIVE", 1),
    ("digraph directive",
     "%:define X 5\nint main(void) { return 0; }",
     "UNSUPPORTED_PREPROCESSING_DIRECTIVE", 1),
    ("include inside comment is fine",
     "// #include <stdio.h>\nint main(void) { return 0; }",
     None, 0),
    ("comment separates tokens",
     "int main(void) {\n int/**/name = 1;\n return 0;\n}",
     None, 0),
    ("hash in the middle of a line",
     "int main(void) {\n int x = 1 # 2;\n return 0;\n}",
     "LEXICAL_ERROR", 2),
    ("unterminated block comment",
     "int main(void) {\n int x /* unterminated\n return 0; }",
     "LEXICAL_ERROR", 2),
    ("hex literal",
     "int main(void) {\n int x = 0x10;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("literal too large",
     "int main(void) {\n int x = 2147483648;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("leading zero literal",
     "int main(void) {\n int x = 012;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("binary literal",
     "int main(void) {\n int x = 0b10;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("float literal",
     "int main(void) {\n int x = 1.0;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("unsigned suffix",
     "int main(void) {\n int x = 4u;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("duplicate declaration",
     "int main(void) {\n int x = 5;\n int x = 6;\n return 0;\n}",
     "NAME_ERROR", 3),
    ("array declaration",
     "int main(void) {\n int x[2];\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("float type",
     "int main(void) {\n float x;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("pointer declaration",
     "int main(void) {\n int *p;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("prototype without definition",
     "int f(void);\nint main(void) { return 0; }",
     "NAME_ERROR", 1),
    ("break outside a loop",
     "int main(void) {\n break;\n return 0;\n}",
     "CONTROL_FLOW_ERROR", 2),
    ("missing final return",
     "int main(void) { if (1) return 0; }",
     "RETURN_ERROR", 1),
    ("increment operator",
     "int main(void) {\n int x = 2;\n x++;\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 3),
    ("return without value in int main",
     "int main(void) {\n return;\n}",
     "RETURN_ERROR", 2),
    ("return value in void function",
     "void f(void) {\n return 1;\n}\nint main(void) { return 0; }",
     "RETURN_ERROR", 2),
    ("line splicing",
     "int main(void) {\n int x = 1; \\\n return 0;\n}",
     "UNSUPPORTED_LINE_SPLICING", 2),
    ("string literal",
     "int main(void) {\n int x = \"a\";\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("character literal",
     "int main(void) {\n int x = 'a';\n return 0;\n}",
     "UNSUPPORTED_FEATURE", 2),
    ("unterminated string",
     "int main(void) {\n int x = \"abc;\n return 0;\n}",
     "LEXICAL_ERROR", 2),
    ("unterminated char literal",
     "int main(void) {\n int x = 'a;\n return 0;\n}",
     "LEXICAL_ERROR", 2),
    ("unknown character",
     "int main(void) {\n int x = @;\n return 0;\n}",
     "LEXICAL_ERROR", 2),
    ("CRLF line numbers",
     "int main(void) {\r\n int x = 1;\r\n int x = 2;\r\n return 0;\r\n}",
     "NAME_ERROR", 3),
    ("stray closing brace",
     "int main(void) { return 0; }\n}",
     "SYNTAX_ERROR", 2),
    ("declaration as if body",
     "int main(void) {\n if (1) int x = 2;\n return 0;\n}",
     "SYNTAX_ERROR", 2),
    ("void used as value",
     "void f(void) { return; }\nint main(void) {\n int x = f();\n return 0;\n}",
     "TYPE_ERROR", 3),
    ("wrong argument count",
     "int f(int a) { return a; }\nint main(void) {\n return f(1, 2);\n}",
     "CALL_ERROR", 3),

    # regression cases for the name_span fix and initializer scope
    ("duplicate parameter",
     "int f(int a, int a) { return 0; }\nint main(void) { return 0; }",
     "NAME_ERROR", 1),
    ("function redefinition",
     "int f(void) { return 0; }\nint f(void) { return 1; }\nint main(void) { return 0; }",
     "NAME_ERROR", 2),
    ("initializer uses its own variable",
     "int main(void) {\n int x = x + 1;\n return 0;\n}",
     "NAME_ERROR", 2),
    ("shadowing initializer sees outer variable",
     "int main(void) {\n int x = 1;\n { int x = x + 1; }\n return 0;\n}",
     None, 0),

    # semantic checks
    ("undeclared variable",
     "int main(void) {\n return y;\n}",
     "NAME_ERROR", 2),
    ("undeclared function",
     "int main(void) {\n return g(1);\n}",
     "NAME_ERROR", 2),
    ("assign to a literal",
     "int main(void) {\n 1 = 2;\n return 0;\n}",
     "TYPE_ERROR", 2),
    ("assign to an expression",
     "int main(void) {\n int x = 0;\n (x + 1) = 2;\n return 0;\n}",
     "TYPE_ERROR", 3),
    ("assign to a function name",
     "int f(void) { return 0; }\nint main(void) {\n f = 1;\n return 0;\n}",
     "TYPE_ERROR", 3),
    ("function used as a variable",
     "int f(void) { return 0; }\nint main(void) {\n return f;\n}",
     "TYPE_ERROR", 3),
    ("variable used as a function",
     "int main(void) {\n int x = 1;\n return x(2);\n}",
     "NAME_ERROR", 3),
    ("seven parameters",
     "int f(int a, int b, int c, int d, int e, int g, int h) { return 0; }\nint main(void) { return 0; }",
     "CALL_ERROR", 1),
    ("main with a parameter",
     "int main(int x) { return x; }",
     "TYPE_ERROR", 1),
    ("main returning void",
     "void main(void) { return; }",
     "TYPE_ERROR", 1),
    ("conflicting prototype and definition",
     "int f(int a);\nint f(int a, int b) { return 0; }\nint main(void) { return 0; }",
     "TYPE_ERROR", 2),
    ("continue outside a loop",
     "int main(void) {\n continue;\n return 0;\n}",
     "CONTROL_FLOW_ERROR", 2),
    ("void call as condition",
     "void f(void) { return; }\nint main(void) {\n if (f()) return 1;\n return 0;\n}",
     "TYPE_ERROR", 3),
    ("duplicate parameter in a prototype",
     "int f(int a, int a);\nint f(int a, int b) { return 0; }\nint main(void) { return 0; }",
     "NAME_ERROR", 1),
    ("return of a void call from int function",
     "void f(void) { return; }\nint main(void) {\n return f();\n}",
     "RETURN_ERROR", 3),
    ("local redeclares a parameter",
     "int f(int a) { int a = 1; return a; }\nint main(void) { return 0; }",
     "NAME_ERROR", 1),
    ("no main function",
     "int f(void) { return 0; }",
     "NAME_ERROR", 0),
    ("for variable not visible after the loop",
     "int main(void) {\n for (int i = 0; i < 2; i = i + 1) ;\n return i;\n}",
     "NAME_ERROR", 3),
]


COLUMNS = {
    "include directive": 1,
    "digraph directive": 1,
    "hash in the middle of a line": 12,
    "unterminated block comment": 8,
    "hex literal": 10,
    "literal too large": 10,
    "leading zero literal": 10,
    "binary literal": 10,
    "float literal": 10,
    "unsigned suffix": 10,
    "duplicate declaration": 6,
    "array declaration": 7,
    "float type": 2,
    "pointer declaration": 6,
    "prototype without definition": 5,
    "break outside a loop": 2,
    "missing final return": 16,
    "increment operator": 3,
    "return without value in int main": 2,
    "return value in void function": 2,
    "line splicing": 13,
    "string literal": 10,
    "character literal": 10,
    "unterminated string": 10,
    "unterminated char literal": 10,
    "unknown character": 10,
    "CRLF line numbers": 6,
    "stray closing brace": 1,
    "declaration as if body": 9,
    "void used as value": 10,
    "wrong argument count": 9,
    "duplicate parameter": 18,
    "function redefinition": 5,
    "initializer uses its own variable": 10,
    "undeclared variable": 9,
    "undeclared function": 9,
    "assign to a literal": 2,
    "assign to an expression": 3,
    "assign to a function name": 2,
    "function used as a variable": 9,
    "variable used as a function": 9,
    "seven parameters": 5,
    "main with a parameter": 5,
    "main returning void": 6,
    "conflicting prototype and definition": 5,
    "continue outside a loop": 2,
    "void call as condition": 6,
    "duplicate parameter in a prototype": 18,
    "return of a void call from int function": 2,
    "local redeclares a parameter": 20,
    "for variable not visible after the loop": 9,
}

# --- gap tests ---
OPS_TEMPLATE = "int main(void) {\n int y = 1 %s 2;\n return 0;\n}"
UNSUPPORTED_OPS = ["+=", "-=", "<<", ">>", "<<=", ">>=", "&", "|", "^", "~", "?", ":", "->", "--", "&="]

CASES += [
    # 1. non-ASCII
    ("non-ASCII character",
     "int main(void) {\n int x = \u00e9;\n return 0;\n}",
     "LEXICAL_ERROR", 2),

    # 2. other unsupported operators (one case per operator)
    *[(f"unsupported operator {op}", OPS_TEMPLATE % op, "UNSUPPORTED_FEATURE", 2)
      for op in UNSUPPORTED_OPS],

    # 3. %: and # near comments
    ("%: inside a line comment",
     "// %:define X 5\nint main(void) { return 0; }", None, 0),
    ("%: inside a block comment",
     "int main(void) { /* %:include <x> */ return 0; }", None, 0),
    ("directive after a comment on the same line",
     "/* c */ #include <x>\nint main(void) { return 0; }",
     "UNSUPPORTED_PREPROCESSING_DIRECTIVE", 1),
    ("directive after a multi-line comment",
     "/* a\n b */ #define X\nint main(void) { return 0; }",
     "UNSUPPORTED_PREPROCESSING_DIRECTIVE", 2),
    ("hash after code on the same line",
     "int main(void) { return 0; } #define X",
     "LEXICAL_ERROR", 1),

    # 5. global variables
    ("global variable",
     "int g;\nint main(void) { return 0; }",
     "UNSUPPORTED_FEATURE", 1),
    ("global variable with initializer",
     "int g = 5;\nint main(void) { return 0; }",
     "UNSUPPORTED_FEATURE", 1),
    ("global variable after main",
     "int main(void) { return 0; }\nint g;",
     "UNSUPPORTED_FEATURE", 2),
]

COLUMNS.update({
    "non-ASCII character": 10,
    **{f"unsupported operator {op}": 12 for op in UNSUPPORTED_OPS},
    "directive after a comment on the same line": 9,
    "directive after a multi-line comment": 7,
    "hash after code on the same line": 30,
    "global variable": 6, # points at ';'
    "global variable with initializer": 7, # points at '='
    "global variable after main": 6,
})


def main() -> int:
    failed = 0
    for name, src, code, line in CASES:
        r = run_frontend(src, "<test>")
        if code is None:
            good = r.ok
            got = "accepted" if r.ok else f"{r.diags.items[0].code.value} line {r.diags.items[0].line}"
        elif r.ok:
            good = False
            got = "accepted (no error)"
        else:
            first = r.diags.items[0]
            col = COLUMNS.get(name)
            good = (first.code.value == code and first.line == line
                    and (col is None or first.col == col))
            got = f"{first.code.value} line {first.line} col {first.col}"
        status = "PASS" if good else "FAIL"
        if not good:
            failed += 1
        want = "accepted" if code is None else f"{code} line {line}"
        print(f"{status}  {name:40} want {want:48} got {got}")
    print(f"\n{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


class FrontendNegativeTests(unittest.TestCase):
    def test_cases(self):
        for name, src, code, line in CASES:
            with self.subTest(name):
                r = run_frontend(src, "<test>")
                if code is None:
                    self.assertTrue(r.ok, f"{name}: should be accepted")
                else:
                    self.assertFalse(r.ok, f"{name}: should be rejected")
                    first = r.diags.items[0]
                    self.assertEqual(first.code.value, code)
                    self.assertEqual(first.line, line)
                    if name in COLUMNS:
                        self.assertEqual(first.col, COLUMNS[name])

    def test_unsupported_ops_single_error(self):
        # each unsupported operator must give exactly one diagnostic (never split)
        for op in UNSUPPORTED_OPS:
            with self.subTest(op):
                r = run_frontend(OPS_TEMPLATE % op, "<test>")
                self.assertEqual(len(r.diags.items), 1)


if __name__ == "__main__":
    sys.exit(main())