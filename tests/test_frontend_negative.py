import unittest
import sys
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
}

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
        print(f"{status}  {name:34} want {want:48} got {got}")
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

if __name__ == "__main__":
    sys.exit(main())