# 교차 Component 약속

> 목적: 이 Component가 다른 Component·Shared와 주고받는 것(MQTT Topic과 Payload, Image Storage, Ground Truth, ID, PdM 데이터셋, integration 조건)을 정한다.
> 읽어야 할 때: MQTT 발행·구독, 이미지·Ground Truth 파일, `product_id`·`sensor_id`, dataset-pdm 출력, Docker 실행 조건을 구현하거나 바꿀 때. 다른 Component가 이 Component와 연동할 때.
> 지위: 책임자 결정(2026-09-25, `DECISIONS.md` D-04)으로 이 파일이 아래 항목의 **구현 기준**이다. `SHARED_CONFIG.json`의 `contract_ref`(null)를 대신한다. 다른 Component가 이 파일에 맞춘다.
> 참고한 Shared: `dltndn-personal-project/smart-factory-shared-repository` `main@c5f9def6cbcf59c6e0a61a24861d84204b14d590`의 `docs/ARCHITECTURE.md`, `docs/INTERFACES.md`, `docs/CONVENTIONS.md`(원격 Contents API로 읽음). 세 문서는 `6bcd2aad8e374a7e96f816051585a49cb5e30f86`과 같다(그 사이 변경은 `issues/`뿐). 아래 "Shared 현재"의 절 번호와 인용은 이 commit 기준이다.

각 항목의 형식: **결정**(구현 기준), **Shared 현재**, **바꿀 것**(Shared 문서 또는 Component가 고칠 내용), **맞출 Component**. Shared 반영과 다른 Component 통보는 `HUMAN.md` H-2다.

## 목록

| ID | 항목 | 맞출 Component |
|---|---|---|
| A-01 | Topic 이름, QoS, retain | Shared, factory-operations, predictive-maintenance, vision-inspection |
| A-02 | Payload 공통 규칙(인코딩, 이름, timestamp, 단위, 버전, 호환성) | Shared, 모든 Component |
| A-03 | Sensor Vibration (O1) | Shared, predictive-maintenance, factory-operations |
| A-04 | 센서 Payload의 `fault_level` 제외 (O2) | Shared, factory-operations |
| A-05 | 정지 중 센서 발행 (O5) | Shared, predictive-maintenance |
| A-06 | Product Created | Shared, vision-inspection, factory-operations |
| A-07 | Image Storage 배치와 제품 이미지 형식 (O12 일부) | Shared, integration, vision-inspection |
| A-08 | runtime Ground Truth 위치·형식 (O4) | Shared, vision-inspection, factory-operations, integration |
| A-09 | `product_id` 유일성과 production sequence (O3) | Shared, integration, factory-operations |
| A-10 | `sensor_id` 형식 (O8) | Shared |
| A-11 | Conveyor Control 명령 (O7) | Shared, factory-operations |
| A-12 | Line Status | Shared, factory-operations |
| A-13 | PdM 학습 진동 데이터셋 (O10) | Shared, predictive-maintenance |
| A-14 | PdM Inference 100 ms 측정 구간 (O11) | Shared, predictive-maintenance, integration |
| A-15 | Vision 학습·평가 이미지 (O12) | Shared, vision-inspection |
| A-16 | runtime 이미지와 Ground Truth의 Vision 활용 | vision-inspection (선택) |
| A-17 | integration 실행 조건 (O13) | integration |
| A-18 | Vision pass-through의 결함 정보 경로 | Shared, vision-inspection, integration, factory-operations |

## A-01 Topic 이름, QoS, retain

**결정**

| Interface | Topic | 방향 | QoS | retain |
|---|---|---|---|---|
| Sensor Vibration | `factory/sensor/<sensor_id>/vibration` (현재 `factory/sensor/motor01/vibration`) | 발행 | 0 | false |
| Product Created | `factory/product/created` | 발행 | 1 | false |
| Line Status | `factory/line/status` | 발행 | 1 | true |
| Conveyor Control | `factory/control/conveyor` | 구독 | 1 | 발행자는 false. 이 Component는 retained 메시지를 적용하지 않는다(A-11) |

- 접두사 `factory`는 설정(`mqtt.topic_prefix`)으로 바꿀 수 있지만 기본값을 쓴다. 나머지 경로는 고정이다.
- MQTT 3.1.1, client_id `factory-simulator`, clean session, keepalive 30초. 인증·TLS 없음(Shared 13절).
- 센서는 초당 10개·약 25 KB라 QoS 0이다. 유실은 허용한다(Shared 12절). 이벤트와 상태는 QoS 1이다. Line Status를 retain하여 늦게 구독한 Dashboard도 현재 상태를 바로 받는다.

**Shared 현재**: INTERFACES "Interface 후보" 표에 같은 Topic 이름이 후보로 있고 "Payload Schema는 미정", 모든 상태 "미정". QoS·retain 언급 없음.

**바꿀 것**: INTERFACES에서 네 Interface의 상태를 확정으로 바꾸고 위 표의 QoS·retain을 적는다.

**맞출 Component**: factory-operations(Line Status 구독 시 retain 처리, Conveyor Control을 retain false·QoS 1로 발행), predictive-maintenance(센서 QoS 0 전제), vision-inspection(Product Created QoS 1).

## A-02 Payload 공통 규칙

**결정**

- UTF-8 JSON 객체 하나. 필드 이름은 소문자 snake_case, Topic은 `/`로 구분한 소문자.
- 모든 Payload에 `schema_version`(정수)을 둔다. 이 문서의 모든 Payload는 `1`이다. 필드 삭제·이름 변경·의미 변경만 버전을 올린다. 선택 필드 추가는 버전을 올리지 않는다. **소비자는 모르는 필드를 무시한다.**
- timestamp: UTC ISO 8601, 밀리초 3자리 고정, `Z` 접미사. 정규식 `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$`. 밀리초 미만은 버린다(반올림하지 않음). 각 Payload의 timestamp 의미는 해당 항목에 적는다.
- 열거값은 대문자(`RUNNING`, `STOP`, `APPLIED`). 단, 결함 유형은 Vision 결과 예시와 같게 소문자(`scratch`, `dent`, `contamination`).
- 단위: 진동 가속도 g(표준 중력가속도 배수), 온도 °C, 회전 속도 rev/min, 길이 m, 이미지 좌표 px(왼쪽 위 원점, x 오른쪽, y 아래).
- 시계: 모든 timestamp는 이 Component가 실행되는 호스트의 시계(Docker Desktop VM의 UTC)로 만든다. 하위 Component는 값을 바꾸지 않는다(Shared 17절).
- 오류 표현: 이 Component는 잘못된 수신 메시지를 적용하지 않고 로그와 Line Status `last_command`(A-12)로 알린다. 오류 응답 Topic은 두지 않는다.

**Shared 현재**: CONVENTIONS "Timestamp: 소수점 이하 자릿수(밀리초 고정 여부): 미정", "Topic·Payload 필드 이름 규칙: 미정 (아키텍처 예시는 소문자 snake_case 필드, `/` 구분 소문자 topic)", "물리 단위(진동, 온도, bbox 좌표계): 미정", "오류 표현: 미정". 버전 필드 규칙 없음. INTERFACES "작성 항목"은 "이름과 계약 버전"을 요구한다.

**바꿀 것**: CONVENTIONS의 위 네 "미정"을 이 결정으로 채우고 `schema_version`·모르는 필드 무시 규칙을 추가한다.

**맞출 Component**: 모든 Component(자기 Payload에도 같은 규칙 적용 권장. 이 Component가 요구하는 것은 Conveyor Control의 형식뿐이다).

## A-03 Sensor Vibration

**결정**: 0.1초 chunk마다 3축 배열 하나를 발행한다. 샘플링 10 kHz.

```json
{
  "schema_version": 1,
  "sensor_id": "motor01",
  "timestamp": "2026-09-25T05:20:13.400Z",
  "seq": 1234,
  "sample_rate_hz": 10000,
  "rpm": 1800.0,
  "temperature": 37.42,
  "vibration_x": [0.0123, -0.0456, "… 1000개"],
  "vibration_y": [0.0101, 0.0022, "… 1000개"],
  "vibration_z": [-0.0031, 0.0007, "… 1000개"]
}
```

| 필드 | 형식 | 의미 |
|---|---|---|
| `sensor_id` | string | A-10 |
| `timestamp` | string | **첫 샘플**의 시각. i번째 샘플(0부터)의 시각은 `timestamp + i / sample_rate_hz` |
| `seq` | int ≥ 0 | 프로세스 기동 후 chunk 번호. 연속이면 1씩 증가. 빈 구간(호스트 잠자기 등)이 있으면 건너뛴 만큼 증가한다. 재기동하면 0부터 다시 시작한다(감소로 재기동을 알 수 있다) |
| `sample_rate_hz` | int | 10000 |
| `rpm` | number | 이 chunk 동안의 모터 회전 속도. 가동 1800.0, 정지 0.0. 실제 설비의 타코미터 값에 해당하며 Ground Truth가 아니다 |
| `temperature` | number | 이 chunk의 베어링 하우징 온도(°C) 한 값. 소수 2자리 |
| `vibration_x/y/z` | number[1000] | 가속도(g), 소수 4자리. x 수평 반경, y 수직 반경, z 축 방향 |

- 발행 시각은 chunk 구간이 끝난 뒤다(`timestamp` + 0.1초 + 생성 시간). 약 25 KB, 초당 10개.
- chunk 하나의 `rpm`과 진동 상태(Fault Level)는 그 chunk가 **시작하는 시각**(`timestamp`)의 라인 상태다. 구간 도중의 변경은 다음 chunk부터 반영된다.
- 분석 윈도우는 소비자가 정한다. BPFO(107.5 Hz)를 인접 고조파(90·120 Hz)와 나누려면 약 1 Hz 해상도, 즉 연속 10개 chunk(1초)를 이어 붙인 윈도우가 필요하다. 이어 붙일 때 `seq`가 1씩 증가하는지 확인한다.
- 설비 기본값(참고, 설정으로 바뀜): 1,800 RPM, 베어링 SKF 6205 형상(BPFO 107.5 Hz, BPFI 162.5 Hz, 2×BSF 141.4 Hz, FTF 12.0 Hz).

**Shared 현재**: ARCHITECTURE 4.1 "최소 데이터: timestamp, sensor_id, vibration_x, vibration_y, vibration_z, temperature, fault_level". 5.2 TimescaleDB "최소 데이터 구조"도 샘플 단위 같은 필드. 샘플링·전송 단위 없음.

**바꿀 것**: INTERFACES에 위 Schema를 적는다. ARCHITECTURE 4.1 최소 데이터를 chunk 형식과 `fault_level` 제외(A-04)로 고친다. 5.2절 최소 구조를 "chunk 단위 적재(배열 또는 샘플 전개는 Operations가 정함)"로 고친다.

**맞출 Component**
- predictive-maintenance: chunk 파싱, 윈도우 구성(연속 `seq` 이어 붙이기), `rpm = 0` chunk 처리(A-05).
- factory-operations: TimescaleDB 적재 형식. 권장은 chunk당 한 행(`timestamp`, `sensor_id`, `seq`, `rpm`, `temperature`, 세 축 `real[]`, 그리고 A-04의 `fault_level`)이다. 샘플마다 한 행이면 초당 10,000행이다. Dashboard "실시간 진동 데이터"는 chunk에서 그린다.

## A-04 센서 Payload의 `fault_level` 제외

**결정**: Sensor Vibration에 `fault_level`을 넣지 않는다. 현재 Fault Level은 Line Status(A-12)에만 있다. 시계열 적재에 `fault_level` 열이 필요하면 Operations가 각 chunk에 as-of join으로 붙인다.

- 규칙: chunk `timestamp` 이하의 `timestamp`를 가진 Line Status 중 가장 최근 것의 `fault_level`. 해당 Line Status가 없으면(구독 시작 직후 등) null.
- Fault Level이 바뀌면 Line Status가 즉시 발행되고, 새 값으로 만든 첫 chunk는 그 뒤에 시작해 0.1초 이상 늦게 발행된다(A-03). 그래서 보통 Line Status가 먼저 도착하지만 Topic 사이의 도착 순서는 보장되지 않는다. 늦게 온 Line Status로 이미 적재한 행을 고칠지는 Operations가 정한다.
- 오차: 변경 경계에서 최대 chunk 하나(0.1초)와 발행 지연(수 ms)이다. 평가·상관분석 용도로 충분하다.

**Shared 현재**: ARCHITECTURE 4.1 최소 데이터와 5.2절에 `fault_level` 포함. 같은 문서 8절은 PdM 입력에 Fault Level을 쓰지 않는다고 하고, INTERFACES는 "여기의 Fault Level은 Dashboard 표시와 평가용이며 AI 추론 입력이 아니다"(Line Status 설명)라고 한다.

**바꿀 것**: ARCHITECTURE 4.1·5.2에서 센서 데이터의 `fault_level`을 빼고 "Line Status에서 결합"으로 적는다.

**맞출 Component**: factory-operations(as-of join). predictive-maintenance는 원래 쓰지 않으므로 변경 없음.

## A-05 정지 중 센서 발행

**결정**: Conveyor가 `STOPPED`여도 센서 발행을 멈추지 않는다. 같은 주기로 `rpm: 0.0`과 센서 노이즈(표준편차 0.01 g)만 담긴 신호, 서서히 식는 온도를 보낸다. 소비자는 `rpm == 0` chunk를 설비 상태 판정에서 뺄 수 있다(모터가 서 있으면 베어링 결함이 진동으로 드러나지 않는다).

**Shared 현재**: 언급 없음.

**바꿀 것**: INTERFACES Sensor Vibration에 정지 중 동작을 적는다.

**맞출 Component**: predictive-maintenance(`rpm == 0` 처리 방침을 정한다. 권장: 판정을 보류하고 직전 상태를 유지).

## A-06 Product Created

**결정**

```json
{
  "schema_version": 1,
  "product_id": "P-00000113",
  "timestamp": "2026-09-25T05:20:13.425Z",
  "image_path": "products/P-00000113.jpg"
}
```

- `timestamp`: 이 Component가 제품 이미지를 받은 시각(검사 카메라 캡처 시각에 해당).
- 발행 전제: 이미지 파일이 최종 경로에 rename으로 완성되었고 Ground Truth 기록이 끝났다(A-07, A-08). 수신 시점에 파일은 완성되어 있다.
- 결함 여부·유형·위치, Fault Level은 넣지 않는다(Shared 8절).
- 시간 관계(Operations의 Time Lag 분석 참고): 불량 여부는 투입 시점의 진동 심각도로 정해진다. 기본 설정에서 투입 → 연마·세정 장비 통과 약 6.7초, 투입 → 캡처(`timestamp`) 약 13.3초다(벨트 0.15 m/s, 장비 1.0 m, 검사 지점 2.0 m).
- 순서·중복: 발행 순서는 캡처 순서다. 재전송·중복 제거는 없다(Shared 12절).

**Shared 현재**: ARCHITECTURE 3.3·4.3에 같은 세 필드의 예시(`"timestamp": "2026-09-09T05:20:13Z"`, 밀리초 없음). INTERFACES Image Reference에 발행 전제.

**바꿀 것**: INTERFACES에 Schema(`schema_version`, 밀리초 timestamp)와 timestamp 의미를 적는다.

**맞출 Component**: vision-inspection(파싱, 모르는 필드 무시), factory-operations(timestamp 의미와 시간 지연을 상관분석에 반영).

## A-07 Image Storage 배치와 제품 이미지 형식

**결정**

| 경로(루트 기준) | 기록 | 읽기 | 내용 |
|---|---|---|---|
| `products/P-XXXXXXXX.jpg` | factory-simulator | vision-inspection, factory-operations | 제품 이미지 |
| `products/.P-XXXXXXXX.jpg.tmp` | factory-simulator | 없음 | 기록 중 임시 파일. 소비자는 점으로 시작하는 파일을 무시한다 |
| `ground_truth/products.jsonl` | factory-simulator | 평가·검증 목적만(A-08). 예외: Vision pass-through(A-18) | runtime Ground Truth |
| `gradcam/` | vision-inspection | factory-operations | 변경 없음 |
| `training/`, `evaluation/` | vision-inspection(필요하면) | vision-inspection | factory-simulator는 쓰지 않는다(A-15) |

- 이 Component는 루트를 `IMAGE_ROOT`(컨테이너 기본 `/data`)로 받고, 없으면 `products/`, `ground_truth/`를 만든다.
- 쓰기 규칙: 같은 디렉터리의 임시 이름에 끝까지 쓰고 닫은 뒤 `rename`한다. 최종 파일이 이미 있으면 덮어쓰지 않고 거부한다. fsync 없음. 한 번 발행한 파일은 바꾸거나 지우지 않는다(삭제 정책 없음, INTERFACES 유지 기간).
- 제품 이미지: JPEG(baseline, sRGB), 640 × 640 px, 품질 0.92. 검사 카메라가 칩 바로 위에서 아래를 본 원근 이미지다. 칩 윗면 높이에서 가로·세로 약 0.16 m를 담고, 이미지 오른쪽이 벨트 진행 방향이다. 한 이미지에 칩 하나가 중앙 근처에 있다(칩 긴 변이 폭의 약 69%). 주석·표시는 없다. 결함은 칩 윗면에만 있다.

**Shared 현재**: INTERFACES Image Reference 표: `products/` 기록 factory-simulator, "`training/`, `evaluation/` | factory-simulator | vision-inspection (학습·평가)". ARCHITECTURE 5.4 `/data/` 아래 `products/`, `training/`, `gradcam/`, `evaluation/`. CONVENTIONS 같은 네 디렉터리. 이미지 형식 언급 없음.

**바꿀 것**: INTERFACES 표와 ARCHITECTURE 5.4, CONVENTIONS의 디렉터리 목록에 `ground_truth/`를 추가하고 `training/`·`evaluation/`의 기록 주체를 바꾼다. 이미지 형식을 Product Created에 적는다.

**맞출 Component**: integration(볼륨 정의, A-17), vision-inspection(이미지 형식 전제, 점 파일 무시).

## A-08 runtime Ground Truth

**결정**: `ground_truth/products.jsonl`(Image Storage)에 Product Created를 발행한 제품마다 한 줄을 추가한다. 발행하지 않은 제품(만료, 저장 실패)은 기록하지 않는다. 한 줄은 `\n`으로 끝난다. 읽는 쪽은 `\n`으로 끝나지 않은 마지막 줄을 무시한다(기록 중일 수 있다). 기록자는 이 Component 하나다. 재기동해도 같은 파일에 이어 쓴다.

```json
{"schema_version":1,"product_id":"P-00000113","timestamp":"2026-09-25T05:20:13.425Z","image_path":"products/P-00000113.jpg","image_size":[640,640],"spawned_at":"2026-09-25T05:20:00.101Z","fault_level":8,"severity":0.7482,"defect_probability":0.3447,"defect":true,"defect_type":"scratch","bbox":[250,301,330,352],"defect_params":{"type":"scratch","center_m":[0.012,-0.008],"length_m":0.04,"angle_deg":35.0,"width_m":0.0009},"render_seed":123456789}
```

| 필드 | 형식 | 의미 |
|---|---|---|
| `timestamp`, `image_path` | | Product Created와 같은 값 |
| `image_size` | [int, int] | [폭, 높이] px |
| `spawned_at` | string | 투입(불량 결정) 시각 |
| `fault_level` | int | 투입 시점 Fault Level |
| `severity` | number | 투입 시점 진동 심각도 `s`(0~1, 소수 4자리) |
| `defect_probability` | number | 투입 시점 불량 확률(소수 4자리) |
| `defect` | bool | 실제 불량 여부 |
| `defect_type` | string\|null | `scratch`, `dent`, `contamination`. 양품은 null |
| `bbox` | [int×4]\|null | 이미지 안 결함 영역 `[x_min, y_min, x_max, y_max]` px. Vision 결과의 `bbox`와 같은 표기. 양품은 null |
| `defect_params` | object\|null | 칩 로컬 좌표의 결함 형상(`04-products.md` 4절). 디버깅용 |
| `render_seed` | int | 렌더링 변화용 seed |

- 용도: Vision의 평가(mAP)·학습 데이터 구성, Operations의 평가, integration의 검증, 디버깅(Shared 3.4, 17절 "Evaluation Only"). **AI 추론 입력으로 읽지 않는다.** 예외: Vision AI 판정이 범위 밖인 동안 vision-inspection의 pass-through가 결함 정보를 읽는다(A-18). 이 파일은 MQTT로 전달하지 않는다.
- 파일 하나에 계속 쌓인다(시연 5분에 150줄, 약 60 KB).

**Shared 현재**: ARCHITECTURE 8절 "Ground Truth는 Evaluation Dataset에서 별도로 관리한다". 위치·형식 없음.

**바꿀 것**: ARCHITECTURE 5.4·8절과 INTERFACES에 위치·형식·용도 제한을 적는다.

**맞출 Component**: vision-inspection(평가에 쓸 경우 읽기), factory-operations(평가에 쓸 경우), integration(Ground Truth가 MQTT Payload에 없는지 검사할 때 이 필드 목록을 기준으로 쓴다).

## A-09 `product_id` 유일성과 production sequence

**결정**
- 형식은 Shared 그대로 `^P-[0-9]{8}$`.
- 유일성 범위: **Image Storage 볼륨 하나의 수명**. 이 Component는 기동할 때 `products/P-*.jpg`의 최대 번호 다음부터 발급한다. 볼륨을 지우면 1부터 다시 시작하므로, integration은 볼륨과 데이터베이스를 함께 초기화한다.
- 번호는 투입 순서로 커진다. Product Created로 발행된 번호는 같은 볼륨에서 다시 쓰지 않는다.
- 발급했지만 발행하지 않은 번호(만료, 렌더러 교체, 저장 실패)는 건너뛰므로 발행된 번호 사이에 빈 번호가 있을 수 있다. 재기동 전에 발급만 된 번호는 재기동 뒤 다시 발급될 수 있다(외부에 나간 적이 없으므로 충돌하지 않는다).
- production sequence는 `product_id`의 숫자 부분이다. 별도 필드를 두지 않는다.

**Shared 현재**: CONVENTIONS ID 표: `product_id` "유일성 범위: 미정", production sequence "미정 / 미정 / 미정".

**바꿀 것**: CONVENTIONS ID 표를 위 결정으로 채운다.

**맞출 Component**: integration(초기화 절차), factory-operations(빈 번호 허용, production sequence 해석).

## A-10 `sensor_id` 형식

**결정**: 정규식 `^[a-z][a-z0-9_]{0,31}$`, 시스템 안에서 유일하다. Topic 경로와 Payload에 같은 값을 쓴다. 이 Component는 하나(`motor01`, 설정 `motor.sensor_id`)를 발행한다.

**Shared 현재**: CONVENTIONS `sensor_id` "형식·유일성 범위: 미정", 예 `motor01`.

**바꿀 것**: CONVENTIONS에 형식을 적는다.

**맞출 Component**: 없음(Shared 문서만).

## A-11 Conveyor Control

**결정**: 명령은 `START`와 `STOP` 두 가지다.

```json
{
  "schema_version": 1,
  "command": "STOP",
  "command_id": "9f1c2e7a-4b1d-4e0a-9a51-0f3b2c7d8e11",
  "timestamp": "2026-09-25T05:21:00.012Z",
  "reason": "INTERLOCK_CRITICAL"
}
```

| 필드 | 필수 | 형식 |
|---|---|---|
| `schema_version` | 예 | 1 |
| `command` | 예 | `START` \| `STOP` |
| `command_id` | 예 | 1~64자 문자열. 발행자가 정한다(UUID 권장). Line Status로 결과를 확인할 때 쓴다 |
| `timestamp` | 예 | 명령 발행 시각. A-02 형식을 권장하고, 이 Component는 소수 0~6자리의 `Z` 형식도 받는다 |
| `reason` | 아니오 | 200자 이하 문자열. 기록용 |

- 처리: 받은 즉시 적용한다. 정지 여부를 판단하지 않는다(Shared 4.4, 17절). `STOP`은 모터 0 RPM, 투입 중지, 칩 이동 정지. `START`는 이어서 가동한다. 이미 그 상태면 `NO_CHANGE`.
- 결과는 Line Status의 `last_command`(A-12)에 `APPLIED`, `NO_CHANGE`, `REJECTED`로 나타나고 Line Status가 즉시 발행된다. 별도 응답 Topic은 없다.
- 거부: JSON이 아니거나 필수 필드가 없거나 값이 틀리면 적용하지 않고 `REJECTED`와 `error`를 남긴다. **retained 메시지는 적용하지 않고** `REJECTED`(`error: "retained_ignored"`)로 남긴다. 재기동 시 오래된 명령이 다시 적용되지 않게 하기 위해서다.
- 기동 시 상태는 항상 `RUNNING`이다(설정 `line.initial_conveyor`). 이전 실행의 STOP은 이어지지 않는다.
- 이 Component는 같은 처리기를 로컬 HTTP(`POST /api/conveyor`)로도 연다. 이때 `source`가 `local`이다.

**Shared 현재**: INTERFACES 후보 표에 Topic만. ARCHITECTURE 7.3 "STOP Command", 16절 "Conveyor Start / Stop Control".

**바꿀 것**: INTERFACES에 Schema와 처리 규칙을 적는다.

**맞출 Component**: factory-operations(Interlock STOP과 운영자 START를 이 형식으로 발행, retain false, 결과는 Line Status `last_command.command_id`로 확인).

## A-12 Line Status

**결정**: 상태가 바뀌면 즉시, 그리고 1초마다(설정 `line.status_period_s`) 발행한다. QoS 1, retain.

```json
{
  "schema_version": 1,
  "online": true,
  "timestamp": "2026-09-25T05:21:00.020Z",
  "conveyor": "STOPPED",
  "fault_level": 8,
  "motor_rpm": 0.0,
  "sensor_id": "motor01",
  "production_active": false,
  "products": {"spawned": 120, "created": 113, "expired": 0, "in_flight": 7, "last_product_id": "P-00000113"},
  "last_command": {
    "command": "STOP",
    "command_id": "9f1c2e7a-4b1d-4e0a-9a51-0f3b2c7d8e11",
    "source": "mqtt",
    "received_at": "2026-09-25T05:21:00.015Z",
    "result": "APPLIED",
    "reason": "INTERLOCK_CRITICAL",
    "error": null
  }
}
```

| 필드 | 형식 | 의미 |
|---|---|---|
| `online` | bool | 정상 발행은 true. 연결이 비정상으로 끊기면 broker가 LWT `{"schema_version":1,"online":false}`를 retain으로 대신 발행한다. 정상 종료할 때도 같은 메시지를 발행한다. `online: false` 메시지에는 다른 필드가 없다 |
| `timestamp` | string | 발행 시각 |
| `conveyor` | string | `RUNNING` \| `STOPPED` |
| `fault_level` | int | 현재 Fault Level(0~10). Dashboard 표시와 평가용이며 AI 추론 입력이 아니다 |
| `motor_rpm` | number | 현재 모터 회전 속도 |
| `sensor_id` | string | 이 라인 모터의 센서 |
| `production_active` | bool | 칩을 투입하고 있는지. `RUNNING`이어도 브라우저 렌더러가 없거나 숨겨져 있으면 false |
| `products.*` | int, string\|null | 프로세스 기동 후 누계. `created`는 Product Created 발행 수 |
| `last_command` | object\|null | 마지막으로 받은 제어 명령과 결과. 기동 후 없으면 null. `result`: `APPLIED` \| `NO_CHANGE` \| `REJECTED`. `source`: `mqtt` \| `local`. 거부된 명령은 알 수 없는 필드를 null로 둔다 |

즉시 발행 조건: `conveyor`, `fault_level`, `production_active`, `last_command`가 바뀔 때, MQTT 연결 직후.

**Shared 현재**: INTERFACES "Line Status는 4.4절 Data Integration의 설비·생산 상태(Conveyor 동작/정지, 현재 Fault Level, 생산 진행)를 전달하고, Conveyor Control 명령의 결과 확인에도 쓴다." Schema 없음. ARCHITECTURE 5.1 Topic 구조 그림에 `line/`이 없다.

**바꿀 것**: INTERFACES에 Schema와 발행 조건을 적고 ARCHITECTURE 5.1 그림에 `line/status`를 추가한다.

**맞출 Component**: factory-operations(Dashboard의 Conveyor Status·Current Fault Level, Control History의 결과 확인, A-04 as-of join, `online: false` 처리).

## A-13 PdM 학습 진동 데이터셋

**결정**: 이 Component의 dataset-pdm 모드가 만든다(`08-dataset-pdm.md`). 형식:

```text
<출력 폴더>/
├─ manifest.json
└─ segments/
   ├─ L00.vib.npy      # float32, shape (n, 3), 열 순서 x, y, z, 단위 g, 소수 4자리로 양자화
   ├─ L00.temp.npy     # float32, shape (n / 1000,), chunk(0.1초)당 온도 °C
   ├─ L01.vib.npy
   └─ …
```

```json
{
  "schema_version": 1,
  "kind": "factory-simulator/pdm-dataset",
  "generator": {"component": "factory-simulator", "commit": "<40자리 SHA 또는 unknown>", "config_sha256": "<병합한 설정의 sha256>"},
  "seed": 20260925,
  "sensor_id": "motor01",
  "sample_rate_hz": 10000,
  "chunk_samples": 1000,
  "units": {"vibration": "g", "temperature": "degC", "rpm": "rev/min"},
  "start_timestamp": "2026-01-01T00:00:00.000Z",
  "segments": [
    {
      "name": "L00",
      "fault_level": 0,
      "severity": 0.0,
      "rpm": 1800.0,
      "n_samples": 1200000,
      "vibration_file": "segments/L00.vib.npy",
      "temperature_file": "segments/L00.temp.npy",
      "sha256": {"vibration": "…", "temperature": "…"}
    }
  ]
}
```

- 라벨은 구간 단위 `fault_level`과 `severity`다. Equipment State(`NORMAL`~`CRITICAL`)로의 대응과 윈도우 분할은 PdM이 정한다.
- 신호는 runtime과 같은 코드·같은 chunk 경계로 만들고, runtime JSON과 같은 소수 4자리로 양자화한다. 온도는 구간마다 그 수준의 정상 상태 온도에서 시작한다(runtime은 Fault Level 변경 뒤 약 60초에 걸쳐 따라간다).
- 기본 구성: Fault Level 0~10 각 120초, 1,800 RPM. 약 158 MB.
- 결정성: 같은 commit, 같은 설정, 같은 seed면 `.npy` 파일이 바이트 단위로 같다.
- 전달: PdM은 파일을 받지 않고 **직접 생성할 수 있다**. `docker run --rm -v "$PWD/pdm-data:/out" <factory-simulator 이미지> dataset-pdm --out /out/<이름>`(`09-runtime.md` 5절). 책임자가 만든 폴더를 넘겨도 된다. 데이터셋은 Image Storage에 두지 않는다(runtime 볼륨과 수명이 다르다).

**Shared 현재**: 언급 없음. ARCHITECTURE 5.4 Image Storage에 진동 데이터 디렉터리가 없다. 4.1은 학습 데이터 생성 책임을 적지 않는다(이 Component 소유는 ARCHITECTURE 초안 2절 결정).

**바꿀 것**: INTERFACES에 데이터셋 Interface(형식, 생성 명령, 결정성)를 추가하고 ARCHITECTURE 4.1 Responsibilities에 "PdM 학습 진동 데이터 생성"을 추가한다.

**맞출 Component**: predictive-maintenance(데이터 로더, 라벨 대응, 재생성 명령).

## A-14 PdM Inference 100 ms 측정 구간

**결정**: PdM이 **분석 윈도우의 마지막 Sensor Vibration 메시지를 받은 시각부터 그 윈도우의 PdM Result 발행 시각까지**를 잰다. 윈도우를 채우는 시간(1초 윈도우면 1초)과 chunk 발행 지연(약 0.1초)은 포함하지 않는다. 참고: chunk의 마지막 샘플은 `timestamp + 0.0999초`이고 발행은 그 직후다.

**Shared 현재**: ARCHITECTURE 2절 "PdM Inference `100ms 이내`". 측정 구간 없음.

**바꿀 것**: ARCHITECTURE 2절 또는 INTERFACES PdM Result에 측정 구간을 적는다.

**맞출 Component**: predictive-maintenance(측정), integration(통합 환경 측정 방법).

## A-15 Vision 학습·평가 이미지

**결정**: 이 Component는 Vision 학습·평가 전용 이미지를 만들지 않는다(ARCHITECTURE 초안 2절 확정). `training/`, `evaluation/`에 쓰지 않는다. Vision의 학습 데이터 출처는 vision-inspection이 정한다. 이 Component가 제공하는 것은 runtime 제품 이미지와 Ground Truth(A-16)뿐이다.

**Shared 현재**: ARCHITECTURE 4.1 "Vision Dataset Generation: Vision 모델 학습을 위한 이미지 생성 시 Domain Randomization을 적용한다", 16절 "Domain Randomization, Image Generation", INTERFACES 표 "`training/`, `evaluation/` | factory-simulator".

**바꿀 것**: ARCHITECTURE 4.1에서 Vision Dataset Generation을 빼거나 "runtime 이미지의 약한 Randomization"으로 줄이고, 17절 책임표와 INTERFACES 표를 고친다.

**맞출 Component**: vision-inspection(학습 데이터 출처 결정). 참고: Shared main에 vision-inspection이 게시한 Issue(I-1 범위 축소 제안, I-4 명확화 질문)가 있다. I-1 내용은 분석해 pass-through의 결함 정보 경로를 정했다(D-50, A-18). `90-shared.md` 절차의 공식 검토(`SHARED_ISSUE_STATUS.yaml` 기록)는 I-1·I-4 모두 아직 요청되지 않았다(`HUMAN.md` H-2).

## A-16 runtime 이미지와 Ground Truth의 Vision 활용

**결정**: Vision은 runtime 이미지(`products/`)와 `ground_truth/products.jsonl`의 `bbox`·`defect_type`을 묶어 오프라인 평가(mAP@0.5) 또는 학습 데이터로 쓸 수 있다. 수집을 빠르게 하려면 Fault Level을 높이고(10에서 불량 60%) 설정 `render.randomization.enabled: true`로 실행한다. 이 Component는 수집 속도(분당 30개)를 바꾸지 않는다(시간 가속 없음).

**Shared 현재**: 없음.

**바꿀 것**: 없음(선택 사항). Vision이 이 방법을 쓰면 INTERFACES에 Ground Truth 사용처로 적는다.

**맞출 Component**: vision-inspection(선택).

## A-17 integration 실행 조건

**결정**: 시스템 compose는 integration이 소유한다. 이 Component가 요구하는 조건:

```yaml
services:
  mosquitto:
    image: eclipse-mosquitto:2.1.2-alpine
    command: ["mosquitto", "-c", "/mosquitto-no-auth.conf"]
  factory-simulator:
    image: factory-simulator:<COMPOSITION.json에 고정한 commit>   # 저장소 루트 Dockerfile로 빌드
    environment:
      MQTT_URL: mqtt://mosquitto:1883
      IMAGE_ROOT: /data
    ports: ["127.0.0.1:8000:8000"]
    volumes: ["image-storage:/data"]
    depends_on: [mosquitto]
volumes:
  image-storage: {}      # Docker가 관리하는 일반 named volume
```

- Mosquitto는 `2.1.2-alpine`으로 고정한다(2.1부터 `max_packet_size` 기본 2 MB. 센서 메시지 약 25 KB로 충분하다). 익명 접속, 1883 포트.
- Image Storage는 일반 named volume이어야 한다. 호스트 폴더 bind mount(VirtioFS)는 쓰지 않는다(stat 갱신 지연, rename 원자성 추론 근거가 없음). 이 Component는 `/data`에 쓰기 권한으로, 다른 Component는 읽기 전용(`:ro`)으로 마운트한다. `gradcam/`을 쓰는 vision-inspection은 쓰기 권한이 필요하다.
- 컨테이너는 root로 실행한다(볼륨 소유권 문제 회피).
- 포트 8000은 맥북 브라우저가 접속하는 화면이다. 다른 Component가 이 HTTP API를 호출하지 않는다.
- 기동 확인: `GET http://factory-simulator:8000/healthz`가 200. Broker가 늦게 떠도 이 Component는 기동하고 재연결한다.
- 초기화: 볼륨과 데이터베이스를 함께 지운다(A-09).
- 제품 이미지는 사람이 브라우저로 화면을 열어 둔 동안에만 생긴다. 브라우저 없이 E2E를 돌리면 센서와 Line Status만 나온다. 제품 흐름까지 자동 검증하려면 `scripts/fake_renderer.py`(`10-verification.md` 3.6절)로 브라우저를 흉내 낸다.

**Shared 현재**: ARCHITECTURE 19.1 integration 담당 "Shared Infrastructure(5절) 실행 정의". CONVENTIONS "공통 실행 방식(Docker Compose 등): 미정".

**바꿀 것**: CONVENTIONS의 공통 실행 방식을 Docker Compose로 채운다.

**맞출 Component**: integration(compose 정의, Mosquitto 버전, 볼륨, 초기화 절차, 가짜 렌더러를 쓴 제품 흐름 검증).

## A-18 Vision pass-through의 결함 정보 경로

**결정**: Vision AI 판정이 현재 범위 밖인 동안(Shared I-1 채택), vision-inspection은 Product Created를 받으면 `ground_truth/products.jsonl`에서 같은 `product_id`의 줄을 읽어 결함 정보를 Vision Result에 옮길 수 있다(D-50). A-08 용도 제한의 유일한 예외다.

- 옮길 수 있는 필드: `defect`, `defect_type`, `bbox`(Vision Result `bbox`와 같은 표기). 나머지 필드는 옮기지 않는다.
- 판정 출처: Vision Result에 판정 출처가 Simulator의 Ground Truth임을 표시한다. 필드는 vision-inspection의 I-3이 정한다.
- 읽기 규칙은 A-08 그대로다: `\n`으로 끝나지 않은 마지막 줄은 무시하고 `product_id`로 찾는다. 이 Component는 그 줄을 쓴 뒤에만 Product Created를 발행하므로(A-06 발행 전제, D-37) 수신 시점에 줄이 있다. 줄이 없으면(일어나지 않아야 한다) Vision의 오류 정책으로 처리하고 추측하지 않는다.
- Image Storage는 Vision도 읽기 전용 마운트 그대로다(A-17).
- MQTT 입력 Payload(Sensor Vibration, Product Created)에는 여전히 Ground Truth를 싣지 않는다. integration의 검사 대상은 그대로다.
- Vision AI 판정이 돌아오면 이 예외는 끝나고 A-08의 평가 전용 제한이 다시 적용된다.

**Shared 현재**: `main@8b1efb06325f711814152f4867d86e4413b4a404` INTERFACES Ground Truth "AI 추론 입력으로 읽지 않는다", Image Reference 표 `ground_truth/products.jsonl` 읽기 "평가·검증 목적만". ARCHITECTURE 3.4·8절, CONVENTIONS Ground Truth도 같은 제한. I-1은 입력 경로를 I-2로 미뤘고, 이 commit의 `issues/index.json`에 I-2는 없다.

**바꿀 것**: INTERFACES Ground Truth 용도와 Image Reference 표, ARCHITECTURE 8절에 이 예외와 조건을 적는다. DOCUMENT_CHANGE 또는 vision-inspection의 I-2로 반영한다. 아직 게시하지 않았다(`HUMAN.md` H-2).

**맞출 Component**: vision-inspection(읽기 구현, 판정 출처 표시(I-3), 줄이 없을 때의 오류 정책), integration(Vision의 `ground_truth/` 읽기 전용 접근. Ground Truth 검사 대상 불변), factory-operations(Vision Result의 결함 값이 AI 판정이 아니라 Simulator Ground Truth 전달값임을 판정 출처로 구분).

## 12절(초안 미결) 대응

| 초안 ID | 해결 |
|---|---|
| O1 | A-03 |
| O2 | A-04 |
| O3 | A-09 |
| O4 | A-08 |
| O5 | A-05 |
| O7 | A-11, A-12 |
| O8 | A-10 |
| O10 | A-13 |
| O11 | A-14 |
| O12 | A-07, A-15, A-16 |
| O13 | A-17 |
