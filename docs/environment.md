# Environment (M1)

Reference environment: Ubuntu on WSL2, Linux x86-64, System V AMD64 ABI, ELF.

## Tool versions
- Python 3.14.4
- gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0
- GNU assembler (GNU Binutils for Ubuntu) 2.46
- QBE 1.3, built from the official release tarball
  (https://c9x.me/compile/release/qbe-1.3.tar.xz)

## QBE install
```bash
sudo apt install -y build-essential git xz-utils curl
curl -LO https://c9x.me/compile/release/qbe-1.3.tar.xz
tar xf qbe-1.3.tar.xz
cd qbe-1.3 && make && sudo make install
```

Note: `git clone https://c9x.me/git/qbe.git` returned HTTP 500 on
3 Nov 2026, so we used the release tarball instead.

## Smoke test (SRS Appendix C.4)
Input `t.ssa`:
```
export function w $main() {
@start
    ret 0
}
```

Commands:
```bash
qbe -t amd64_sysv -o t.s t.ssa
gcc -c t.s -o t.o
gcc -no-pie t.o -o t
./t; echo $?
```

Result: exit status 0 (expected 0). Passed.
