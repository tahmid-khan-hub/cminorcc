"""SRS Appendix B acceptance examples (B.1-B.5).

Positive programs go through the whole pipeline and must exit 0.
Negative cases must exit 1, name the expected category on stderr,
give a line:column location, and leave no .s file behind.
"""
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CMINORCC = os.path.join(ROOT, "cminorcc")

B1 = """int main(void) {
    // A directive-looking #include is just a comment.
    int a = 10; /* a non-nested block comment */
    int/**/b = 2;
    int total = a + b * 3;
    if (total != 16) return 1;
    return 0;
}
"""

B2 = """int fact(int n);
int main(void) {
    if (fact(5) != 120) return 1;
    return 0;
}
int fact(int n) {
    if (n <= 1) return 1;
    return n * fact(n - 1);
}
"""

B3 = """int main(void) {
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
"""

B4 = """void noop(void) { return; }
int add(int a, int b) { return a + b; }
int main(void) {
    noop();
    if (add(19, 23) != 42) return 1;
    return 0;
}
"""


def wrap(body):
    """Put a statement list inside an otherwise valid main."""
    return "int main(void) {\n" + body + "\n    return 0;\n}\n"


# (name, source, accepted categories)
NEGATIVE = [
    ("include_directive", "#include <stdio.h>\nint main(void) { return 0; }\n",
     {"UNSUPPORTED_PREPROCESSING_DIRECTIVE"}),
    ("digraph_define", "%:define X 5\nint main(void) { return 0; }\n",
     {"UNSUPPORTED_PREPROCESSING_DIRECTIVE"}),
    ("line_splice", "int main(void) { \\\n return 0; }\n",
     {"UNSUPPORTED_LINE_SPLICING"}),
    ("unterminated_comment", "int main(void) {\n    int x /* unterminated\n    return 0;\n}\n",
     {"LEXICAL_ERROR"}),
    ("hex_literal", wrap("    int x = 0x10;"),
     {"UNSUPPORTED_FEATURE"}),
    ("literal_out_of_range", wrap("    int x = 2147483648;"),
     {"UNSUPPORTED_FEATURE", "LEXICAL_ERROR"}),
    ("leading_zero_literal", wrap("    int x = 012;"),
     {"UNSUPPORTED_FEATURE"}),
    ("duplicate_in_scope", wrap("    int x = 5;\n    int x = 6;"),
     {"NAME_ERROR"}),
    ("array_declaration", wrap("    int x[2];"),
     {"UNSUPPORTED_FEATURE"}),
    ("float_type", wrap("    float x;"),
     {"UNSUPPORTED_FEATURE"}),
    ("pointer_type", wrap("    int *p;"),
     {"UNSUPPORTED_FEATURE"}),
    ("prototype_without_definition", "int f(void);\nint main(void) { return 0; }\n",
     {"NAME_ERROR"}),
    ("break_outside_loop", wrap("    break;"),
     {"CONTROL_FLOW_ERROR"}),
    ("continue_outside_loop", wrap("    continue;"),
     {"CONTROL_FLOW_ERROR"}),
    ("missing_final_return", "int main(void) { if (1) return 0; }\n",
     {"RETURN_ERROR"}),
    ("increment_operator", "int main(void) { int x = 2; x++; return 0; }\n",
     {"UNSUPPORTED_FEATURE"}),
    ("bare_return_in_int", "int main(void) { return; }\n",
     {"RETURN_ERROR"}),
    ("value_return_in_void", "void f(void) { return 1; }\nint main(void) { return 0; }\n",
     {"RETURN_ERROR"}),
    ("undeclared_variable", wrap("    y = 1;"),
     {"NAME_ERROR"}),
    ("wrong_argument_count",
     "int f(int a) { return a; }\nint main(void) { return f(1, 2); }\n",
     {"CALL_ERROR"}),
]

# valid programs that look suspicious: must be accepted by --check
VALID_TRICKY = [
    ("comment_with_include", "// #include <stdio.h>\nint main(void) { return 0; }\n"),
    ("token_boundary_comment", wrap("    int/**/name = 1;")),
    ("hash_inside_block_comment", "/* # and %: here are fine */\nint main(void) { return 0; }\n"),
]


def run_cc(args, source=None, cwd=None):
    """Run cminorcc, optionally writing source to case.cm in cwd first."""
    if source is not None:
        with open(os.path.join(cwd, "case.cm"), "w", newline="") as f:
            f.write(source)
    return subprocess.run([CMINORCC] + args, cwd=cwd, capture_output=True,
                          text=True, timeout=5)


def build_and_run(source):
    """source -> .s -> .o -> executable -> run; returns the exit status of main."""
    with tempfile.TemporaryDirectory() as d:
        p = run_cc(["case.cm", "-o", "case.s"], source, d)
        if p.returncode != 0:
            raise AssertionError("compile failed:\n" + p.stderr)
        for cmd in (["gcc", "-c", "case.s", "-o", "case.o"],
                    ["gcc", "-no-pie", "case.o", "-o", "case"]):
            subprocess.run(cmd, cwd=d, check=True, capture_output=True, timeout=20)
        return subprocess.run(["./case"], cwd=d, timeout=5).returncode


class PositiveExamples(unittest.TestCase):
    def test_b1_precedence_comments_locals(self):
        self.assertEqual(build_and_run(B1), 0)

    def test_b2_prototypes_recursion(self):
        self.assertEqual(build_and_run(B2), 0)

    def test_b3_loops_continue_shadowing_short_circuit(self):
        self.assertEqual(build_and_run(B3), 0)

    def test_b4_void_calls_arguments(self):
        self.assertEqual(build_and_run(B4), 0)

    def test_tricky_but_valid_sources(self):
        for name, src in VALID_TRICKY:
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                p = run_cc(["--check", "case.cm"], src, d)
                self.assertEqual(p.returncode, 0, p.stderr)


class NegativeExamples(unittest.TestCase):
    def test_b5_negative_cases(self):
        for name, src, accepted in NEGATIVE:
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                p = run_cc(["case.cm", "-o", "case.s"], src, d)
                self.assertEqual(p.returncode, 1, f"exit {p.returncode}; stderr: {p.stderr}")
                self.assertTrue(any(c in p.stderr for c in accepted),
                                f"expected one of {sorted(accepted)}; got:\n{p.stderr}")
                self.assertRegex(p.stderr, r"\d+:\d+", "no line:column location")
                self.assertFalse(os.path.exists(os.path.join(d, "case.s")),
                                 "a .s file was produced from invalid source")
                self.assertNotIn("Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()