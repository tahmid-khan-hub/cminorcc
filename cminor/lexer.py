from cminor.diagnostics import Code, DiagnosticBag
from cminor.tokens import Token, TokenKind

def read_source(path: str) -> str:
    """Read a source file without translating line endings.
    \\r\\n for windows and \\n for linux"""
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        return f.read()

class Lexer:
    def __init__(self, source: str, path: str, diags: DiagnosticBag):
        self.src = source
        self.path = path
        self.diags = diags
        self.pos = 0 # index into self.src
        self.line = 1 # 1-based
        self.col = 1 # 1-based

    # char access

    def at_end(self) -> bool:
        return self.pos >= len(self.src)
    
    def peek(self, offset: int = 0) -> str:
        # look at a character without consuming it. '' at end of input
        i = self.pos + offset
        return self.src[i] if i < len(self.src) else ""

    def advance(self) -> str:
        # consume one character and update line/col
        ch = self.src[self.pos]
        if ch == "\n":
            self.pos += 1
            self.line += 1
            self.col = 1
        elif ch == "\r" and self.peek(1) == "\n":
            self.pos += 2
            self.line += 1
            self.col = 1
        else:
            self.pos += 1
            self.col += 1
        return ch

    # helpers

    def error(self, code: Code, message: str, line: int, col: int) -> None:
        self.diags.report(code, message, self.path, line, col)

    def at_newline(self) -> bool:
        ch = self.peek()
        return ch == "\n" or (ch == "\r" and self.peek(1) == "\n")

    # whitespace and comments
    def skip_trivia(self) -> None:
        """skip whitespace and comments.
        a comment separates tokens, so 'a/**/b' still gives a then b."""
        while not self.at_end():
            ch = self.peek()
            if ch in " \t\v\f" or self.at_newline():
                self.advance()
            elif ch == "/" and self.peek(1) == "/":
                # line comment, runs up to (not including) the line end
                while not self.at_end() and not self.at_newline():
                    self.advance()
            elif ch == "/" and self.peek(1) == "*":
                start_line, start_col = self.line, self.col
                self.advance()
                self.advance()
                while True:
                    if self.at_end():
                        self.error(Code.LEXICAL_ERROR, "unterminated block comment", start_line, start_col)
                        break
                    if self.peek() == "*" and self.peek(1) == "/":
                        self.advance()
                        self.advance()
                        break
                    self.advance()
            else:
                break
    
    # main loop
    def tokenize(self) -> list[Token]:
        tokens: list[Token] = []
        while True:
            self.skip_trivia()
            if self.at_end():
                tokens.append(Token(TokenKind.EOF, "", self.path, self.line, self.col))
                return tokens
            # temp tokens rules
            line, col = self.line, self.col
            ch = self.advance()
            self.error(Code.LEXICAL_ERROR, f"unexpected character {ch!r}", line, col)