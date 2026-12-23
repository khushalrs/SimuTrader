.PHONY: up up-local migrate down logs api web test smoke-backend

LOCAL = docker compose --profile dev --profile local

up:
	docker compose up --build

up-local: ## everything, including Postgres and Redis
	$(LOCAL) up --build

migrate: ## create or update the database tables (run once, with up-local running)
	$(LOCAL) exec api alembic upgrade head

test: ## backend tests
	cd apps/api && python -m pytest -q

down:
	$(LOCAL) down

logs:
	docker compose logs -f

api:
	docker compose up --build api

web:
	docker compose up --build web

smoke-backend:
	./scripts/run_backend_smoke.sh
