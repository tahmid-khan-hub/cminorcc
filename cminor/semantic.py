from cminor.ast_nodes import *
from cminor.diagnostics import Code, DiagnosticBag, Related
from cminor.symbols import Symbol, SymbolTable

MAX_PARAMS = 6

class SemanticAnalyzer:
    def __init__(self, diags: DiagnosticBag):
        self.diags = diags
        self.table = SymbolTable()
        self.path = ""
        self.cur_ret: str | None = None # return type of the function being checked
        self.loop_depth = 0

    # helpers
    def error(self, code: Code, message: str, span: Span, related: Related | None = None) -> None:
        self.diags.report(code, message, span.file, span.line, span.col, related=related)

    def note_at(self, sym: Symbol, message: str) -> Related:
        return Related(self.path, sym.line, sym.col, message)

    def need_int(self, t: str, span: Span, what: str) -> None:
        if t == "void":
            self.error(Code.TYPE_ERROR, f"void value used as {what}", span)

    # entry point
    def analyze(self, prog: Program) -> SymbolTable:
        self.path = prog.span.file
        for f in prog.functions: # source order = "declared before use"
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
            self.error(Code.CALL_ERROR, f"function '{f.name}' has {n} parameters, the maximum is {MAX_PARAMS}", f.name_span)

        if isinstance(f, FuncDecl):
            # a definition checks its parameters in visit_body; a prototype must check here
            seen: dict[str, Span] = {}
            for p in f.params:
                if p.name is None:
                    continue
                if p.name in seen:
                    prev_span = seen[p.name]
                    self.error(Code.NAME_ERROR, f"duplicate parameter '{p.name}'", p.name_span,
                               Related(self.path, prev_span.line, prev_span.col, "first declared here"))
                else:
                    seen[p.name] = p.name_span

        if f.name == "main" and (f.ret_type != "int" or n != 0):
            self.error(Code.TYPE_ERROR, "main must be declared exactly as 'int main(void)'", f.name_span)

        sym = self.table.lookup_function(f.name)
        if sym is None:
            sym = self.table.declare_function(f.name, f.ret_type, n, f.name_span.line, f.name_span.col)
        elif sym.ret_type != f.ret_type or sym.param_count != n:
            self.error(Code.TYPE_ERROR, f"conflicting declaration of '{f.name}'", f.name_span, self.note_at(sym, "previous declaration is here"))

        if isinstance(f, FuncDef):
            if sym.defined:
                self.error(Code.NAME_ERROR, f"redefinition of function '{f.name}'", f.name_span, self.note_at(sym, "first declared here"))
                return
            sym.defined = True
            self.visit_body(f)

    def visit_body(self, f: FuncDef) -> None:
        self.cur_ret = f.ret_type
        self.loop_depth = 0
        # parameters and the body's top-level items share ONE scope
        self.table.push_scope()
        for p in f.params:
            if p.name is None:
                continue # parser already reported this
            sym = self.table.declare_var(p.name, "param", p.name_span.line, p.name_span.col)
            if sym is None:
                prev = self.table.lookup_in_current_scope(p.name)
                self.error(Code.NAME_ERROR, f"duplicate parameter '{p.name}'", p.name_span, self.note_at(prev, "first declared here"))
            else:
                p.symbol = sym
        for item in f.body.items:
            self.visit_stmt(item)
        self.table.pop_scope()

        # course rule: an int function must END with 'return <expr>;'
        if f.ret_type == "int":
            items = f.body.items
            last = items[-1] if items else None
            if not isinstance(last, ReturnStmt):
                self.error(Code.RETURN_ERROR, f"int function '{f.name}' must end with 'return <expression>;'", f.body.span)
        self.cur_ret = None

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
            self.visit_expr(s.expr) # a void call is fine as a statement
        elif isinstance(s, IfStmt):
            self.need_int(self.visit_expr(s.cond), s.cond.span, "condition")
            self.visit_stmt(s.then)
            if s.otherwise is not None:
                self.visit_stmt(s.otherwise)
        elif isinstance(s, WhileStmt):
            self.need_int(self.visit_expr(s.cond), s.cond.span, "condition")
            self.loop_depth += 1
            self.visit_stmt(s.body)
            self.loop_depth -= 1
        elif isinstance(s, ForStmt):
            self.table.push_scope() # the for-declared variable lives here
            if isinstance(s.init, VarDecl):
                self.visit_vardecl(s.init)
            elif s.init is not None:
                self.visit_expr(s.init)
            if s.cond is not None:
                self.need_int(self.visit_expr(s.cond), s.cond.span, "condition")
            if s.update is not None:
                self.visit_expr(s.update)
            self.loop_depth += 1
            self.visit_stmt(s.body)
            self.loop_depth -= 1
            self.table.pop_scope()
        elif isinstance(s, ReturnStmt):
            self.visit_return(s)
        elif isinstance(s, BreakStmt):
            if self.loop_depth == 0:
                self.error(Code.CONTROL_FLOW_ERROR, "'break' outside of a loop", s.span)
        elif isinstance(s, ContinueStmt):
            if self.loop_depth == 0:
                self.error(Code.CONTROL_FLOW_ERROR, "'continue' outside of a loop", s.span)
        # NullStmt needs nothing

    def visit_return(self, s: ReturnStmt) -> None:
        if self.cur_ret == "int":
            if s.value is None:
                self.error(Code.RETURN_ERROR, "int function must return a value", s.span)
            else:
                t = self.visit_expr(s.value)
                if t == "void":
                    self.error(Code.RETURN_ERROR, "cannot return a void value from an int function", s.span)
        else:  # void function
            if s.value is not None:
                self.visit_expr(s.value)
                self.error(Code.RETURN_ERROR, "void function cannot return a value", s.span)

    def visit_vardecl(self, d: VarDecl) -> None:
        # the initializer is resolved BEFORE the new name exists
        if d.init is not None:
            t = self.visit_expr(d.init)
            self.need_int(t, d.init.span, "an initializer")
        sym = self.table.declare_var(d.name, "local", d.name_span.line, d.name_span.col)
        if sym is None:
            prev = self.table.lookup_in_current_scope(d.name)
            self.error(Code.NAME_ERROR, f"redeclaration of '{d.name}' in the same scope", d.name_span, self.note_at(prev, "first declared here"))
        else:
            d.symbol = sym

    # expressions: resolve names, set e.type and e.is_lvalue, return the type
    def visit_expr(self, e: Expr) -> str:
        e.is_lvalue = False
        if isinstance(e, IntLiteral):
            e.type = "int"

        elif isinstance(e, Identifier):
            e.type = "int" # on error too, to avoid cascades
            sym = self.table.lookup_var(e.name)
            if sym is not None:
                e.symbol = sym
                e.is_lvalue = True
                self.table.uses.append(e)
            elif self.table.lookup_function(e.name) is not None:
                self.error(Code.TYPE_ERROR, f"'{e.name}' is a function, not a variable", e.span)
            else:
                self.error(Code.NAME_ERROR, f"use of undeclared variable '{e.name}'", e.span)

        elif isinstance(e, Call):
            e.type = "int"
            arg_types = [self.visit_expr(a) for a in e.args]
            for a, t in zip(e.args, arg_types):
                self.need_int(t, a.span, "a call argument")
            if self.table.lookup_var(e.name) is not None:
                self.error(Code.NAME_ERROR, f"'{e.name}' is a variable, not a function", e.span)
            else:
                fn = self.table.lookup_function(e.name)
                if fn is None:
                    self.error(Code.NAME_ERROR, f"call to undeclared function '{e.name}'", e.span)
                else:
                    e.symbol = fn
                    e.type = fn.ret_type
                    self.table.uses.append(e)
                    if len(e.args) != fn.param_count:
                        self.error(Code.CALL_ERROR, f"'{e.name}' expects {fn.param_count} argument(s), got {len(e.args)}", e.span, self.note_at(fn, "declared here"))

        elif isinstance(e, Unary):
            self.need_int(self.visit_expr(e.operand), e.operand.span, f"operand of '{e.op}'")
            e.type = "int"

        elif isinstance(e, Binary):
            lt = self.visit_expr(e.left)
            rt = self.visit_expr(e.right)
            self.need_int(lt, e.left.span, f"operand of '{e.op}'")
            self.need_int(rt, e.right.span, f"operand of '{e.op}'")
            e.type = "int"

        elif isinstance(e, Assign):
            self.visit_expr(e.target)
            ok = isinstance(e.target, Identifier) and e.target.is_lvalue
            unresolved = isinstance(e.target, Identifier) and e.target.symbol is None
            if not ok and not unresolved:
                self.error(Code.TYPE_ERROR, "left side of '=' must be a modifiable variable", e.target.span)
            vt = self.visit_expr(e.value)
            self.need_int(vt, e.value.span, "the right side of '='")
            e.type = "int"

        return e.type