# 03 진동 계획 (M2)

> 목적: SRV-2(진동·온도 모델과 chunk 루프)의 PLAN 정의와 단계 개요.
> 읽어야 할 때: SRV-2를 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/03-vibration.md`. server task 공통 규칙은 `02-server-core.md` 2절.

## 1. 요약

| task | 선행 | size | 내용 |
|---|---|---|---|
| SRV-2 | SRV-1 | M | `vibration/model.py`(severity, 신호, 온도), `vibration/loop.py`(샘플 시계, 스냅숏, 건너뜀), 설정 `motor`·`bearing`·`vibration`·`temperature` |

`LineState`는 SRV-3에서 생긴다. 루프는 `(motor_rpm, severity)`를 읽는 객체를 받으므로 SRV-2의 테스트는 속성 두 개를 가진 가짜 상태를 쓰고, 앱 lifespan 연결은 SRV-3이 한다.

## 2. task

### SRV-2 진동과 온도

```yaml
  - id: SRV-2
    milestone: M2
    type: feature
    title: 진동·온도 모델과 chunk 생성 루프
    why: Fault Level에 따라 RMS·BPFO 포락 진폭이 단조 증가하는 합성 진동을 샘플 시계에 맞춰 만든다. interactive와 dataset-pdm이 같은 코드를 쓴다 (D-17, D-18, D-19, D-36, C-06, C-07)
    depends_on: [SRV-1]
    scope: [server/**, config/**, docs/spec/03-vibration.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 진동 모델 테스트 전체가 통과한다 (s(f) 표, 결정성, rpm 0, Kurtosis, 30·60 Hz 스펙트럼, 온도 55.0·25.0 ± 0.3 °C 등 10 3.2절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_vibration_model.py server/tests/test_vibration_model.py::test_severity_table"}
      - id: A2
        text: f = 0, 2, …, 10에서 x축 RMS와 y축 포락 스펙트럼의 BPFO 진폭이 순증가하고, BPFO 진폭이 f=10에서 20~300 Hz 중앙값의 10배 이상, f=0에서 3배 미만이다 (C-06)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_vibration_model.py::test_rms_increases_with_fault_level server/tests/test_vibration_model.py::test_bpfo_envelope_increases_with_fault_level"}
      - id: A3
        text: rpm·s가 일정하면 generate(0, 2000)과 generate(0, 1000) + generate(1000, 1000)(새 인스턴스)이 노이즈를 포함해 atol 1e-9로 같다 (03 6절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_vibration_model.py::test_chunk_invariance"}
      - id: A4
        text: chunk 하나(1,000 × 3) 생성이 100회 평균 5 ms 이하다
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_vibration_model.py::test_chunk_generation_under_5ms"}
      - id: A5
        text: 가짜 시계로 반복마다 0~5 ms 지연을 넣어 300초 동안 3,000 chunk, 모든 발행 시각이 timestamp + 0.1초 이상 + 0.2초 미만, seq 0~2999 연속, timestamp가 100 ms 격자다 (C-07)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_vibration_loop.py::test_publish_times_stay_on_sample_clock"}
      - id: A6
        text: 가짜 시계를 5초 건너뛰면 WARNING 한 번과 seq 50 증가, chunk 구간 도중 Fault Level 변경은 다음 chunk부터 반영된다 (D-17, D-36)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_vibration_loop.py::test_gap_skips_with_warning server/tests/test_vibration_loop.py::test_state_snapshot_at_chunk_start"}
      - id: A7
        text: fs < 2.5·f_res, chunk_s × fs가 정수가 아님, d ≥ D인 설정을 키 경로와 함께 거부한다 (03 3절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_config.py::test_vibration_constraints"}
      - id: A8
        text: server 단위 테스트 전체가 통과한다
        check: {type: command, run: "make server-test"}
    size: M
```

단계 개요:
1. 설정 4절 추가와 교차 검증(3절 끝). → A7
2. `model.py`: `severity(f)`, 회전각 기준점, 고조파·Unbalance, 임펄스(흔들림 `u_k`, 꼬리 기억), 노이즈 스트림, `skip_to`. → A1, A3
3. `ThermalModel`. → A1
4. 스펙트럼·포락 테스트(FFT는 테스트 안에서만). → A2
5. 성능 확인, 필요하면 벡터화. → A4
6. `loop.py`: 5절 의사 코드 그대로(절대 목표 시각, 스냅숏, `max_gap_s`). 발행 dict는 이 task에서 만드는 `mqtt/payloads.sensor()`(A-03, 순수 함수)로 만든다. Payload 형식 테스트 전체는 SRV-6. → A5, A6
7. `make server-test`. → A8

읽을 spec: 03 전체, 02 6·7절, 05 3·6절(`payloads.sensor`), AGREEMENTS A-03, 10 3.2절, D-17·D-18·D-19·D-36.

메모: 테스트 파라미터(±4σ, atol, 5 ms)는 spec 10 3.2절 값이다. 성능 기준을 못 맞추면 기준을 바꾸지 않고 멈춘다(`80-escalate.md` repeated-failure).
