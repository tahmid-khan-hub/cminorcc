from cminor.diagnostics import Code, DiagnosticBag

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