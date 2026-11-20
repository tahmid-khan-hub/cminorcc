"""CM-NFR-003: at least 100 distinct malformed/mutated inputs, 5 s timeout each.

Every input must end in a controlled outcome:
  exit 0 (the mutation happened to stay valid) with a .s file, or
  exit 1 with a known error category on stderr and NO .s file.
A traceback, 'internal compiler error', timeout, or any other exit status fails.

Run:   python3 -m unittest tests.test_mutations -v
Dump the corpus for the evidence folder:   python3 -m tests.test_mutations --dump DIR
"""
import os
import random
import subprocess
import sys
import tempfile
import time
import unittest

from tests.test_srs_examples import B1, B2, B3, B4, CMINORCC

SEED = 20261120
RANDOM_COUNT = 100
TIMEOUT = 5

KNOWN = ("LEXICAL_ERROR", "SYNTAX_ERROR", "NAME_ERROR", "TYPE_ERROR", "CALL_ERROR",
         "RETURN_ERROR", "CONTROL_FLOW_ERROR", "UNSUPPORTED_FEATURE",
         "UNSUPPORTED_PREPROCESSING_DIRECTIVE", "UNSUPPORTED_LINE_SPLICING",
         "IO_ERROR", "BACKEND_ERROR", "COMMAND_ERROR", "LIMIT_ERROR")

BASES = [B1, B2, B3, B4,
         "int main(void) { int a = 3; while (a > 0) { a = a - 1; } return a; }\n",
         "int f(int a, int b, int c) { return a * b + c; }\n"
         "int main(void) { return f(1, 2, 3) - 5; }\n"]

STRAY = b"@$`\\\"'~^?:#%[]"
KEYWORDS = [b"int", b"void", b"if", b"else", b"while", b"for", b"break", b"continue", b"return"]


def m_delete_byte(d, r):
    i = r.randrange(len(d)); del d[i]; return d

def m_duplicate_byte(d, r):
    i = r.randrange(len(d)); d.insert(i, d[i]); return d

def m_swap_adjacent(d, r):
    i = r.randrange(len(d) - 1); d[i], d[i + 1] = d[i + 1], d[i]; return d

def m_insert_stray(d, r):
    d.insert(r.randrange(len(d) + 1), STRAY[r.randrange(len(STRAY))]); return d

def m_delete_token(d, r):
    parts = bytes(d).split(b" ")
    del parts[r.randrange(len(parts))]
    return bytearray(b" ".join(parts))

def m_truncate(d, r):
    return d[:r.randrange(1, len(d))]

def m_replace_keyword(d, r):
    present = [k for k in KEYWORDS if k in d]
    if not present:
        return m_delete_byte(d, r)
    old = r.choice(present)
    new = r.choice([k for k in KEYWORDS if k != old])
    return bytearray(bytes(d).replace(old, new, 1))

def m_drop_bracket(d, r):
    spots = [i for i, c in enumerate(d) if c in b"(){};"]
    if not spots:
        return m_delete_byte(d, r)
    del d[r.choice(spots)]
    return d

def m_huge_literal(d, r):
    d[r.randrange(len(d) + 1):0] = b"99999999999999999999"; return d

def m_nonascii(d, r):
    d[r.randrange(len(d) + 1):0] = r.choice([b"\xc3\xa9", b"\xff", b"\xe2\x82\xac"]); return d

def m_nul(d, r):
    d.insert(r.randrange(len(d) + 1), 0); return d

def m_lone_cr(d, r):
    spots = [i for i, c in enumerate(d) if c == 10]
    if spots:
        d[r.choice(spots)] = 13
    return d

MUTATORS = [m_delete_byte, m_duplicate_byte, m_swap_adjacent, m_insert_stray,
            m_delete_token, m_truncate, m_replace_keyword, m_drop_bracket,
            m_huge_literal, m_nonascii, m_nul, m_lone_cr]

# fixed hand-made nasty inputs (name, bytes)
SPECIAL = [
    ("empty_file", b""),
    ("only_whitespace", b" \t\n\r\n\x0b\x0c"),
    ("only_comments", b"// nothing\n/* here */\n"),
    ("binary_garbage", bytes(range(256))),
    ("lone_backslash", b"\\"),
    ("lone_hash", b"#"),
    ("unterminated_string", b'int main(void) { return "abc; }\n'),
    ("unterminated_char", b"int main(void) { return 'a; }\n"),
    ("very_long_identifier", b"int main(void) { int " + b"a" * 3000 + b" = 1; return 0; }\n"),
    ("line_over_2048", b"int main(void) { return 0; }" + b" " * 2100 + b"\n"),
    ("deep_parentheses", b"int main(void) { return " + b"(" * 5000 + b"1" + b")" * 5000 + b"; }\n"),
    ("deep_blocks", b"int main(void) {" + b"{" * 5000 + b"}" * 5000 + b" return 0; }\n"),
    ("deep_unary", b"int main(void) { return " + b"-" * 5000 + b"1; }\n"),
    ("deep_else_if", b"int main(void) { " + b"if (1) " * 3000 + b"return 0; return 0; }\n"),
    ("many_open_braces", b"{" * 20000),
    ("utf8_bom", b"\xef\xbb\xbfint main(void) { return 0; }\n"),
    ("nul_in_middle", b"int main(void) {\x00 return 0; }\n"),
]


def corpus():
    """Deterministic list of (name, bytes); at least 100 distinct mutated inputs."""
    rng = random.Random(SEED)
    bases = [b.encode() for b in BASES]
    seen = set(bases)
    items = []
    while len(items) < RANDOM_COUNT:
        base = bytearray(rng.choice(bases))
        data = bytes(rng.choice(MUTATORS)(base, rng))
        if data in seen:
            continue
        seen.add(data)
        items.append((f"mut_{len(items):03d}", data))
    for name, data in SPECIAL:
        if data not in seen:
            seen.add(data)
            items.append((f"special_{name}", data))
    return items


def run_case(data):
    """Returns (problem or None, exit status, seconds)."""
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "case.cm")
        out = os.path.join(d, "case.s")
        with open(src, "wb") as f:
            f.write(data)
        t0 = time.time()
        try:
            p = subprocess.run([CMINORCC, "case.cm", "-o", "case.s"], cwd=d,
                               capture_output=True, text=True, errors="replace",
                               timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return f"timeout after {TIMEOUT} s", None, TIMEOUT
        took = time.time() - t0
        err = p.stderr
        if "Traceback" in err or "internal compiler error" in err:
            return "crash:\n" + err[-600:], p.returncode, took
        if p.returncode == 0:
            return (None if os.path.exists(out) else "exit 0 but no .s produced"), 0, took
        if p.returncode == 1:
            if os.path.exists(out):
                return "error exit but a .s file was produced", 1, took
            if not any(code in err for code in KNOWN):
                return "exit 1 without a known error category:\n" + err[-400:], 1, took
            return None, 1, took
        return f"unexpected exit status {p.returncode}:\n" + err[-400:], p.returncode, took


class MutatedInputs(unittest.TestCase):
    def test_corpus_has_at_least_100_distinct_inputs(self):
        items = corpus()
        self.assertGreaterEqual(len({d for _, d in items}), 100)

    def test_every_input_ends_in_a_controlled_outcome(self):
        failures, accepted, rejected = [], 0, 0
        for name, data in corpus():
            problem, status, _ = run_case(data)
            if problem:
                failures.append(f"{name}: {problem}")
            elif status == 0:
                accepted += 1
            else:
                rejected += 1
        print(f"\nmutation run: {rejected} rejected cleanly, {accepted} still valid, "
              f"{len(failures)} failed")
        self.assertEqual(failures, [], "\n" + "\n".join(failures))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--dump":
        os.makedirs(sys.argv[2], exist_ok=True)
        for name, data in corpus():
            with open(os.path.join(sys.argv[2], name + ".cm"), "wb") as f:
                f.write(data)
        print(f"wrote {len(corpus())} files to {sys.argv[2]}")
    else:
        unittest.main()