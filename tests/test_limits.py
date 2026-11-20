import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CMINORCC = os.path.join(ROOT, "cminorcc")
LIMIT = 32 * 1024

BASE = "int main(void) {\n    return 0;\n}\n"


def program_of_size(n):
    """A valid program of exactly n bytes: comment lines, then BASE, then trailing spaces."""
    pad = n - len(BASE)
    lines = "// " + "x" * 76 + "\n"            # 80 bytes per comment line
    count, rest = divmod(pad, len(lines))
    return lines * count + BASE + " " * rest


def run(source_text, out_name="out.s"):
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "big.cm")
        out = os.path.join(d, out_name)
        with open(src, "w", newline="") as f:
            f.write(source_text)
        p = subprocess.run([CMINORCC, src, "-o", out],
                           capture_output=True, text=True, timeout=5)
        return p.returncode, p.stderr, os.path.exists(out)


class InputSizeLimit(unittest.TestCase):
    def test_exactly_limit_is_accepted(self):
        text = program_of_size(LIMIT)
        self.assertEqual(len(text.encode()), LIMIT)
        code, err, produced = run(text)
        self.assertEqual(code, 0, err)
        self.assertTrue(produced)

    def test_one_byte_over_is_limit_error(self):
        text = program_of_size(LIMIT + 1)
        self.assertEqual(len(text.encode()), LIMIT + 1)
        code, err, produced = run(text)
        self.assertEqual(code, 1)
        self.assertIn("LIMIT_ERROR", err)
        self.assertFalse(produced)


if __name__ == "__main__":
    unittest.main()