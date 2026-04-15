.PHONY: lint typecheck test web-typecheck verify docker-live-llm

lint:
	ruff check .

typecheck:
	mypy src apps/api tests

web-typecheck:
	pnpm -C apps/web typecheck

test:
	pytest

verify: lint typecheck test web-typecheck

docker-live-llm:
	bash scripts/run-live-llm-docker.sh
