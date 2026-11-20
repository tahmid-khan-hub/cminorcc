"""CM-NFR-002: every minimum in SRS section 12 must work end to end
(source -> .s -> .o -> executable -> exit status).  Programs just above the
limits must give a controlled outcome (compile, or LIMIT_ERROR), never a crash.
"""
import os
import subprocess
import tempfile
import unittest

from tests.test_srs_examples import build_and_run, run_cc


def many_functions(n=32):
    """n functions with 6 parameters each, plus main; main sums all calls."""
    parts = []
    for k in range(n):
        parts.append(f"int f{k}(int a, int b, int c, int d, int e, int g) "
                     f"{{ return a + b + c + d + e + g; }}\n")
    calls = "".join(f"    s = s + f{k}(1, 1, 1, 1, 1, 1);\n" for k in range(n))
    parts.append("int main(void) {\n    int s = 0;\n" + calls + "    return s;\n}\n")
    return "".join(parts), 6 * n          # 32 * 6 = 192


def many_locals(n=64):
    lines = ["    int v0 = 0;"] + [f"    int v{i} = v{i-1} + 1;" for i in range(1, n)]
    return "int main(void) {\n" + "\n".join(lines) + f"\n    return v{n-1};\n}}\n", n - 1


def nested_blocks(depth=16):
    inner = "int x = 7; x = x + 0;"
    return ("int main(void) {\n" + "{ " * depth + inner + " }" * depth +
            "\n    return 5;\n}\n"), 5


def nested_parens(depth=16):
    return "int main(void) { return " + "(" * depth + "3" + ")" * depth + "; }\n", 3


def nested_binary(depth=16):
    expr = "1"
    for _ in range(depth - 1):
        expr = f"(1 + {expr})"
    return f"int main(void) {{ return {expr}; }}\n", depth


def nested_calls(depth=16):
    expr = "7"
    for _ in range(depth):
        expr = f"id({expr})"
    return f"int id(int x) {{ return x; }}\nint main(void) {{ return {expr}; }}\n", 7


def long_line(width=2048):
    code = "int main(void) { return 0; }"
    return code + " " * (width - len(code)) + "\n", 0


def long_comment_line(width=2048):
    return "//" + "x" * (width - 2) + "\nint main(void) { return 0; }\n", 0


def token_count(n_tokens=4000):
    """Exactly n_tokens tokens (not counting an end-of-file marker)."""
    fixed = 6 + 5 + 4                     # int main ( void ) {   int x = 9 ;   return x ; }
    stmts, extra = divmod(n_tokens - fixed, 6)
    body = "    x = x + 0;\n" * stmts + "    ;\n" * extra
    return "int main(void) {\n    int x = 9;\n" + body + "    return x;\n}\n", 9


MINIMA = [
    ("32_functions_6_params", many_functions),
    ("64_locals_in_one_block", many_locals),
    ("16_nested_blocks", nested_blocks),
    ("16_nested_parentheses", nested_parens),
    ("16_nested_binary_expressions", nested_binary),
    ("16_nested_calls", nested_calls),
    ("2048_character_code_line", long_line),
    ("2048_character_comment_line", long_comment_line),
    ("4000_tokens", token_count),
]


class MinimumLimits(unittest.TestCase):
    def test_every_minimum_compiles_and_runs(self):
        for name, make in MINIMA:
            with self.subTest(name):
                source, expected = make()
                self.assertEqual(build_and_run(source), expected)


class JustAboveLimits(unittest.TestCase):
    """Above the minimum the compiler may accept or reject, but only in a controlled way."""

    def controlled(self, source):
        with tempfile.TemporaryDirectory() as d:
            p = run_cc(["case.cm", "-o", "case.s"], source, d)
            self.assertIn(p.returncode, (0, 1), p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertNotIn("internal compiler error", p.stderr)
            if p.returncode == 1:
                self.assertIn("LIMIT_ERROR", p.stderr)
                self.assertFalse(os.path.exists(os.path.join(d, "case.s")))

    def test_40_functions(self):
        self.controlled(many_functions(40)[0])

    def test_100_locals(self):
        self.controlled(many_locals(100)[0])

    def test_40_nested_blocks(self):
        self.controlled(nested_blocks(40)[0])

    def test_40_nested_parentheses(self):
        self.controlled(nested_parens(40)[0])

    def test_5000_tokens(self):
        self.controlled(token_count(5000)[0])

    def test_3000_character_line(self):
        self.controlled(long_line(3000)[0])


if __name__ == "__main__":
    unittest.main()