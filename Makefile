PYTHON ?= python3
QBE    ?= qbe

.PHONY: all build check-tools test test-frontend mutations evidence smoke clean

all: build

check-tools:
	@command -v $(PYTHON) >/dev/null || { echo "missing: $(PYTHON)"; exit 1; }
	@command -v $(QBE)    >/dev/null || { echo "missing: $(QBE) (install QBE 1.3, see README)"; exit 1; }
	@command -v gcc       >/dev/null || { echo "missing: gcc (apt install build-essential)"; exit 1; }
	@command -v as        >/dev/null || { echo "missing: as (apt install binutils)"; exit 1; }
	@$(PYTHON) --version
	@gcc --version | head -n 1
	@as --version | head -n 1
	@echo "qbe: $$(command -v $(QBE))"

build: check-tools
	chmod +x cminorcc
	$(PYTHON) -m compileall -q cminor
	./cminorcc --version

test: build
	$(PYTHON) -m unittest discover -s tests -v
	$(PYTHON) tests/test_frontend_limits.py

test-frontend:
	$(PYTHON) -m unittest -v tests.test_frontend_negative tests.test_frontend_positive \
	    tests.test_frontend_shapes tests.test_integration
	$(PYTHON) tests/test_frontend_limits.py

mutations: build
	$(PYTHON) -m unittest -v tests.test_mutations

evidence: build
	$(PYTHON) scripts/make_evidence.py

smoke: check-tools
	@mkdir -p build/smoke
	@printf 'export function w $$main() {\n@start\n    ret 0\n}\n' > build/smoke/t.ssa
	$(QBE) -t amd64_sysv -o build/smoke/t.s build/smoke/t.ssa
	gcc -c build/smoke/t.s -o build/smoke/t.o
	gcc -no-pie build/smoke/t.o -o build/smoke/t
	@./build/smoke/t; echo "smoke test exit status: $$? (expected 0)"

clean:
	rm -rf build
	find . -name __pycache__ -type d -prune -exec rm -rf {} +