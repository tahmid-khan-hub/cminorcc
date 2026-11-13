import os
import subprocess
import tempfile
import unittest

from cminor import backend
from cminor.diagnostics import Code, DiagnosticBag
from tests.helpers import ROOT

GOOD = "export function w $main() {\n@start\n\tret 7\n}\n"
BAD = "this is not qbe\n"
CC = os.path.join(ROOT, "cminorcc")


def read(path):
    with open(path) as f:
        return f.read()

def write(path, data):
    with open(path, "wb") as f:
        f.write(data.encode())
    return path

def leftovers(d):
    return [f for f in os.listdir(d) if f.startswith("tmp")]


class BackendTests(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = self._t.name

    def tearDown(self):
        self._t.cleanup()

    def test_success(self):
        out, bag = os.path.join(self.d, "a.s"), DiagnosticBag()
        self.assertTrue(backend.emit_assembly(GOOD, out, bag))
        self.assertIn("main", read(out))
        self.assertFalse(bag.has_errors)
        self.assertEqual(leftovers(self.d), [])

    def test_invalid_il_keeps_old_s(self):
        out, bag = write(os.path.join(self.d, "k.s"), "OLD\n"), DiagnosticBag()
        self.assertFalse(backend.emit_assembly(BAD, out, bag))
        self.assertEqual(bag.items[0].code, Code.BACKEND_ERROR)
        self.assertEqual(read(out), "OLD\n")
        self.assertEqual(leftovers(self.d), [])

    def test_missing_qbe_keeps_old_s(self):
        out, bag = write(os.path.join(self.d, "k.s"), "OLD\n"), DiagnosticBag()
        self.assertFalse(backend.emit_assembly(GOOD, out, bag, qbe_exe="no-such-qbe"))
        self.assertEqual(bag.items[0].code, Code.BACKEND_ERROR)
        self.assertEqual(read(out), "OLD\n")

    def test_missing_directory(self):
        bag = DiagnosticBag()
        self.assertFalse(backend.emit_assembly(GOOD, os.path.join(self.d, "nodir", "x.s"), bag))
        self.assertEqual(bag.items[0].code, Code.IO_ERROR)

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_readonly_directory(self):
        ro = os.path.join(self.d, "ro")
        os.makedirs(ro)
        os.chmod(ro, 0o555)
        try:
            bag = DiagnosticBag()
            self.assertFalse(backend.emit_assembly(GOOD, os.path.join(ro, "x.s"), bag))
            self.assertEqual(bag.items[0].code, Code.IO_ERROR)
        finally:
            os.chmod(ro, 0o755)


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory()
        d = cls._t.name
        cls.d = d
        cls.good = write(os.path.join(d, "good.cm"), "int main(void) {\n    return 0;\n}\n")
        cls.crlf = write(os.path.join(d, "crlf.cm"), "int main(void) {\r\n    return 0;\r\n}\r\n")
        cls.hexf = write(os.path.join(d, "hex.cm"), "int main(void) {\n    int x = 0x10;\n    return 0;\n}\n")
        cls.inc = write(os.path.join(d, "inc.cm"), "#include <stdio.h>\nint main(void) { return 0; }\n")
        cls.cmt = write(os.path.join(d, "cmt.cm"), "// #include <stdio.h>\nint main(void) { return 0; }\n")
        cls.txt = write(os.path.join(d, "notes.txt"), "hello\n")
        cls.dir = os.path.join(d, "dir.cm")
        os.makedirs(cls.dir)

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    def test_commands(self):
        g, d = self.good, self.d
        rows = [  # name, args, expected exit, text in stdout, text in stderr
            ("--help", ["--help"], 0, "exit codes", ""),
            ("--version", ["--version"], 0, "cminorcc", ""),
            ("--capabilities", ["--capabilities"], 0, "qbe", ""),
            ("no arguments", [], 2, "", "COMMAND_ERROR"),
            ("two input files", [g, self.cmt], 2, "", "COMMAND_ERROR"),
            ("unknown option", ["--frobnicate", g], 2, "", ""),
            ("--check + --dump-tokens", ["--check", "--dump-tokens", g], 2, "", "cannot be combined"),
            ("--backend=llvm", ["--backend=llvm", g], 2, "", "llvm"),
            ("wrong extension", [self.txt], 2, "", "COMMAND_ERROR"),
            ("-o with a dump", ["--dump-tokens", g, "-o", os.path.join(d, "x.s")], 2, "", ""),
            ("-o same as input", [g, "-o", g], 2, "", "overwrite"),
            ("missing input file", [os.path.join(d, "nope.cm")], 1, "", "IO_ERROR"),
            ("input is a directory", [self.dir], 1, "", "IO_ERROR"),
            ("--dump-tokens", ["--dump-tokens", g], 0, "KW_INT", ""),
            ("CRLF line numbers", ["--dump-tokens", self.crlf], 0, ":3:1\tRBRACE", ""),
            ("// #include is a comment", ["--dump-tokens", self.cmt], 0, "", ""),
            ("#include rejected", ["--dump-tokens", self.inc], 1, "", "UNSUPPORTED_PREPROCESSING_DIRECTIVE"),
            ("0x10 rejected", ["--dump-tokens", self.hexf], 1, "", "UNSUPPORTED_FEATURE"),
            ("lexer error stops --check", ["--check", self.hexf], 1, "", "UNSUPPORTED_FEATURE"),
        ]
        for name, args, code, out_has, err_has in rows:
            with self.subTest(name):
                r = subprocess.run([CC, *args], capture_output=True, text=True)
                self.assertEqual(r.returncode, code, msg=r.stderr)
                self.assertIn(out_has, r.stdout)
                self.assertIn(err_has, r.stderr)


if __name__ == "__main__":
    unittest.main()