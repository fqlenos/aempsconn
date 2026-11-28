POETRY ?= poetry
RUN := $(POETRY) run

.DEFAULT_GOAL := help

.PHONY: help install format config lint typecheck security test package-check check build e2e live

help: ## Show the available targets
	@awk 'BEGIN { FS = ":.*## " } /^[a-zA-Z0-9_-]+:.*## / { printf "  %-14s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

install: ## Install the package with the dev and security groups
	$(POETRY) install --with dev,security --no-interaction --no-ansi

format: ## Format the code and apply safe lint fixes
	$(RUN) ruff format src tests
	$(RUN) ruff check --fix src tests

config: ## Validate pyproject.toml and the lock file
	$(POETRY) check --strict --lock

lint: ## Check formatting and lint rules
	$(RUN) ruff format --check src tests
	$(RUN) ruff check src tests

typecheck: ## Run mypy in strict mode
	$(RUN) mypy

# The editable project itself is not on PyPI and cannot be audited, so pip-audit
# checks the pinned list of every other installed distribution.
security: ## Scan the source with Bandit and the dependencies with pip-audit
	$(RUN) bandit -c pyproject.toml -r src
	@reqs="$$(mktemp)"; \
	trap 'rm -f "$$reqs"' EXIT; \
	$(RUN) pip freeze --exclude-editable > "$$reqs" && \
	$(RUN) pip-audit --strict --no-deps --disable-pip -r "$$reqs" --progress-spinner off

test: ## Run unit and integration tests with coverage
	$(RUN) pytest tests/unit tests/integration --cov=aempsconn --cov-branch \
		--cov-report=term-missing --cov-fail-under=90

package-check: ## Build into a temporary directory and validate the distributions
	@tmp="$$(mktemp -d)"; \
	trap 'rm -rf "$$tmp"' EXIT; \
	$(POETRY) build --no-interaction --no-ansi --output "$$tmp" && \
	$(RUN) twine check --strict "$$tmp"/* && \
	$(RUN) check-wheel-contents "$$tmp"/*.whl

check: config lint typecheck security test package-check ## Run the complete validation gate

build: check ## Run the gate, then build the distributions into dist/
	$(POETRY) build --no-interaction --no-ansi

e2e: ## Run the end-to-end workflow tests
	$(RUN) pytest tests/e2e -m e2e

live: ## Run the smoke tests against the live CIMA API (network)
	$(RUN) pytest tests/live -m live
