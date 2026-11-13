import unittest

from cminor import ir, irgen, qbegen
from tests.helpers import *


def arith():
    a, b = Symbol("a", "local", 1), Symbol("b", "local", 2)
    return main_only([decl(a, lit(2)), decl(b, binop("+", ref(a), lit(3))),
                      ret(binop("*", ref(a), ref(b)))])

def xassign():                        # x + (x = 5): left operand is read first
    x = Symbol("x", "local", 1)
    return main_only([decl(x, lit(1)), ret(binop("+", ref(x), assign(x, lit(5))))])

def while_loop():
    i, s = Symbol("i", "local", 1), Symbol("s", "local", 2)
    return main_only([
        decl(i, lit(1)), decl(s, lit(0)),
        WhileStmt(SP, binop("<=", ref(i), lit(5)), Block(SP, [
            stmt(assign(s, binop("+", ref(s), ref(i)))),
            stmt(assign(i, binop("+", ref(i), lit(1)))),
        ])),
        ret(ref(s))])

def ifelse():
    a, b, m = Symbol("a", "local", 1), Symbol("b", "local", 2), Symbol("m", "local", 3)
    return main_only([
        decl(a, lit(7)), decl(b, lit(3)), decl(m, lit(0)),
        IfStmt(SP, binop(">", ref(a), ref(b)), stmt(assign(m, ref(a))), stmt(assign(m, ref(b)))),
        ret(ref(m))])

def for_continue():
    sm, k = Symbol("sum", "local", 1), Symbol("i", "local", 2)
    return main_only([
        decl(sm, lit(0)),
        ForStmt(SP, decl(k, lit(1)), binop("<=", ref(k), lit(5)),
                assign(k, binop("+", ref(k), lit(1))),
                Block(SP, [
                    IfStmt(SP, binop("==", ref(k), lit(3)), ContinueStmt(SP), None),
                    stmt(assign(sm, binop("+", ref(sm), ref(k)))),
                ])),
        ret(ref(sm))])

def for_break():                      # for (;;) { if (i == 4) break; i = i + 1; }
    i = Symbol("i", "local", 1)
    return main_only([
        decl(i, lit(0)),
        ForStmt(SP, None, None, None, Block(SP, [
            IfStmt(SP, binop("==", ref(i), lit(4)), BreakStmt(SP), None),
            stmt(assign(i, binop("+", ref(i), lit(1)))),
        ])),
        ret(ref(i))])

def and_value():
    a, b = Symbol("a", "local", 1), Symbol("b", "local", 2)
    return main_only([decl(a, lit(1)), decl(b, lit(0)), ret(binop("&&", ref(a), ref(b)))])

def or_value():
    a, b = Symbol("a", "local", 1), Symbol("b", "local", 2)
    return main_only([decl(a, lit(0)), decl(b, lit(3)), ret(binop("||", ref(a), ref(b)))])

def sc_skips():                       # 0 && (t = 1): right side must NOT run
    a, t = Symbol("a", "local", 1), Symbol("t", "local", 2)
    return main_only([decl(a, lit(0)), decl(t, lit(0)),
                      IfStmt(SP, binop("&&", ref(a), assign(t, lit(1))), ret(lit(1)), None),
                      ret(ref(t))])

def sc_runs():                        # 1 && (t = 7): right side must run
    a, t = Symbol("a", "local", 1), Symbol("t", "local", 2)
    return main_only([decl(a, lit(1)), decl(t, lit(0)),
                      IfStmt(SP, binop("&&", ref(a), assign(t, lit(7))), ret(ref(t)), None),
                      ret(lit(99))])

def division():                       # -7 / 2 = -3 (truncates toward zero), -7 % 2 = -1
    a = Symbol("a", "local", 1)
    q = binop("/", ref(a), lit(2))
    r = binop("%", ref(a), lit(2))
    return main_only([
        decl(a, Unary(SP, "-", lit(7), type="int")),
        IfStmt(SP, binop("!=", q, Unary(SP, "-", lit(3), type="int")), ret(lit(1)), None),
        IfStmt(SP, binop("!=", r, Unary(SP, "-", lit(1), type="int")), ret(lit(2)), None),
        ret(lit(0))])

def fact():
    n = Symbol("n", "param", 1)
    f = Symbol("fact", "function", 100, ret_type="int", param_count=1)
    fd = func("int", "fact", [n], [
        IfStmt(SP, binop("<=", ref(n), lit(1)), ret(lit(1)), None),
        ret(binop("*", ref(n), call(f, binop("-", ref(n), lit(1))))),
    ])
    return Program(SP, [fd, func("int", "main", [], [ret(call(f, lit(5)))])])

def calls():                          # void call + two arguments
    pa, pb = Symbol("a", "param", 1), Symbol("b", "param", 2)
    noop = Symbol("noop", "function", 101, ret_type="void", param_count=0)
    add = Symbol("add", "function", 102, ret_type="int", param_count=2)
    return Program(SP, [
        func("void", "noop", [], [ret()]),
        func("int", "add", [pa, pb], [ret(binop("+", ref(pa), ref(pb)))]),
        func("int", "main", [], [stmt(call(noop, t="void")),
                                 ret(call(add, lit(19), lit(23)))]),
    ])

def srs_b3():                         # SRS Appendix B.3
    sum1, touched = Symbol("sum", "local", 1), Symbol("touched", "local", 2)
    ii, sum2 = Symbol("i", "local", 3), Symbol("sum", "local", 4)
    return main_only([
        decl(sum1, lit(0)), decl(touched, lit(0)),
        ForStmt(SP, decl(ii, lit(1)), binop("<=", ref(ii), lit(5)),
                assign(ii, binop("+", ref(ii), lit(1))),
                Block(SP, [
                    IfStmt(SP, binop("==", ref(ii), lit(3)), ContinueStmt(SP), None),
                    Block(SP, [decl(sum2, lit(9)),
                               stmt(assign(sum2, binop("+", ref(sum2), lit(1))))]),
                    stmt(assign(sum1, binop("+", ref(sum1), ref(ii)))),
                ])),
        IfStmt(SP, binop("&&", lit(0), assign(touched, lit(1))), ret(lit(1)), None),
        IfStmt(SP, binop("||", lit(1), assign(touched, lit(2))), Block(SP, [NullStmt(SP)]), None),
        IfStmt(SP, binop("!=", ref(sum1), lit(12)), ret(lit(1)), None),
        IfStmt(SP, binop("!=", ref(touched), lit(0)), ret(lit(1)), None),
        ret(lit(0))])


CASES = [("arith", arith, 10), ("xassign", xassign, 6), ("while", while_loop, 15),
         ("ifelse", ifelse, 7), ("for_continue", for_continue, 12), ("for_break", for_break, 4),
         ("and_value", and_value, 0), ("or_value", or_value, 1),
         ("sc_skips", sc_skips, 0), ("sc_runs", sc_runs, 7), ("division", division, 0),
         ("fact", fact, 120), ("calls", calls, 42), ("srs_b3", srs_b3, 0)]


class EndToEnd(unittest.TestCase):
    def test_exit_codes(self):
        for name, build, expected in CASES:
            with self.subTest(name):
                self.assertEqual(compile_and_run(build()), expected)

    def test_deterministic(self):                 # CM-NFR-004
        for name, build, _ in CASES:
            with self.subTest(name):
                prog = build()
                self.assertEqual(ir.format_program(irgen.generate(prog)),
                                 ir.format_program(irgen.generate(prog)))
                self.assertEqual(qbegen.generate(irgen.generate(prog)),
                                 qbegen.generate(irgen.generate(prog)))

    def test_blocks_well_formed(self):            # CM-IR-003
        for name, build, _ in CASES:
            for fn in irgen.generate(build()).functions:
                with self.subTest(f"{name}:{fn.name}"):
                    labels = {b.label for b in fn.blocks}
                    self.assertEqual(len(labels), len(fn.blocks), "duplicate label")
                    for b in fn.blocks:
                        self.assertTrue(b.terminated, f"{b.label} has no terminator")
                        self.assertFalse(any(isinstance(i, ir.TERMINATORS) for i in b.instrs[:-1]))
                        last = b.instrs[-1]
                        if isinstance(last, ir.Br):
                            self.assertIn(last.if_true, labels)
                            self.assertIn(last.if_false, labels)
                        if isinstance(last, ir.Jmp):
                            self.assertIn(last.target, labels)


if __name__ == "__main__":
    unittest.main()