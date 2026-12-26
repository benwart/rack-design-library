.PHONY: help install lint test docs-build docs-serve check

SERVE_ADDR ?= 127.0.0.1:8005
UV ?= asdf exec uv
PRE_COMMIT ?= asdf exec pre-commit

help:
	@echo "Available targets:"
	@echo "  install     Sync Python environment with all dependency groups"
	@echo "  lint        Run pre-commit hooks across all files"
	@echo "  test        Run pytest suite"
	@echo "  docs-build  Build Zensical documentation site"
	@echo "  docs-serve  Serve Zensical documentation on $(SERVE_ADDR)"
	@echo "  check       Run lint, test, and docs-build"

install:
	$(UV) sync --all-groups

lint:
	$(PRE_COMMIT) run --all-files

test:
	$(UV) run --group dev pytest

docs-build:
	$(UV) run --group docs zensical build

docs-serve:
	$(UV) run --group docs zensical serve --dev-addr $(SERVE_ADDR)

check: lint test docs-build
