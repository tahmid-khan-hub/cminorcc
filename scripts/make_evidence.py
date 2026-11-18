import os
import platform
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

EV = "docs/evidence"            # committed
BUILD = "build/evidence"        # .o and executable (git-ignored)
CC = "./cminorcc"

DEMO = """int sum_to(int n) {
    int s = 0;
    for (int i = 1; i <= n; i = i + 1) {
        s = s + i;
    }
    return s;
}

int main(void) {
    if (sum_to(5) != 15) return 1;
    return 0;
}
"""

# one failing program per error category
ERRORS = {
    "LEXICAL_ERROR": "int main(void) {\n    int x = 1 # 2;\n    return 0;\n}\n",
    "SYNTAX_ERROR": "int main(void) {\n    int x = ;\n    return 0;\n}\n",
    "NAME_ERROR": "int main(void) {\n    return y;\n}\n",
    "TYPE_ERROR": "void f(void) {\n    return;\n}\nint main(void) {\n    int x = f();\n    return 0;\n}\n",
    "CALL_ERROR": "int f(int a) {\n    return a;\n}\nint main(void) {\n    return f(1, 2);\n}\n",
    "RETURN_ERROR": "int main(void) {\n    int a = 1;\n}\n",
    "CONTROL_FLOW_ERROR": "int main(void) {\n    break;\n    return 0;\n}\n",
    "UNSUPPORTED_FEATURE": "int main(void) {\n    int x = 0x10;\n    return 0;\n}\n",
    "UNSUPPORTED_PREPROCESSING_DIRECTIVE": "#include <stdio.h>\nint main(void) {\n    return 0;\n}\n",
    "UNSUPPORTED_LINE_SPLICING": "int main(void) {\n    int x = 1; \\\n    return 0;\n}\n",
}

log = []
results = []


def run(cmd, env=None):
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    log.append(f"$ {' '.join(cmd)}\n[exit status {r.returncode}]\n")
    return r


def save(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write(text)


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def first_line(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    return (r.stdout or r.stderr).splitlines()[0]


def error_record(source, cmd, r):
    return (f"--- source ---\n{source}\n--- command ---\n{' '.join(cmd)}\n"
            f"--- exit status ---\n{r.returncode}\n--- stdout ---\n{r.stdout}\n--- stderr ---\n{r.stderr}")


def main():
    os.makedirs(BUILD, exist_ok=True)
    demo = f"{EV}/demo.cm"
    save(demo, DEMO)

    # 1-4: front-end and IR dumps
    for flag, name in (("--dump-tokens", "01_tokens.txt"), ("--dump-ast", "02_ast.txt"),
                       ("--dump-symbols", "03_symbols.txt"), ("--dump-ir", "04_student_ir.txt")):
        r = run([CC, flag, demo])
        save(f"{EV}/{name}", r.stdout)
        check(f"{flag} -> {name}", r.returncode == 0 and r.stdout.strip() != "")
        again = subprocess.run([CC, flag, demo], capture_output=True, text=True)
        check(f"{flag} is deterministic", again.stdout == r.stdout)

    # 5: backend IL, written to a file
    r = run([CC, "--emit-backend-ir", demo, "-o", f"{EV}/05_backend_il.ssa"])
    check("--emit-backend-ir -> 05_backend_il.ssa", r.returncode == 0)

    # 6: assembly, then object, then executable (gcc only ever sees .s and .o)
    asm, obj, exe = f"{EV}/06_assembly.s", f"{BUILD}/demo.o", f"{BUILD}/demo"
    r = run([CC, demo, "-o", asm])
    check("compile -> 06_assembly.s", r.returncode == 0)
    check("gcc -c", run(["gcc", "-c", asm, "-o", obj]).returncode == 0)
    check("gcc -no-pie", run(["gcc", "-no-pie", obj, "-o", exe]).returncode == 0)
    run(["file", obj, exe])
    ran = run([exe])
    check("executable exit status is 0", ran.returncode == 0, f"(exit={ran.returncode})")

    # error examples: one file per category
    for code, src in ERRORS.items():
        cm = f"{EV}/errors/{code}.cm"
        out = f"{BUILD}/err.s"
        save(cm, src)
        if os.path.exists(out):
            os.remove(out)
        cmd = [CC, cm, "-o", out]
        r = run(cmd)
        save(f"{EV}/errors/{code}.txt", error_record(src, cmd, r))
        check(f"error {code}", r.returncode == 1 and code in r.stderr and not os.path.exists(out))

    # IO_ERROR: input file does not exist
    cmd = [CC, f"{EV}/errors/does_not_exist.cm"]
    r = run(cmd)
    save(f"{EV}/errors/IO_ERROR.txt", error_record("(file does not exist)", cmd, r))
    check("error IO_ERROR", r.returncode == 1 and "IO_ERROR" in r.stderr)

    # COMMAND_ERROR: no input file
    cmd = [CC]
    r = run(cmd)
    save(f"{EV}/errors/COMMAND_ERROR.txt", error_record("(no input file)", cmd, r))
    check("error COMMAND_ERROR", r.returncode == 2 and "COMMAND_ERROR" in r.stderr)

    # BACKEND_ERROR: run with a PATH that has no qbe
    with tempfile.TemporaryDirectory() as empty:
        env = {"PATH": empty, "PYTHONPATH": ROOT}
        out = f"{BUILD}/noqbe.s"
        cmd = [sys.executable, "-m", "cminor.cli", demo, "-o", out]
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        log.append(f"$ PATH=<empty dir> {' '.join(cmd)}\n[exit status {r.returncode}]\n")
        save(f"{EV}/errors/BACKEND_ERROR.txt", error_record(DEMO, ["PATH=<empty dir>"] + cmd, r))
        check("error BACKEND_ERROR (qbe missing)",
              r.returncode == 1 and "BACKEND_ERROR" in r.stderr and not os.path.exists(out))

    # toolchain log
    header = "\n".join([
        "Evidence trace: demo.cm (a for loop and a function call) through every stage",
        f"Python:    {sys.version.split()[0]} on {platform.platform()}",
        f"gcc:       {first_line(['gcc', '--version'])}",
        f"assembler: {first_line(['as', '--version'])}",
        "QBE:       1.3, built from https://c9x.me/compile/release/qbe-1.3.tar.xz",
        "Target:    qbe -t amd64_sysv (run by cminor/backend.py), linked with gcc -no-pie",
        "Note:      gcc only ever receives .s and .o files, never C Minor source.",
        "",
    ])
    save(f"{EV}/07_toolchain_log.txt", header + "\n" + "\n".join(log))

    print(f"\n{sum(results)}/{len(results)} checks passed; evidence written to {EV}/")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())