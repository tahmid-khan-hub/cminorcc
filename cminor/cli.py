import argparse
import importlib
import importlib.util
import os
import shutil
import sys
import tempfile

from cminor import backend, ir, irgen, qbegen
from cminor.diagnostics import Code, DiagnosticBag
from cminor.lexer import Lexer, format_tokens, read_source

from cminor.frontend import run_frontend
from cminor.ast_dump import format_ast
from cminor.symbols_dump import format_symbols

MAX_INPUT_BYTES = 32 * 1024      # SRS section 12 minimum: 32 KiB of valid input

VERSION = "cminorcc 0.1.0 (C Minor SRS 1.0)"
EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2
ACTION_FLAGS = ("check", "dump_tokens", "dump_ast", "dump_symbols", "dump_ir", "emit_backend_ir")


class FrontendMissing(Exception):
    pass


class ArgParser(argparse.ArgumentParser):
    def error(self, message):
        print(f"cminorcc: error: COMMAND_ERROR: {message}", file=sys.stderr)
        print("try 'cminorcc --help'", file=sys.stderr)
        sys.exit(EXIT_USAGE)


def make_parser():
    p = ArgParser(
        prog="cminorcc", allow_abbrev=False, usage="cminorcc [options] input.cm",
        description="C Minor compiler: C Minor source -> x86-64 assembly (.s) through QBE.",
        epilog="exit codes: 0 success, 1 source/file/backend error, 2 invalid command line")
    p.add_argument("source", nargs="?", help="exactly one .cm or .c file")
    p.add_argument("-o", dest="output", metavar="PATH",
                   help="output path (.s, or the backend IL with --emit-backend-ir)")
    p.add_argument("--check", action="store_true", help="run through semantic analysis only")
    p.add_argument("--dump-tokens", action="store_true", help="print the tokens")
    p.add_argument("--dump-ast", action="store_true", help="print the AST")
    p.add_argument("--dump-symbols", action="store_true", help="print the symbol table")
    p.add_argument("--dump-ir", action="store_true", help="print the student IR")
    p.add_argument("--emit-backend-ir", action="store_true",
                   help="write the QBE IL (.ssa) to -o PATH, or to stdout")
    p.add_argument("--backend", metavar="llvm|qbe", help="select the backend (only qbe is supported)")
    p.add_argument("--capabilities", action="store_true", help="describe what this compiler supports")
    p.add_argument("--version", action="store_true", help="print the version")
    return p


def usage_error(message):
    print(f"cminorcc: error: COMMAND_ERROR: {message}", file=sys.stderr)
    print("try 'cminorcc --help'", file=sys.stderr)
    return EXIT_USAGE


def capabilities_text():
    
    qbe_path = shutil.which("qbe")
    installed = f"found at {qbe_path}" if qbe_path else "NOT FOUND on PATH"
    return f"""{VERSION}
    
language:   C Minor 1.0 (course teaching profile, SRS 1.0; not ISO C23)
target:     Linux x86-64, System V AMD64 ABI, ELF
backend:    qbe (default and only supported backend)
  qbe:      release {backend.QBE_REFERENCE_VERSION} tested, target {backend.QBE_TARGET}, {installed}
            (qbe has no --version flag, so the tested release is reported)
source:     exactly one self-contained .cm or .c file
preprocessing: disabled; '#' directives, '%:' and backslash-newline are rejected
limits (minimum supported): 32 KiB input, 4000 tokens, 16 block nesting levels,
            16 expression nesting levels, 32 functions, 6 parameters per function,
            64 locals per block, 2048 characters per line
max input:  32768 bytes (larger files are rejected with LIMIT_ERROR)
language:   int only; functions with 0..6 int parameters; if/else, while, for,
            break, continue, return; + - * / % < <= > >= == != ! && || =
excluded:   globals, pointers, arrays, structs, char/bool/unsigned/float,
            ++ -- compound assignment, bitwise operators, shifts, ?:, casts,
            comma operator, do-while, switch, goto, string/character literals,
            hex/octal/binary/suffixed literals, variadics, library calls
output:     the only run-time output is the exit status of main
extensions: none
"""


def load(module, attr):
    # fetch a front-end piece that another team member is still writing
    if importlib.util.find_spec(module) is None:
        raise FrontendMissing(f"{module.replace('.', '/')}.py does not exist yet")
    obj = getattr(importlib.import_module(module), attr, None)
    if obj is None:
        raise FrontendMissing(f"{module}.{attr} is missing")
    return obj


def write_text_atomic(path, text, diags):
    directory = os.path.dirname(os.path.abspath(path))
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        with os.fdopen(fd, "w", newline="\n") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
        tmp = None
        return True
    except OSError as e:
        diags.report(Code.IO_ERROR, f"cannot write '{path}': {e.strerror}", path)
        return False
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def report(diags):
    diags.print_all()
    return EXIT_ERROR if diags.has_errors else EXIT_OK


def run(args):
    path = args.source
    diags = DiagnosticBag()

    try:

        size = os.path.getsize(path)
        if size > MAX_INPUT_BYTES:

            diags.report(Code.LIMIT_ERROR,
                         f"input is {size} bytes; the limit is {MAX_INPUT_BYTES} bytes",
                         path)
            return report(diags)
        source = read_source(path)
    except OSError as e:
        diags.report(Code.IO_ERROR, f"cannot read '{path}': {e.strerror}", path)
        return report(diags)

    if args.dump_tokens:
        res = run_frontend(source, path, stop_after="lex")
        print(format_tokens(res.tokens))          # shown even if some were rejected
        return report(res.diags)

    stop = "parse" if args.dump_ast else "semantic"
    res = run_frontend(source, path, stop_after=stop)
    if not res.ok:                                # each stage stops the pipeline on errors
        return report(res.diags)

    if args.dump_ast:
        print(format_ast(res.program))
        return EXIT_OK
    if args.dump_symbols:
        print(format_symbols(res.table))
        return EXIT_OK
    if args.check:
        return report(res.diags)

    diags = res.diags
    ir_program = irgen.generate(res.program)
    if args.dump_ir:
        print(ir.format_program(ir_program))
        return EXIT_OK

    qbe_text = qbegen.generate(ir_program)
    if args.emit_backend_ir:
        if args.output:
            write_text_atomic(args.output, qbe_text, diags)
        else:
            sys.stdout.write(qbe_text)
        return report(diags)

    out = args.output or os.path.splitext(path)[0] + ".s"
    backend.emit_assembly(qbe_text, out, diags)
    return report(diags)


def main(argv=None):
    args = make_parser().parse_args(argv)
    chosen = [n for n in ACTION_FLAGS if getattr(args, n)]

    if args.version or args.capabilities:
        if chosen or args.source or args.output:
            return usage_error("--version and --capabilities cannot be combined with files or other actions")
        if args.version:
            print(VERSION)
        if args.capabilities:
            sys.stdout.write(capabilities_text())
        return EXIT_OK

    if len(chosen) > 1:
        names = " and ".join("--" + n.replace("_", "-") for n in chosen)
        return usage_error(f"options {names} cannot be combined")
    if args.source is None:
        return usage_error("exactly one input file (.cm or .c) is required")
    if args.backend is not None and args.backend != "qbe":
        if args.backend == "llvm":
            return usage_error("backend 'llvm' is not supported by this compiler (only 'qbe')")
        return usage_error(f"unknown backend '{args.backend}' (only 'qbe' is supported)")
    if not args.source.endswith((".cm", ".c")):
        return usage_error(f"input '{args.source}' must be a .cm or .c file")
    if args.output and chosen and chosen[0] != "emit_backend_ir":
        return usage_error("-o can only be used when compiling or with --emit-backend-ir")
    if args.output and os.path.abspath(args.output) == os.path.abspath(args.source):
        return usage_error("the output path would overwrite the input file")

    try:
        return run(args)
    except FrontendMissing as e:
        print(f"cminorcc: the front end is not complete yet: {e}", file=sys.stderr)
        return EXIT_ERROR
    except Exception as e:                    # never crash with a traceback
        if os.environ.get("CMINORCC_DEBUG"):
            raise
        print(f"cminorcc: internal compiler error: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())