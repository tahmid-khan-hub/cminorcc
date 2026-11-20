import os
import shutil
import subprocess
import tempfile

from cminor.diagnostics import Code, DiagnosticBag

QBE_TARGET = "amd64_sysv"
QBE_REFERENCE_VERSION = "1.3"
TIMEOUT_SECONDS = 20


def qbe_available(qbe_exe: str = "qbe") -> bool:
    return shutil.which(qbe_exe) is not None


def qbe_version_note() -> str:
    # qbe has no --version flag, so we report the release we installed and tested
    return f"QBE {QBE_REFERENCE_VERSION} (target {QBE_TARGET})"


def _remove(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def emit_assembly(qbe_text: str, out_path: str, diags: DiagnosticBag, qbe_exe: str = "qbe") -> bool:
    """Turn QBE IL into assembly at out_path. Returns True on success.
    On any failure an existing out_path is left untouched and temp files are removed."""
    out_dir = os.path.dirname(os.path.abspath(out_path))
    ssa_tmp = None
    s_tmp = None
    try:
        # temp files live next to the output, so the final rename is atomic
        try:
            fd, ssa_tmp = tempfile.mkstemp(suffix=".ssa", dir=out_dir)
            with os.fdopen(fd, "w", newline="\n") as f:
                f.write(qbe_text)
            fd, s_tmp = tempfile.mkstemp(suffix=".s", dir=out_dir)
            os.close(fd)
        except OSError as e:
            diags.report(Code.IO_ERROR,
                         f"cannot write to output directory '{out_dir}': {e.strerror}", out_path)
            return False

        cmd = [qbe_exe, "-t", QBE_TARGET, "-o", s_tmp, ssa_tmp]   # list, never a shell string
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
        except FileNotFoundError:
            diags.report(Code.BACKEND_ERROR,
                         f"backend executable '{qbe_exe}' was not found "
                         f"(command was: {' '.join(cmd)})", out_path)
            return False
        except subprocess.TimeoutExpired:
            diags.report(Code.BACKEND_ERROR,
                         f"'{qbe_exe}' did not finish within {TIMEOUT_SECONDS} seconds "
                         f"(command was: {' '.join(cmd)})", out_path)
            return False
        except OSError as e:
            diags.report(Code.BACKEND_ERROR,
                         f"cannot run '{qbe_exe}': {e.strerror} "
                         f"(command was: {' '.join(cmd)})", out_path)
            return False

        if r.returncode != 0:
            msg = f"{qbe_exe} failed: command '{' '.join(cmd)}' exited with status {r.returncode}"
            detail = r.stderr.strip()
            if detail:
                msg += f": {detail}"
            diags.report(Code.BACKEND_ERROR, msg, out_path)
            return False

        if os.path.getsize(s_tmp) == 0:
            diags.report(Code.BACKEND_ERROR, f"{qbe_exe} produced no assembly", out_path)
            return False

        try:
            os.chmod(s_tmp, 0o644)
            os.replace(s_tmp, out_path)           # atomic replace of the final .s
            s_tmp = None                          # moved, so nothing to clean up
        except OSError as e:
            diags.report(Code.IO_ERROR, f"cannot write '{out_path}': {e.strerror}", out_path)
            return False
        return True
    finally:
        for p in (ssa_tmp, s_tmp):
            if p:
                _remove(p)