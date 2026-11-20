"""Integration tests through the real command line (python -m cminor.cli).

Covers the frontend ledger rows that needed the driver:
  CM-SYN-003  --dump-ast shows the tree with source positions
  CM-SEM-005  no .s (and no temp files) after any source error
  CM-SEM-006  --dump-symbols lists names, kinds, scopes, locations, resolutions
  CM-NFR-004  every dump and the backend IL are byte-identical across runs
  CM-CLI-003  --dump-*/--check combinations are rejected with exit 2

None of these need qbe: every source error stops before the backend runs.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEMO = """int sum_to(int n) {
    int s = 0;
    for (int i = 1; i <= n; i = i + 1) {
        s = s + i;
    }
    return s;
}

int main(void) {
    int x = 1;
    {
        int x = 2;
        x = x + 1;
    }
    if (sum_to(5) != 15 || x != 1) return 1;
    return 0;
}
"""

# one invalid program per frontend stage, with the expected category
INVALID = [
    ("lexical", "int main(void) {\n int x = 1 @ 2;\n return 0;\n}\n", "LEXICAL_ERROR"),
    ("unsupported", "int main(void) {\n int x = 0x10;\n return 0;\n}\n", "UNSUPPORTED_FEATURE"),
    ("directive", "#include <stdio.h>\nint main(void) { return 0; }\n",
     "UNSUPPORTED_PREPROCESSING_DIRECTIVE"),
    ("syntax", "int main(void) {\n int x = ;\n return 0;\n}\n", "SYNTAX_ERROR"),
    ("name", "int main(void) {\n return y;\n}\n", "NAME_ERROR"),
    ("type", "void f(void) { }\nint main(void) {\n int x = f();\n return 0;\n}\n", "TYPE_ERROR"),
    ("call", "int f(int a) { return a; }\nint main(void) {\n return f(1, 2);\n}\n", "CALL_ERROR"),
    ("control", "int main(void) {\n break;\n return 0;\n}\n", "CONTROL_FLOW_ERROR"),
    ("return", "int main(void) {\n return;\n}\n", "RETURN_ERROR"),
]

DUMP_FLAGS = ["--dump-tokens", "--dump-ast", "--dump-symbols", "--dump-ir", "--emit-backend-ir"]


def cminorcc(*args, cwd=None):
    env = dict(os.environ, PYTHONPATH=ROOT)
    env.pop("CMINORCC_DEBUG", None)
    return subprocess.run([sys.executable, "-m", "cminor.cli", *args], capture_output=True, text=True, cwd=cwd, env=env, timeout=30)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", newline="") as f:
            f.write(text)
        return path

    # CM-SYN-003
    def test_dump_ast_shows_tree_with_positions(self):
        src = self.write("demo.cm", DEMO)
        r = cminorcc("--dump-ast", src)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        lines = r.stdout.splitlines()
        self.assertTrue(lines[0].startswith("Program @1:1"), lines[0])
        for kind in ("FuncDef int sum_to", "FuncDef int main", "Param n", "ForStmt", "VarDecl s", "Block", "IfStmt", "ReturnStmt"):
            self.assertIn(kind, r.stdout)
        for line in lines:
            if line.strip() and not line.strip().endswith("-"):
                self.assertRegex(line, r"@\d+:\d+$")
        self.assertTrue(any(l.startswith("  FuncDef") for l in lines))

    def test_dump_ast_precedence_shape(self):
        src = self.write("p.cm", "int main(void) {\n return 1 + 2 * 3 - 7;\n}\n")
        r = cminorcc("--dump-ast", src)
        self.assertEqual(r.returncode, 0, r.stderr)
        ops = [l.strip().split(" @")[0] for l in r.stdout.splitlines() if "Binary" in l]
        # (1 + (2 * 3)) - 7: the root operator is '-', '*' is deepest
        self.assertIn("-", ops[0])
        self.assertIn("*", ops[-1])

    # CM-SEM-006
    def test_dump_symbols_lists_scopes_and_resolutions(self):
        src = self.write("demo.cm", DEMO)
        r = cminorcc("--dump-symbols", src)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        for section in ("Functions", "Variables", "Uses"):
            self.assertIn(section, out)
        self.assertRegex(out, r"sum_to\s+int\(1 int param")
        self.assertRegex(out, r"main\s+int\(0 int param")
        self.assertRegex(out, r"n\s+param\s+uid=\d+\s+@1:16")
        self.assertRegex(out, r"i\s+local\s+uid=\d+\s+@3:14")
        x_uids = re.findall(r"^\s+x\s+local\s+uid=(\d+)\s+@(\d+):", out, re.M)
        self.assertEqual(len(x_uids), 2, out)
        inner_uid = [u for u, line in x_uids if line == "12"][0]
        self.assertRegex(out, rf"@13:\d+\s+use x -> uid={inner_uid} ")

    # CM-NFR-004
    def test_every_dump_is_deterministic(self):
        src = self.write("demo.cm", DEMO)
        for flag in DUMP_FLAGS:
            with self.subTest(flag=flag):
                a = cminorcc(flag, src)
                b = cminorcc(flag, src)
                self.assertEqual(a.returncode, 0, a.stderr)
                self.assertNotEqual(a.stdout, "")
                self.assertEqual(a.stdout, b.stdout)

    def test_diagnostics_are_deterministic(self):
        src = self.write("bad.cm", "int main(void) {\n int x = 1;\n int x = 2;\n return y;\n}\n")
        a = cminorcc("--check", src)
        b = cminorcc("--check", src)
        self.assertEqual(a.returncode, 1)
        self.assertEqual(a.stderr, b.stderr)

    # CM-SEM-005
    def test_no_s_file_after_any_source_error(self):
        for name, text, code in INVALID:
            with self.subTest(case=name):
                src = self.write(name + ".cm", text)
                out = os.path.join(self.dir, name + ".s")
                r = cminorcc(src, "-o", out)
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertIn(f"error: {code}:", r.stderr)
                self.assertRegex(r.stderr, r":\d+:\d+: error: ")
                self.assertFalse(os.path.exists(out), f"{out} was created")
                r = cminorcc(src)
                self.assertEqual(r.returncode, 1)
                self.assertFalse(os.path.exists(os.path.join(self.dir, name + ".s")))
        leftovers = [f for f in os.listdir(self.dir) if not f.endswith(".cm")]
        self.assertEqual(leftovers, [], "temp or output files were left behind")

    def test_existing_s_survives_source_error(self):
        out = self.write("prog.s", "previous assembly\n")
        src = self.write("prog.cm", "int main(void) {\n return x;\n}\n")
        r = cminorcc(src, "-o", out)
        self.assertEqual(r.returncode, 1)
        with open(out) as f:
            self.assertEqual(f.read(), "previous assembly\n")

    def test_emit_backend_ir_writes_nothing_on_error(self):
        src = self.write("e.cm", "int main(void) {\n return;\n}\n")
        out = os.path.join(self.dir, "e.ssa")
        r = cminorcc("--emit-backend-ir", src, "-o", out)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertFalse(os.path.exists(out))

    def test_dumps_never_create_s(self):
        src = self.write("demo.cm", DEMO)
        for flag in DUMP_FLAGS[:-1] + ["--check"]:
            cminorcc(flag, src, cwd=self.dir)
        self.assertEqual(sorted(os.listdir(self.dir)), ["demo.cm"])

    # CM-CLI-003
    def test_dump_and_check_together_is_usage_error(self):
        src = self.write("demo.cm", DEMO)
        for flag in DUMP_FLAGS:
            with self.subTest(flag=flag):
                r = cminorcc(flag, "--check", src)
                self.assertEqual(r.returncode, 2)
                self.assertIn("COMMAND_ERROR", r.stderr)
                self.assertEqual(r.stdout, "")

    def test_stdout_stderr_split(self):
        src = self.write("bad.cm", "int main(void) {\n return y;\n}\n")
        r = cminorcc("--dump-symbols", src)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("NAME_ERROR", r.stderr)


if __name__ == "__main__":
    unittest.main()