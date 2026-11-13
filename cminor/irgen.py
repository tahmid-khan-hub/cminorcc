from cminor.ast_nodes import *
from cminor import ir

ARITH = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "rem"}
COMPARE = {"<": "lt", "<=": "le", ">": "gt", ">=": "ge", "==": "eq", "!=": "ne"}


def var_of(sym) -> ir.Var:
    # one IR variable per declaration; uid keeps shadowed names apart
    return ir.Var(sym.name, sym.uid)


def has_assign(e) -> bool:
    # does this expression contain an assignment anywhere inside it?
    if isinstance(e, Assign):
        return True
    if isinstance(e, Binary):
        return has_assign(e.left) or has_assign(e.right)
    if isinstance(e, Unary):
        return has_assign(e.operand)
    if isinstance(e, Call):
        return any(has_assign(a) for a in e.args)
    return False


class FunctionBuilder:
    def __init__(self, name, ret_type, params):
        self.fn = ir.Function(name, ret_type, params)
        self.temp_count = 0
        self.label_count = 0
        self.current = None
        self.start_block(self.new_label())          # entry block B0

    # ---- helpers ----
    def new_temp(self):
        self.temp_count += 1
        return ir.Temp(self.temp_count)

    def new_label(self):
        label = f"B{self.label_count}"
        self.label_count += 1
        return label

    def start_block(self, label):
        self.current = ir.Block(label)
        self.fn.blocks.append(self.current)

    def emit(self, ins):
        # code after a return/break/continue is unreachable, but QBE still needs
        # valid blocks, so it goes into a fresh block
        if self.current.terminated:
            self.start_block(self.new_label())
        self.current.instrs.append(ins)

    def snapshot(self, v):
        # copy a variable's current value into a temp so a later assignment
        # in the same expression cannot change the value we already read
        t = self.new_temp()
        self.emit(ir.Assign(t, v))
        return t

    # ---- expressions: each returns the operand holding the result ----
    def expr(self, e):
        if isinstance(e, IntLiteral):
            return ir.Const(e.value)

        if isinstance(e, Identifier):
            return var_of(e.symbol)

        if isinstance(e, Assign):
            value = self.expr(e.value)              # right side first
            target = var_of(e.target.symbol)
            self.emit(ir.Assign(target, value))
            return target

        if isinstance(e, Unary):
            a = self.expr(e.operand)
            if e.op == "+":
                return a
            t = self.new_temp()
            self.emit(ir.UnOp(t, "neg" if e.op == "-" else "not", a))
            return t

        if isinstance(e, Binary):
            if e.op in ("&&", "||"):
                raise NotImplementedError("&& and || come in a later step")
            a = self.expr(e.left)                   # left operand first
            if isinstance(a, ir.Var) and has_assign(e.right):
                a = self.snapshot(a)
            b = self.expr(e.right)
            t = self.new_temp()
            if e.op in ARITH:
                self.emit(ir.BinOp(t, ARITH[e.op], a, b))
            else:
                self.emit(ir.Cmp(t, COMPARE[e.op], a, b))
            return t

        if isinstance(e, Call):
            args = []
            for i, arg in enumerate(e.args):        # arguments left to right
                v = self.expr(arg)
                if isinstance(v, ir.Var) and any(has_assign(a) for a in e.args[i + 1:]):
                    v = self.snapshot(v)
                args.append(v)
            dst = None if e.type == "void" else self.new_temp()
            self.emit(ir.Call(dst, e.name, args))
            return dst

        raise NotImplementedError(type(e).__name__)

    # ---- statements ----
    def stmt(self, s):
        if isinstance(s, Block):
            for item in s.items:
                self.stmt(item)
        elif isinstance(s, VarDecl):
            if s.init is not None:
                value = self.expr(s.init)
                self.emit(ir.Assign(var_of(s.symbol), value))
        elif isinstance(s, ExprStmt):
            self.expr(s.expr)
        elif isinstance(s, NullStmt):
            pass
        elif isinstance(s, ReturnStmt):
            value = None if s.value is None else self.expr(s.value)
            self.emit(ir.Ret(value))
        else:
            raise NotImplementedError(type(s).__name__)

    def finish(self):
        # every block must end with a terminator
        if not self.current.terminated:
            self.emit(ir.Ret() if self.fn.ret_type == "void" else ir.Ret(ir.Const(0)))


def gen_function(fd: FuncDef) -> ir.Function:
    params = [var_of(p.symbol) for p in fd.params]
    b = FunctionBuilder(fd.name, fd.ret_type, params)
    b.stmt(fd.body)
    b.finish()
    return b.fn


def generate(program: Program) -> ir.IRProgram:
    # prototypes (FuncDecl) need no IR; only definitions become functions
    return ir.IRProgram([gen_function(f) for f in program.functions if isinstance(f, FuncDef)])