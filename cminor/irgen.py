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
        self.sc_count = 0           # counter for short-circuit result variables
        self.loops = []             # stack of (break_label, continue_label)
        self.current = None
        self.start_block(self.new_label())          # entry block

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

    def jump(self, label):
        # end the current block with a jump, unless it already ended
        # (return / break / continue)
        if not self.current.terminated:
            self.current.instrs.append(ir.Jmp(label))

    def snapshot(self, v):
        # copy a variable's current value into a temp so a later assignment
        # in the same expression cannot change the value we already read
        t = self.new_temp()
        self.emit(ir.Assign(t, v))
        return t

    # ---- conditions: jump to true_label or false_label ----
    def cond(self, e, true_label, false_label):
        if isinstance(e, Binary) and e.op == "&&":
            mid = self.new_label()
            self.cond(e.left, mid, false_label)     # left false -> skip the right side
            self.start_block(mid)
            self.cond(e.right, true_label, false_label)
        elif isinstance(e, Binary) and e.op == "||":
            mid = self.new_label()
            self.cond(e.left, true_label, mid)      # left true -> skip the right side
            self.start_block(mid)
            self.cond(e.right, true_label, false_label)
        elif isinstance(e, Unary) and e.op == "!":
            self.cond(e.operand, false_label, true_label)
        else:
            v = self.expr(e)
            if isinstance(v, ir.Const):             # constant condition: plain jump
                self.emit(ir.Jmp(true_label if v.value != 0 else false_label))
            else:
                self.emit(ir.Br(v, true_label, false_label))

    def logical_value(self, e):
        # && or || used as a value: store 1 or 0 in a compiler-made variable.
        # The big uid cannot clash with the front end's uids.
        self.sc_count += 1
        result = ir.Var("sc", 100000 + self.sc_count)
        true_l = self.new_label()
        false_l = self.new_label()
        end_l = self.new_label()
        self.cond(e, true_l, false_l)
        self.start_block(true_l)
        self.emit(ir.Assign(result, ir.Const(1)))
        self.emit(ir.Jmp(end_l))
        self.start_block(false_l)
        self.emit(ir.Assign(result, ir.Const(0)))
        self.emit(ir.Jmp(end_l))
        self.start_block(end_l)
        return result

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
                return self.logical_value(e)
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

        elif isinstance(s, IfStmt):
            then_l = self.new_label()
            else_l = self.new_label() if s.otherwise is not None else None
            end_l = self.new_label()
            self.cond(s.cond, then_l, else_l or end_l)
            self.start_block(then_l)
            self.stmt(s.then)
            self.jump(end_l)
            if s.otherwise is not None:
                self.start_block(else_l)
                self.stmt(s.otherwise)
                self.jump(end_l)
            self.start_block(end_l)

        elif isinstance(s, WhileStmt):
            cond_l = self.new_label()
            body_l = self.new_label()
            end_l = self.new_label()
            self.jump(cond_l)
            self.start_block(cond_l)
            self.cond(s.cond, body_l, end_l)
            self.start_block(body_l)
            self.loops.append((end_l, cond_l))      # break -> end, continue -> condition
            self.stmt(s.body)
            self.loops.pop()
            self.jump(cond_l)
            self.start_block(end_l)

        elif isinstance(s, ForStmt):
            if isinstance(s.init, VarDecl):
                self.stmt(s.init)
            elif s.init is not None:
                self.expr(s.init)
            cond_l = self.new_label()
            body_l = self.new_label()
            upd_l = self.new_label()
            end_l = self.new_label()
            self.jump(cond_l)
            self.start_block(cond_l)
            if s.cond is None:                      # missing condition means true
                self.emit(ir.Jmp(body_l))
            else:
                self.cond(s.cond, body_l, end_l)
            self.start_block(body_l)
            self.loops.append((end_l, upd_l))       # break -> end, continue -> update
            self.stmt(s.body)
            self.loops.pop()
            self.jump(upd_l)
            self.start_block(upd_l)
            if s.update is not None:
                self.expr(s.update)
            self.jump(cond_l)
            self.start_block(end_l)

        elif isinstance(s, BreakStmt):
            self.emit(ir.Jmp(self.loops[-1][0]))

        elif isinstance(s, ContinueStmt):
            self.emit(ir.Jmp(self.loops[-1][1]))

        else:
            raise NotImplementedError(type(s).__name__)

    # ---- finishing ----
    def renumber(self):
        # rename labels to B0, B1, B2... in block order so the dump is tidy
        names = {b.label: f"B{i}" for i, b in enumerate(self.fn.blocks)}
        for b in self.fn.blocks:
            b.label = names[b.label]
            for ins in b.instrs:
                if isinstance(ins, ir.Br):
                    ins.if_true = names[ins.if_true]
                    ins.if_false = names[ins.if_false]
                elif isinstance(ins, ir.Jmp):
                    ins.target = names[ins.target]

    def finish(self):
        # every block must end with a terminator
        if not self.current.terminated:
            self.emit(ir.Ret() if self.fn.ret_type == "void" else ir.Ret(ir.Const(0)))
        assert all(b.terminated for b in self.fn.blocks), "block without terminator"
        self.renumber()


def gen_function(fd: FuncDef) -> ir.Function:
    params = [var_of(p.symbol) for p in fd.params]
    b = FunctionBuilder(fd.name, fd.ret_type, params)
    b.stmt(fd.body)
    b.finish()
    return b.fn


def generate(program: Program) -> ir.IRProgram:
    # prototypes (FuncDecl) need no IR; only definitions become functions
    return ir.IRProgram([gen_function(f) for f in program.functions if isinstance(f, FuncDef)])