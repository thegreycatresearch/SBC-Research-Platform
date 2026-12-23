# SBC Research Platform - developer shortcuts. Run `make help`.
.DEFAULT_GOAL := help
BACKEND := backend
UV := cd $(BACKEND) && uv

.PHONY: help install lint format test test-fast migrate migrate-down revision seed serve check-db db-up db-down compose-up compose-down clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Install backend dependencies (uv)
	$(UV) sync

lint: ## Ruff lint + format check
	$(UV) run ruff check . && $(UV) run ruff format --check .

format: ## Auto-format and fix lint
	$(UV) run ruff format . && $(UV) run ruff check --fix .

test: ## Run the full test-suite (needs PostGIS, see db-up)
	$(UV) run pytest -q

test-fast: ## Run only tests that do not need a database
	$(UV) run pytest -q -m "not db"

migrate: ## Apply migrations
	$(UV) run alembic upgrade head

migrate-down: ## Roll back one migration
	$(UV) run alembic downgrade -1

revision: ## Autogenerate a migration: make revision m="add foo"
	$(UV) run alembic revision --autogenerate -m "$(m)"

seed: ## Register well-known external data sources
	$(UV) run sbc seed-data-sources

serve: ## Run the API locally with auto-reload
	$(UV) run sbc serve --reload

check-db: ## Check DB connectivity and migration state
	$(UV) run sbc check-db

db-up: ## Start only the PostGIS container
	docker compose up -d db

db-down: ## Stop the PostGIS container
	docker compose stop db

compose-up: ## Start the full stack (db + migrate + api)
	docker compose up --build -d

compose-down: ## Stop the full stack
	docker compose down

clean: ## Remove caches
	rm -rf $(BACKEND)/.pytest_cache $(BACKEND)/.ruff_cache $(BACKEND)/.mypy_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
