from __future__ import annotations
from dataclasses import dataclass, field

# ---------- operands ----------
@dataclass(frozen=True)
class Const:
    value: int
    def __str__(self): return str(self.value)

@dataclass(frozen=True)
class Var:                       # a source variable; uid makes it unique per declaration
    name: str
    uid: int
    def __str__(self): return f"{self.name}.{self.uid}"

@dataclass(frozen=True)
class Temp:                      # compiler temporary, assigned exactly once
    n: int
    def __str__(self): return f"t{self.n}"

# ---------- instructions ----------
@dataclass
class Assign:
    dst: Var | Temp
    src: object
    def __str__(self): return f"{self.dst} = {self.src}"

@dataclass
class BinOp:                     # op: add sub mul div rem
    dst: Temp
    op: str
    a: object
    b: object
    def __str__(self): return f"{self.dst} = {self.op} {self.a}, {self.b}"

@dataclass
class Cmp:                       # op: lt le gt ge eq ne  (result is 0 or 1)
    dst: Temp
    op: str
    a: object
    b: object
    def __str__(self): return f"{self.dst} = {self.op} {self.a}, {self.b}"

@dataclass
class UnOp:                      # op: neg not
    dst: Temp
    op: str
    a: object
    def __str__(self): return f"{self.dst} = {self.op} {self.a}"

@dataclass
class Call:
    dst: Temp | None             # None for a void call
    func: str
    args: list
    def __str__(self):
        args = ", ".join(str(a) for a in self.args)
        call = f"call {self.func}({args})"
        return f"{self.dst} = {call}" if self.dst is not None else call

@dataclass
class Br:
    cond: object
    if_true: str
    if_false: str
    def __str__(self): return f"br {self.cond}, {self.if_true}, {self.if_false}"

@dataclass
class Jmp:
    target: str
    def __str__(self): return f"jmp {self.target}"

@dataclass
class Ret:
    value: object | None = None
    def __str__(self): return "ret" if self.value is None else f"ret {self.value}"

TERMINATORS = (Br, Jmp, Ret)

# ---------- structure ----------
@dataclass
class Block:
    label: str
    instrs: list = field(default_factory=list)

    @property
    def terminated(self) -> bool:
        return bool(self.instrs) and isinstance(self.instrs[-1], TERMINATORS)

@dataclass
class Function:
    name: str
    ret_type: str                # "int" or "void"
    params: list                 # list of Var
    blocks: list = field(default_factory=list)

@dataclass
class IRProgram:
    functions: list = field(default_factory=list)

# ---------- printer (--dump-ir) ----------
def format_function(fn: Function) -> str:
    params = ", ".join(str(p) for p in fn.params)
    lines = [f"func {fn.name}({params}) -> {fn.ret_type}:"]
    for b in fn.blocks:
        lines.append(f"  {b.label}:")
        for ins in b.instrs:
            lines.append(f"    {ins}")
    return "\n".join(lines)

def format_program(prog: IRProgram) -> str:
    return "\n\n".join(format_function(f) for f in prog.functions)