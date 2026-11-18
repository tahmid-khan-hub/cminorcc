from cminor.ast_nodes import *
from cminor.diagnostics import Code, DiagnosticBag, Related
from cminor.symbols import Symbol, SymbolTable

MAX_PARAMS = 6

class SemanticAnalyzer:
    def __init__(self, diags: DiagnosticBag):
        self.diags = diags
        self.table = SymbolTable()
        self.path = ""

    # helpers
    def error(self, code: Code, message: str, span: Span, related: Related | None = None) -> None:
        self.diags.report(code, message, span.file, span.line, span.col, related=related)

    def note_at(self, sym: Symbol, message: str) -> Related:
        return Related(self.path, sym.line, sym.col, message)

    # entry point
    def analyze(self, prog: Program) -> SymbolTable:
        self.path = prog.span.file
        for f in prog.functions: # source order: "declared before use"
            self.visit_function(f)
        self.finish()
        return self.table

    def finish(self) -> None:
        for sym in self.table.functions.values():
            if not sym.defined:
                self.diags.report(Code.NAME_ERROR, f"function '{sym.name}' is declared but never defined", self.path, sym.line, sym.col)
        if "main" not in self.table.functions:
            self.diags.report(Code.NAME_ERROR, "program has no definition of 'int main(void)'", self.path)

    # functions
    def visit_function(self, f: FuncDecl | FuncDef) -> None:
        n = len(f.params)
        if n > MAX_PARAMS:
            self.error(Code.CALL_ERROR, f"function '{f.name}' has {n} parameters, the maximum is {MAX_PARAMS}", f.span)
        if f.name == "main" and (f.ret_type != "int" or n != 0):
            self.error(Code.TYPE_ERROR, "main must be declared exactly as 'int main(void)'", f.span)

        sym = self.table.lookup_function(f.name)
        if sym is None:
            sym = self.table.declare_function(f.name, f.ret_type, n, f.span.line, f.span.col)
        elif sym.ret_type != f.ret_type or sym.param_count != n:
            self.error(Code.TYPE_ERROR, f"conflicting declaration of '{f.name}'", f.span, self.note_at(sym, "previous declaration is here"))

        if isinstance(f, FuncDef):
            if sym.defined:
                self.error(Code.NAME_ERROR, f"redefinition of function '{f.name}'", f.span, self.note_at(sym, "first declared here"))
                return
            sym.defined = True
            self.visit_body(f)

    def visit_body(self, f: FuncDef) -> None:
        # parameters and the body's top-level items share ONE scope,
        # so 'int f(int a) { int a; }' is a redeclaration
        self.table.push_scope()
        for p in f.params:
            if p.name is None:
                continue # parser already reported this
            sym = self.table.declare_var(p.name, "param", p.span.line, p.span.col)
            if sym is None:
                prev = self.table.lookup_in_current_scope(p.name)
                self.error(Code.NAME_ERROR, f"duplicate parameter '{p.name}'", p.span, self.note_at(prev, "first declared here"))
            else:
                p.symbol = sym
        for item in f.body.items:
            self.visit_stmt(item)
        self.table.pop_scope()

    # statements
    def visit_stmt(self, s: Stmt) -> None:
        if isinstance(s, VarDecl):
            self.visit_vardecl(s)
        elif isinstance(s, Block):
            self.table.push_scope()
            for item in s.items:
                self.visit_stmt(item)
            self.table.pop_scope()
        elif isinstance(s, ExprStmt):
            self.visit_expr(s.expr)
        elif isinstance(s, IfStmt):
            self.visit_expr(s.cond)
            self.visit_stmt(s.then)
            if s.otherwise is not None:
                self.visit_stmt(s.otherwise)
        elif isinstance(s, WhileStmt):
            self.visit_expr(s.cond)
            self.visit_stmt(s.body)
        elif isinstance(s, ForStmt):
            self.table.push_scope() # the for-declared variable lives here
            if isinstance(s.init, VarDecl):
                self.visit_vardecl(s.init)
            elif s.init is not None:
                self.visit_expr(s.init)
            if s.cond is not None:
                self.visit_expr(s.cond)
            if s.update is not None:
                self.visit_expr(s.update)
            self.visit_stmt(s.body)
            self.table.pop_scope()
        elif isinstance(s, ReturnStmt):
            if s.value is not None:
                self.visit_expr(s.value)
        # NullStmt, BreakStmt, ContinueStmt need nothing here

    def visit_vardecl(self, d: VarDecl) -> None:
        # the initializer is resolved BEFORE the new name exists,
        # so 'int x = x;' does not see itself
        if d.init is not None:
            self.visit_expr(d.init)
        sym = self.table.declare_var(d.name, "local", d.span.line, d.span.col)
        if sym is None:
            prev = self.table.lookup_in_current_scope(d.name)
            self.error(Code.NAME_ERROR, f"redeclaration of '{d.name}' in the same scope", d.span, self.note_at(prev, "first declared here"))
        else:
            d.symbol = sym

    # expressions (name resolution only, types come in the next step)
    def visit_expr(self, e: Expr) -> None:
        if isinstance(e, Identifier):
            sym = self.table.lookup_var(e.name)
            if sym is not None:
                e.symbol = sym
            elif self.table.lookup_function(e.name) is not None:
                self.error(Code.TYPE_ERROR, f"'{e.name}' is a function, not a variable", e.span)
            else:
                self.error(Code.NAME_ERROR, f"use of undeclared variable '{e.name}'", e.span)
        elif isinstance(e, Call):
            for a in e.args:
                self.visit_expr(a)
            if self.table.lookup_var(e.name) is not None:
                self.error(Code.NAME_ERROR, f"'{e.name}' is a variable, not a function", e.span)
            else:
                fn = self.table.lookup_function(e.name)
                if fn is None:
                    self.error(Code.NAME_ERROR, f"call to undeclared function '{e.name}'", e.span)
                else:
                    e.symbol = fn
        elif isinstance(e, Unary):
            self.visit_expr(e.operand)
        elif isinstance(e, Binary):
            self.visit_expr(e.left)
            self.visit_expr(e.right)
        elif isinstance(e, Assign):
            self.visit_expr(e.target)
            self.visit_expr(e.value)
        # IntLiteral needs nothing