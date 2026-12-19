CLUSTER_NAME ?= nextjs-bench
CLUSTER_CPUS ?= 4
CLUSTER_MEMORY ?= 6G
POD_CPU_LIMIT ?= 500m
POD_MEM_LIMIT ?= 512Mi
RUNS ?= 1
RUN_LABEL ?= matrix-cpu$(POD_CPU_LIMIT)-mem$(POD_MEM_LIMIT)
BOOT_TRIALS ?= 3
IDLE_DURATION_SEC ?= 12
SWEEP_DURATION_SEC ?= 6
COMPLEX_SWEEP_DURATION_SEC ?= 8
FULL_LOAD_DURATION_SEC ?= 15

.PHONY: help setup build-switchyard build deploy benchmark benchmark-only charts status clean-k8s clean-cluster

help:
	@echo "Next.js 16.5 Server Benchmark: TS Server (Node) vs Go Server (Switchyard) for TS & Go Routes"
	@echo ""
	@echo "Targets:"
	@echo "  make benchmark         Full pipeline: setup kiac -> build & load 4 images -> run benchmark(s) -> draw charts"
	@echo "  make setup             Start Apple container service & ensure kiac cluster '$(CLUSTER_NAME)' is ready"
	@echo "  make build-switchyard  Build the Next.js Switchyard Go server binary from vercel/next.js source"
	@echo "  make build             Build Switchyard + loadgen + 4 matrix container images and load into kiac"
	@echo "  make benchmark-only    Run benchmark(s) against already-built images and regenerate charts"
	@echo "  make charts            Regenerate PNG charts and Markdown reports for latest run & all archived matrix runs"
	@echo "  make status            Show kiac cluster, pods, services, and resource usage"
	@echo "  make clean-k8s         Delete benchmark namespace from kiac cluster"
	@echo "  make clean-cluster     Delete the kiac cluster '$(CLUSTER_NAME)'"
	@echo ""
	@echo "Configurable Variables (override on CLI, e.g. make benchmark RUNS=2 POD_CPU_LIMIT=1000m):"
	@echo "  RUNS=$(RUNS)  POD_CPU_LIMIT=$(POD_CPU_LIMIT)  POD_MEM_LIMIT=$(POD_MEM_LIMIT)"
	@echo "  RUN_LABEL=$(RUN_LABEL)  CLUSTER_NAME=$(CLUSTER_NAME)"

setup:
	@CLUSTER_NAME="$(CLUSTER_NAME)" CLUSTER_CPUS="$(CLUSTER_CPUS)" CLUSTER_MEMORY="$(CLUSTER_MEMORY)" \
		./scripts/setup-cluster.sh

build-switchyard:
	@./scripts/build-switchyard.sh

build: setup
	@CLUSTER_NAME="$(CLUSTER_NAME)" ./scripts/build-and-load.sh

benchmark-only:
	@set -e; \
	for i in $$(seq 1 $(RUNS)); do \
		if [ "$(RUNS)" -gt 1 ]; then \
			LABEL="$(RUN_LABEL)-r$$i"; \
		else \
			LABEL="$(RUN_LABEL)"; \
		fi; \
		echo ""; \
		echo "============================================================"; \
		echo " Starting 2x2 Matrix Benchmark Run $$i / $(RUNS) (label=$$LABEL)"; \
		echo "============================================================"; \
		CLUSTER_NAME="$(CLUSTER_NAME)" \
		POD_CPU_LIMIT="$(POD_CPU_LIMIT)" \
		POD_MEM_LIMIT="$(POD_MEM_LIMIT)" \
		RUN_LABEL="$$LABEL" \
		BOOT_TRIALS="$(BOOT_TRIALS)" \
		IDLE_DURATION_SEC="$(IDLE_DURATION_SEC)" \
		SWEEP_DURATION_SEC="$(SWEEP_DURATION_SEC)" \
		COMPLEX_SWEEP_DURATION_SEC="$(COMPLEX_SWEEP_DURATION_SEC)" \
		FULL_LOAD_DURATION_SEC="$(FULL_LOAD_DURATION_SEC)" \
		node ./scripts/run-benchmark.mjs; \
		uv run --with matplotlib --with numpy python3 ./scripts/generate-charts.py; \
	done

benchmark: build benchmark-only
	@echo ""
	@echo "==> All benchmark runs completed!"
	@echo "    Latest report:    benchmark/latest/summary.md"
	@echo "    All-runs summary: benchmark/summary_all_runs.md"

charts:
	@uv run --with matplotlib --with numpy python3 ./scripts/generate-charts.py

status:
	@kiac get clusters || true
	@kubectl --context "kiac-$(CLUSTER_NAME)" -n nextjs-bench get pods,svc -o wide || true
	@kubectl --context "kiac-$(CLUSTER_NAME)" -n nextjs-bench top pods || true

clean-k8s:
	@kubectl --context "kiac-$(CLUSTER_NAME)" delete namespace nextjs-bench --ignore-not-found

clean-cluster:
	@kiac delete cluster --name "$(CLUSTER_NAME)"
