# Historical development targets retained when upgrading an assembled workspace.
.PHONY: build-ui init-dev
build-ui init-dev:
	python3 -B tempo/tools/local_development.py $@
