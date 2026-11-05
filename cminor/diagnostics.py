import sys
from dataclasses import dataclass
from enum import Enum

"""
A Diagnostic is one reported problem. A DiagnosticBag collects them so a stage can keep going after an error and report several independent ones.
"""

class Code(str, Enum):
    # error categories
    LEXICAL_ERROR = "LEXICAL_ERROR"
    SYNTAX_ERROR = "SYNTAX_ERROR"
    NAME_ERROR = "NAME_ERROR"
    TYPE_ERROR = "TYPE_ERROR"
    CALL_ERROR = "CALL_ERROR"
    RETURN_ERROR = "RETURN_ERROR"
    CONTROL_FLOW_ERROR = "CONTROL_FLOW_ERROR"
    UNSUPPORTED_FEATURE = "UNSUPPORTED_FEATURE"
    UNSUPPORTED_PREPROCESSING_DIRECTIVE = "UNSUPPORTED_PREPROCESSING_DIRECTIVE"
    UNSUPPORTED_LINE_SPLICING = "UNSUPPORTED_LINE_SPLICING"
    IO_ERROR = "IO_ERROR"
    BACKEND_ERROR = "BACKEND_ERROR"
    COMMAND_ERROR = "COMMAND_ERROR"
    LIMIT_ERROR = "LIMIT_ERROR"

@dataclass(frozen=True)
class Related:
    # a secondary location
    path: str
    line: int
    col: int
    message: str

@dataclass(frozen=True)
class Diagnostic:
    code: Code
    message: str
    path: str = ""
    line: int = 0 # 1-based; 0 means "no source location"
    col: int = 0 # 1-based
    severity: str = "error" # "error" or "warning"
    related: Related | None = None

    def format(self) -> str:
        if self.line > 0:
            where = f"{self.path}:{self.line}:{self.col}: "
        elif self.path:
            where = f"{self.path}: "
        else:
            where = ""
        text = f"{where}{self.severity}: {self.code.value}: {self.message}"
        if self.related is not None:
            r = self.related
            text += f"\n{r.path}:{r.line}:{r.col}: note: {r.message}"
        return text

class DiagnosticBag:
    # collects diagnostics, stops recording after max_errors to avoid cascades.
    def __init__(self, max_errors: int = 20):
        self.max_errors = max_errors
        self.items: list[Diagnostic] = []
        self.error_count = 0
        self.truncated = False
    
    def report(self, code: Code, message: str, path: str = "", line: int = 0, col: int = 0,
    related: Related | None = None, severity: str = "error") -> None:
        if severity == "error":
            if self.error_count >= self.max_errors:
                self.truncated = True
                return
            self.error_count += 1
        self.items.append(Diagnostic(code, message, path, line, col, severity, related))

    @property
    def has_errors(self) -> bool:
        return self.error_count > 0
    
    def print_all(self, stream=None) -> None:
        stream = stream or sys.stderr
        for d in self.items:
            print(d.format(), file=stream)
        if self.truncated:
            print(f"too many errors (showing first {self.max_errors})", file=stream)