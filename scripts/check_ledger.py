"""Check that every COMPULSORY requirement ID of SRS v1.0 has a row in a traceability ledger.

Usage: python3 scripts/check_ledger.py
Reads docs/traceability.csv (or the older frontend/backend files if they exist).
Exit status 0 if every ID is covered by at least one row with an observed result
and an evidence/test reference; 1 otherwise.  Pending rows are listed, not failed.
"""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["docs/traceability.csv", "docs/traceability_frontend.csv", "docs/traceability_backend.csv"]

RANGES = {
    "CM-SCP": 7, "EXT": 10, "CM-LANG": 6, "CM-LEX": 7, "CM-SYN": 5, "CM-SEM": 7,
    "CM-EXP": 8, "CM-STM": 6, "CM-IR": 4, "CM-CG": 9, "CM-CLI": 5, "CM-DIA": 4,
    "CM-NFR": 5, "CM-VER": 6, "CM-DEL": 6, "CM-CHG": 3,
}
REQUIRED = [f"{p}-{i:03d}" for p, n in RANGES.items() for i in range(1, n + 1)]


def main():
    rows = {}
    for rel in FILES:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                rows.setdefault(r["Req ID"].strip(), []).append((rel, r))

    if not rows:
        print("no ledger file found in docs/")
        return 1
    missing = [i for i in REQUIRED if i not in rows]
    duplicate = [i for i in REQUIRED if len(rows.get(i, [])) > 1]
    unknown = sorted(set(rows) - set(REQUIRED))
    incomplete, pending = [], []
    for i in REQUIRED:
        for rel, r in rows.get(i, []):
            if r["Status"].strip() == "Pending":
                pending.append(i)
            elif not (r["Observed result"].strip() and r["Test(s) / inspection"].strip()):
                incomplete.append(i)

    print(f"{len(REQUIRED)} compulsory IDs in the SRS; {len(REQUIRED) - len(missing)} have a ledger row")
    if missing:
        print("MISSING (no row in either ledger):", " ".join(missing))
    if duplicate:
        print("DUPLICATE (row in both ledgers; make sure they agree):", " ".join(duplicate))
    if unknown:
        print("NOT AN SRS ID (typo?):", " ".join(unknown))
    if incomplete:
        print("INCOMPLETE (Done without test or observed result):", " ".join(incomplete))
    if pending:
        print(f"PENDING ({len(pending)}):", " ".join(pending))
    return 1 if (missing or incomplete or unknown) else 0


if __name__ == "__main__":
    sys.exit(main())