.PHONY: install lint test start build deploy status experiments cleanup

install:
	python -m pip install -r requirements-dev.txt

lint:
	ruff check app tests
	ruff format --check app tests

test:
	pytest

start:
	./scripts/start-minikube.sh

build:
	./scripts/build.sh

deploy:
	./scripts/deploy.sh

status:
	./scripts/status.sh

experiments:
	@for script in scripts/experiments/0*.sh; do bash "$$script" || exit $$?; done

cleanup:
	./scripts/cleanup.sh
