BACKEND_PORT ?= 8000
TEST_DATABASE_URL ?= postgresql://meetings:meetings@localhost:5433/meetings_test

.PHONY: up down test lint eval-retrieval eval-answers

up:            ## Build and start everything
	docker compose up -d --build

down:
	docker compose down

test:          ## Backend unit + integration tests, front end unit tests (needs `docker compose up -d db`)
	cd backend && TEST_DATABASE_URL=$(TEST_DATABASE_URL) uv run pytest -q
	cd frontend && npm test

lint:
	cd backend && uv run ruff format --check . && uv run ruff check .
	cd frontend && npm run lint && npm run typecheck

eval-retrieval: ## No API key needed
	cd backend && uv run python -m evals.retrieval_eval --api http://localhost:$(BACKEND_PORT)

eval-answers:  ## Needs ANTHROPIC_API_KEY or OPENAI_API_KEY in the environment and in the running backend
	cd backend && uv run python -m evals.answer_eval --api http://localhost:$(BACKEND_PORT)
