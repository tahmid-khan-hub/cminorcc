import sys
from cminor.lexer import Lexer, read_source
from cminor.diagnostics import DiagnosticBag

path = sys.argv[1]
diags = DiagnosticBag()
tokens = Lexer(read_source(path), path, diags).tokenize()
for t in tokens:
    print(f"{t.line}:{t.col}\t{t.kind.name}\t{t.text!r}")
diags.print_all()
