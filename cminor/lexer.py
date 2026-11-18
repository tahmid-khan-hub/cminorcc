from cminor.diagnostics import Code, DiagnosticBag
from cminor.tokens import Token, TokenKind, KEYWORDS

PUNCT = {
    "(": TokenKind.LPAREN, ")": TokenKind.RPAREN,
    "{": TokenKind.LBRACE, "}": TokenKind.RBRACE,
    ";": TokenKind.SEMI,   ",": TokenKind.COMMA,
}

# supported operators
OPS_2 = {
    "<=": TokenKind.LE, ">=": TokenKind.GE,
    "==": TokenKind.EQ, "!=": TokenKind.NE,
    "&&": TokenKind.AND, "||": TokenKind.OR,
}
OPS_1 = {
    "+": TokenKind.PLUS, "-": TokenKind.MINUS, "*": TokenKind.STAR,
    "/": TokenKind.SLASH, "%": TokenKind.PERCENT,
    "<": TokenKind.LT, ">": TokenKind.GT,
    "!": TokenKind.NOT, "=": TokenKind.ASSIGN,
}

# recognizable but outside C Minor 
UNSUPPORTED_3 = {"<<=", ">>="}
UNSUPPORTED_2 = {"++", "--", "+=", "-=", "*=", "/=", "%=", "<<", ">>", "&=", "|=", "^=", "->"}
UNSUPPORTED_1 = {"&", "|", "^", "~", "?", ":", "[", "]"}

# C23 reserved words that are not C Minor keywords
RESERVED_UNSUPPORTED = {
    "auto", "case", "char", "const", "default", "do", "double", "enum",
    "extern", "float", "goto", "inline", "long", "register", "restrict",
    "short", "signed", "sizeof", "static", "struct", "switch", "typedef",
    "union", "unsigned", "volatile",
    "alignas", "alignof", "bool", "constexpr", "false", "nullptr",
    "static_assert", "thread_local", "true", "typeof", "typeof_unqual",
    "_Atomic", "_BitInt", "_Complex", "_Decimal128", "_Decimal32",
    "_Decimal64", "_Generic", "_Imaginary", "_Noreturn", "_Alignas", "_Alignof", "_Bool", "_Static_assert", "_Thread_local",
}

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
        self.item_line = 0 # line of the last item scanned, used to detect directive position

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

    @staticmethod
    def is_ident_start(ch: str) -> bool:
        return ch == "_" or ("a" <= ch <= "z") or ("A" <= ch <= "Z")

    @staticmethod
    def is_ident_part(ch: str) -> bool:
        return Lexer.is_ident_start(ch) or ("0" <= ch <= "9")

    @staticmethod
    def is_digit(ch: str) -> bool:
        return "0" <= ch <= "9"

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

    def scan_operator(self, tokens: list[Token]) -> bool:
        # scan punctuation/operators, returns True if it consumed something.
        line, col = self.line, self.col
        t3 = self.src[self.pos:self.pos + 3]
        t2 = self.src[self.pos:self.pos + 2]
        t1 = self.src[self.pos:self.pos + 1]

        # longest match first
        if t3 in UNSUPPORTED_3:
            text = t3
        elif t2 in OPS_2:
            kind, text = OPS_2[t2], t2
            for _ in text:
                self.advance()
            tokens.append(Token(kind, text, self.path, line, col))
            return True
        elif t2 in UNSUPPORTED_2:
            text = t2
        elif t1 in OPS_1 or t1 in PUNCT:
            kind = PUNCT.get(t1) or OPS_1[t1]
            self.advance()
            tokens.append(Token(kind, t1, self.path, line, col))
            return True
        elif t1 in UNSUPPORTED_1:
            text = t1
        else:
            return False
        
        # unsupported operator
        for _ in text:
            self.advance()
        self.error(Code.UNSUPPORTED_FEATURE, f"unsupported operator '{text}'", line, col)
        return True

    def scan_word(self, tokens: list[Token]) -> bool:
        # scan an identifier or keyword. returns True if it consumed something.
        if not self.is_ident_start(self.peek()):
            return False
        line, col = self.line, self.col
        start = self.pos
        while self.is_ident_part(self.peek()):
            self.advance()
        text = self.src[start:self.pos]

        if text in KEYWORDS:
            tokens.append(Token(KEYWORDS[text], text, self.path, line, col))
        elif text in RESERVED_UNSUPPORTED:
            self.error(Code.UNSUPPORTED_FEATURE, f"'{text}' is a C reserved word outside C Minor", line, col)
        else:
            tokens.append(Token(TokenKind.IDENT, text, self.path, line, col))
        return True

    def scan_number(self, tokens: list[Token]) -> bool:
        # scan an integer literal, or one whole malformed number-like lexeme
        if not self.is_digit(self.peek()):
            return False
        line, col = self.line, self.col
        start = self.pos

        # grab the whole number-like lexeme: 0x10, 4u, 1.0, 012, 1e+5 ...
        while True:
            ch = self.peek()
            if self.is_ident_part(ch) or ch == ".":
                self.advance()
            elif ch in ("+", "-") and self.src[self.pos - 1] in "eEpP":
                self.advance() # exponent sign, e.g. 1e+5
            else:
                break

        text = self.src[start:self.pos]

        if not text.isascii() or not text.isdigit():
            self.error(Code.UNSUPPORTED_FEATURE, f"unsupported number form '{text}'", line, col)
        elif len(text) > 1 and text[0] == "0":
            self.error(Code.UNSUPPORTED_FEATURE, f"leading-zero literal '{text}' is not supported", line, col)
        elif len(text) > 10 or int(text) > 2147483647:
            self.error(Code.UNSUPPORTED_FEATURE, f"integer literal '{text}' is out of range (max 2147483647)", line, col)
        else:
            tokens.append(Token(TokenKind.INT_LITERAL, text, self.path, line, col))

        return True

    def scan_hash(self, first_on_line: bool) -> bool:
        # '#' or '%:' -> directive if first on its line, otherwise a lexical error
        if self.peek() == "#":
            text = "#"
        elif self.peek() == "%" and self.peek(1) == ":":
            text = "%:"
        else:
            return False
        
        line, col = self.line, self.col
        for _ in text:
            self.advance()
        if first_on_line:
            self.error(Code.UNSUPPORTED_PREPROCESSING_DIRECTIVE, f"preprocessing directive '{text}' is not supported (no preprocessor is run)", line, col)
            # skip the rest of the line so one directive gives one error
            while not self.at_end() and not self.at_newline():
                self.advance()
        else:
            self.error(Code.LEXICAL_ERROR, f"unexpected '{text}'", line, col)
        return True

    def scan_backslash(self) -> bool:
        if self.peek() != "\\":
            return False
        line, col = self.line, self.col
        nxt = self.peek(1)
        is_splice = nxt == "\n" or (nxt == "\r" and self.peek(2) == "\n")
        self.advance() # only the backslash: no line joining happens
        if is_splice:
            self.error(Code.UNSUPPORTED_LINE_SPLICING, "backslash-newline line splicing is not supported", line, col)
        else:
            self.error(Code.LEXICAL_ERROR, "unexpected character '\\\\'", line, col)
        return True

    def scan_quoted(self) -> bool:
        # string / character literal: read the whole thing, report once
        quote = self.peek()
        if quote not in ('"', "'"):
            return False
        kind = "string" if quote == '"' else "character"
        line, col = self.line, self.col
        self.advance()
        while True:
            if self.at_end() or self.at_newline():
                self.error(Code.LEXICAL_ERROR, f"unterminated {kind} literal", line, col)
                return True
            
            ch = self.advance()
            if ch == "\\":
                if not self.at_end() and not self.at_newline():
                    self.advance() # skip the escaped character
            elif ch == quote:
                self.error(Code.UNSUPPORTED_FEATURE, f"{kind} literals are not part of C Minor", line, col)
                return True
    
    def scan_unknown(self) -> None:
        line, col = self.line, self.col
        ch = self.advance()
        if ord(ch) > 127:
            self.error(Code.LEXICAL_ERROR, f"non-ASCII character {ch!r} (U+{ord(ch):04X}) is not supported", line, col)
        else:
            self.error(Code.LEXICAL_ERROR, f"unexpected character {ch!r}", line, col)

    # main loop
    def tokenize(self) -> list[Token]:
        tokens: list[Token] = []
        while True:
            self.skip_trivia()
            if self.at_end():
                tokens.append(Token(TokenKind.EOF, "", self.path, self.line, self.col))
                return tokens
            first_on_line = self.item_line != self.line
            self.item_line = self.line
            if self.scan_hash(first_on_line): # before operators, so '%:' is not split
                continue
            if self.scan_operator(tokens):
                continue
            if self.scan_word(tokens):
                continue
            if self.scan_number(tokens):
                continue
            if self.scan_quoted():
                continue
            if self.scan_backslash():
                continue
            self.scan_unknown()

def format_tokens(tokens: list[Token]) -> str:
    # Stable, human-readable token dump for --dump-tokens. One token per line: path:line:col  KIND  'text'
    lines = []
    for t in tokens:
        lines.append(f"{t.file}:{t.line}:{t.col}\t{t.kind.name}\t{t.text!r}")
    return "\n".join(lines)