# 02. 데이터 모델 v2

이 문서는 현재 코드(`lab/store.py`·`judge.py`·`radar.py`·`intake.py`)의 데이터 모델을 그대로 적는다. 이전 판(v1)
문서 없이 읽을 수 있다. v1 대비 바뀐 곳: Dataset에 참고 필드 선언과 `baseline_id`(§2.1~2.3), Config에
`kind`(§2.5), 참고 필드 값(§2.7), 기준선 대비 Verdict(§2.10), 어휘 매핑(§3.4), 계약 `pfl.measurement/2`와
`pfl.reference/1`(§4). Phase 1 구현(v1)에서 무엇을 왜 바꿨는지는 [04 부록 A](04_PROJECT_SPEC.md)에 기록으로 남아 있다.
코드의 줄 번호는 2026-12-09 기준이다.

## 1. 저장 원칙

1. **정본은 원장 하나다.** Dataset마다 `lab/data/{dataset_id}/ledger.jsonl`. 한 줄이 이벤트 하나다.
2. **상태는 파생이다.** 구성 목록·전선·현재 판정·레이더 눈금은 원장을 처음부터 다시 읽어 만든다.
3. **덧붙이기만 한다.** 틀린 측정은 `decision: void`로 무효 표시한다.
4. **`lab/data/`는 커밋하지 않는다**(NC-15). 시드는 `seed` 명령이 만든다.
5. **v1 원장은 읽지 않는다.** 계약과 판정 버전이 바뀌었다(`pfl.measurement/2`, `pfl-judge/2`). 첫 이벤트에
   `baseline_id`가 없는 원장은 v1으로 보고 그 Dataset만 500 `ledger_version`으로 연다(목록에는 `error` 표시와
   함께 남는다). 사람이 `lab/data/{id}`를 옮긴 뒤 `seed`를 다시 돌린다. 앱은 옛 원장을 변환하거나 지우지 않는다.

### 1.1 정규 JSON과 해시

`canonical(obj) = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`
(`store.canonical` L65~66). `input_sha256`·`event_sha256`은 그 UTF-8 바이트의 sha256이다. 중복 키·`NaN`·
`Infinity`·깊이 32 초과는 거부한다(`store.loads_strict` L101~110).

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
| `direction` | `"higher"` | 고정(NC-19 개정 v2). 필드는 남긴다. `judge.interval`(L50~63)이 읽기 때문이다 |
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

### 2.4 Cohort

"같은 평가셋·같은 조건에서 쟀는가"를 가리는 네 필드다. Dataset이 생성 때 선언하고, 측정마다 다시 적어 낸다.

| 필드 | 형 | 규칙 |
|---|---|---|
| `eval_set_sha256` | string | 평가셋 파일의 sha256. 64자리 16진수. 대소문자를 가리지 않고 비교한다(저장은 소문자). 계산: `python3 lab/server.py hash FILE` |
| `n_units` | int | 평가 단위(문항) 수. 1 이상의 정수, `bool` 불가 |
| `n_runs` | int | 반복 횟수. 1 이상의 정수, `bool` 불가 |
| `fixed` | object | Dataset이 정한 고정 조건(예: `{"model": "…"}`). 키는 축 key와 같은 형식, 16개 이하. 값은 비어 있지 않은 120자 이하 문자열 또는 유한한 수 |

네 필드 밖의 키는 받지 않는다. 대조 규칙(`judge.cohort_problem` L173~192): 측정의 코호트가 Dataset의 코호트와
`eval_set_sha256`·`n_units`·`n_runs`가 같고, `fixed`의 **키 집합과 값이 모두** 같아야 한다(문자열 `"3"`과 수
`3`은 다르다). 빠진 필드를 "같음"으로 치지 않는다. 하나라도 다르거나 없거나 형식이 틀리면 400이 아니라
`INCOMPARABLE` 판정이고 원장에 남는다(§3.3). Dataset 생성 때의 형식 오류만 400 `invalid_cohort`다.
측정에 코호트를 적지 않았다고 Dataset의 코호트를 물려주지 않는다.

E4는 `fixed = {"model": "claude-haiku-5-5"}`라 검사 필드가 `mh_front.validate_comparability`(L90~120)의
4개와 일치한다.

참고 필드에는 코호트 검사를 하지 않는다. 운영 축은 평가셋이 아니라 로그·인벤토리에서 나오기 때문이다.
대신 값마다 `collected_at`과 `source`를 받는다. 기준선과 후보의 수집 조건을 맞추는 것은 사용자 책임이다.

### 2.5 Config

| 필드 | 형 | 규칙 |
|---|---|---|
| `id` | string | `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` |
| `title?` | string | 120자 이하. 계약에서 생략하거나 비우면 `id`가 제목이 된다 |
| `type` | `"baseline"` \| `"repo"` \| `"skill"` \| `"pipeline"` \| `"harness"` | `baseline` = 현재 시스템. Dataset의 현재 기준선 id로 내는 측정만 `baseline`이고, 그 측정은 `baseline`이어야 한다(어긋나면 400) |
| `kind` | `"add"` \| `"remove"` | **v2.** `baseline`이 아니면 필수, `baseline`이면 금지. `remove` = 기준선에서 레이어 하나를 끈 시스템 |
| `status` | `"predicted"` \| `"measured"` | 아래 상태 전이 |
| `note?` | string | 600자 이하. 사람이 읽는 메모 |
| `source?` | object | 어디서 온 구성인가. 형식은 자유다. 후보 투입이 만든 구성은 `{"mode": "paste" \| "github" \| "agent", "repo"?}`, E4 가져오기는 `{"artifact_sha256", "lineage"}`(§6) |
| `prediction?` | Prediction | 예측을 거친 구성에만. 실측으로 승격돼도 남는다 |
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
| `active` | `deactivate`·`reactivate` 결정을 반영한 활성 여부. 처음에는 `true` |
| `void` | `void` 결정으로 측정이 무효가 됐는가. 한번 `true`면 되돌아오지 않는다 |
| `suggest_deactivate_by` | pool 안에서 이 구성을 지배하는 구성 id 목록(`live.dominated_by`와 같은 값). 비어 있지 않으면 화면이 '비활성 제안'을 띄운다. 제안일 뿐이고 앱은 비활성화하지 않는다 |
| `provisional?` | 예측 구성에만. `{"kind", "label", "relation"}`(§2.8). 판정 필드가 아니다 |
| `on_map` | 지도에 그리는가. 기준선이 pool에 있을 때 pool 안의 구성과 비활성 구성(흐리게 남는다)은 `true`. 예측 구성은 잠정 라벨이 "추정 불가"가 아니면 `true`. 선반으로 가는 구성은 `false` |
| `shelf_group`, `shelf_reason` | 선반 묶음(`"not_measured"`·`"incomparable"`·`"unknown"`·`"void"`)과 사유 한 줄. 지도에 놓이는 구성은 둘 다 `null` |
| `target_set` | 이 구성의 측정이 가리키는 겨냥셋 요약 + `reach_matches`(§2.9, §5). 없으면 `null` |
| `events` | 이 구성에 닿은 원장 이벤트의 요약 목록 `[{"seq", "at", "type", "actor", "input_sha256", "keys"?, "action"?}]` |

상태 전이(`store.submit` L910~965, `store.append_predicted`):

| 지금 | 들어온 것 | 결과 |
|---|---|---|
| 없음 | 예측(`candidate_predicted`) | `predicted` |
| 없음 또는 `predicted` | 실측(`config_measured`) | `measured`. 예측을 거쳤으면 `prediction`이 남는다 |
| `measured`, 제출 당시 판정이 `NOT_MEASURED`·`INCOMPARABLE` | 실측 | 다시 낼 수 있다. 새 측정과 새 판정으로 바뀐다(이력은 원장에) |
| `measured`, 제출 당시 판정이 쌍별 4종 또는 `BASELINE` | 실측 | 409 `already_measured`. 같은 코호트에서 유리한 결과가 나올 때까지 다시 재는 길을 열지 않는다 |
| `void` | 실측·참고 필드 | 409 `config_void` |
| 이미 있는 구성(상태 무관) | 예측 | 409 `not_applicable`. 실측을 예측으로 되돌리지 않는다(후보 투입은 `-2`, `-3`…을 붙인 새 id로 기록한다) |
| 없음, 구성이 이미 500개 | 예측·실측 | 409 `dataset_full`(§7) |

참고 필드 제출과 결정은 `status`를 바꾸지 않는다. `measured`에서 다른 상태로 가는 전이는 없다.

### 2.6 Measurement와 AxisValue

Measurement는 계약(§4)의 본문이다: `cohort`, `values`, `target`(기준선이 아니면 필수), `reference?`, `evidence?`.

AxisValue(판정 축 값):

| 필드 | 형 | 규칙 |
|---|---|---|
| `value` | number | 0 ≤ value ≤ 1 |
| `ci` | `[lo, hi]` | 판정에 필수. 0 ≤ lo ≤ value ≤ hi ≤ 1. 키가 없으면 400이 아니라 `NOT_MEASURED`(§3.3) |
| `n?` | int | 분모 건수, ≥ 1. 없으면 경고 "{축}: 분모 건수(n) 미기재" |
| `ci_method?` | string | 120자 이하 |

값이 0은 아닌데 크기가 1e-6 미만이면 경고 "{축}: 값의 크기가 1e-6 미만 — 단위를 바꾸세요"가 붙는다. 경고는
응답의 `warnings`에만 실리고 판정을 바꾸지 않는다.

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

### 2.8 Prediction

아직 재지 않은 후보의 추정이다. LLM 투입(`…/candidates`)이나 에이전트 직접 추정(`…/estimates`)이 만들고
`candidate_predicted` 이벤트의 `payload.prediction`에 실린다. 참고 필드는 예측하지 않는다.

| 필드 | 형 | 규칙 |
|---|---|---|
| `ranges` | `{axis_key: {"lo", "hi"} \| null}` | Dataset의 판정 축 키가 각각 정확히 한 번. `lo ≤ hi`. 추정 경로를 거친 값은 `0 ≤ lo ≤ hi ≤ 1`. 추정하지 못한 축은 `null` |
| `analysis` | object | 검증을 통과한 추정 본문([04 §5.3](04_PROJECT_SPEC.md)의 스키마): `summary`, `touches`, `axes`, `confidence`, `risks`, `target_items`, `measurement_plan`. 화면의 '예측 분석'에만 쓴다 |
| `model` | string | 추정을 만든 모델 이름. LLM 경로는 설정의 모델, 에이전트 경로는 본문에 적어 낸 `model`, 시드는 `"seed-synthetic"` |
| `intake_sha256` | string | 후보 자료의 정규 JSON 해시 |
| `widened?` | `{axis_key: {"from", "to"}}` | 최소 폭(NC-17)을 적용한 축만. 예측 범위가 기준선의 CI 폭보다 좁으면 중심을 둔 채 그 폭까지 넓히고([0,1] 안으로 민다) 원래 범위를 `from`에 남긴다 |

잠정 라벨(구성의 파생 필드 `provisional = {"kind", "label", "relation"}`)은 조회 때 예측 범위를 구간으로 놓고
**현재 기준선과의 쌍별 관계**로 계산한다(`judge.provisional`). 원장의 판정 필드에 쓰이지 않고, 예측 구성은
pool·전선·비활성 제안에 들어가지 않는다.

| 계산 결과 | `kind` | 잠정 라벨 `label` | 자리 |
|---|---|---|---|
| 범위가 기준선을 지배 (`ADOPT`에 해당) | `adopt` | 추정: 채택 가능성 | 지도(속 빈 점) |
| 상충 또는 동률 (`KEEP_ON_FRONT`) | `keep` | 추정: 상충 가능성 | 지도 |
| 기준선이 지배 (`REJECT`) | `reject` | 추정: 탈락 가능성 | 지도 |
| 구간 겹침 (`UNRESOLVED`) | `unres` | 추정: 미결 (예측 범위가 기준선과 겹침) | 지도 |
| 범위가 `null`인 축 있음 | `unknown` | 추정 불가 (일부 축 예측 없음) | 선반 `unknown` |
| 기준선이 없음(지정이 풀렸거나 pool 밖) | `unknown` | 추정 불가 (기준선 없음) | 선반 `unknown` |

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
| `id`, `config_id` | string | 영문·숫자로 시작하는 영문·숫자·점·밑줄·하이픈 1~64자. `id`가 이미 있으면 409 `targetset_exists`(고치거나 지울 수 없다. 다시 인증했으면 새 id). Dataset에 겨냥셋이 이미 500개면 409 `dataset_full` |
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

Verdict의 필드는 위 일곱 개가 전부다(`judge._blank` L229~231에 `store.submit`이 `basis_sha256`을 더한다).
Phase 1 구현에 있던 전선 대비 판정의 필드(`front`·`relations`·`dominated_by`·`displaced`·`unresolved_with`·
`pool_sha256`)는 없다. 전선 관련 정보는 파생 필드 `live`에만 있다. `basis_sha256`은 `stage`가 `dominance`가
아니면 `""`다.

축별 기호(`judge.axis_symbols` L99~111). x = 후보, y = 기준선의 정규화 구간이고 `EPS = 1e-9`다.

| 기호 | 조건 | 뜻 |
|---|---|---|
| `>` | `x.lo > y.hi + EPS` | 후보가 확실히 낫다 |
| `<` | `y.lo > x.hi + EPS` | 기준선이 확실히 낫다 |
| `=` | 위 둘이 아니고 한쪽 하한이 다른 쪽 상한 이상 | 맞닿음 |
| `~` | 걸쳐 겹침 | 미결 |

### 2.11 Decision

`config_id`, `action`, `reason`(필수, 5~600자). 앱은 제안만 하고 이 이벤트는 사람만 만든다. 모르는 필드·
모르는 `action`·형식이 틀린 `config_id`는 400 `invalid_decision`, 사유가 없거나 길이가 틀리면 400
`reason_required`, 없는 구성은 404 `config_not_found`다.

| action | 효과 | 할 수 없는 때 (409 `not_applicable`) |
|---|---|---|
| `deactivate` / `reactivate` | pool에서 빠진다 / 돌아온다(NC-08) | 예측 구성, 무효 구성, 이미 비활성 / 이미 활성 |
| `set_baseline` | 이 구성이 기준선이 된다(`store.ACTIONS` L38. Phase 1 구현의 `set_current`를 개명했다). 모든 구성의 `live`가 새 기준선 대비로 다시 계산되고 제출 당시 `verdict`는 그대로다 | pool에 없는 구성(§3.1: 측정되고 활성이며 제출 당시 판정이 쌍별 4종 또는 `BASELINE`이어야 한다), 이미 기준선인 구성 |
| `void` | 측정 무효. 되돌릴 수 없다 | 예측 구성, 이미 무효인 구성 |
| `note` | 기록만. 빼기 후보의 "제거를 승인함"도 이것으로 남긴다. 앱은 아무것도 끄지 않는다 | 없음(무효·예측 구성에도 남길 수 있다) |

현재 기준선을 `deactivate`하거나 `void`하면 기준선 지정이 풀린다(`baseline_id_now`가 `null`). 사람이 다른
구성을 `set_baseline`할 때까지 지도 대신 "기준선이 지정되지 않았습니다 — 기준선을 지정하세요" 알림이 뜬다.

### 2.12 LedgerEvent

원장 한 줄이다(`Store._append` L869~889). 한 줄은 정규 JSON(§1.1) + 줄바꿈이고 512KB를 넘으면 413이다.

| 필드 | 형 | 뜻 |
|---|---|---|
| `seq` | int | 1부터 빈틈없이 1씩 는다 |
| `at` | string | 기록 시각. KST ISO-8601, 초 단위 |
| `type` | string | 아래 표의 7종 |
| `actor` | string | 누가 넣었나. 아래 표의 5종(`store.ACTORS`) |
| `config_id?` | string | 관련 구성. `dataset_created`·`intake_failed`에는 없다 |
| `payload` | object | 입력 원문(검증을 통과한 그대로) |
| `input_sha256` | string | `payload`의 정규 JSON 해시 |
| `verdict?` | Verdict | `config_measured`에만 있다 |
| `prev_sha256` | string | 직전 이벤트의 `event_sha256`. 첫 이벤트는 `0` 64개 |
| `event_sha256` | string | 이 필드를 뺀 이벤트 전체의 정규 JSON 해시 |

사슬 검사(`store.verify_chain`, CLI `verify`)는 줄마다 `seq` 연속, `prev_sha256` 일치, `event_sha256`·
`input_sha256` 재계산 일치, `dataset_created`가 첫 줄에만 있음을 본다. 끊긴 곳을 만나면 그 `seq`와 사유를
돌려주고, 그 Dataset의 조회·제출은 500 `ledger_corrupt`가 된다. 원장은 자동으로 고치지 않는다.

| `actor` | 언제 쓰이나 |
|---|---|
| `ui` | HTTP API로 들어온 Dataset 생성·측정·참고 필드·결정·겨냥셋 등록(웹 화면과 직접 호출 모두) |
| `cli` | CLI `submit`·`reference` |
| `seed` | CLI `seed`가 만든 이벤트 |
| `llm` | lab이 LLM을 불러 만든 예측과 투입 실패(`POST …/candidates`의 job) |
| `agent` | 에이전트 직접 추정(`POST …/estimates`). lab은 LLM을 부르지 않고 에이전트가 만든 추정 JSON을 받아 적는다 |

| type | 언제 | payload | `verdict` |
|---|---|---|---|
| `dataset_created` | Dataset 생성. 항상 `seq = 1` | Dataset 정의 | — |
| `config_measured` | 실측 제출이 계약 검증을 통과 | `pfl.measurement/2` 본문 | 있음 |
| `reference_recorded` | **v2.** 참고 필드만 따로 제출 | `pfl.reference/1` 본문 | **없음.** 판정을 돌리지 않았다는 표시다 |
| `candidate_predicted` | 추정이 검증을 통과했다. 경로는 셋이다: LLM 투입 job(actor `llm`), 에이전트 직접 추정(actor `agent`, LLM 호출 없음), 시드의 합성 예측(actor `seed`) | `{"config", "prediction", "intake"}`. `intake`는 후보 자료 요약 `{"mode": "paste" \| "github" \| "agent", "title", "kind", "sha256", "bytes", "repo"?, "files"?}`(자료 원문은 싣지 않는다. 시드에는 `intake`가 없다) | — |
| `intake_failed` | LLM 투입 job의 실패: 응답 검증 2회 실패, LLM·GitHub의 네트워크·HTTP 오류, 레포 읽기 실패. 구성을 만들지 않는다. 에이전트 직접 추정의 검증 실패는 400이고 원장에 남지 않는다 | `{"intake", "reason", "detail", "calls"}`. `reason`은 실패 코드([04 §5.4](04_PROJECT_SPEC.md)), `calls`는 LLM 호출 횟수 | — |
| `target_set_certified` | TargetSet 등록 | TargetSet(§2.9. 문항 포함) | — |
| `decision` | 사람의 결정 | Decision | — |

400·404·409가 난 제출은 원장에 남기지 않는다.

## 3. 파생 규칙

### 3.1 pool과 전선

pool = `status == "measured"`이고, 제출 당시 판정이 쌍별 4종 또는 `BASELINE`이고, `void`가 아니고,
`active`인 구성. 예측 구성은 들어가지 않는다. 전선은 `judge.front(pool, axes)`(L118~124)이고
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
     "delta": 0.211538, "radius": 1.105769, "radius_ci": [1.075, 1.134259], "symbol": "▲",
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
`live.diet`(빼기)나 `live.verdict`의 화면 이름(더하기)이다. pool 밖의 측정된 구성은 그 자리에 제출 당시 판정의
화면 이름(미측정·비교불가)이나 "비활성"·"무효"가 오고, 기준선이 없으면 "기준선 없음"이다. 기준선 자신의 카드는
제목이 `기준선 · 성능 — · 운영 —`이고 값이 있는 축은 `delta: 0`, `radius: 1`, `symbol: null`이다. 숫자는 소수
여섯째 자리로 반올림한다. 예측 구성에는 카드가 없다(`radar: null`). **요약 기호는 판정이 아니고 어떤 판정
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
| Dataset에 구성이 이미 500개인데 새 구성 id로 제출 | 409 `dataset_full` |

## 5. 상태 조회 응답

`GET api/datasets/{id}`. 원장에서 매번 계산한다(`store.view_of`). 아래는 시드 직후의 `e4`다. 빈 객체·빈 배열로
줄인 `axes`·`cohort`·`values`·`measurement`·`verdict`·`source`·`events`·`spokes`는 §2의 엔티티다.

```json
{
  "dataset": {"id": "e4", "title": "E4 인용판정 하네스", "synthetic": false, "axes": [],
              "reference_fields": [], "cohort": {}, "baseline_id": "c000", "source": {},
              "created_at": "<KST ISO-8601>", "baseline_id_now": "c000"},
  "baseline": {"id": "c000", "values": {}},
  "front": ["c000", "c301", "c302"], "dominated": {},
  "shelf": [],
  "shelf_groups": {"not_measured": [], "incomparable": [], "unknown": [], "void": []},
  "predicted": [], "stairs": {"recall|specificity": ["c000", "c302"]},
  "notices": [], "notices_en": [],
  "summary": {"n_configs": 3, "n_front": 3, "n_suggest": 0, "n_unresolved": 2, "n_predicted": 0,
              "by_verdict": {"REJECT": 0, "ADOPT": 0, "UNRESOLVED": 2, "KEEP_ON_FRONT": 0}},
  "configs": [
    {"id": "c302", "title": "c302 · JUDGE.def_supported", "type": "harness", "kind": "add",
     "status": "measured", "note": "…", "source": {},
     "measurement": {}, "verdict": {}, "reference": {}, "events": [],
     "in_pool": true, "is_baseline": false, "active": true, "void": false,
     "on_map": true, "shelf_group": null, "shelf_reason": null,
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

최상위 필드:

| 필드 | 뜻 |
|---|---|
| `dataset` | Dataset 정의(§2.1) + `created_at`(첫 이벤트의 시각) + `baseline_id_now`(현재 기준선. 지정이 풀렸으면 `null`) |
| `baseline` | `{"id", "values"}`. 현재 기준선의 판정 축 값이다. 기준선이 없거나 pool에 없으면(아직 안 쟀거나 `NOT_MEASURED`·`INCOMPARABLE`·비활성·무효) `null`이고 지도에 원점이 없다 |
| `front`, `dominated` | pool 전체의 전선(id 정렬)과 지배 맵 `{지배당한 id: [지배자 id…]}`(§3.1). 판정이 아니다 |
| `shelf` | 지도 밖 선반에 있는 구성 id 전부(정렬). `shelf_groups`의 네 묶음을 합친 것이다 |
| `shelf_groups` | 선반의 묶음별 id 목록(각각 정렬). 키는 항상 넷이다: `not_measured`(제출 당시 판정이 `NOT_MEASURED`), `incomparable`(`INCOMPARABLE`), `unknown`(잠정 라벨이 "추정 불가"인 예측 구성), `void`(무효 처리된 구성). 화면의 선반 칩 묶음이 이것을 그린다 |
| `predicted` | 예측 구성 id(정렬). 선반 `unknown`에 있는 것도 포함한다 |
| `stairs` | 판정 축 쌍마다(`"X키\|Y키"`) 보조 계단 레이어에 이을 구성 id 목록. 전선 구성원 중 그 두 축의 점추정에서도 지배당하지 않는 것을 X 오름차순으로(`judge.projection_stair`). 그리기용이고 판정이 아니다 |
| `notices` | 화면 위 알림 문장. "기준선 {id}를 {지배자}가 지배합니다" / "기준선이 지정되지 않았습니다 — 기준선을 지정하세요" / "기준선 {id}의 판정 축 값이 없습니다 — 현재 시스템을 먼저 재야 합니다" 중 해당하는 것 |
| `notices_en` | `notices`와 같은 순서의 영어판. 영어 화면이 쓴다. 표시용이고 원장에 들어가지 않는다 ([04 §4.6](04_PROJECT_SPEC.md)) |
| `summary` | 화면의 Dataset 요약이 쓰는 건수다. `n_configs` 전체 구성 수(예측·선반 포함), `n_front` 전선 구성 수, `n_suggest` 지배당한 구성 수(= `dominated`의 키 수, 비활성 제안 대상), `n_unresolved` `live.verdict`가 `UNRESOLVED`인 구성 수, `n_predicted` 예측 구성 수, `by_verdict` `live.verdict`가 쌍별 4종(`REJECT`·`ADOPT`·`UNRESOLVED`·`KEEP_ON_FRONT`)인 구성의 종류별 수. `by_verdict`는 pool 안의 구성만 세므로 기준선·선반·예측·비활성 구성은 들어가지 않는다 |
| `configs` | 구성 목록(§2.5의 필드 + 파생 필드). 원장에 처음 나온 순서다. `radar`·`bubble`은 측정된 구성에만 값이 있고 예측 구성은 `radar: null`에 `bubble` 키가 없으며 대신 `provisional`이 있다. pool 밖 구성은 `live: null`이다 |
| `target_sets` | 등록된 겨냥셋 요약(§2.9), 등록 순 |
| `ledger_head` | 마지막 이벤트의 `seq`·`event_sha256`과 `chain_ok` |

합성 데모(`demo`)의 시드 직후 값은 `shelf: ["G", "I"]`, `shelf_groups: {"not_measured": ["I"], "incomparable":
["G"], "unknown": [], "void": []}`, `summary: {"n_configs": 11, "n_front": 4, "n_suggest": 4, "n_unresolved": 2,
"n_predicted": 1, "by_verdict": {"REJECT": 2, "ADOPT": 2, "UNRESOLVED": 2, "KEEP_ON_FRONT": 1}}`다(전부 가상 값).

원장이 끊겼으면 500 `ledger_corrupt`, v1 원장이면 500 `ledger_version`, 없는 Dataset이면 404
`dataset_not_found`다.

`target_sets`는 등록된 겨냥셋의 요약(§2.9)을 등록 순으로 담는다. 구성의 `target_set`은 그 구성의 측정이
가리키는 겨냥셋의 요약에 `reach_matches`를 더한 것이고, 가리키는 겨냥셋이 없거나 등록되지 않았거나 다른
구성의 것이면 `null`이다. 둘 다 표시용이다.

## 6. E4 원장 변환 매핑

대상: `gate/scripts/mh_archive_e4_C2.jsonl`(4줄, 후보 3개). 같은 `candidate_id`의 마지막 줄이 최신이다
(`mh_front.load_archive` L207~225). 가져오기 조건은 `mh_front.judgeable`(L251~264)과 같다
(`store.mh_skip_reason` L1082~1091): `status`가 `INVALID`·`PRUNED`·`UNJUDGED`·`REJECTED_C0`가 아니고,
`sample_gate.passed`가 `true`이고, `objectives`가 있는 레코드만 가져온다. 건너뛴 레코드는 `seed` 출력에 사유와
함께 한 줄씩 나온다. 가져올 레코드의 코호트 4개 필드가 서로 다르면 `seed`는 종료코드 3(`cohort_mixed`)으로
끝나고 아무것도 쓰지 않는다.

필드 매핑(`store.from_mh_archive` L1102~1139, `store.mh_cohort`, `store.mh_dataset`):

| 계약 `pfl.measurement/2` | `mh_archive` 레코드 |
|---|---|
| `config.id` | `candidate_id` |
| `config.type`, `config.kind` | `origin == "baseline"`이면 `"baseline"`(kind 없음), 그 밖은 `"harness"`·`"add"` |
| `config.title` | `"{candidate_id} · {harness.edited_surface를 쉼표로 이은 것}"`. 고친 곳이 없으면 `"… · 기준선"`. 120자에서 자른다 |
| `config.note` | `harness.diff_from_parent`(제어문자를 공백으로 바꾸고 600자에서 자른다). 없으면 생략 |
| `config.source` | `{"artifact_sha256": harness.prompt_sha256, "lineage": {"parent_ids", "generation", "origin"}}` |
| `cohort.eval_set_sha256` | `measurement.label_sheet_sha256`(소문자로) |
| `cohort.n_units`, `cohort.n_runs` | `measurement.n_units`, `measurement.n_runs` |
| `cohort.fixed` | `{"model": harness.model}` |
| `values.recall`, `values.specificity` | `objectives[축].value`, `ci` ← `objectives[축].ci_qid`, `ci_method` ← `"{bootstrap.ci_method} bootstrap B={bootstrap.B}, cluster={bootstrap.cluster_unit}"`(120자) |
| `target` | `{"scope": "all"}` |
| `evidence` | `{"raw_files": [{"name"}…] ← measurement.raw_files, "ci_claim": {축: objectives[축].ci_claim}, "reference_fields": 레코드의 reference_fields 그대로, "measured_at": created_at}` |

레코드의 `status`는 가져오지 않는다(lab의 판정은 lab이 다시 낸다). Dataset 정의는 `id: "e4"`, 축은 아래 표,
`cohort`는 첫 레코드의 코호트, `source: {"archive": 파일 이름, "archive_sha256": 파일 sha256}`이다.

Phase 1 구현(v1)의 매핑과 달라진 곳:

| 항목 | v1 | v2 |
|---|---|---|
| `contract` | `pfl.measurement/1` | `pfl.measurement/2` |
| `config.kind` | 없음 | `origin == "baseline"`이면 없음, 그 밖은 `"add"` |
| Dataset `baseline_id` | 없음(첫 `baseline`이 현재 구성) | `origin == "baseline"`인 레코드의 id(`c000`). 그런 레코드가 정확히 하나가 아니면 `seed` 종료코드 2 |
| Dataset `axes` | `key`·`name`·`direction`·`unit`·`noise` | + `numerator`·`denominator` (`recall` 재현율: "맞게 지지 판정한 양성 단위 수" ÷ "양성 단위 수", `specificity` 특이도: "맞게 기각한 음성 단위 수" ÷ "음성 단위 수". `store.MH_AXES`) |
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

다른 실험의 원장(`gate/scripts/mh_archive_e5_C2.jsonl` 등)도 같은 매핑 함수로 읽을 수 있는 형식이지만, `seed`가
가져오는 것과 완료 조건은 E4뿐이다.

## 7. 제한값

| 항목 | 값 | 넘으면 |
|---|---|---|
| Dataset당 구성 | 500개(`store.MAX_CONFIGS`). 예측 구성도 센다 | 새 구성 id의 측정 제출과 예측 기록(LLM 투입·에이전트 직접 추정·시드)이 409 `dataset_full`. 이미 있는 구성의 제출은 영향 없음 |
| Dataset당 겨냥셋 / 겨냥셋당 문항 | 500개 / 2,000개 | 409 `dataset_full` / 400 `invalid_targetset` |
| 판정 축 / 참고 필드 선언 | 2~3개 / 0~8개 | 400 `invalid_axes` / `invalid_reference_fields` |
| 코호트 `fixed` 키 | 16개 | 400 `invalid_cohort`(Dataset 생성 때) |
| 요청 본문 | 1바이트~256KB | 413 `too_large` |
| 원장 이벤트 한 줄 | 512KB | 413 `too_large` |
| `evidence.raw_files` | 100개 | 400 `contract_violation` |
| 붙여넣기 후보 본문 | 20~60,000자 | 400 `invalid_candidate` |
| 레포 README / 파일 트리 / 설정 파일 | 40KB(40,960바이트) / 경로 300개 / 6개·각 6KB(6,144바이트). 넘는 부분은 잘라 읽는다 | — |
| LLM 응답 / LLM 타임아웃 | 1MB / 180초(연결 테스트는 20초) | job 실패 |
| 동시 LLM 작업 | 1건 | 409 `intake_busy` |
| 원장 조회 한 쪽 | `limit` 1~500(기본 200) | 범위 안으로 맞춘다 |
