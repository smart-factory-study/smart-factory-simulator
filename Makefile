# 검증 진입점 (docs/spec/10-verification.md 2절). macOS 기본 GNU Make 3.81에서 동작한다.

VENV := server/.venv
VENV_PY := $(VENV)/bin/python
VENV_STAMP := $(VENV)/.installed
WEB_STAMP := web/node_modules/.installed

.PHONY: venv server-test server-docker-test web-install web-check web-build smoke

venv: $(VENV_STAMP)

# D-47: 저장소 루트에서 `python -m factory_simulator`가 동작하도록 site-packages에 server/ 경로 .pth를 둔다.
$(VENV_STAMP): server/requirements.txt server/requirements-dev.txt
	python3 -m venv $(VENV)
	$(VENV_PY) -m pip install -q --disable-pip-version-check -r server/requirements-dev.txt
	$(VENV_PY) -c "import os, sysconfig; open(os.path.join(sysconfig.get_paths()['purelib'], 'factory_simulator_server.pth'), 'w').write(os.path.abspath('server') + '\n')"
	touch $(VENV_STAMP)

server-test: venv
	$(VENV_PY) -m pytest -q -m "not docker" server/tests

server-docker-test: venv
	$(VENV_PY) -m pytest -q -m docker server/tests

web-install: $(WEB_STAMP)

$(WEB_STAMP): web/package-lock.json
	cd web && npm ci --no-audit --no-fund
	touch $(WEB_STAMP)

web-check: web-install
	cd web && npm run typecheck && npm test && npm run build

web-build: web-install
	cd web && npm run build

# compose 전체 자동 확인(spec 10 3.6절). Docker가 필요하고 프로젝트 fsim-smoke, 포트 18000·11883을 쓴다.
smoke: venv
	$(VENV_PY) scripts/smoke.py
