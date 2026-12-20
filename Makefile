.PHONY: test test-core test-ui test-bridge dev dev-api stop

DEV_DB := $(CURDIR)/core/.dev/applications.db
SAMPLE := $(CURDIR)/application.csv

test: test-core test-ui test-bridge

test-core:
	cd core && uv run pytest

test-ui:
	cd desktop && npm test

test-bridge:
	cd desktop/bridge && cargo test

dev:
	@mkdir -p core/.dev
	@bash -eu -o pipefail -c '\
		set -m; \
		cd "$(CURDIR)/core" && uv run python -m jobtracker --db "$(DEV_DB)" --http 127.0.0.1:8765 --sample "$(SAMPLE)" & \
		api_pid=$$!; \
		trap "kill -- -\$$api_pid 2>/dev/null || kill \$$api_pid 2>/dev/null || true" EXIT INT TERM; \
		ready=0; \
		for _ in $$(seq 1 50); do \
			if curl -sf -X POST http://127.0.0.1:8765/rpc -H "content-type: application/json" -d "{\"id\":1,\"method\":\"ping\",\"params\":{}}" >/dev/null; then \
				ready=1; break; \
			fi; \
			sleep 0.2; \
		done; \
		test "$$ready" = 1; \
		printf "API http://127.0.0.1:8765\nApp http://127.0.0.1:1420\n"; \
		cd "$(CURDIR)/desktop" && npm run dev -- --host 127.0.0.1'

dev-api:
	mkdir -p core/.dev
	cd core && uv run python -m jobtracker --db "$(DEV_DB)" --http 127.0.0.1:8765 --sample "$(SAMPLE)"

stop:
	@bash -c '\
		for port in 8765 1420; do \
			pids=$$(ss -ltnp "sport = :$$port" 2>/dev/null | sed -n "s/.*pid=\\([0-9]*\\).*/\\1/p" | sort -u); \
			if [ -n "$$pids" ]; then kill $$pids || true; fi; \
		done'
