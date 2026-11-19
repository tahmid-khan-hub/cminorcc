import sys
from dataclasses import dataclass
from cminor.ast_nodes import Program
from cminor.diagnostics import Code, DiagnosticBag
from cminor.lexer import Lexer
from cminor.parser import Parser
from cminor.semantic import SemanticAnalyzer
from cminor.symbols import SymbolTable
from cminor.tokens import Token

sys.setrecursionlimit(10000) # deep nesting (16 levels) must not crash the parser
# declared implementation limits (documented in --capabilities and the user guide)
MAX_INPUT_CHARS = 1024 * 1024 # 1 MiB, far above the 32 KiB minimum

@dataclass
class FrontendResult:
    diags: DiagnosticBag
    tokens: list[Token] | None = None
    program: Program | None = None
    table: SymbolTable | None = None

    @property
    def ok(self) -> bool:
        return not self.diags.has_errors

def run_frontend(source: str, path: str, stop_after: str = "semantic") -> FrontendResult:
    # stop_after is 'lex', 'parse' or 'semantic'.
    # a stage that reports errors stops the pipeline, so one bad token never causes extra misleading errors in the next stage
    diags = DiagnosticBag()
    result = FrontendResult(diags)

    if len(source) > MAX_INPUT_CHARS:
        diags.report(Code.LIMIT_ERROR, f"input has {len(source)} characters, the limit is {MAX_INPUT_CHARS}", path)
        return result

    try:
        result.tokens = Lexer(source, path, diags).tokenize()
        if diags.has_errors or stop_after == "lex":
            return result

        result.program = Parser(result.tokens, diags).parse_program()
        if diags.has_errors or stop_after == "parse":
            return result

        result.table = SemanticAnalyzer(diags).analyze(result.program)
    except RecursionError:
        # nesting deeper than the compiler supports: a controlled error, not a crash
        diags.report(Code.LIMIT_ERROR, "nesting is too deep for this compiler", path)
        result.program = None
        result.table = None
    return result