# 03 진동과 온도

> 목적: Fault Level에서 진동 심각도, 진동 신호, 온도를 만드는 식과 기본값, chunk 생성 방식을 정한다.
> 읽어야 할 때: `server/factory_simulator/vibration/`, dataset-pdm, 진동 관련 테스트. 발행 형식은 `AGREEMENTS.md` A-03.

## 1. 인과와 진동 심각도

```text
Fault Level f (0~10) ──▶ 심각도 s = (f / 10)^γ ──┬─▶ 결함 성분 진폭(Unbalance, 베어링 임펄스, 고조파 증가)
                                                  └─▶ 불량 확률 p(s)  (04-products.md 3절)
```

- `s(f) = (f / 10)^γ`, `γ = vibration.severity_exponent` 기본 1.3. `s`는 결함 성분 진폭을 0~1로 정규화한 값과 같다(초안 4.3절의 `A(f)` 정규화).
- `s`는 신호를 분석해서 구하지 않는다(PdM 기능 중복 방지).

| f | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| s(소수 4자리) | 0.0000 | 0.0501 | 0.1234 | 0.2091 | 0.3039 | 0.4061 | 0.5148 | 0.6290 | 0.7482 | 0.8720 | 1.0000 |

## 2. 신호 모델

기호: 샘플링 `fs`, 절대 샘플 번호 `n`(생성기 시작부터), 회전 속도 `rpm`(chunk 안에서 일정), `fr = rpm / 60`, 축 `a ∈ {x, y, z}`.

**회전각** `θ[n]`(rad)은 rpm이 바뀌어도 연속인 누적각이다. 생성기는 `(n_b, θ_b, fr_b)`를 가지고 `θ[n] = θ_b + 2π·fr_b·(n − n_b)/fs`로 계산한다. chunk 시작에서 rpm이 바뀌면 그 시점의 θ로 `(n_b, θ_b)`를 갱신한다.

**베어링 결함 주파수**(`d/D`: 볼 지름/피치 지름, `φ`: 접촉각, `N_b`: 볼 수):
- `BPFO = (N_b·fr/2)·(1 − (d/D)·cos φ)`, `BPFI = (N_b·fr/2)·(1 + (d/D)·cos φ)`
- 회전당 통과 수 `r_o = BPFO/fr`, `r_i = BPFI/fr`(기본 3.5847, 5.4153)

**축별 가속도**(g):

```text
v_a[n] = R_a[n] + P_a[n] + σ_n · ξ_a[n]

R_a[n] = G_a · Σ_{h=1..3} A_h(s) · sin(h·(θ[n] + ψ_a) + ϕ_h)   (rpm > 0),   R_a[n] = 0   (rpm = 0)
A_1(s) = B_1 + U_max·s                                                # 1X + Unbalance
A_h(s) = B_h · (1 + g_h·s)   (h = 2, 3)                               # 고조파 증가

P_a[n] = H_a · Σ_k c_k · e^{−τ_k/τ_d} · sin(2π·f_res·τ_k),  0 ≤ τ_k < 5·τ_d, τ_k = n/fs − t_k   # rpm = 0이면 새 임펄스 없음
```

- 외륜 임펄스: 누적 통과 위상 `φ_o[n] = r_o·θ[n]/(2π)`가 정수 `k`를 지나는 시각 `t_k^o`에 발생. 크기 `c_k = w_o·I_max·s`.
- 내륜 임펄스: `φ_i[n] = r_i·θ[n]/(2π)`가 정수 `k`를 지나는 시각 `t_k^i`에 발생. 크기 `c_k = w_i·I_max·s·0.5·(1 + cos θ(t_k^i))`(하중 영역 1X 변조).
- 발생 시각 흔들림: `t_k ← t_k + j·(2u_k − 1)/(r·fr)`. `u_k = splitmix64(splitmix64(model_seed·2 + race) ^ k) / 2^64`, `race`는 외륜 0, 내륜 1. 순수 함수라 chunk 경계와 무관하다.
- `c_k`의 `s`는 그 임펄스가 발생한 chunk의 값이다. chunk 끝 근처(`t_k > chunk_end − 5·τ_d`)에서 시작한 임펄스는 생성기가 `(t_k, c_k)`를 기억해 다음 chunk에서 꼬리를 이어 그린다.
- 노이즈 `ξ_a[n]`: `numpy.random.default_rng([model_seed, 1]).standard_normal((N, 3))`를 chunk마다 순서대로 뽑는다(열 x, y, z).
- 결과를 `vibration.round_decimals`(4)자리로 반올림한다(발행·데이터셋 공통).

`splitmix64`(64비트 부호 없는 산술, `M = 2^64 − 1`):

```python
def splitmix64(x: int) -> int:
    x = (x + 0x9E3779B97F4A7C15) & M
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & M
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & M
    return x ^ (x >> 31)
```

`model_seed`: interactive는 설정 `seed`, dataset-pdm은 `08-dataset-pdm.md` 2절.

## 3. 기본 파라미터

| 설정 키 | 기본값 | 기호·의미 |
|---|---|---|
| `motor.sensor_id` | `motor01` | `AGREEMENTS.md` A-10 |
| `motor.rpm` | 1800 | 가동 회전 속도(fr 30 Hz) |
| `bearing.balls` | 9 | `N_b`(SKF 6205) |
| `bearing.ball_diameter_mm` | 7.94 | `d` |
| `bearing.pitch_diameter_mm` | 39.04 | `D` |
| `bearing.contact_angle_deg` | 0 | `φ` |
| `vibration.sample_rate_hz` | 10000 | `fs` |
| `vibration.chunk_s` | 0.1 | chunk 길이(`N = 1000`) |
| `vibration.severity_exponent` | 1.3 | `γ` |
| `vibration.harmonics_g` | [0.05, 0.02, 0.01] | `B_1, B_2, B_3` |
| `vibration.harmonic_growth` | [0.0, 1.0, 2.0] | `g_1`(쓰지 않음), `g_2`, `g_3` |
| `vibration.harmonic_phases_rad` | [0.0, 0.3, 1.1] | `ϕ_1..3` |
| `vibration.unbalance_max_g` | 0.40 | `U_max` |
| `vibration.impulse_max_g` | 3.0 | `I_max` |
| `vibration.impulse_outer_weight` | 1.0 | `w_o` |
| `vibration.impulse_inner_weight` | 0.5 | `w_i` |
| `vibration.impulse_jitter` | 0.01 | `j`(주기 대비) |
| `vibration.resonance_hz` | 3200 | `f_res` |
| `vibration.resonance_decay_s` | 0.0006 | `τ_d` |
| `vibration.noise_g` | 0.01 | `σ_n` |
| `vibration.axis_gain_rot` | {x: 1.0, y: 0.8, z: 0.3} | `G_a` |
| `vibration.axis_gain_imp` | {x: 0.6, y: 1.0, z: 0.2} | `H_a` |
| `vibration.axis_phase_rad` | {x: 0.0, y: 1.5708, z: 0.7854} | `ψ_a` |
| `vibration.round_decimals` | 4 | |
| `vibration.max_gap_s` | 1.0 | 5절 |

파생값(기본): BPFO 107.54 Hz, BPFI 162.46 Hz, FTF 11.95 Hz, 2×BSF 141.4 Hz. 설정 검증: `fs ≥ 2.5·f_res`, `chunk_s × fs`가 정수, `d < D`(위반하면 `vibration.sample_rate_hz`, `vibration.chunk_s`, `bearing.ball_diameter_mm` 키 경로로 오류). 필드 범위: `impulse_jitter`는 0 이상 0.5 미만(임펄스 순서가 바뀌지 않게), 세 항 목록은 길이 3, `motor.sensor_id`는 A-10 정규식.

## 4. 온도 모델

```text
T*(rpm, s) = T_amb + (rpm / motor.rpm) · (ΔT_run + ΔT_fault · s)
T_{k+1} = T_k + (T*(rpm_k, s_k) − T_k) · (1 − e^{−chunk_s / τ_T})
발행값 = round(T_k + σ_T · η_k, 2),  η_k ~ N(0,1) from default_rng([model_seed, 2])
```

| 설정 키 | 기본값 |
|---|---|
| `temperature.ambient_c` | 25.0 (`T_amb`) |
| `temperature.run_rise_c` | 12.0 (`ΔT_run`) |
| `temperature.fault_rise_c` | 18.0 (`ΔT_fault`) |
| `temperature.tau_s` | 60.0 (`τ_T`) |
| `temperature.noise_c` | 0.05 (`σ_T`) |

- 초기값 `T_0 = T*(기동 시 rpm, 기동 시 s)`. 기본이면 37.0 °C, Fault Level 10 가동 정상 상태는 55.0 °C.
- `T_k`는 k번째 chunk의 값이며 그 chunk를 만든 뒤 한 번 갱신한다.

## 5. 샘플 시계와 chunk 생성 루프

```text
N = fs × chunk_s                                  # 1000
t0 = wall_ns()를 밀리초로 내림, m0 = mono()          # 루프 시작 때 한 번
k = 0
snap = (state.motor_rpm, state.severity)          # chunk 0이 시작하는 순간의 상태
반복:
    sleep until m0 + (k + 1) × chunk_s            # chunk 구간이 끝날 때까지
    next_snap = (state.motor_rpm, state.severity) # 방금 시작한 다음 chunk의 상태
    k_done = floor((mono() − m0) / chunk_s) − 1   # 끝난 마지막 chunk 번호
    if (k_done − k) × chunk_s > max_gap_s:        # 호스트 잠자기 등
        WARNING 로그, k = k_done                  # 건너뛴다. 생성기는 skip_to(k × N)
        snap = next_snap                          # 건너뛴 구간의 시작 상태는 모르므로 현재 상태
    rpm, s = snap                                 # chunk 하나 동안 고정
    x, y, z = model.generate(n_start = k × N, n = N, rpm, s)
    temp = thermal.step(rpm, s)
    publish(timestamp = t0 + k × chunk_s, seq = k, rpm, temp, x, y, z)
    k += 1
    snap = next_snap
```

- **chunk는 그 구간이 시작하는 순간의 상태로 만든다**(`DECISIONS.md` D-36). 구간이 끝난 뒤 읽은 상태를 쓰면, 구간 도중의 Fault Level 변경이 그보다 이른 `timestamp`의 chunk에 들어가 as-of join(`AGREEMENTS.md` A-04)과 어긋난다. 그래서 상태 변경은 변경 시각 뒤에 시작하는 첫 chunk부터 반영된다(샘플 시각 기준 최대 0.1초 늦음). 밀린 chunk를 보충하는 동안에는 스냅숏이 조금 늦게 찍힐 수 있다.

- 벽시계를 샘플마다 읽지 않는다. `sleep(chunk_s)` 반복이 아니라 절대 목표 시각을 쓰므로 지연이 쌓이지 않는다.
- 밀렸지만 `max_gap_s` 이하면 기다리지 않고 연달아 만든다(보충).
- `skip_to(n)`: 회전각을 해석적으로 `n`까지 진행하고 기억한 임펄스 꼬리를 버린다. 노이즈 난수열은 이어서 뽑는다(빈 구간 뒤의 연속성은 요구하지 않는다).
- rpm이 0이면 R·P 항이 0이고 새 임펄스가 없다. 기억한 꼬리는 마저 그린다.
- 발행은 `Publisher.publish_sensor`를 부른다. MQTT가 끊겨 있으면 adapter가 버린다(`05-mqtt.md` 3절).

## 6. 구현 규칙

- `VibrationModel(params, model_seed)`는 상태(회전각 기준점, 임펄스 꼬리, 노이즈 난수기)를 가진 클래스이고 I/O가 없다. `generate(n_start, n, rpm, s) -> ndarray (n, 3) float64`(반올림 전), `skip_to(n)`.
- **chunk 불변성**: rpm·s가 일정하면 `generate(0, 2N)`과 `generate(0, N)` + `generate(N, N)`(새 인스턴스, 같은 seed)의 결과가 `atol 1e-9`로 같다. 노이즈도 포함한다.
- `ThermalModel(params, model_seed, rpm0, s0)`: `step(rpm, s) -> float`(발행값).
- 성능: chunk 하나(1,000 × 3) 생성이 맥북에서 5 ms 이하. numpy 벡터 연산으로 만들고 임펄스는 chunk당 수십 개라 반복문을 허용한다.
- `params`는 `ModelParams.from_config(config)`(3·4절 값의 불변 묶음)다. `model.py`는 설정 모듈을 import하지 않는다.
- 임펄스가 속하는 chunk: 흔들림을 더한 `t_k`가 `[n_start/fs, (n_start+n)/fs)`에 있는 chunk가 그 임펄스를 발생시킨다. 생성기는 race마다 다음 통과 번호 `k`를 기억해 각 `k`를 한 번만 발생시킨다. 처음(또는 `skip_to` 뒤) 시작 번호는 `floor(φ(구간 시작) − 0.5) + 1`이다(흔들림이 주기의 0.5배 미만이라 그보다 앞선 통과는 이미 지났다. 설정 `impulse_jitter < 0.5`). `s = 0`이면 진폭이 0인 임펄스는 그리지 않고 번호만 진행한다.
- 루프의 시각 계산(목표 시각, `timestamp`, `k_done`)은 정수 ns로 한다(`t0 + k × chunk_s` = `t0 + k·N·10^9 // fs`). 부동소수 오차로 목표보다 먼저 깨거나 격자에서 벗어나지 않게 하기 위해서다. 목표 전에 깨면 남은 시간만큼 다시 잔다.
