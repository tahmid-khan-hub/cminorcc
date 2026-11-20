import sys
import unittest
sys.path.insert(0, ".")
from cminor.frontend import run_frontend

# (name, source). Every program here must be ACCEPTED by the frontend.
CASES = [
    ("B.1 precedence, comments, locals",
     """int main(void) {
 // A directive-looking #include is just a comment.
 int a = 10; /* a non-nested block comment */
 int/**/b = 2;
 int total = a + b * 3;
 if (total != 16) return 1;
 return 0;
}
"""),
    ("B.2 prototype and recursion",
     """int fact(int n);
int main(void) {
 if (fact(5) != 120) return 1;
 return 0;
}
int fact(int n) {
 if (n <= 1) return 1;
 return n * fact(n - 1);
}
"""),
    ("B.3 loops, continue, shadowing, short circuit",
     """int main(void) {
 int sum = 0;
 int touched = 0;
 for (int i = 1; i <= 5; i = i + 1) {
 if (i == 3) continue;
 { int sum = 9; sum = sum + 1; }
 sum = sum + i;
 }
 if (0 && (touched = 1)) return 1;
 if (1 || (touched = 2)) { ; }
 if (sum != 12) return 1;
 if (touched != 0) return 1;
 return 0;
}
"""),
    ("B.4 void function and arguments",
     """void noop(void) { return; }
int add(int a, int b) { return a + b; }
int main(void) {
 noop();
 if (add(19, 23) != 42) return 1;
 return 0;
}
"""),

    # expressions
    ("operator precedence and left associativity",
     "int main(void) {\n if (1 - 2 - 3 != -4) return 1;\n if (100 / 10 / 5 != 2) return 1;\n if (2 + 3 * 4 - 6 / 2 % 2 != 13) return 1;\n return 0;\n}\n"),
    ("unary operators",
     "int main(void) {\n int x = 5;\n if (- - x != 5) return 1;\n if (!!x != 1) return 1;\n if (+x != 5) return 1;\n if (-x + x != 0) return 1;\n return 0;\n}\n"),
    ("comparison and equality chains",
     "int main(void) {\n if ((1 < 2) != 1) return 1;\n if (1 < 2 == 1 > 0) { ; }\n if (3 >= 3 && 3 <= 3 && 3 != 4) { ; }\n return 0;\n}\n"),
    ("assignment chain is right associative",
     "int main(void) {\n int a = 0;\n int b = 0;\n a = b = 3;\n if (a != 3) return 1;\n if (b != 3) return 1;\n return 0;\n}\n"),
    ("parenthesized assignment target",
     "int main(void) {\n int x = 0;\n (x) = 7;\n return x - 7;\n}\n"),
    ("assignment as expression value",
     "int main(void) {\n int x = 0;\n int y = (x = 4) + 1;\n return y - 5;\n}\n"),
    ("largest literal",
     "int main(void) {\n int x = 2147483647;\n return 0;\n}\n"),
    ("expression statements and null statements",
     "int main(void) {\n int x = 1;\n x + 1;\n 5;\n ;\n ;\n return 0;\n}\n"),
    ("short circuit with side-effect calls",
     "int touch(int v) { return v; }\nint main(void) {\n int r = touch(0) && touch(1);\n int s = touch(1) || touch(0);\n return r + s - 1;\n}\n"),

    # statements and scopes
    ("dangling else binds to nearest if",
     "int main(void) {\n int x = 0;\n if (1) if (0) x = 1; else x = 2;\n return x - 2;\n}\n"),
    ("while with break and continue",
     "int main(void) {\n int i = 0;\n int n = 0;\n while (1) {\n i = i + 1;\n if (i > 10) break;\n if (i % 2 == 0) continue;\n n = n + 1;\n }\n return n - 5;\n}\n"),
    ("for with every part omitted",
     "int main(void) {\n for (;;) { break; }\n return 0;\n}\n"),
    ("for with expression initializer",
     "int main(void) {\n int i = 0;\n for (i = 0; i < 3; i = i + 1) ;\n return i - 3;\n}\n"),
    ("two for loops reuse the same variable name",
     "int main(void) {\n for (int i = 0; i < 2; i = i + 1) ;\n for (int i = 0; i < 2; i = i + 1) ;\n return 0;\n}\n"),
    ("nested loops, break leaves the inner loop only",
     "int main(void) {\n int count = 0;\n for (int i = 0; i < 3; i = i + 1) {\n for (int j = 0; j < 3; j = j + 1) {\n if (j == 1) break;\n count = count + 1;\n }\n }\n return count - 3;\n}\n"),
    ("nested blocks and mixed declarations",
     "int main(void) {\n int a = 1;\n a = a + 1;\n int b = a;\n { int c = b; { int d = c; d = d + 1; } }\n return 0;\n}\n"),
    ("inner block shadows a parameter",
     "int f(int a) {\n { int a = 2; a = a + 1; }\n return a;\n}\nint main(void) { return f(0); }\n"),
    ("inner initializer sees the outer variable",
     "int main(void) {\n int x = 1;\n { int x = x + 1; }\n return 0;\n}\n"),

    # functions
    ("mutual recursion with prototypes",
     "int is_odd(int n);\nint is_even(int n) {\n if (n == 0) return 1;\n return is_odd(n - 1);\n}\nint is_odd(int n) {\n if (n == 0) return 0;\n return is_even(n - 1);\n}\nint main(void) { return is_even(10) - 1; }\n"),
    ("six parameters",
     "int sum6(int a, int b, int c, int d, int e, int f) { return a + b + c + d + e + f; }\nint main(void) { return sum6(1, 2, 3, 4, 5, 6) - 21; }\n"),
    ("prototype with unnamed parameters",
     "int add(int, int);\nint main(void) { return add(1, 2) - 3; }\nint add(int a, int b) { return a + b; }\n"),
    ("prototype names may differ from the definition",
     "int add(int x, int y);\nint main(void) { return add(1, 2) - 3; }\nint add(int a, int b) { return a + b; }\n"),
    ("zero-argument call",
     "int five(void) { return 5; }\nint main(void) { return five() - 5; }\n"),
    ("nested calls and argument order",
     "int id(int x) { return x; }\nint add(int a, int b) { return a + b; }\nint main(void) { return add(id(1), add(id(2), id(3))) - 6; }\n"),
    ("void function with early return",
     "void f(int x) {\n if (x) return;\n x = 1;\n}\nint main(void) {\n f(0);\n return 0;\n}\n"),
    ("void function reaching its closing brace",
     "void f(void) { int x = 1; x = x + 1; }\nint main(void) { f(); return 0; }\n"),
    ("early returns before the final return",
     "int sign(int x) {\n if (x < 0) return -1;\n if (x == 0) return 0;\n return 1;\n}\nint main(void) { return sign(-5) + 1; }\n"),

    # lexical forms
    ("CRLF line endings and comments",
     "int main(void) {\r\n // comment with # and %\r\n /* block\r\n comment */\r\n return 0;\r\n}\r\n"),
    ("identifiers with underscores and digits",
     "int _a1(int __x2) { return __x2; }\nint main(void) { int _ = _a1(3); return _ - 3; }\n"),
    ("tabs, form feed and vertical tab as whitespace",
     "int\tmain(void)\f{\v return\t0;\n}\n"),
]

def check(name, src):
    r = run_frontend(src, "<test>")
    if r.ok:
        return True, ""
    return False, r.diags.items[0].format()

def main() -> int:
    failed = 0
    for name, src in CASES:
        good, detail = check(name, src)
        if not good:
            failed += 1
        print(f"{'PASS' if good else 'FAIL'}  {name:50} {detail}")
    print(f"\n{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0

class FrontendPositiveTests(unittest.TestCase):
    def test_cases(self):
        for name, src in CASES:
            with self.subTest(name):
                good, detail = check(name, src)
                self.assertTrue(good, f"{name}: {detail}")

if __name__ == "__main__":
    sys.exit(main())