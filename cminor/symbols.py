from dataclasses import dataclass

@dataclass(eq=False)
class Symbol:
    name: str
    kind: str # "param" | "local" | "function"
    uid: int # unique per declaration
    ret_type: str | None = None # functions only: "int" or "void"
    param_count: int | None = None # functions only
    line: int = 0 # declaration position, for diagnostics
    col: int = 0
    defined: bool = False # functions only: has a body been seen?
    scope_id: int = -1 # variables only: which scope declared it
    depth: int = 0 # variables only: nesting depth (0 = function level)

class SymbolTable:
    # Function table (file level) plus a stack of variable scopes

    def __init__(self):
        self.functions: dict[str, Symbol] = {}
        self.scopes: list[dict[str, Symbol]] = []
        self.scope_ids: list[int] = [] # for --dump-symbols later
        self._next_uid = 1
        self._next_scope_id = 0
        self.all_vars: list[Symbol] = [] # every declared param/local, in order
        self.uses: list = [] # every resolved Identifier/Call node

    def new_uid(self) -> int:
        uid = self._next_uid
        self._next_uid += 1
        return uid

    # scopes
    def push_scope(self) -> int:
        sid = self._next_scope_id
        self._next_scope_id += 1
        self.scopes.append({})
        self.scope_ids.append(sid)
        return sid

    def pop_scope(self) -> None:
        self.scopes.pop()
        self.scope_ids.pop()

    def current_scope_id(self) -> int:
        return self.scope_ids[-1]

    # variables
    def declare_var(self, name: str, kind: str, line: int, col: int) -> Symbol | None:
        # Declare in the innermost scope. Returns None if the name is already declared in THIS scope (the caller reports NAME_ERROR)
        scope = self.scopes[-1]
        if name in scope:
            return None
        sym = Symbol(name, kind, self.new_uid(), line=line, col=col)
        sym.scope_id = self.current_scope_id()
        sym.depth = len(self.scopes) - 1
        scope[name] = sym
        self.all_vars.append(sym)
        return sym

    def lookup_var(self, name: str) -> Symbol | None:
        for scope in reversed(self.scopes): # innermost first = shadowing
            if name in scope:
                return scope[name]
        return None

    def lookup_in_current_scope(self, name: str) -> Symbol | None:
        return self.scopes[-1].get(name)

    # functions
    def declare_function(self, name: str, ret_type: str, param_count: int, line: int, col: int) -> Symbol:
        sym = Symbol(name, "function", self.new_uid(), ret_type, param_count, line=line, col=col)
        self.functions[name] = sym
        return sym

    def lookup_function(self, name: str) -> Symbol | None:
        return self.functions.get(name)