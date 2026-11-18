from cminor.ast_nodes import *

def format_ast(prog: Program) -> str:
    # indented tree, one node per line, with source positions,  parentheses are not nodes: grouping shows through the tree shape
    lines: list[str] = []

    def line(d: int, label: str, text: str, n: Node) -> None:
        pre = "  " * d + (label + ": " if label else "")
        s = n.span
        extra = ""
        if isinstance(n, Expr) and n.type is not None: # after semantics
            extra = f" <{n.type}>"
        lines.append(f"{pre}{text}{extra} @{s.line}:{s.col}")

    def visit(n, d: int, label: str = "") -> None:
        if n is None:
            lines.append("  " * d + (label + ": " if label else "") + "-")
        elif isinstance(n, Program):
            line(d, label, "Program", n)
            for f in n.functions: visit(f, d + 1)
        elif isinstance(n, FuncDecl):
            line(d, label, f"FuncDecl {n.ret_type} {n.name}", n)
            for p in n.params: visit(p, d + 1)
        elif isinstance(n, FuncDef):
            line(d, label, f"FuncDef {n.ret_type} {n.name}", n)
            for p in n.params: visit(p, d + 1)
            visit(n.body, d + 1, "body")
        elif isinstance(n, Param):
            line(d, label, f"Param {n.name or '_'}", n)
        elif isinstance(n, Block):
            line(d, label, "Block", n)
            for i in n.items: visit(i, d + 1)
        elif isinstance(n, VarDecl):
            line(d, label, f"VarDecl {n.name}", n)
            if n.init is not None: visit(n.init, d + 1, "init")
        elif isinstance(n, ExprStmt):
            line(d, label, "ExprStmt", n)
            visit(n.expr, d + 1)
        elif isinstance(n, NullStmt):
            line(d, label, "NullStmt", n)
        elif isinstance(n, IfStmt):
            line(d, label, "IfStmt", n)
            visit(n.cond, d + 1, "cond")
            visit(n.then, d + 1, "then")
            if n.otherwise is not None: visit(n.otherwise, d + 1, "else")
        elif isinstance(n, WhileStmt):
            line(d, label, "WhileStmt", n)
            visit(n.cond, d + 1, "cond")
            visit(n.body, d + 1, "body")
        elif isinstance(n, ForStmt):
            line(d, label, "ForStmt", n)
            visit(n.init, d + 1, "init")
            visit(n.cond, d + 1, "cond")
            visit(n.update, d + 1, "update")
            visit(n.body, d + 1, "body")
        elif isinstance(n, BreakStmt):
            line(d, label, "BreakStmt", n)
        elif isinstance(n, ContinueStmt):
            line(d, label, "ContinueStmt", n)
        elif isinstance(n, ReturnStmt):
            line(d, label, "ReturnStmt", n)
            if n.value is not None: visit(n.value, d + 1)
        elif isinstance(n, IntLiteral):
            line(d, label, f"IntLiteral {n.value}", n)
        elif isinstance(n, Identifier):
            line(d, label, f"Identifier {n.name}", n)
        elif isinstance(n, Call):
            line(d, label, f"Call {n.name}", n)
            for a in n.args: visit(a, d + 1)
        elif isinstance(n, Unary):
            line(d, label, f"Unary({n.op})", n)
            visit(n.operand, d + 1)
        elif isinstance(n, Binary):
            line(d, label, f"Binary({n.op})", n)
            visit(n.left, d + 1)
            visit(n.right, d + 1)
        elif isinstance(n, Assign):
            line(d, label, "Assign", n)
            visit(n.target, d + 1, "target")
            visit(n.value, d + 1, "value")
        else:
            raise TypeError(f"unknown AST node {type(n).__name__}")

    visit(prog, 0)
    return "\n".join(lines)