from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from cminor.tokens import Token

"""
AST for C Minor. Rules:
- every node has a span 
- parentheses are NOT nodes: tree shape already shows grouping and
  '(x) = 1' is a valid assignment target 
- fields marked 'filled by semantics' are None/False after parsing
"""

@dataclass(frozen=True)
class Span:
    file: str
    line: int
    col: int
    end_line: int
    end_col: int # column just past the last character

    @staticmethod
    def from_tokens(first: Token, last: Token) -> "Span":
        return Span(first.file, first.line, first.col, last.line, last.col + len(last.text))
    
    @staticmethod
    def merge(a: "Span", b: "Span") -> "Span":
        return Span(a.file, a.line, a.col, b.end_line, b.end_col)

# eq=False keeps identity hashing, so nodes can be dict keys in semantics/irgen
node = dataclass(eq=False)

@node
class Node:
    span: Span

# expressions
@node
class Expr(Node):
    # filled by semantics
    type: str | None = field(default=None, kw_only=True) # "int" or "void"
    is_lvalue: bool = field(default=False, kw_only=True)    # modifiable int variable

@node
class IntLiteral(Expr):
    value: int

@node
class Identifier(Expr):
    name: str
    symbol: Any = field(default=None, kw_only=True) # filled by semantics

@node
class Call(Expr):
    name: str
    args: list[Expr]
    symbol: Any = field(default=None, kw_only=True) # function symbol, filled by semantics

@node
class Unary(Expr):
    op: str # "+", "-", "!"
    operand: Expr

@node
class Binary(Expr):
    op: str # "+","-","*","/","%","<","<=",">",">=","==","!=","&&","||"
    left: Expr
    right: Expr

@node
class Assign(Expr):
    target: Expr # parser allows any expression; semantics checks it is an identifier
    value: Expr

# statements
@node
class Stmt(Node):
    pass

@node
class VarDecl(Stmt):
    name: str
    init: Expr | None
    name_span: Span | None = field(default=None, kw_only=True) # position of the name token
    symbol: Any = field(default=None, kw_only=True) # filled by semantics

@node
class ExprStmt(Stmt):
    expr: Expr

@node
class NullStmt(Stmt): # a lone ';'
    pass

@node
class Block(Stmt):
    items: list[Stmt] # VarDecl or any statement, in source order

@node
class IfStmt(Stmt):
    cond: Expr
    then: Stmt
    otherwise: Stmt | None

@node
class WhileStmt(Stmt):
    cond: Expr
    body: Stmt

@node
class ForStmt(Stmt):
    init: VarDecl | Expr | None
    cond: Expr | None # None means always true
    update: Expr | None
    body: Stmt

@node
class BreakStmt(Stmt):
    pass

@node
class ContinueStmt(Stmt):
    pass

@node
class ReturnStmt(Stmt):
    value: Expr | None

# top level
@node
class Param(Node):
    name: str | None # prototypes may omit the name
    name_span: Span | None = field(default=None, kw_only=True)
    symbol: Any = field(default=None, kw_only=True) # filled by semantics

@node
class FuncDecl(Node): # prototype
    ret_type: str # "int" or "void"
    name: str
    params: list[Param] # '(void)' gives an empty list
    name_span: Span | None = field(default=None, kw_only=True)

@node
class FuncDef(Node):
    ret_type: str
    name: str
    params: list[Param]
    body: Block
    name_span: Span | None = field(default=None, kw_only=True)

@node
class Program(Node):
    functions: list[FuncDecl | FuncDef]