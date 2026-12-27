.PHONY: setup dev demo test e2e lint benchmark
BIN = backend/.venv/bin

setup: ## Install everything and create the database
	cd backend && python3 -m venv .venv && .venv/bin/pip install -q -e '.[dev]'
	cd frontend && npm install --no-audit --no-fund
	$(BIN)/lumenos migrate

dev: ## Backend on 8400, web app on 3100. Ctrl+C stops both.
	@trap 'kill 0' EXIT; $(BIN)/lumenos migrate && ($(BIN)/lumenos serve & cd frontend && npm run dev)

demo: ## Same, with the labelled test-card provider switched on
	LUMENOS_ENABLE_FIXTURES=true $(MAKE) dev

test:
	cd backend && .venv/bin/pytest -q

e2e:
	cd frontend && npx playwright install chromium && npx playwright test

lint:
	cd backend && .venv/bin/ruff check .
	cd frontend && npm run typecheck

benchmark:
	$(BIN)/lumenos benchmark run --out docs/results/context-retrieval.json
