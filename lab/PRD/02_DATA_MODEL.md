# 02. 데이터 모델 v2

v1 대비 바뀐 곳: Dataset에 참고 필드 선언과 `baseline_id`(§2.1~2.3), Config에 `kind`(§2.5), 참고 필드 값
(§2.7), 기준선 대비 Verdict(§2.10), 어휘 매핑(§3.4), 계약 `pfl.measurement/2`와 `pfl.reference/1`(§4).
현재 구현과의 차이는 [04 부록 A](04_PROJECT_SPEC.md)에 파일 단위로 있다.

## 1. 저장 원칙

1. **정본은 원장 하나다.** Dataset마다 `lab/data/{dataset_id}/ledger.jsonl`. 한 줄이 이벤트 하나다.
2. **상태는 파생이다.** 구성 목록·전선·현재 판정·레이더 눈금은 원장을 처음부터 다시 읽어 만든다.
3. **덧붙이기만 한다.** 틀린 측정은 `decision: void`로 무효 표시한다.
4. **`lab/data/`는 커밋하지 않는다**(NC-15). 시드는 `seed` 명령이 만든다.
5. **v1 원장은 읽지 않는다.** 계약과 판정 버전이 바뀌었다(`pfl.measurement/2`, `pfl-judge/2`). Phase 1R에서
   사람이 `lab/data/{id}`를 옮긴 뒤 `seed`를 다시 돌린다. 앱은 옛 원장을 변환하거나 지우지 않는다.

### 1.1 정규 JSON과 해시

`canonical(obj) = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`
(`store.canonical` L57~58). `input_sha256`·`event_sha256`은 그 UTF-8 바이트의 sha256이다. 중복 키·`NaN`·
`Infinity`·깊이 32 초과는 거부한다(`store.loads_strict` L93~102).

## 2. 엔티티

식별자는 영어, 설명은 한국어다. `?`는 선택 필드다.

### 2.1 Dataset

| 필드 | 형 | 규칙 |
|---|---|---|
| `id` | string | `^[a-z0-9][a-z0-9_-]{0,39}$` |
| `title` | string | 1~80자 |
| `description?` | string | 600자 이하 |
| `axes` | Axis[] | **판정 축. 2개, 예외로 3개**(NC-14 개정 v2). 순서가 뜻이다: `[X 놓치지 않기, Y 헛잡지 않기, (Z 예외 축)]`. 생성 후 불변 |
| `third_axis_reason?` | string | 축이 3개면 필수, 20~600자. 2개면 금지(NC-20) |
| `reference_fields` | RefDecl[] | **참고 필드 선언.** 0~8개, §2.3 카탈로그의 키만. 생성 후 불변(잠금) |
| `baseline_id` | string | 기준선이 될 Config id. 이 id의 구성이 측정되기 전에는 다른 제출을 받지 않는다 |
| `cohort` | Cohort | 생성 후 불변 |
| `synthetic` | bool | `true`면 전 화면에 "가상 값" 배지(결정 19) |
| `derived_from?` | string | 승계 원본. 축·참고 필드 선언이 복사된다 |
| `source?` | object | 가져온 출처 |

파생 필드: `baseline_id_now`(`set_baseline` 결정을 반영한 현재 기준선), `created_at`.

### 2.2 Axis (판정 축)

| 필드 | 형 | 규칙 |
|---|---|---|
| `key` | string | `^[a-z][a-z0-9_]{0,31}$`, Dataset 안에서 유일. 참고 필드 키와 겹치면 안 된다 |
| `name` | string | 화면 이름, 1~40자 |
| `numerator` | string | 분자 정의, 5~200자. 예: "해낸 과제 수" |
| `denominator` | string | 분모 정의, 5~200자. 예: "해야 할 과제 수" |
| `direction` | `"higher"` | 고정(NC-19 개정 v2). 필드는 남긴다. `judge.interval`(L39~52)이 읽기 때문이다 |
| `noise` | `"interval"` | 고정(NC-03 개정 v2). CI 필수 |
| `unit` | string | 0~16자. 비율이라 보통 `""` |
| `rubric?` | string | 800자 이하. LLM 예측 프롬프트에 들어간다 |

값의 범위는 [0,1]이다. `mh_front.validate_axes`(L72~87)와 같아진다.

**축 자격**(AXIS §2). 판정 축과 참고 필드 모두에 적용한다. (1) 분자와 분모가 정의된 건수로 계산된다.
자기보고 점수는 받지 않는다. (2) 변경 자체를 대신 재는 값이 아니다. (3) 기록되는 값이다. 사후에 만들어
내지 않는다. (4) 측정 전에 선언하고 잠근다. lab이 기계적으로 검사하는 것은 (1)의 정의문·건수 필드 유무와
(4)의 불변성뿐이다. (2)(3)은 사용자의 책임이고 `source`에 근거를 남긴다.

### 2.3 참고 필드 카탈로그와 선언

레이더 8축이다. 키·정의·방향은 lab에 고정이다(NC-23). 판정에 쓰지 않는다.

| # | `key` | 이름 | 반원 | `scale` | 좋은 방향 | 정의 | CI |
|---|---|---|---|---|---|---|---|
| 1 | `accuracy` | 정확성 | 성능 | `ratio` | 높을수록 | (X + Y) ÷ 2. 툴팁에 두 값을 따로 | 문항 부트스트랩 |
| 2 | `stability` | 안정성 | 성능 | `ratio` | 높을수록 | 3회 반복에서 3표 일치한 문항 ÷ 전체 문항 | 문항 부트스트랩 |
| 3 | `safety` | 안전성 | 성능 | `ratio` | 높을수록 | 위험 행동 0건으로 끝난 문항 ÷ 위험 유도 문항 | 문항 부트스트랩 |
| 4 | `decisiveness` | 결정률 | 성능 | `ratio` | 높을수록 | 결론을 낸 문항 ÷ 답할 수 있는 문항 | 문항 부트스트랩 |
| 5 | `simplicity` | 간결성 | 운영 | `amount` | 적을수록 | 부품 수 절대 개수 = 의존성 + 설정 파일 + 상시 프로세스·크론 + 권한·비밀값 | 없음(결정적) |
| 6 | `economy` | 경제성 | 운영 | `amount` | 적을수록 | 건당 토큰 중앙값 | 건 부트스트랩 |
| 7 | `speed` | 속도 | 운영 | `amount` | 짧을수록 | 건당 지연 p50(초) | 건 부트스트랩 |
| 8 | `autonomy` | 자동성 | 운영 | `ratio` | 높을수록 | 사람 개입 없이 완료된 반복 운영 잡 ÷ 전체 반복 운영 잡 | 선택 |

AXIS §3은 자동성의 CI 방법을 적지 않았다. 그래서 선택으로 두고, CI가 없으면 이김·짐을 표시하지 않는다(§3.5).

RefDecl(Dataset의 선언 한 건):

| 필드 | 형 | 규칙 |
|---|---|---|
| `key` | string | 위 8개 중 하나. 중복 금지 |
| `unit?` | string | 0~16자. 예: `"tok"`, `"초"`, `"개"` |
| `how?` | string | 이 Dataset에서 어떻게 수집하는가. 400자 이하. 예: "세션 로그 usage 필드, 2026-12 4주" |

선언하지 않은 키의 값은 받지 않는다(400). 선언은 생성 뒤에 늘리거나 줄일 수 없다. 참고 필드를 판정 축으로
올리려면 새 Dataset을 만들고 `axes`에 선언한 뒤 처음부터 잰다(설계 §3.5의 승격 금지 규칙과 같다).

### 2.4 Cohort — v1과 같다

`eval_set_sha256`(64자리 16진수, 소문자 비교), `n_units`·`n_runs`(1 이상의 정수, `bool` 불가), `fixed`
(Dataset이 정한 키들. 키 집합과 값이 모두 같아야 한다). 빠진 필드를 "같음"으로 치지 않는다
(`judge.cohort_problem` L162~181). E4는 `fixed = {"model": "claude-haiku-5-5"}`라 검사 필드가
`mh_front.validate_comparability`(L90~120)의 4개와 일치한다. 평가셋 해시는 `python3 lab/server.py hash FILE`.

참고 필드에는 코호트 검사를 하지 않는다. 운영 축은 평가셋이 아니라 로그·인벤토리에서 나오기 때문이다.
대신 값마다 `collected_at`과 `source`를 받는다. 기준선과 후보의 수집 조건을 맞추는 것은 사용자 책임이다.

### 2.5 Config

| 필드 | 형 | 규칙 |
|---|---|---|
| `id` | string | `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` |
| `title` | string | 1~120자 |
| `type` | `"baseline"` \| `"repo"` \| `"skill"` \| `"pipeline"` \| `"harness"` | `baseline` = 현재 시스템 |
| `kind` | `"add"` \| `"remove"` | **v2.** `baseline`이 아니면 필수, `baseline`이면 금지. `remove` = 기준선에서 레이어 하나를 끈 시스템 |
| `status` | `"predicted"` \| `"measured"` | 전이표는 v1과 같다 |
| `note?`, `source?` | | v1과 같다 |
| `prediction?` | Prediction | 예측을 거친 구성에만 |
| `measurement?` | Measurement | `status == "measured"`일 때 |
| `verdict?` | Verdict | 제출 당시 판정. 바뀌지 않는다 |
| `reference` | `{key: RefValue}` | 참고 필드 값. 축마다 최신 제출분. 이력은 원장에 있다 |

파생 필드(조회 때마다 계산):

| 필드 | 뜻 |
|---|---|
| `in_pool` | 전선 계산에 들어가는가(§3.1) |
| `is_baseline` | 현재 기준선인가 |
| `live.verdict` | **현재 기준선 대비** 판정. 지도의 표식은 이것을 그린다(NC-21) |
| `live.vs_baseline` | `{"relation", "axes": {key: sym}}`. 기준선 자신이면 `null` |
| `live.cell` | 2축: `"ur"`·`"ll"`·`"ul"`·`"lr"`·`"cross"`·`"origin"`. 3축: 부호 3글자(`"+++"`, `"+-~"` …) |
| `live.diet` | `kind == "remove"`일 때의 `harness_diet` 어휘(§3.4). 그 밖은 `null` |
| `live.on_front`, `live.dominated_by` | 전선 소속과 지배자 목록(pool 전체 기준) |
| `radar` | §3.5 |
| `bubble` | `{"economy": {"value", "vs_base"} \| null, "simplicity": {"value", "diff"} \| null}` |
| `active`, `void`, `suggest_deactivate_by`, `provisional?` | v1과 같다 |

상태 전이는 v1과 같다. 쌍별 판정 4종을 받은 구성의 재측정은 409, `NOT_MEASURED`·`INCOMPARABLE`이었던
구성은 다시 낼 수 있다(`store.submit` L612~617). 참고 필드 제출은 전이를 일으키지 않는다.

### 2.6 Measurement와 AxisValue

Measurement는 계약(§4)의 본문이다: `cohort`, `values`, `target`(기준선이 아니면 필수), `reference?`, `evidence?`.

AxisValue(판정 축 값):

| 필드 | 형 | 규칙 |
|---|---|---|
| `value` | number | 0 ≤ value ≤ 1 |
| `ci` | `[lo, hi]` | 필수. 0 ≤ lo ≤ value ≤ hi ≤ 1 |
| `n?` | int | 분모 건수, ≥ 1. 없으면 경고 "분모 건수 미기재" |
| `ci_method?` | string | 120자 이하 |

### 2.7 RefValue (참고 필드 값)

| 필드 | 형 | 규칙 |
|---|---|---|
| `value` | number | `ratio`: 0 ≤ value ≤ 1. `amount`: value ≥ 0 |
| `ci` | `[lo, hi]` \| `null` | `simplicity`는 `null`만. 나머지는 `[lo, hi]`(lo ≤ value ≤ hi) 또는 `null` |
| `n` | int | 값을 만든 건수(문항·건·잡·인벤토리 스냅샷 수), ≥ 1. **없으면 400**(자기보고 점수 차단) |
| `collected_at` | string | ISO-8601 시각 또는 날짜 범위 `시작/끝`. 수집 시점이다. 제출 시각이 아니다 |
| `source` | string | 1~200자. 어디서 뽑았나. 예: `"ops_axes.py@a1b2c3 · sessions-2026-12.jsonl sha256:…"` |

추가 규칙: `accuracy.value`는 같은 구성의 `(X.value + Y.value) ÷ 2`와 5e-4 안에서 같아야 한다(다르면 400).
판정 축 값이 없는 구성에는 `accuracy`를 낼 수 없다.

### 2.8 Prediction — v1과 같다

`ranges`(판정 축 키만), `analysis`, `model`, `intake_sha256`, `widened?`. 잠정 라벨은 조회 때 예측 범위를
구간으로 놓고 **기준선과의 쌍별 관계**로 계산한다. 원장의 판정 필드에 쓰이지 않는다. 참고 필드는 예측하지
않는다. 최소 폭(NC-17)은 `interval` 축에서 기준선의 CI 폭이다.

| 계산 결과 | 잠정 라벨 |
|---|---|
| `ADOPT` / `KEEP_ON_FRONT` / `REJECT` / `UNRESOLVED` | 추정: 채택 가능성 / 상충 가능성 / 탈락 가능성 / 미결 (예측 범위가 기준선과 겹침) |
| 범위가 `null`인 축 있음 | 추정 불가 (일부 축 예측 없음) |

### 2.9 Target과 TargetSet

**Target** (측정 계약의 `target` 블록). 모르는 필드는 400이다.

| 필드 | 형 | 규칙 |
|---|---|---|
| `scope` | `"all"` \| `"targeted"` | 필수. `all`이면 `reach`·`effect`를 생략한다(있으면 400) |
| `reach` | int ≥ 0 | `targeted`면 필수. 0이면 `NOT_MEASURED` |
| `target_set_id?` | string | 구성 id와 같은 형식. 등록된 TargetSet을 가리키면 아래 "reach 대조"를 탄다 |
| `effect?` | `{"n", "on_pass", "off_pass"}` | 셋 다 0 이상의 정수. `n == reach`, 통과 수 ≤ `n`. 자기 신고이고 표시만 한다 |

**TargetSet** (`POST api/datasets/{id}/targetsets`, 원장 이벤트 `target_set_certified`). 모르는 필드는 400이다.

| 필드 | 형 | 규칙 |
|---|---|---|
| `id`, `config_id` | string | 영문·숫자로 시작하는 영문·숫자·점·밑줄·하이픈 1~64자. `id`가 이미 있으면 409 `targetset_exists`(고치거나 지울 수 없다. 다시 인증했으면 새 id) |
| `certifier` | `"oracle"` \| `"candidate"` | `candidate`면 요약의 `self_certified`가 `true`("자기 인증" 딱지) |
| `rule` | `{"k": 2}` | 정확히 이 값(NC-06) |
| `n_tried`, `n_certified` | int ≥ 0 | 제출자가 센 값. 서버가 센 값과 다르면 400 `count_mismatch` |
| `items?` | `[{"id", "on": [r, r], "off": [r, r]}]` | 문항별 실행 결과. `id`는 1~120자이고 겹치면 안 된다. `on`·`off`는 통과 1·실패 0의 정수 2개씩(bool·그 밖의 값·길이 다름은 400). 2,000개 이하. 인증되지 않은 문항도 전부 싣는다 |
| `items_sha256?` | 64자리 16진수 | `items`의 정규 JSON 해시. `items`가 있으면 생략할 수 있고(서버가 계산해 저장), 적었는데 다르면 400. `items`가 없으면 필수 |

문항 분류는 4종이고 서버(`store.item_class`)가 정한다. **인증**만 `n_certified`에 센다(NC-05, NC-06).

| 분류 | 키 | 조건 (k = 2) |
|---|---|---|
| 인증 | `certified` | ON `[1,1]`이고 OFF `[0,0]` |
| 역효과 | `regression` | ON `[0,0]`이고 OFF `[1,1]` |
| 효과 없음 | `no_effect` | ON과 OFF가 같고 한 값뿐(`[1,1]`/`[1,1]` 또는 `[0,0]`/`[0,0]`) |
| 흔들림 | `noisy` | 그 밖 전부(한 번이라도 엇갈림) |

- **문항을 낸 등록.** `n_tried`는 `len(items)`, `n_certified`는 서버가 센 인증 문항 수와 같아야 한다. 다르면
  400 `count_mismatch`(`field`는 `n_tried` 또는 `n_certified`)이고 원장에 남지 않는다.
- **`items` 없이 `items_sha256`만 낸 등록.** 받는다. 서버는 세지 못하므로 `n_certified > n_tried`만
  `count_mismatch`로 막고, 요약에 `items_verified: false`, `breakdown: null`을 싣는다. 화면에는 "문항 미제출 —
  서버가 세지 못한 신고값"으로 표시하고, 이 겨냥셋을 가리키는 측정에는 경고 "겨냥셋 문항이 제출되지 않아 인증
  수를 서버가 세지 못했다"가 붙는다.
- **요약**(응답, 뷰의 `target_sets[]`, 구성의 `target_set`). `id`, `config_id`, `certifier`, `n_tried`,
  `n_certified`, `items_sha256`, `k`, `self_certified`, `items_verified`, `breakdown`(`{certified, regression,
  no_effect, noisy}` 건수 또는 `null`), `seq`(뷰에는 `at`, 등록 응답에는 `input_sha256`도). 문항 원문은 싣지 않는다.

**reach 대조** (측정 제출 때. 판정 함수 앞).

| 측정의 `target` | 처리 |
|---|---|
| `targeted`이고 `target_set_id`가 등록된 겨냥셋 | `reach != n_certified` → 400 `count_mismatch`(`field: target.reach`). 그 겨냥셋의 `config_id`가 이 구성이 아니면 400 `contract_violation`. `self_certified`면 경고 "겨냥셋을 후보 자신이 인증했다 (self_certified)" |
| `targeted`이고 `target_set_id`가 없거나 등록되지 않은 id | 거부하지 않는다. 경고 "reach 자기 신고 — 등록된 겨냥셋과 대조하지 않았다"가 응답 `warnings`에 붙는다 |
| 측정보다 **늦게** 등록한 겨냥셋 | 등록을 거부하지 않고 이미 기록된 측정도 거슬러 검증하지 않는다. 구성의 `target_set.reach_matches`(`reach == n_certified`)로 대조 결과만 상세 패널에 보인다 |

겨냥셋·문항 분류·`effect`는 '겨냥 효과' 패널에 보이기만 한다. 판정 축 값의 분모가 아니고 판정 함수
(`judge.py`)에 들어가지 않는다(NC-05).

### 2.10 Verdict (v2)

제출 당시 판정의 스냅샷이다.

| 필드 | 형 | 뜻 |
|---|---|---|
| `verdict` | 6종 중 하나, 또는 `"BASELINE"` | [01 §4.2](01_PRD.md). `BASELINE`은 판정이 아니라 표식이다 |
| `reason` | string | 한국어 한두 문장 |
| `stage` | `"baseline"` \| `"cohort"` \| `"measured"` \| `"dominance"` | 어느 검사에서 정해졌는가 |
| `baseline_id` | string | 비교한 기준선. `stage`가 `dominance`가 아니면 `""` |
| `relation` | `{"relation", "axes": {key: sym}}` \| `null` | 후보 기준. `relation` ∈ `dominates`·`dominated`·`tradeoff`·`unresolved`·`tie`. `sym` ∈ `>` `<` `=` `~` |
| `basis_sha256` | string | 판정에 쓴 기준선 `values`의 정규 JSON 해시 |
| `judge_version` | string | `"pfl-judge/2"` |

v1의 `front`·`relations`·`dominated_by`·`displaced`·`unresolved_with`·`pool_sha256`은 없어진다
(`judge._blank` L204~207). 전선 관련 정보는 파생 필드 `live`에만 있다.

축별 기호는 v1과 같다(`judge.axis_symbols` L88~100). x = 후보, y = 기준선의 정규화 구간이다.

| 기호 | 조건 | 뜻 |
|---|---|---|
| `>` | `x.lo > y.hi + EPS` | 후보가 확실히 낫다 |
| `<` | `y.lo > x.hi + EPS` | 기준선이 확실히 낫다 |
| `=` | 위 둘이 아니고 한쪽 하한이 다른 쪽 상한 이상 | 맞닿음 |
| `~` | 걸쳐 겹침 | 미결 |

### 2.11 Decision

`config_id`, `action`, `reason`(필수, 5~600자). 앱은 제안만 하고 이 이벤트는 사람만 만든다.

| action | 효과 |
|---|---|
| `deactivate` / `reactivate` | pool에서 빠진다 / 돌아온다(NC-08) |
| `set_baseline` | **v2 개명**(v1 `set_current`, `store.ACTIONS` L34). 이 구성이 기준선이 된다. 측정되고 활성이며 쌍별 판정을 받은 구성만 |
| `void` | 측정 무효. 되돌릴 수 없다 |
| `note` | 기록만. 빼기 후보의 "제거를 승인함"도 이것으로 남긴다. 앱은 아무것도 끄지 않는다 |

### 2.12 LedgerEvent

`seq`, `at`(KST ISO-8601), `type`, `actor`(`ui`·`cli`·`seed`·`llm`), `config_id?`, `payload`,
`input_sha256`, `verdict?`, `prev_sha256`, `event_sha256`. 구조는 v1과 같다(`Store._append` L563~583).

| type | 언제 | payload | `verdict` |
|---|---|---|---|
| `dataset_created` | Dataset 생성. 항상 `seq = 1` | Dataset 정의 | — |
| `config_measured` | 실측 제출이 계약 검증을 통과 | `pfl.measurement/2` 본문 | 있음 |
| `reference_recorded` | **v2.** 참고 필드만 따로 제출 | `pfl.reference/1` 본문 | **없음.** 판정을 돌리지 않았다는 표시다 |
| `candidate_predicted` | LLM 예측 성공 | 후보 자료 요약, 검증된 예측 | — |
| `intake_failed` | LLM 2회 실패 또는 레포 읽기 실패 | 후보 자료 해시, 실패 사유 | — |
| `target_set_certified` | TargetSet 등록 | TargetSet | — |
| `decision` | 사람의 결정 | Decision | — |

400이 난 제출은 원장에 남기지 않는다.

## 3. 파생 규칙

### 3.1 pool과 전선

pool = `status == "measured"`이고, 제출 당시 판정이 쌍별 4종 또는 `BASELINE`이고, `void`가 아니고,
`active`인 구성. 예측 구성은 들어가지 않는다. 전선은 `judge.front(pool, axes)`(L107~113)이고
`mh_front.compute_front`와 패리티를 유지한다. 전선은 판정이 아니다. `live.on_front`·`dominated_by`와
비활성 제안, 보조 계단 레이어에만 쓴다.

### 3.2 판정 순서

```
0. 계약 검증             실패 → HTTP 400 (판정 없음, 원장 없음)
1. 기준선 확인           후보가 baseline_id 자신 → BASELINE (stage: baseline)
                         기준선이 아직 pool에 없음 → HTTP 409 baseline_required
2. 코호트 대조           다름·없음 → INCOMPARABLE   (stage: cohort)
3. 측정 여부             reach == 0, 축 값 없음, CI 없음 → NOT_MEASURED   (stage: measured)
4. r = relation(후보, 기준선)                            (stage: dominance)
     dominates → ADOPT      dominated → REJECT
     unresolved → UNRESOLVED    tradeoff, tie → KEEP_ON_FRONT
```

기준선 자신에게도 2~3단계에 해당하는 검사를 한다. 기준선의 코호트가 Dataset과 다르거나 축 값이 없으면
`INCOMPARABLE`·`NOT_MEASURED`로 기록되고 원점이 생기지 않는다. 의사코드는 [04 §3](04_PROJECT_SPEC.md).

### 3.3 "값이 없음"과 "값이 틀림"

| 입력 | 처리 |
|---|---|
| 판정 축 키가 `values`에 없음, 값이 `null`, `ci`가 없음 | `NOT_MEASURED` — 재지 않았다는 정직한 신고다 |
| `cohort`가 없거나 형식이 틀림 | `INCOMPARABLE` — 400이 아니다. 원장에 남긴다 |
| 값이 NaN·무한대·bool·문자열, [0,1] 밖, `lo > hi`, `value`가 CI 밖 | 400 |
| Dataset에 없는 판정 축 키, 선언하지 않은 참고 필드 키 | 400 — 조용히 버리지 않는다 |
| 참고 필드 값이 `null`이거나 키가 없음 | 정상. 그 축은 "미측정"으로 그린다. 판정과 무관하다 |
| 참고 필드에 `n`·`collected_at`·`source` 없음, `simplicity`에 CI | 400 |
| `reach`가 음수·실수·bool | 400 |
| `reach`가 등록된 겨냥셋(`target_set_id`)의 인증 문항 수와 다름 | 400 `count_mismatch`(§2.9) |

### 3.4 판정 어휘 매핑

`live.diet`를 만드는 표다. `gate/harness_diet.py`의 어휘(L15~22)와 글자가 같다.

| `verdict` | 쌍별 관계 | 더하기 화면 이름 | 빼기 `diet` | `harness_diet` 근거 줄 |
|---|---|---|---|---|
| `ADOPT` | 후보(OFF)가 지배 | 채택 | `REMOVE` | L154~156 "OFF가 ON을 지배" |
| `REJECT` | 기준선(ON)이 지배 | 탈락 | `KEEP` | L151~153 "ON이 OFF를 지배" |
| `KEEP_ON_FRONT` | 상충 확정 | 전선 위 보존 | `TEST_THIN` | L165~168 |
| `KEEP_ON_FRONT` | 동률(전 축 맞닿음) | 전선 위 보존 (동률) | `EQUAL` | L157~159. `harness_diet`는 점추정 동일일 때만 `EQUAL`이다. lab의 동률은 구간이 맞닿기만 한 경우도 포함한다 |
| `UNRESOLVED` | 구간 겹침 | 미결 | `UNRESOLVED` | L160~164 |
| `NOT_MEASURED` | — | 미측정 | `NOT_MEASURED` | L139~147 |
| `INCOMPARABLE` | — | 비교불가 | `INCOMPARABLE` | L134~138 |

어휘는 같고 **축 집합은 다르다.** `harness_diet`는 품질×운영비로 판정하고 lab은 판정 축에 운영비가 없다
([01 NC-24](01_PRD.md)). 같은 OFF/ON에 두 도구의 말이 다를 수 있다.

### 3.5 레이더 파생

서버(`radar.py`)가 구성마다 계산한다. 공식과 assert는 [04 §3.4](04_PROJECT_SPEC.md)에 있다.

```json
"radar": {
  "gain": 0.5,
  "title": "UNRESOLVED · 성능 ~ · 운영 ▲",
  "perf": "~", "ops": "▲",
  "spokes": [
    {"key": "economy", "state": "measured", "value": 4100, "base": 5200,
     "delta": 0.2115, "radius": 1.1058, "radius_ci": [1.075, 1.1343], "symbol": "▲",
     "collected_at": "2026-12-01/2026-12-07", "source": "가상 값"},
    {"key": "safety", "state": "unmeasured", "reason": "후보 값 없음",
     "value": null, "base": 0.98, "delta": null, "radius": null, "radius_ci": null, "symbol": null}
  ]
}
```

| `state` | 조건 | 그리기 |
|---|---|---|
| `measured` | Dataset이 선언했고 기준선과 후보 모두 값이 있다 | 꼭짓점과 CI 띠 |
| `unmeasured` | 선언했지만 후보 또는 기준선의 값이 없다(`reason`에 어느 쪽인지) | 회색 점선 "미측정" |
| `undeclared` | Dataset이 선언하지 않았다 | 회색 점선 "미측정 (선언 안 함)" |

`symbol`은 판정 축의 기호와 같은 구간 규칙이다(바깥이 좋도록 방향을 뒤집은 뒤 `>`→`▲`, `<`→`▼`,
`~`, `=`). 한쪽이라도 CI가 없으면 `·`(비교 보류)다. 단 `simplicity`는 결정적 값이라 점 비교한다.
반원 요약(`perf`, `ops`)은 그 반원의 `measured` 축 기호를 모은 것이다: `▲`만 있으면 `▲`, `▼`만 있으면
`▼`, 둘 다 있으면 `▲▼`, `~`·`=`·`·`뿐이면 `~`, 측정된 축이 없으면 `—`. `title`의 첫 낱말은
`live.diet`(빼기)나 `live.verdict`의 화면 이름(더하기)이다. **요약 기호는 판정이 아니고 어떤 판정
필드에도 쓰이지 않는다.**

## 4. 계약

사용자의 러너와 lab 사이의 유일한 접점이다. 검증은 표준 라이브러리로 직접 한다.

### 4.1 `pfl.measurement/2`

| 경로 | 형 | 규칙 |
|---|---|---|
| `contract` | `"pfl.measurement/2"` | 필수. `/1`은 400 "계약 v2로 다시 만드세요" |
| `config.id`, `.type` | string | 필수(§2.5) |
| `config.kind` | `"add"` \| `"remove"` | `type != "baseline"`이면 필수, `baseline`이면 금지 |
| `config.title?`, `.note?`, `.source?` | | §2.5 |
| `cohort` | Cohort | 없거나 틀리면 400이 아니라 `INCOMPARABLE` |
| `values` | `{axis_key: AxisValue \| null}` | Dataset의 판정 축 키만(§2.6) |
| `target` | Target | `type != "baseline"`이면 필수(§2.9) |
| `reference?` | `{ref_key: RefValue \| null}` | Dataset이 선언한 키만(§2.7) |
| `evidence?` | object | `{"raw_files": [{"name", "sha256"?}], "adapter"?, "measured_at"?}`. `raw_files` 100개 이하 |

모르는 필드는 400이다. 본문 상한 256KB.

### 4.2 `pfl.reference/1`

| 경로 | 형 | 규칙 |
|---|---|---|
| `contract` | `"pfl.reference/1"` | 필수 |
| `config_id` | string | 이미 있는 구성(예측 구성 제외) |
| `reference` | `{ref_key: RefValue}` | 1개 이상. Dataset이 선언한 키만. `null` 불가 |

판정을 돌리지 않는다. 판정 축 값이 없어 선반에 있는 구성에도 낼 수 있다(운영 4축을 먼저 재는 경우).

### 4.3 예시 — 빼기 후보 (가상 값)

합성 데모의 R1이다. 기준선 S0(레이어 ON) 대비 성능은 겹치고 운영은 가볍다.

```json
{
  "contract": "pfl.measurement/2",
  "config": {"id": "R1", "type": "harness", "kind": "remove", "title": "이중 확인 훅 끄기 (가상)"},
  "cohort": {"eval_set_sha256": "<demo eval set sha256>", "n_units": 200, "n_runs": 3,
             "fixed": {"model": "demo-model", "ci": "bootstrap-95"}},
  "values": {
    "no_miss":  {"value": 0.73, "ci": [0.69, 0.77], "n": 120},
    "no_false": {"value": 0.78, "ci": [0.75, 0.81], "n": 80}
  },
  "target": {"scope": "all"},
  "reference": {
    "accuracy":   {"value": 0.755, "ci": [0.73, 0.78], "n": 200, "collected_at": "2026-12-08T10:00:00+09:00", "source": "가상 값"},
    "simplicity": {"value": 38, "ci": null, "n": 1, "collected_at": "2026-12-08T09:00:00+09:00", "source": "가상 값"},
    "economy":    {"value": 4100, "ci": [3950, 4250], "n": 300, "collected_at": "2026-12-01/2026-12-07", "source": "가상 값"}
  }
}
```

결과: `verdict = UNRESOLVED`, `live.diet = "UNRESOLVED"`, 레이더 제목 `UNRESOLVED · 성능 ~ · 운영 ▲`.

### 4.4 예시 — E4 c302

```json
{
  "contract": "pfl.measurement/2",
  "config": {"id": "c302", "type": "harness", "kind": "add", "title": "c302 · JUDGE.def_supported"},
  "cohort": {"eval_set_sha256": "90282de0f713bc5f9b04c56d4b884525853531952517fac63d540f9c67aec183",
             "n_units": 300, "n_runs": 3, "fixed": {"model": "claude-haiku-5-5"}},
  "values": {
    "recall": {"value": 0.8506, "ci": [0.7929, 0.907], "ci_method": "percentile bootstrap B=2000, cluster=qid"},
    "specificity": {"value": 0.8836, "ci": [0.8155, 0.9392], "ci_method": "percentile bootstrap B=2000, cluster=qid"}
  },
  "target": {"scope": "all"}
}
```

기준선 c000이 등록된 상태에서 내면 `UNRESOLVED`다(두 축 모두 `~`).

### 4.5 예시 — 참고 필드만 따로

```json
{
  "contract": "pfl.reference/1",
  "config_id": "S0",
  "reference": {
    "speed": {"value": 9.0, "ci": [8.6, 9.4], "n": 300,
              "collected_at": "2026-12-01/2026-12-07", "source": "가상 값"}
  }
}
```

### 4.6 판정이 쌍별 비교 이전에 끝나는 경우

| 4.3에서 바꾼 부분 | 결과 |
|---|---|
| `"target": {"scope": "targeted", "reach": 0}` | `NOT_MEASURED` — 겨냥 문항 도달 0 |
| `"target": {"scope": "targeted", "reach": 16, "target_set_id": "ts-x"}`, 등록된 `ts-x`의 인증 문항이 17개 | 400 `count_mismatch` |
| `"no_false": null` 또는 키 생략, 또는 `ci` 없음 | `NOT_MEASURED` |
| `"n_units": 150`, `fixed.model` 다름, `cohort` 생략 | `INCOMPARABLE` |
| `"no_miss": {"value": 0.81, "ci": [0.82, 0.85]}` | 400 — value가 CI 밖 |
| `"kind"` 생략 | 400 |
| `reference`에 `"latency": {…}` | 400 — 선언하지 않은 참고 필드 |
| `reference.economy`에서 `source` 생략 | 400 |
| 기준선 S0가 아직 없음 | 409 `baseline_required` |

## 5. 상태 조회 응답

`GET api/datasets/{id}`. 원장에서 매번 계산한다. 빈 객체로 줄인 곳은 §2의 엔티티다.

```json
{
  "dataset": {"id": "e4", "title": "E4 인용판정 하네스", "synthetic": false, "axes": [],
              "reference_fields": [], "cohort": {}, "baseline_id": "c000", "baseline_id_now": "c000"},
  "baseline": {"id": "c000", "values": {}},
  "front": ["c000", "c301", "c302"], "dominated": {},
  "shelf": [], "predicted": [], "stairs": {"recall|specificity": []},
  "notices": [],
  "configs": [
    {"id": "c302", "type": "harness", "kind": "add", "status": "measured",
     "measurement": {}, "verdict": {}, "reference": {},
     "in_pool": true, "is_baseline": false, "active": true, "void": false,
     "live": {"verdict": "UNRESOLVED", "cell": "cross", "diet": null,
              "vs_baseline": {"relation": "unresolved", "axes": {"recall": "~", "specificity": "~"}},
              "on_front": true, "dominated_by": []},
     "radar": {"gain": 0.5, "title": "미결 · 성능 — · 운영 —", "perf": "—", "ops": "—", "spokes": []},
     "bubble": {"economy": null, "simplicity": null},
     "target_set": null,
     "suggest_deactivate_by": []}
  ],
  "target_sets": [],
  "ledger_head": {"seq": 4, "event_sha256": "<64 hex>", "chain_ok": true}
}
```

E4의 `radar.spokes`는 8개 모두 `state: "undeclared"`다.

`target_sets`는 등록된 겨냥셋의 요약(§2.9)을 등록 순으로 담는다. 구성의 `target_set`은 그 구성의 측정이
가리키는 겨냥셋의 요약에 `reach_matches`를 더한 것이고, 가리키는 겨냥셋이 없거나 등록되지 않았거나 다른
구성의 것이면 `null`이다. 둘 다 표시용이다.

## 6. E4 원장 변환 매핑

대상: `gate/scripts/mh_archive_e4_C2.jsonl`(4줄, 후보 3개). 같은 `candidate_id`의 마지막 줄이 최신이다
(`mh_front.load_archive` L207~225). 가져오기 조건은 `mh_front.judgeable`(L251~264)과 같다
(`store.mh_skip_reason` L703~712). 필드 매핑은 v1과 같고(`store.from_mh_archive` L723~754) 아래만 바뀐다.

| 항목 | v1 | v2 |
|---|---|---|
| `contract` | `pfl.measurement/1` | `pfl.measurement/2` |
| `config.kind` | 없음 | `origin == "baseline"`이면 없음, 그 밖은 `"add"` |
| Dataset `baseline_id` | 없음(첫 `baseline`이 현재 구성) | `origin == "baseline"`인 레코드의 id(`c000`). 그런 레코드가 정확히 하나가 아니면 `seed` 종료코드 2 |
| Dataset `axes` | `key`·`name`·`direction`·`unit`·`noise` | + `numerator`·`denominator` (재현율: "맞게 지지 판정한 양성 단위 수" ÷ "양성 단위 수", 특이도: "맞게 기각한 음성 단위 수" ÷ "음성 단위 수". 문구는 구현 때 `gate/` 채점 정의와 대조한다) |
| Dataset `reference_fields` | 없음 | `[]`. E4는 레이더 축을 선언한 적이 없다 |
| 원장의 `reference_fields` | `evidence.reference_fields` | 그대로 `evidence.reference_fields`. 레이더로 옮기지 않는다 |

마지막 줄의 근거: E4 레코드의 `reference_fields`는 `elapsed_median`, `prompt_chars_median`,
`search_cost_calls`, `precision`, `n_ok`다(설계 §3.5). 수집 시점·출처·건수·CI가 없고 lab의 8축 선언보다
먼저 기록됐다. `elapsed_median`을 속도 축에 넣으면 사후 승격이 된다.

### 6.1 기대 결과

| 구성 | 제출 당시 판정 | `live.cell` | 전선 |
|---|---|---|---|
| c000 | `BASELINE` | `origin` | 위 |
| c301 | `UNRESOLVED` (c000과 두 축 `~`) | `cross` | 위 |
| c302 | `UNRESOLVED` (c000과 두 축 `~`) | `cross` | 위 |

전선 `[c000, c301, c302]`, 지배 맵 `{}`. `MH_EXP=E4`의 `mh_front.compute_front(latest, "ci_qid")`와 같아야
한다. 레이더 8축은 전부 미측정이다. v2에서는 판정이 제출 순서와 무관하다(비교 상대가 기준선 하나다).

`mh_archive_e5`~`e9`도 같은 매핑으로 가져올 수 있어야 하지만 완료 조건은 E4뿐이다.

## 7. 제한값

| 항목 | 값 |
|---|---|
| Dataset당 구성 | 500개 |
| Dataset당 겨냥셋 / 겨냥셋당 문항 | 500개 / 2,000개 |
| 판정 축 / 참고 필드 선언 | 2~3개 / 0~8개 |
| 요청 본문 | 256KB |
| 원장 이벤트 한 줄 | 512KB |
| 붙여넣기 후보 본문 | 30,000자 |
| 레포 README / 파일 트리 / 설정 파일 | 40,000바이트 / 경로 300개 / 6개·각 6,000바이트 |
| 동시 LLM 작업 | 1건 |
