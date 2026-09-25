# 검증 진입점 (docs/spec/10-verification.md 2절). macOS 기본 GNU Make 3.81에서 동작한다.

VENV := server/.venv
VENV_PY := $(VENV)/bin/python
VENV_STAMP := $(VENV)/.installed

.PHONY: venv server-test

venv: $(VENV_STAMP)

# D-47: 저장소 루트에서 `python -m factory_simulator`가 동작하도록 site-packages에 server/ 경로 .pth를 둔다.
$(VENV_STAMP): server/requirements.txt server/requirements-dev.txt
	python3 -m venv $(VENV)
	$(VENV_PY) -m pip install -q --disable-pip-version-check -r server/requirements-dev.txt
	$(VENV_PY) -c "import os, sysconfig; open(os.path.join(sysconfig.get_paths()['purelib'], 'factory_simulator_server.pth'), 'w').write(os.path.abspath('server') + '\n')"
	touch $(VENV_STAMP)

server-test: venv
	$(VENV_PY) -m pytest -q -m "not docker" server/tests
