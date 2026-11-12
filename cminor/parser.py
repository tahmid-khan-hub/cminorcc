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