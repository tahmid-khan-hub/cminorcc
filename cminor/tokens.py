from dataclasses import dataclass
from enum import Enum, auto

class TokenKind(Enum):
    # only 9 keyworks supported
    KW_INT = auto()
    KW_VOID = auto()
    KW_IF = auto()
    KW_ELSE = auto()
    KW_WHILE = auto()
    KW_FOR = auto()
    KW_BREAK = auto()
    KW_CONTINUE = auto()
    KW_RETURN = auto()

    # names and numbers
    IDENT = auto()
    INT_LITERAL = auto()

    # punctuation 
    # ( ) { } ; ,
    LPAREN = auto()
    RPAREN = auto() 
    LBRACE = auto()      
    RBRACE = auto()      
    SEMI = auto()        
    COMMA = auto()  

    # operators
    # + - * / % < <= > >= == != ! && || =
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    PERCENT = auto()
    LT = auto()
    LE = auto() 
    GT = auto()
    GE = auto()
    EQ = auto() 
    NE = auto() 
    NOT = auto()       
    AND = auto()       
    OR = auto()
    ASSIGN = auto() 
    
    EOF = auto()

KEYWORDS = {
    "int": TokenKind.KW_INT,
    "void": TokenKind.KW_VOID,
    "if": TokenKind.KW_IF,
    "else": TokenKind.KW_ELSE,
    "while": TokenKind.KW_WHILE,
    "for": TokenKind.KW_FOR,
    "break": TokenKind.KW_BREAK,
    "continue": TokenKind.KW_CONTINUE,
    "return": TokenKind.KW_RETURN,
}

@dataclass(frozen=True)
class Token:
    kind: TokenKind
    text: str
    file: str
    line: int
    col: int