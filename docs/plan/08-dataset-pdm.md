# 08 dataset-pdm 계획 (M3)

> 목적: SRV-7(dataset-pdm CLI)의 PLAN 정의와 단계 개요.
> 읽어야 할 때: SRV-7을 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/08-dataset-pdm.md`, `AGREEMENTS.md` A-13. server task 공통 규칙은 `02-server-core.md` 2절.

## 1. 요약

| task | 선행 | size | 내용 |
|---|---|---|---|
| SRV-7 | SRV-2 | S | `datasets/pdm.py`, `__main__ dataset-pdm`, 설정 `dataset_pdm`, manifest |

- 실제 선행은 SRV-2(진동 모델)뿐이지만 `server/**`를 SRV-3~6과 같이 쓰므로 그 task들과 동시에 돌리지 않는다. PLAN 순서는 SRV-6 뒤다(`README.md` 4절).
- 기본 구성(1,320초 분량)을 1분 안쪽에 만드는 것은 spec 08 1절의 목표다. acceptance로 두지 않고 PR 본문에 측정 시간을 적는다.

## 2. task

### SRV-7 dataset-pdm

```yaml
  - id: SRV-7
    milestone: M3
    type: feature
    title: dataset-pdm 모드
    why: PdM 학습용 진동 데이터셋을 runtime과 같은 코드·같은 chunk 경계로, 같은 seed면 바이트 단위로 같게 만든다 (AGREEMENTS A-13, spec 08, C-08)
    depends_on: [SRV-2]
    scope: [server/**, config/**, docs/spec/08-dataset-pdm.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: --levels 0,10 --seconds-per-level 2로 두 번 만든 모든 .npy와 manifest.json이 바이트 단위로 같다 (C-08)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_dataset_pdm.py::test_same_seed_identical_bytes"}
      - id: A2
        text: manifest가 A-13 필드를 갖고 sha256이 파일과 맞으며, 배열 shape (20000, 3)·(20,), dtype float32, 값이 소수 4자리로 양자화되어 있다. L10의 첫 1,000샘플이 같은 model_seed의 generate(0, 1000, 1800, 1.0)을 반올림한 값과 같다. 비어 있지 않은 --out이면 종료 코드 2다 (10 3.7절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_dataset_pdm.py server/tests/test_dataset_pdm.py::test_matches_runtime_model server/tests/test_dataset_pdm.py::test_nonempty_out_exit_2"}
      - id: A3
        text: 저장소 루트에서 CLI가 데이터셋을 만들고 manifest.json이 있으며, 같은 --out으로 다시 실행하면 종료 코드 2다 (08 1·4절)
        check:
          type: command
          run: |
            make venv >/dev/null || exit 1
            out="$(mktemp -d)/v1"
            server/.venv/bin/python -m factory_simulator dataset-pdm --out "$out" --levels 0,10 --seconds-per-level 1 && test -f "$out/manifest.json" && test -f "$out/segments/L10.vib.npy" || exit 1
            server/.venv/bin/python -m factory_simulator dataset-pdm --out "$out" --levels 0 --seconds-per-level 1
            test $? -eq 2
      - id: A4
        text: server 단위 테스트 전체가 통과한다
        check: {type: command, run: "make server-test"}
    size: S
```

단계 개요:
1. 설정 `dataset_pdm`(08 1절 표).
2. `datasets/pdm.py`: 구간 생성(2절 1~5번), sha256, manifest(A-13 키 순서), 실패 시 manifest 미작성, `generator.commit`(`GIT_COMMIT` → `git rev-parse HEAD` → `unknown`).
3. `__main__.py`: 인자 검증과 종료 코드(0·1·2). → A3
4. 테스트. → A1, A2
5. 기본 구성 한 번 실행해 시간과 크기를 PR 본문에 적는다(출력은 `pdm-data/` 또는 임시 폴더, commit하지 않음). `make server-test`. → A4

읽을 spec: 08 전체, 03 2절(`model_seed`), 02 8절(`config_sha256`), AGREEMENTS A-13, 10 3.7절.
