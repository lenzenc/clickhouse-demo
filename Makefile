.PHONY: up down setup schema seed reset serve ui demo stats

up:      ## Start ClickHouse
	docker compose up -d --wait

down:    ## Stop ClickHouse (data is kept in a Docker volume)
	docker compose down

setup:   ## Install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && npm install

schema:
	cd backend && uv run storeops schema

seed:    ## Backfill history (does nothing if already seeded)
	cd backend && uv run storeops seed

reset:   ## Destroy the ClickHouse container and volume, then start fresh, seed and run
	@if lsof -nP -iTCP:8000 -iTCP:5173 -sTCP:LISTEN >/dev/null 2>&1; then \
		echo "The app is still running (port 8000 or 5173). Stop it with Ctrl-C first."; exit 1; fi
	docker compose down --volumes --remove-orphans
	$(MAKE) demo

serve:   ## API + live generator on :8000
	cd backend && uv run storeops serve

ui:      ## Dashboard on :5173
	cd frontend && npm run dev

stats:
	cd backend && uv run storeops stats

demo:    ## Everything, in one terminal. Ctrl-C stops the app.
	$(MAKE) up setup seed
	$(MAKE) -j2 serve ui
