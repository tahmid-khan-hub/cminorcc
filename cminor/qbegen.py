from cminor import ir

CMP = {"lt": "csltw", "le": "cslew", "gt": "csgtw",
       "ge": "csgew", "eq": "ceqw", "ne": "cnew"}


def slot(v):
    return f"%v.{v.name}.{v.uid}"        # the stack slot of a variable


def incoming(v):
    return f"%p.{v.name}.{v.uid}"        # a parameter as it arrives


def operands(ins):
    # every operand an instruction mentions (used to find all variables)
    if isinstance(ins, ir.Assign):
        return [ins.dst, ins.src]
    if isinstance(ins, (ir.BinOp, ir.Cmp)):
        return [ins.dst, ins.a, ins.b]
    if isinstance(ins, ir.UnOp):
        return [ins.dst, ins.a]
    if isinstance(ins, ir.Call):
        return [ins.dst] + list(ins.args)
    if isinstance(ins, ir.Br):
        return [ins.cond]
    if isinstance(ins, ir.Ret):
        return [ins.value]
    return []


def all_vars(fn):
    # parameters first, then every variable in order of first appearance
    seen = {}
    for p in fn.params:
        seen[p] = True
    for block in fn.blocks:
        for ins in block.instrs:
            for op in operands(ins):
                if isinstance(op, ir.Var):
                    seen[op] = True
    return list(seen)


class Emitter:
    def __init__(self):
        self.lines = []
        self.loads = 0

    def out(self, text):
        self.lines.append("    " + text)

    def val(self, op):
        # QBE text for an operand; a variable is loaded from its slot first
        if isinstance(op, ir.Const):
            return str(op.value)
        if isinstance(op, ir.Temp):
            return f"%t{op.n}"
        self.loads += 1
        r = f"%l{self.loads}"
        self.out(f"{r} =w loadw {slot(op)}")
        return r

    def instr(self, ins):
        if isinstance(ins, ir.Assign):
            v = self.val(ins.src)
            if isinstance(ins.dst, ir.Var):
                self.out(f"storew {v}, {slot(ins.dst)}")
            else:
                self.out(f"%t{ins.dst.n} =w copy {v}")

        elif isinstance(ins, ir.BinOp):
            a = self.val(ins.a)
            b = self.val(ins.b)
            self.out(f"%t{ins.dst.n} =w {ins.op} {a}, {b}")

        elif isinstance(ins, ir.Cmp):
            a = self.val(ins.a)
            b = self.val(ins.b)
            self.out(f"%t{ins.dst.n} =w {CMP[ins.op]} {a}, {b}")

        elif isinstance(ins, ir.UnOp):
            a = self.val(ins.a)
            if ins.op == "neg":
                self.out(f"%t{ins.dst.n} =w sub 0, {a}")
            else:                                   # not
                self.out(f"%t{ins.dst.n} =w ceqw {a}, 0")

        elif isinstance(ins, ir.Call):
            args = [self.val(a) for a in ins.args]
            arglist = ", ".join(f"w {a}" for a in args)
            if ins.dst is not None:
                self.out(f"%t{ins.dst.n} =w call ${ins.func}({arglist})")
            else:
                self.out(f"call ${ins.func}({arglist})")

        elif isinstance(ins, ir.Br):
            c = self.val(ins.cond)
            self.out(f"jnz {c}, @{ins.if_true}, @{ins.if_false}")

        elif isinstance(ins, ir.Jmp):
            self.out(f"jmp @{ins.target}")

        elif isinstance(ins, ir.Ret):
            if ins.value is None:
                self.out("ret")
            else:
                self.out(f"ret {self.val(ins.value)}")

        else:
            raise NotImplementedError(type(ins).__name__)


def gen_function(fn: ir.Function) -> str:
    em = Emitter()
    for i, block in enumerate(fn.blocks):
        em.lines.append(f"@{block.label}")
        if i == 0:
            # all stack slots live in the first block
            for v in all_vars(fn):
                em.out(f"{slot(v)} =l alloc4 4")
            for p in fn.params:
                em.out(f"storew {incoming(p)}, {slot(p)}")
        for ins in block.instrs:
            em.instr(ins)
    params = ", ".join(f"w {incoming(p)}" for p in fn.params)
    ret = "w " if fn.ret_type == "int" else ""
    export = "export " if fn.name == "main" else ""
    head = f"{export}function {ret}${fn.name}({params}) {{"
    return "\n".join([head] + em.lines + ["}"])


def generate(program: ir.IRProgram) -> str:
    return "\n\n".join(gen_function(f) for f in program.functions) + "\n"