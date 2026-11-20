import os
import subprocess
import tempfile

from cminor.ast_nodes import *
from cminor.symbols import Symbol
from cminor import irgen, qbegen

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SP = Span("test.cm", 1, 1, 1, 1)

def lit(v):          return IntLiteral(SP, v, type="int")
def ref(s):          return Identifier(SP, s.name, type="int", symbol=s, is_lvalue=True)
def binop(op, l, r): return Binary(SP, op, l, r, type="int")
def assign(s, v):    return Assign(SP, ref(s), v, type="int")
def decl(s, init):   return VarDecl(SP, s.name, init, symbol=s)
def stmt(e):         return ExprStmt(SP, e)
def ret(e=None):     return ReturnStmt(SP, e)
def call(fs, *args, t="int"):
    return Call(SP, fs.name, list(args), type=t, symbol=fs)
def func(rt, name, params, items):
    return FuncDef(SP, rt, name, [Param(SP, p.name, symbol=p) for p in params], Block(SP, items))
def main_only(items):
    return Program(SP, [func("int", "main", [], items)])


def run_tool(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"{' '.join(cmd)} failed: {r.stderr}")


def compile_and_run(prog):
    # AST -> IR -> QBE -> .s -> .o -> executable, then return its exit status
    with tempfile.TemporaryDirectory() as d:
        base = os.path.join(d, "prog")
        with open(base + ".ssa", "w") as f:
            f.write(qbegen.generate(irgen.generate(prog)))
        run_tool(["qbe", "-t", "amd64_sysv", "-o", base + ".s", base + ".ssa"])
        run_tool(["gcc", "-c", base + ".s", "-o", base + ".o"])
        run_tool(["gcc", "-no-pie", base + ".o", "-o", base])
        return subprocess.run([base]).returncode