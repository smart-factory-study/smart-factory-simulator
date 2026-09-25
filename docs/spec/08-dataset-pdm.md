# 08 dataset-pdm 모드

> 목적: PdM 학습 진동 데이터셋을 만드는 CLI, 생성 방식, 결정성을 정한다. 출력 형식은 `AGREEMENTS.md` A-13이 원본이다.
> 읽어야 할 때: `server/factory_simulator/datasets/`, dataset 관련 테스트.

## 1. CLI

```text
python -m factory_simulator dataset-pdm --out <폴더> [--levels 0,1,…,10] [--seconds-per-level 120] [--seed N]
```

| 인자 | 기본값(설정 키) | 규칙 |
|---|---|---|
| `--out` | 필수 | 없으면 만든다. 이미 있고 비어 있지 않으면 쓰지 않고 종료 코드 2 |
| `--levels` | `dataset_pdm.levels` [0, 1, …, 10] | 쉼표 구분 정수 0~10, 중복 불가 |
| `--seconds-per-level` | `dataset_pdm.seconds_per_level` 120 | `vibration.chunk_s`의 정수배 |
| `--seed` | 설정 `seed` | 부호 없는 64비트 정수 |

| 설정 키 | 기본값 |
|---|---|
| `dataset_pdm.levels` | [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10] |
| `dataset_pdm.seconds_per_level` | 120 |
| `dataset_pdm.start_timestamp` | `2026-01-01T00:00:00.000Z` |

- 설정은 `serve`와 같은 방식으로 읽는다(`02-server-core.md` 8절). MQTT에 연결하지 않고 HTTP를 열지 않는다. 브라우저가 필요 없다.
- 벽시계와 무관하게 최대 속도로 만든다. 기본 구성(1,320초 분량)은 맥북에서 1분 안쪽이 목표다.
- 진행 로그: 구간마다 INFO 한 줄. 끝나면 출력 폴더와 총 크기.
- 종료 코드: 0 성공, 2 인자·설정 오류, 1 그 밖의 실패. 실패하면 만들던 파일을 남기되 `manifest.json`은 쓰지 않는다(manifest가 있으면 완성본이다).

## 2. 생성

구간 하나(Fault Level `f`):

1. `model_seed = splitmix64(seed ^ (1000 + f))`(`03-vibration.md` 2절).
2. `s = s(f)`, `rpm = motor.rpm`. `VibrationModel(params, model_seed)`, `ThermalModel(params, model_seed, rpm, s)`.
3. chunk `N = fs × chunk_s` 단위로 `generate(k × N, N, rpm, s)`를 `seconds_per_level / chunk_s`번 반복한다. runtime 루프와 같은 경계다.
4. 결과를 `vibration.round_decimals`로 반올림하고 float32로 바꿔 `(n, 3)` 배열로 이어 붙인다. 온도는 chunk마다 `step(rpm, s)` 한 값.
5. `segments/L{f:02d}.vib.npy`, `segments/L{f:02d}.temp.npy`를 `numpy.save`로 쓴다(`allow_pickle=False`).

모든 구간을 쓴 뒤 각 파일의 sha256을 계산해 `manifest.json`을 쓴다(A-13 형식, `json.dumps(indent=2, ensure_ascii=False)`, 키 순서는 A-13 예시 순서).

- `generator.commit`: 환경 변수 `GIT_COMMIT`(Docker 빌드 인자로 넣는다), 없으면 `git rev-parse HEAD`, 그것도 실패하면 `unknown`.
- `generator.config_sha256`: `02-server-core.md` 8절.
- 구간의 `start_timestamp`는 manifest 최상위 값 하나다(구간마다 같은 가상 시각에서 시작한다). 샘플 시각이 필요하면 `start_timestamp + i / sample_rate_hz`.

## 3. 결정성

- 같은 코드, 같은 설정, 같은 seed면 `.npy` 파일이 바이트 단위로 같다. 구간 순서·`--levels` 구성과 무관하게 구간 하나의 내용은 `(seed, f, seconds_per_level)`로만 정해진다.
- `manifest.json`도 같은 commit이면 같다(생성 시각을 넣지 않는다).
- runtime과의 관계: 같은 `model_seed`·rpm·s로 runtime 루프를 돌리면 같은 값이 나온다(단, runtime의 `model_seed`는 설정 `seed` 그대로라 기본 실행과 데이터셋의 값 자체는 다르다).

## 4. 실행 방법

- 로컬: `server/.venv/bin/python -m factory_simulator dataset-pdm --out ./pdm-data/v1`.
- Docker: `09-runtime.md` 5절의 이미지로 `docker run --rm -v "$PWD/pdm-data:/out" factory-simulator:local dataset-pdm --out /out/v1`. 이미지의 entrypoint가 `python -m factory_simulator`이므로 인자만 준다.
- 출력 폴더(`pdm-data/`)는 commit하지 않는다(`.gitignore`).
