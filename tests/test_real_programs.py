import os
import subprocess
import tempfile
import unittest

from tests.helpers import ROOT

CC = os.path.join(ROOT, "cminorcc")

PROGRAMS = {
 "ret7": ("int main(void) {\n    return 7;\n}\n", 7),
 "arith": ("int main(void) {\n    int a = 2;\n    int b = a + 3;\n    return a * b;\n}\n", 10),
 "fact": ("int fact(int n) {\n    if (n <= 1) return 1;\n    return n * fact(n - 1);\n}\n"
          "int main(void) {\n    return fact(5);\n}\n", 120),
 "for_sum": ("int main(void) {\n    int sum = 0;\n"
             "    for (int i = 1; i <= 10; i = i + 1) {\n        sum = sum + i;\n    }\n"
             "    return sum;\n}\n", 55),
 "while_break_continue": ("int main(void) {\n    int i = 0;\n    int s = 0;\n    while (1) {\n"
             "        i = i + 1;\n        if (i > 10) break;\n        if (i % 2 == 0) continue;\n"
             "        s = s + i;\n    }\n    return s;\n}\n", 25),
 "mutual_recursion": ("int is_odd(int n);\n"
             "int is_even(int n) {\n    if (n == 0) return 1;\n    return is_odd(n - 1);\n}\n"
             "int is_odd(int n) {\n    if (n == 0) return 0;\n    return is_even(n - 1);\n}\n"
             "int main(void) {\n    return is_even(10) * 10 + is_odd(7);\n}\n", 11),
 "shadowing": ("int main(void) {\n    int x = 1;\n    {\n        int x = 5;\n        x = x + 1;\n    }\n"
               "    return x;\n}\n", 1),
 "void_and_6_params": ("void noop(void) {\n    return;\n}\n"
             "int sum6(int a, int b, int c, int d, int e, int f) {\n    return a + b + c + d + e + f;\n}\n"
             "int main(void) {\n    noop();\n    return sum6(1, 2, 3, 4, 5, 6);\n}\n", 21),
 "division_truncates": ("int main(void) {\n    int a = -7;\n    if (a / 2 != -3) return 1;\n"
             "    if (a % 2 != -1) return 2;\n    return 0;\n}\n", 0),
 "left_to_right": ("int main(void) {\n    int x = 1;\n    return x + (x = 5);\n}\n", 6),
 "short_circuit": ("int main(void) {\n    int t = 0;\n    if (0 && (t = 1)) return 1;\n"
             "    if (1 || (t = 2)) { }\n    return t;\n}\n", 0),
}

NEGATIVE = {
 "undeclared": ("int main(void) {\n    return x;\n}\n", "NAME_ERROR"),
 "missing_return": ("int main(void) {\n    int a = 1;\n}\n", "RETURN_ERROR"),
 "break_outside": ("int main(void) {\n    break;\n    return 0;\n}\n", "CONTROL_FLOW_ERROR"),
 "wrong_arg_count": ("int f(int a) {\n    return a;\n}\nint main(void) {\n    return f(1, 2);\n}\n", "CALL_ERROR"),
 "bad_literal": ("int main(void) {\n    return 012;\n}\n", "UNSUPPORTED_FEATURE"),
}


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


class RealPrograms(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = self._t.name

    def tearDown(self):
        self._t.cleanup()

    def write(self, name, src):
        path = os.path.join(self.d, name + ".cm")
        with open(path, "w", newline="") as f:
            f.write(src)
        return path

    def test_positive(self):
        for name, (src, expected) in PROGRAMS.items():
            with self.subTest(name):
                cm = self.write(name, src)
                base = cm[:-3]
                r = sh([CC, cm, "-o", base + ".s"])
                self.assertEqual(r.returncode, 0, msg=r.stderr)
                self.assertEqual(sh(["gcc", "-c", base + ".s", "-o", base + ".o"]).returncode, 0)
                self.assertEqual(sh(["gcc", "-no-pie", base + ".o", "-o", base]).returncode, 0)
                self.assertEqual(subprocess.run([base]).returncode, expected)

    def test_negative(self):
        for name, (src, code) in NEGATIVE.items():
            with self.subTest(name):
                cm = self.write(name, src)
                out = cm[:-3] + ".s"
                r = sh([CC, cm, "-o", out])
                self.assertEqual(r.returncode, 1)
                self.assertIn(code, r.stderr)
                self.assertFalse(os.path.exists(out), "no .s may exist after an error")

    def test_existing_s_survives_an_error(self):     # CM-CG-007
        cm = self.write("bad", NEGATIVE["undeclared"][0])
        out = cm[:-3] + ".s"
        with open(out, "w") as f:
            f.write("OLD\n")
        self.assertEqual(sh([CC, cm, "-o", out]).returncode, 1)
        with open(out) as f:
            self.assertEqual(f.read(), "OLD\n")

    def test_dumps_deterministic(self):              # CM-NFR-004
        cm = self.write("fact", PROGRAMS["fact"][0])
        for flag in ("--dump-tokens", "--dump-ast", "--dump-symbols", "--dump-ir", "--emit-backend-ir"):
            with self.subTest(flag):
                a, b = sh([CC, flag, cm]), sh([CC, flag, cm])
                self.assertEqual(a.returncode, 0, msg=a.stderr)
                self.assertEqual(a.stdout, b.stdout)
                self.assertNotEqual(a.stdout.strip(), "")

    def test_crlf_source_compiles(self):
        cm = self.write("crlf", "int main(void) {\r\n    return 3;\r\n}\r\n")
        base = cm[:-3]
        self.assertEqual(sh([CC, cm, "-o", base + ".s"]).returncode, 0)
        sh(["gcc", "-c", base + ".s", "-o", base + ".o"])
        sh(["gcc", "-no-pie", base + ".o", "-o", base])
        self.assertEqual(subprocess.run([base]).returncode, 3)


if __name__ == "__main__":
    unittest.main()