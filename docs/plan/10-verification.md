# 10 검증 계획

> 목적: `agent/config.yaml` verify 명령을 어느 task가 언제 넣는지, 그 비용, acceptance 명령이 쓰는 포트, 사람 task HUM-1·HUM-2의 PLAN 정의와 기록 방법.
> 읽어야 할 때: verify 명령을 추가하는 task(ASSET-5, SRV-1, SRV-6, WEB-1, RUN-2), 사람 task를 준비·기록할 때. 같이 읽을 spec: `docs/spec/10-verification.md`.

## 1. verify 명령 추가 순서

명령 문자열은 spec 10 4절 그대로다. 추가하는 task는 먼저 그 명령을 직접 실행해 통과를 확인하고, 추가한 뒤 `python3 agent/core/tools/validate.py --remote`를 실행한다(AGENTS.md 검사 절). 목록 끝에 붙인다.

| 순서(PLAN 순) | 추가하는 task | name | run | 추정 시간 |
|---|---|---|---|---|
| 기존 | BOOT-1 | `agent-files` | `python3 agent/core/tools/validate.py` | 5초 미만 |
| 1 | ASSET-5 | `assets` | spec 10 4절(check_glb 네 번) | 5초 미만 |
| 2 | SRV-1 | `server-unit` | `make server-test` | 1~2분(첫 실행 pip 설치 +1분) |
| 3 | SRV-6 | `server-docker` | `make server-docker-test` | 1~1.5분(broker 재시작 대기 포함) |
| 4 | WEB-1 | `web` | `make web-check` | 약 30초(첫 `npm ci` +1분) |
| 5 | RUN-2 | `smoke` | `make smoke` | 약 2분(첫 이미지 빌드는 수 분) |

- 추정 시간은 계획 시점의 어림이다. 실제 값은 각 task PR 본문에 적는다.
- `agent.py verify`는 task acceptance를 먼저, 그다음 verify 명령 전체를 돈다. 그래서 task마다 내는 공통 비용은 다음과 같다(PLAN 순서로 진행할 때).

| 구간 | 공통 verify | 공통 비용(추정) |
|---|---|---|
| ASSET-1~4 | agent-files | 수 초 |
| ASSET-5 | + assets | 수 초 |
| SRV-1~SRV-5 | + server-unit | 1~2분 |
| SRV-6~SRV-7 | + server-docker | 2~3.5분 |
| WEB-1~RUN-1 | + web | 2.5~4분 |
| RUN-2 뒤(FIX 포함) | + smoke | 4.5~6분 |

- `server-docker` 뒤로는 Docker Desktop이 켜져 있어야 모든 task가 끝난다(web만 고치는 task도). 꺼져 있으면 실패로 멈춘다(H-1).
- `budget.verify_attempts` 3, `check_timeout` 1800초는 바꾸지 않는다. smoke 첫 빌드도 1800초 안이다.
- 에셋의 Blender 재생성 비교는 느려서 공통 verify에 넣지 않는다(spec 10 4절). ASSET task의 A3만 한다.

## 2. acceptance 명령의 규칙

- 명령은 이 맥에서 비대화식으로 돈다: Docker 28, Node 23/npm 10, `python3` 3.12, `/opt/homebrew/bin/blender` 5.2.2, `curl`, `sips`, `/usr/bin/make`. uv·mosquitto·pytest는 호스트에 없다. pytest는 `server/.venv`로, MQTT 클라이언트는 컨테이너 안 `mosquitto_pub/sub`나 venv의 paho로 쓴다.
- `agent.py`는 명령을 `/bin/sh`로 실행한다. 여러 줄 명령은 각 줄의 실패를 `|| exit 1`이나 `&&`로 잇는다.
- 테스트 이름을 가리키는 acceptance는 그 이름의 테스트가 있어야 통과한다(D-42). 테스트 파일에 테스트를 더하는 것은 된다. 이름을 바꾸거나 기대값을 느슨하게 하면 acceptance를 약하게 바꾼 것이다(AGENTS.md 불변 규칙).
- 고정 포트와 compose 프로젝트(동시에 도는 검증끼리 겹치지 않게):

| 사용처 | HTTP | MQTT | compose 프로젝트 |
|---|---|---|---|
| SRV-1 A4 | 18080 | (없음, `mqtt://127.0.0.1:1`) | |
| RUN-2 A3 / A4 | 18081 / 18082 | (없음) | |
| RUN-1 A2·A3 | 18001 | 11884 | `fsim-run1` |
| smoke(RUN-2 A1, verify) | 18000 | 11883 | `fsim-smoke` |
| server-docker 테스트 | 앱은 테스트가 정함 | Docker가 임의 포트 할당(D-09) | |
| 개발·시연 | 8000 | 1883 | `factory-simulator` |

## 3. 사람 task

HUM-1·HUM-2는 `owner: human`이라 `agent.py start`가 고르지 않는다. 조율 agent가 RUN-2 merge 뒤 책임자에게 요청한다(`HUMAN.md`).

### HUM-1 맥북 브라우저 확인

```yaml
  - id: HUM-1
    milestone: M6
    type: chore
    title: 맥북 브라우저 확인 (M-01~M-14)
    why: 렌더링·결함 모양·bbox·탭 숨김·성능은 자동 검사로 확인할 수 없다. 에셋 외형 리뷰도 여기로 옮겼다 (C-11, D-03, spec HUMAN.md H-3)
    depends_on: [RUN-2]
    scope: [docs/reviews/HUM-1.md]
    owner: human
    acceptance:
      - id: M01
        text: 에셋 외형 (기존 ASSET-2~4 A4, ASSET-5 A2)
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-01. 결과는 docs/reviews/HUM-1.md"}
      - id: M02
        text: 첫 화면
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-02. 결과는 docs/reviews/HUM-1.md"}
      - id: M03
        text: 배치와 움직임
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-03. 결과는 docs/reviews/HUM-1.md"}
      - id: M04
        text: 칩 흐름
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-04. 결과는 docs/reviews/HUM-1.md"}
      - id: M05
        text: Fault Level
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-05. 결과는 docs/reviews/HUM-1.md"}
      - id: M06
        text: 결함
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-06. 결과는 docs/reviews/HUM-1.md"}
      - id: M07
        text: 제품 이미지
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-07. 결과는 docs/reviews/HUM-1.md"}
      - id: M08
        text: bbox
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-08. 결과는 docs/reviews/HUM-1.md"}
      - id: M09
        text: STOP/START
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-09. 결과는 docs/reviews/HUM-1.md"}
      - id: M10
        text: 탭 숨김
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-10. 결과는 docs/reviews/HUM-1.md"}
      - id: M11
        text: 창 가림
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-11. 결과는 docs/reviews/HUM-1.md"}
      - id: M12
        text: 재연결과 교체
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-12. 결과는 docs/reviews/HUM-1.md"}
      - id: M13
        text: Safari
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-13. 결과는 docs/reviews/HUM-1.md"}
      - id: M14
        text: 성능
        check: {type: manual, how: "docs/spec/10-verification.md 5절 M-14. 결과는 docs/reviews/HUM-1.md"}
    size: M
```

준비와 순서(항목 문장은 spec 10 5절이 원본, 여기서 반복하지 않는다):
1. 최신 main에서 `docker compose down -v && docker compose up -d --build`(product_id 1부터). Chrome으로 `http://localhost:8000`, 터미널에 `scripts/mqtt_watch.sh`.
2. M-01: `blender/renders/*.png`, `line.png`와 750 px 축소본(`01-assets.md` 4절), 그리고 브라우저 화면.
3. M-02~M-08: Fault Level 0에서 시작해 M-05에서 8·10으로. M-08은 `?debug=bbox`.
4. M-09(`scripts/conveyor.sh STOP`, 90초 뒤 START), M-10·M-11(탭·창), M-12(새 탭, 새로고침, `docker compose restart factory-simulator`).
5. M-13 Safari, M-14 `?debug=stats`와 Chrome 작업 관리자.
약 30분(spec HUMAN.md H-3).

### HUM-2 5분 시연 리허설

```yaml
  - id: HUM-2
    milestone: M6
    type: chore
    title: 5분 시연 리허설
    why: 실제 시연 전에 순서·시간 문제를 찾는다 (C-12, spec HUMAN.md H-4)
    depends_on: [HUM-1]
    scope: [docs/reviews/HUM-2.md]
    owner: human
    acceptance:
      - id: T1
        text: 시나리오를 5분 안에 끝까지 진행했다
        check: {type: manual, how: "docs/spec/00-overview.md 3절 시나리오, 판정은 docs/spec/10-verification.md 5절 HUM-2. 결과는 docs/reviews/HUM-2.md"}
      - id: T2
        text: 각 단계의 '보여 줄 것'이 모두 보였다
        check: {type: manual, how: "docs/spec/00-overview.md 3절 표의 단계별 '보여 줄 것'. 결과는 docs/reviews/HUM-2.md"}
      - id: T3
        text: 끝난 뒤 Line Status products.expired가 0이다
        check: {type: manual, how: "scripts/mqtt_watch.sh의 마지막 factory/line/status에서 products.expired 확인. 결과는 docs/reviews/HUM-2.md"}
    size: S
```

## 4. 사람 task 기록과 완료

D-45. `agent.py`는 사람 task를 시작·검증하지 않으므로 기록은 다음과 같이 한다.

1. 책임자가 확인한 결과를 `docs/reviews/HUM-<n>.md`에 쓰거나 채팅으로 알린다. 채팅이면 조율 agent가 받은 그대로 옮긴다(판정을 바꾸지 않는다).
   - 형식: 머리말(확인 날짜, 확인한 main commit SHA, 브라우저·macOS 버전), 표(ID | 결과 통과/실패 | 메모), 실패 항목의 재현 방법.
2. 조율 agent가 `agent/tasks/HUM-<n>.yaml`을 쓴다.
   - 모두 통과: `status: done`, `commit`(확인한 main SHA), `finished_at`, `checks`(모두 `pass`).
   - 일부 실패: `status: verifying`, 통과 항목 `pass`, 실패 항목 `pending`. 실패 항목마다 `FIX-<번호>` task를 PLAN에 추가한다(`00-overview.md` 4절).
3. 1·2를 한 PR로 올리고 `validate.py --remote` 통과 뒤 조율 agent가 merge한다(D-01).
4. FIX가 merge되면 책임자가 `pending` 항목만 다시 확인하고 2~3을 반복한다.

책임자의 실제 확인 없이 `pass`를 쓰지 않는다(AGENTS.md 불변 규칙: 검증 증거 없이 완료를 주장하지 않는다).
