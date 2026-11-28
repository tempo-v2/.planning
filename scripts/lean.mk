.PHONY: start start-dev
export TEMPO_SOURCE TEMPO_DB TEMPO_PORT

start:
	python3 -B .planning/scripts/manage_lean.py start

start-dev:
	python3 -B .planning/scripts/manage_lean.py start-dev
