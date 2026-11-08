from dataclasses import dataclass

@dataclass(eq=False)
class Symbol:
    name: str
    kind: str # "param" | "local" | "function"
    uid: int # unique per declaration
    ret_type: str | None = None # functions only: "int" or "void"
    param_count: int | None = None # functions only