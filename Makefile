.PHONY: docs docs-serve check scripts test-db test-services test format types boundaries observability migration web-check web-lint web-types web-test
TEST_DB := postgresql+asyncpg://postgres:test@127.0.0.1:55432/postgres
KEY := AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=

test-db: ## Throwaway Postgres for tests, kept in memory
	docker start ad-test-db 2>/dev/null || docker run -d --name ad-test-db --tmpfs /var/lib/postgresql \
	  -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:18-alpine
	until docker exec ad-test-db pg_isready -qh 127.0.0.1 -U postgres; do sleep 0.5; done

check: test format types boundaries ## Everything for the backend: make -j check

test-services: ## Throwaway Redis, RabbitMQ, MySQL, MongoDB and S3 storage
	docker start ad-test-mysql 2>/dev/null || docker run -d --name ad-test-mysql --tmpfs /var/lib/mysql \
	  -e MYSQL_ROOT_PASSWORD=test -e MYSQL_ROOT_HOST=localhost mysql:8.4 \
	  mysqld --performance-schema=OFF --skip-log-bin --skip-name-resolve --mysqlx=OFF
	docker start ad-test-mongodb 2>/dev/null || docker run -d --name ad-test-mongodb --tmpfs /data/db \
	  -e MONGO_INITDB_ROOT_USERNAME=root -e MONGO_INITDB_ROOT_PASSWORD=test mongo:8 --wiredTigerCacheSizeGB 0.25
	docker start ad-test-s3 2>/dev/null || docker run -d --name ad-test-s3 -p 127.0.0.1:57070:7070 --tmpfs /data \
	  -e ROOT_ACCESS_KEY=test -e ROOT_SECRET_KEY=test-secret versity/versitygw:v1.12.0 posix /data
	docker start ad-test-redis ad-test-rabbitmq 2>/dev/null || { \
	  docker run -d --name ad-test-redis -p 127.0.0.1:56379:6379 redis:8-alpine sh -c \
	    'echo "user default on >test ~* &* +@all" > /data/users.acl; chown redis /data/users.acl; exec docker-entrypoint.sh redis-server --aclfile /data/users.acl' && \
	  docker run -d --name ad-test-rabbitmq -e RABBITMQ_DEFAULT_PASS=test -e RABBITMQ_DEFAULT_USER=admin \
	    -p 127.0.0.1:55673:15672 -p 127.0.0.1:55672:5672 rabbitmq:4.3-management-alpine; }
	until docker exec ad-test-mysql mysqladmin ping -h 127.0.0.1 --silent >/dev/null 2>&1; do sleep 1; done
	until docker exec ad-test-mongodb mongosh --quiet -u root -p test --eval 0 >/dev/null 2>&1; do sleep 1; done
	until curl -sfu admin:test http://127.0.0.1:55673/api/health/checks/local-alarms >/dev/null; do sleep 1; done

test: test-db test-services ## All backend tests, including those that need Docker
	cd apps/api && uv run pytest -n 6 --dist worksteal --durations 6

format:
	cd apps/api && uv run ruff format --check . && uv run ruff check .

types:
	cd apps/api && uv run mypy

observability: ## Configuration of the observability stack
	observability/check.sh

scripts: ## The scripts in scripts/, without installing anything
	scripts/check.sh

boundaries: ## Which layer and module may import which
	cd apps/api && uv run lint-imports

migration: test-db ## make migration m="add things"
	cd apps/api && DATABASE_URL=$(TEST_DB) SECRET_KEY=$(KEY) uv run alembic upgrade head && \
	  DATABASE_URL=$(TEST_DB) SECRET_KEY=$(KEY) uv run alembic revision --autogenerate -m "$(m)"

web-lint:
	cd apps/web && pnpm lint

web-types:
	cd apps/web && pnpm typecheck

web-test:
	cd apps/web && pnpm test

web-check: web-lint web-types web-test ## make -j web-check

MKDOCS := uvx --from mkdocs==1.6.1 --with mkdocs-material==9.8.3 mkdocs

docs: ## The documentation as a website in site/
	$(MKDOCS) build --strict

docs-serve:
	$(MKDOCS) serve -a 127.0.0.1:8001
