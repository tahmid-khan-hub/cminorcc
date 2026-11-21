# Test Report

## Environment
- Date: 2026-11-21
- OS: Ubuntu 26.04.1 LTS on WSL2, Windows laptop (fresh install)
- Python: 3.14.4
- gcc: 15.2.0 (Ubuntu 15.2.0-16ubuntu1)
- GNU as: 2.46 (GNU Binutils for Ubuntu)
- QBE: 1.3 (built from https://c9x.me/compile/release/qbe-1.3.tar.xz)

## Clean-clone check
Fresh `git clone` on a new laptop, following only the README:
- `make`: passed
- `make smoke`: passed (exit status 0)
- `make test`: passed

## Results
- Unit test run: Ran 47 tests in 40.2 s, result OK
- Frontend limit tests: 24/24 passed
- Frontend negative cases: 79
- Frontend positive cases: 34
- Mutated / malformed inputs: 100+ (117), each with a 5-second timeout, all controlled
- Full output: `docs/evidence/test_results.txt`

## Commands used
    make
    make smoke
    make test > docs/evidence/test_results.txt 2>&1
