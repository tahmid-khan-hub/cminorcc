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