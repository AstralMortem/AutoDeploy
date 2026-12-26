.PHONY: check test-db test format types migration web-check web-lint web-types
TEST_DB := postgresql+asyncpg://postgres:test@127.0.0.1:55432/postgres
KEY := AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=

test-db: ## Throwaway Postgres for tests, kept in memory
	docker start ad-test-db 2>/dev/null || docker run -d --name ad-test-db --tmpfs /var/lib/postgresql \
	  -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:18-alpine
	until docker exec ad-test-db pg_isready -qh 127.0.0.1 -U postgres; do sleep 0.5; done

check: test format types ## Everything for the backend: make -j check

test: test-db ## All backend tests, including those that need Docker
	cd apps/api && uv run pytest -n 6 --dist worksteal

format:
	cd apps/api && uv run ruff format --check . && uv run ruff check .

types:
	cd apps/api && uv run mypy

migration: test-db ## make migration m="add things"
	cd apps/api && DATABASE_URL=$(TEST_DB) SECRET_KEY=$(KEY) uv run alembic upgrade head && \
	  DATABASE_URL=$(TEST_DB) SECRET_KEY=$(KEY) uv run alembic revision --autogenerate -m "$(m)"

web-lint:
	cd apps/web && pnpm lint

web-types:
	cd apps/web && pnpm typecheck

web-check: web-lint web-types ## make -j web-check
