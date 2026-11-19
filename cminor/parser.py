from cminor.ast_nodes import *
from cminor.diagnostics import Code, DiagnosticBag
from cminor.tokens import Token, TokenKind

class ParseError(Exception):
    """Raised on a syntax error to unwind to the nearest recovery point."""

def describe(tok: Token) -> str:
    return "end of file" if tok.kind == TokenKind.EOF else f"'{tok.text}'"

class Parser:
    def __init__(self, tokens: list[Token], diags: DiagnosticBag):
        self.tokens = tokens # always ends with an EOF token
        self.diags = diags
        self.pos = 0
        self.last_error_pos = -1 # token index of the last reported error

    # token access
    # Look at a token without consuming it
    def peek(self, offset: int = 0) -> Token:
        i = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[i]

    def previous(self) -> Token:
        return self.tokens[max(self.pos - 1, 0)]

    def at_end(self) -> bool:
        return self.peek().kind == TokenKind.EOF

    # check whether the current token matches one of the provided token kinds
    def check(self, *kinds: TokenKind) -> bool:
        return self.peek().kind in kinds

    # consume the current token and move the parser forward
    def advance(self) -> Token:
        tok = self.peek()
        if tok.kind != TokenKind.EOF: # never move past EOF
            self.pos += 1
        return tok

    def match(self, *kinds: TokenKind) -> Token | None:
        # consume the next token if it is one of kinds
        if self.check(*kinds):
            return self.advance()
        return None

    # require a particular token at the current position
    def expect(self, kind: TokenKind, what: str) -> Token:
        if self.check(kind):
            return self.advance()
        self.error_here(f"expected {what}, found {describe(self.peek())}")

    # errors and recovery
    def error_here(self, message: str) -> None:
        tok = self.peek()
        # one error per token position: avoids repeated cascades
        if self.pos != self.last_error_pos:
            self.diags.report(Code.SYNTAX_ERROR, message, tok.file, tok.line, tok.col)
            self.last_error_pos = self.pos
        raise ParseError(message)

    def unsupported_here(self, message: str) -> None:
        tok = self.peek()
        if self.pos != self.last_error_pos:
            self.diags.report(Code.UNSUPPORTED_FEATURE, message, tok.file, tok.line, tok.col)
            self.last_error_pos = self.pos
        raise ParseError(message)

    # recover from a syntax error so that parsing can continue
    def synchronize(self) -> None:
        # panic mode: skip to just after ';', or stop before '}' / EOF
        while not self.at_end():
            if self.check(TokenKind.RBRACE):
                return
            if self.advance().kind == TokenKind.SEMI:
                return

    # spans
    def span_from(self, first: Token) -> Span:
        # span from 'first' to the last token consumed so far
        return Span.from_tokens(first, self.previous())

    # expressions 
    # handles assignment expressions (=) and ensures they are evaluated right to left. Example: a = b = 5 is parsed as a = (b = 5)
    def assignment_expr(self) -> Expr:
        # assignment_expr = logical_or [ "=" assignment_expr ] ;
        first = self.peek()
        target = self.logical_or()
        if self.match(TokenKind.ASSIGN):
            value = self.assignment_expr() # recursion = right-associative
            return Assign(self.span_from(first), target, value)
        return target
    
    # a reusable function that handles all left-associative binary operators. Example: a + b - c becomes (a + b) - c
    def binary_level(self, operand, *kinds: TokenKind) -> Expr:
        first = self.peek()
        left = operand()
        while self.check(*kinds):
            op = self.advance().text
            right = operand()
            left = Binary(self.span_from(first), op, left, right)
        return left
    
    # here, each level calls the next higher-precedence level to ensure operators are parsed in the correct precedence order
    def logical_or(self) -> Expr:
        return self.binary_level(self.logical_and, TokenKind.OR)

    def logical_and(self) -> Expr:
        return self.binary_level(self.equality, TokenKind.AND)

    def equality(self) -> Expr:
        return self.binary_level(self.relational, TokenKind.EQ, TokenKind.NE)

    def relational(self) -> Expr:
        return self.binary_level(self.additive, TokenKind.LT, TokenKind.LE, TokenKind.GT, TokenKind.GE)

    def additive(self) -> Expr:
        return self.binary_level(self.multiplicative, TokenKind.PLUS, TokenKind.MINUS)

    def multiplicative(self) -> Expr:
        return self.binary_level(self.unary, TokenKind.STAR, TokenKind.SLASH, TokenKind.PERCENT)
    
    def unary(self) -> Expr:
        # unary = ( "+" | "-" | "!" ) unary | primary ;
        first = self.peek()
        if self.match(TokenKind.PLUS, TokenKind.MINUS, TokenKind.NOT):
            operand = self.unary()
            return Unary(self.span_from(first), first.text, operand)
        return self.primary()
    
    def primary(self) -> Expr:
        first = self.peek()
        if self.match(TokenKind.INT_LITERAL):
            return IntLiteral(self.span_from(first), int(first.text))
        if self.match(TokenKind.IDENT):
            if self.match(TokenKind.LPAREN):
                args: list[Expr] = []
                if not self.check(TokenKind.RPAREN):
                    args.append(self.assignment_expr())
                    while self.match(TokenKind.COMMA):
                        args.append(self.assignment_expr())
                self.expect(TokenKind.RPAREN, "')' after call arguments")
                return Call(self.span_from(first), first.text, args)
            return Identifier(self.span_from(first), first.text)
        if self.match(TokenKind.LPAREN):
            inner = self.assignment_expr()
            self.expect(TokenKind.RPAREN, "')'")
            return inner  # no Paren node: the tree shape already shows grouping
        self.error_here(f"expected expression, found {describe(first)}")
    
    # statements

    def local_decl(self) -> VarDecl:
        # local_decl = "int" identifier [ "=" assignment_expr ] ";" ;
        first = self.expect(TokenKind.KW_INT, "'int'")
        if self.check(TokenKind.STAR):
            self.unsupported_here("pointers are not supported in C Minor")
        name = self.expect(TokenKind.IDENT, "a variable name")
        init = None
        if self.match(TokenKind.ASSIGN):
            init = self.assignment_expr()
        self.expect(TokenKind.SEMI, "';' after declaration")
        return VarDecl(self.span_from(first), name.text, init, name_span=Span.from_tokens(name, name))
    
    def block(self) -> Block:
        first = self.expect(TokenKind.LBRACE, "'{'")
        items: list[Stmt] = []
        while not self.check(TokenKind.RBRACE) and not self.at_end():
            try:
                items.append(self.block_item())
            except ParseError:
                self.synchronize()
        self.expect(TokenKind.RBRACE, "'}'")
        return Block(self.span_from(first), items)

    def block_item(self) -> Stmt:
        if self.check(TokenKind.KW_INT):
            return self.local_decl()
        return self.statement()
    
    def statement(self) -> Stmt:
        first = self.peek()
        if self.check(TokenKind.LBRACE):
            return self.block()
        if self.check(TokenKind.KW_IF):
            return self.if_stmt()
        if self.check(TokenKind.KW_WHILE):
            return self.while_stmt()
        if self.check(TokenKind.KW_FOR):
            return self.for_stmt()
        if self.match(TokenKind.KW_BREAK):
            self.expect(TokenKind.SEMI, "';' after 'break'")
            return BreakStmt(self.span_from(first))
        if self.match(TokenKind.KW_CONTINUE):
            self.expect(TokenKind.SEMI, "';' after 'continue'")
            return ContinueStmt(self.span_from(first))
        if self.match(TokenKind.KW_RETURN):
            value = None
            if not self.check(TokenKind.SEMI):
                value = self.assignment_expr()
            self.expect(TokenKind.SEMI, "';' after return")
            return ReturnStmt(self.span_from(first), value)
        if self.match(TokenKind.SEMI):
            return NullStmt(self.span_from(first))
        if self.check(TokenKind.KW_INT):
            # only reachable as the body of if/while/for or an else
            self.error_here("a declaration is not allowed here, put it inside braces")
        e = self.assignment_expr()
        self.expect(TokenKind.SEMI, "';' after expression")
        return ExprStmt(self.span_from(first), e)

    def if_stmt(self) -> IfStmt:
        first = self.advance()
        self.expect(TokenKind.LPAREN, "'(' after 'if'")
        cond = self.assignment_expr()
        self.expect(TokenKind.RPAREN, "')' after condition")
        then = self.statement()
        otherwise = None
        if self.match(TokenKind.KW_ELSE): # greedy match = dangling else rule
            otherwise = self.statement()
        return IfStmt(self.span_from(first), cond, then, otherwise)

    def while_stmt(self) -> WhileStmt:
        first = self.advance() 
        self.expect(TokenKind.LPAREN, "'(' after 'while'")
        cond = self.assignment_expr()
        self.expect(TokenKind.RPAREN, "')' after condition")
        body = self.statement()
        return WhileStmt(self.span_from(first), cond, body)

    def for_stmt(self) -> ForStmt:
        first = self.advance()
        self.expect(TokenKind.LPAREN, "'(' after 'for'")
        if self.check(TokenKind.KW_INT):
            init = self.local_decl()  # consumes its own ';'
        elif self.match(TokenKind.SEMI):
            init = None
        else:
            init = self.assignment_expr()
            self.expect(TokenKind.SEMI, "';' after for initializer")
        cond = None
        if not self.check(TokenKind.SEMI):
            cond = self.assignment_expr()
        self.expect(TokenKind.SEMI, "';' after for condition")
        update = None
        if not self.check(TokenKind.RPAREN):
            update = self.assignment_expr()
        self.expect(TokenKind.RPAREN, "')' after for clauses")
        body = self.statement()
        return ForStmt(self.span_from(first), init, cond, update, body)
    
    # top level

    def parse_program(self) -> Program:
        first = self.peek()
        functions: list[FuncDecl | FuncDef] = []
        while not self.at_end():
            start = self.pos
            try:
                functions.append(self.external())
            except ParseError:
                self.synchronize_top()
            if self.pos == start:
                self.advance() # guarantee progress, never loop forever
        return Program(self.span_from(first), functions)

    def synchronize_top(self) -> None:
        # top-level recovery: skip past the next ';' or '}'
        while not self.at_end():
            if self.advance().kind in (TokenKind.SEMI, TokenKind.RBRACE):
                return
    
    def external(self) -> FuncDecl | FuncDef:
        first = self.peek()
        if not self.check(TokenKind.KW_INT, TokenKind.KW_VOID):
            self.error_here(f"expected a function declaration or definition, found {describe(first)}")
        ret_type = self.advance().text
        if self.check(TokenKind.STAR):
            self.unsupported_here("pointers are not supported in C Minor")
        name = self.expect(TokenKind.IDENT, "a function name")
        if self.check(TokenKind.SEMI, TokenKind.ASSIGN):
            self.unsupported_here("global variables are not supported in C Minor")
        self.expect(TokenKind.LPAREN, "'(' after function name")
        params = self.params()
        self.expect(TokenKind.RPAREN, "')' after parameters")
        if self.match(TokenKind.SEMI):
            return FuncDecl(self.span_from(first), ret_type, name.text, params, name_span=Span.from_tokens(name, name))
        if self.check(TokenKind.LBRACE):
            for p in params:
                if p.name is None:
                    self.diags.report(Code.SYNTAX_ERROR, "parameter name is required in a function definition", p.span.file, p.span.line, p.span.col)
            body = self.block()
            return FuncDef(self.span_from(first), ret_type, name.text, params, body, name_span=Span.from_tokens(name, name))
        self.error_here(f"expected ';' or '{{' after parameter list, found {describe(self.peek())}")

    def params(self) -> list[Param]:
        # "(void)" gives an empty list
        if self.check(TokenKind.KW_VOID) and self.peek(1).kind == TokenKind.RPAREN:
            self.advance()
            return []
        params = [self.param()]
        while self.match(TokenKind.COMMA):
            params.append(self.param())
        return params

    def param(self) -> Param:
        first = self.peek()
        if not self.check(TokenKind.KW_INT):
            self.error_here("expected a parameter 'int name' or '(void)' for no parameters")
        self.advance()
        if self.check(TokenKind.STAR):
            self.unsupported_here("pointers are not supported in C Minor")
        name = self.match(TokenKind.IDENT) # optional in prototypes
        return Param(self.span_from(first), name.text if name else None, name_span=Span.from_tokens(name, name) if name else None)