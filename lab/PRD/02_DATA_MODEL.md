# 02 · 데이터 모델 — Pareto Frontier Lab

작성일 2026-12-08 (KST). 모든 JSON 은 UTF-8, 키는 snake_case 영문. 숫자는 JSON number(bool 금지, NaN/Infinity 금지).

## 0. 개체 관계

```
Dataset 1 ── * Config ── 0..1 Prediction
   │             ├── 0..1 Targeting (TargetSet 인증)
   │             ├── 0..1 Verdict (등록 시점, 원장 고정)
   │             └── 0..* HumanDecision
   └── * LedgerEvent (append-only, 해시 체인)
```

파일 배치(데이터셋 하나 = 디렉터리 하나):

```
lab/data/<dataset>/
  state.json          # Dataset + Config[] 전체 (파생·덮어쓰기, 원자적 교체)
  ledger.jsonl        # LedgerEvent 1행씩 append-only
  inputs/<sha256>.json  # 원장 행이 가리키는 입력 원문
lab/data/settings.json  # LLM 연결 (0600, gitignore)
```

`lab/data/` 전체가 gitignore 대상이다. `seed` 명령이 E4·데모를 재생성한다.
`[NEEDS CLARIFICATION]` 데모 데이터셋을 커밋해 둘지. 추천 기본값: **커밋하지 않고** `seed` 로 생성(원장 타임스탬프가 커밋마다 바뀌는 잡음을 피한다).

## 1. Dataset

```json
{
  "schema": "pfl.dataset/1",
  "name": "e4",
  "title": "예시: E4 인용판정 하네스",
  "description": "pareto-measurement-gates E4 C2 원장. CI = ci_qid.",
  "synthetic": false,
  "created_at": "2026-12-08T14:19:00+09:00",
  "axes": [
    {"key": "recall", "name": "재현율", "direction": "higher", "unit": "", "rubric": "문제 주장 중 판정기가 잡은 비율"},
    {"key": "specificity", "name": "특이도", "direction": "higher", "unit": "", "rubric": "정상 주장 중 정상으로 둔 비율"}
  ],
  "cohort": {
    "dataset_sha256": "90282de0f713bc5f9b04c56d4b884525853531952517fac63d540f9c67aec183",
    "dataset_label": "SF-300 v2",
    "n_units": 300,
    "n_runs": 3,
    "evaluator": "claude-haiku-5-5"
  },
  "options": {"require_targeting": false, "certification_k": 2},
  "source": {"kind": "mh_archive", "file": "mh_archive_e4_C2.jsonl", "archive_sha256": "7bf8ad63…"},
  "configs": []
}
```

| 필드 | 제약 | 비고 |
|---|---|---|
| `name` | `^[a-z0-9_-]{1,40}$` | URL 세그먼트. 생성 후 불변 |
| `axes[]` | 2~6개, `key` 중복 금지 | 생성 후 불변 (FR-01) |
| `axes[].direction` | `higher` \| `lower` | 판정기는 `lower` 축을 부호 반전해 "클수록 좋음"으로 정규화 |
| `axes[].unit` | ≤20자, 표시 전용 | 판정에 쓰지 않음 |
| `axes[].rubric` | ≤800자 | LLM 예측 프롬프트와 툴팁에 쓰임 |
| `cohort` | 아래 §1.1 | 생성 후 불변 |
| `options.require_targeting` | bool, 기본 false | FR-41 |
| `options.certification_k` | int ≥1, 기본 2 | DolphinBench 2/2 |

### 1.1 Cohort (비교 가능성의 단위)

`mh_front.validate_comparability` 의 4필드와 1:1 대응이다.

| lab 필드 | mh_front 필드 | 검증 |
|---|---|---|
| `dataset_sha256` | `measurement.label_sheet_sha256` | 64 hex, 대소문자 무시 비교 |
| `n_units` | `measurement.n_units` | `int > 0` (bool 불가) |
| `n_runs` | `measurement.n_runs` | `int > 0` |
| `evaluator` | `harness.model` | 비어 있지 않은 문자열, 공백 제거 후 정확 일치 |

`dataset_label` 은 표시용이며 비교에 쓰지 않는다. 사용자가 자유 문자열을 넣으면 서버가 sha256 으로 접어 `dataset_sha256` 을 만들고 원문은 `dataset_label` 에 둔다.
`[NEEDS CLARIFICATION]` 필드명 `evaluator` vs 프로토타입의 `model`. 추천 **`evaluator`**: 범용 도메인에서 "모델"은 판정 대상일 수도 있어 혼동된다. 어댑터가 `harness.model → evaluator` 로 매핑한다.

## 2. Config

```json
{
  "id": "c302",
  "title": "c302 · JUDGE.def_supported",
  "type": "harness",
  "role": "incumbent",
  "status": "measured",
  "source_url": "",
  "note": "SUPPORTED 정의에 바꿔 말하기·결합·단순 계산 인정 문장 추가",
  "values": {
    "recall":      {"value": 0.8506, "ci": [0.7929, 0.9070], "ci_label": "ci_qid 95%"},
    "specificity": {"value": 0.8836, "ci": [0.8155, 0.9392], "ci_label": "ci_qid 95%"}
  },
  "cohort": {"dataset_sha256": "9028…", "n_units": 300, "n_runs": 3, "evaluator": "claude-haiku-5-5"},
  "targeting": null,
  "prediction": null,
  "verdict": { "…": "§4 Verdict" },
  "on_front": true,
  "dominated_by": [],
  "displaced_by": [],
  "live_relations": {"c000": {"relation": "unresolved", "axes": {"recall": "~", "specificity": "~"}}},
  "human_decision": null,
  "input_sha256": "efe3957d…",
  "measured_at": "2026-12-08T14:19:00+09:00",
  "predicted_at": null
}
```

| 필드 | 값 | 설명 |
|---|---|---|
| `type` | `baseline` \| `repo` \| `skill` \| `pipeline` \| `harness` | 출처 종류. 판정에는 영향 없음(`baseline` 은 겨냥 인증 면제) |
| `role` | `incumbent` \| `candidate` | 내 시스템 구성 vs 입장 후보. 화면 분류용. `incumbent` 는 전선 상태만, `candidate` 는 입장 판정을 표시 |
| `status` | `predicted` \| `measured` | 측정 제출로 `predicted → measured` 승격만 가능, 역방향 없음 |
| `values[axis]` | `{value, ci?, ci_label?}` | `ci` 없으면 폭 0 구간. `ci[0] ≤ value ≤ ci[1]` 필수 |
| `targeting` | §3 또는 null | |
| `prediction` | §2.1 또는 null | 승격 후에도 유령으로 보존 |
| `verdict` | §4 | 등록(또는 승격) 시점 판정. 이후 변하지 않음 |
| `on_front`, `dominated_by` | 파생 | 현재 풀 기준 매 조회마다 재계산 |
| `displaced_by[]` | 파생 누적 | 이 구성을 지배한 `ADOPT` 후보 id. "비활성 제안" 배지 근거 |
| `live_relations` | 파생 | 현재 전선 각 구성과의 관계(§4.2 기호) |
| `human_decision` | `{decision, at, note}` 또는 null | `decision ∈ {accept, hold, accept_deactivation, remeasure}` |

### 2.1 Prediction (Phase 2)

```json
{
  "ranges": {"recall": {"lo": 0.80, "hi": 0.90}, "specificity": {"lo": 0.85, "hi": 0.95}},
  "confidence": 0.35,
  "summary": "…3~5문장…",
  "layers": ["판정기 프롬프트"],
  "axes_affected": [{"axis": "recall", "direction": "up", "why": "…"}],
  "risks": ["…"],
  "measurement_plan": ["같은 300문항·3회·claude-haiku-5-5 로 측정"],
  "targeting_tests": [{"name": "…", "passes_with": "…", "fails_without": "…"}],
  "intake_sha256": "…",
  "llm": {"base_url_host": "127.0.0.1:8642", "model": "…"},
  "provisional": {"basis": "UNRESOLVED", "label": "추정: 미결 (예측 범위가 겹침)"}
}
```

`ranges` 는 모든 축에 대해 `lo ≤ hi` 유한수. 판정기는 `{value: (lo+hi)/2, ci: [lo, hi]}` 로 바꿔 **같은 함수**로 잠정 라벨을 낸다. 코호트는 없으므로 비교 가능성 검사는 **건너뛴다**(예측 전용 경로, 가짜 코호트를 만들지 않는다).

## 3. Targeting — TargetSet 인증

```json
{
  "schema": "pfl.targeting/1",
  "k": 2,
  "items": [
    {"id": "Q035-sf-Idrop015", "reached": true,  "with_runs": ["pass","pass"], "without_runs": ["fail","fail"]},
    {"id": "Q058-sf-S117",     "reached": true,  "with_runs": ["pass","fail"], "without_runs": ["fail","fail"]},
    {"id": "Q111-sf-Idrop008", "reached": false, "with_runs": [],              "without_runs": []}
  ],
  "summary": {"declared": 3, "reach": 2, "certified_gain": 1, "certified_regression": 0, "noisy": 1}
}
```

규칙(서버가 `summary` 를 재계산하며 제출된 `summary` 는 무시한다):

- `reached` = 개입 기회가 있었던 문항(`reach_check.py` 의미: 개입 **전** 기준선에서 대상이 후보 집합에 들어온 문항). 사용자가 선언한다.
- `certified_gain` = `reached` ∧ `with_runs` 가 `k` 개 모두 `pass` ∧ `without_runs` 가 `k` 개 모두 `fail`.
- `certified_regression` = `reached` ∧ with 전부 `fail` ∧ without 전부 `pass`.
- `noisy` = `reached` 이나 위 둘 다 아님.
- `reach = count(reached)`. **`reach == 0 → NOT_MEASURED`**.
- `with_runs`/`without_runs` 길이가 `k` 가 아니면 그 문항은 `noisy` 로 센다(인증 실패를 통과로 올리지 않음).
- 문항 id 는 `^[A-Za-z0-9._:-]{1,80}$`, 중복 금지, 최대 5,000개.

이 블록은 **축 값과 독립**이다. 전선 좌표는 전체 코호트에서 재고(비교 가능성), 겨냥 인증은 "이 효과가 후보 때문인가"를 가른다. 01 FR-41 의 `[NEEDS CLARIFICATION]` 두 건이 이 정의에 걸려 있다.

## 4. Verdict

```json
{
  "verdict": "UNRESOLVED",
  "reason": "미결 — c000 와 CI가 걸쳐 겹친다. 표본을 늘려 재측정",
  "recommendation": "표본을 늘려 같은 코호트에서 재측정. 그 전까지 더 단순한 구성 유지",
  "front_at_judgment": ["c000", "c301"],
  "relations": {
    "c000": {"relation": "unresolved", "axes": {"recall": "~", "specificity": "~"}},
    "c301": {"relation": "unresolved", "axes": {"recall": "~", "specificity": "~"}}
  },
  "dominated_by": [],
  "displaces": [],
  "targeting_flag": "not_certified",
  "judged_at": "2026-12-08T14:19:00+09:00",
  "rule": "sound-interval-dominance/annex4",
  "judge_version": "lab.judge/1"
}
```

### 4.1 판정 어휘 (6종, 닫힌 집합)

| `verdict` | 한국어 | 조건 |
|---|---|---|
| `NOT_MEASURED` | 미측정 | 축 값 누락·비유한·CI 형식 오류, 또는 `targeting.reach == 0`, 또는 `require_targeting` 인데 targeting 없음 |
| `INCOMPARABLE` | 비교불가 | 코호트 4필드 중 하나라도 누락·형식 오류·불일치 |
| `REJECT` | 탈락 | 전선 구성 중 하나 이상이 후보를 지배 |
| `ADOPT` | 채택 | 후보가 전선 구성 중 하나 이상을 지배 (REJECT 아님이 선행) |
| `UNRESOLVED` | 미결 | 위 둘 아님 ∧ 전선 구성과의 관계에 `unresolved` 가 하나 이상 |
| `KEEP_ON_FRONT` | 전선 위 보존 | 위 모두 아님 (관계가 전부 `tradeoff` 또는 `tie`, 또는 전선이 비어 있음) |

`targeting_flag ∈ {certified, zero_effect_reached, not_certified, not_applicable}`. `baseline` 은 `not_applicable`.

### 4.2 관계 기호

`relation ∈ {dominates, dominated, tradeoff, unresolved, tie}` (후보 기준). `mh_front.relation` 문자열과의 대응은 패리티 테스트가 고정한다:

| mh_front | lab |
|---|---|
| `x 지배` | `dominates` |
| `y 지배` | `dominated` |
| `트레이드오프(비지배)` | `tradeoff` |
| `미결(CI 겹침)` | `unresolved` |
| `동률(병존)` | `tie` |

축별 기호 `>`(후보 우세 확정) `<`(상대 우세 확정) `=`(접촉 또는 동일) `~`(걸쳐 겹침).

## 5. LedgerEvent

```json
{"seq": 12, "at": "2026-12-08T14:19:00+09:00", "event": "config.measure", "dataset": "e4",
 "config_id": "c302", "input_sha256": "efe3957d…", "verdict": "UNRESOLVED",
 "actor": "api", "prev_sha256": "3f1a…", "row_sha256": "9c0e…"}
```

| 필드 | 설명 |
|---|---|
| `seq` | 1부터 단조 증가 |
| `at` | KST(`+09:00`) ISO 8601, 초 단위 |
| `event` | `dataset.create` \| `config.register` \| `config.intake` \| `config.intake_failed` \| `config.measure` \| `config.decision` \| `settings.update` |
| `input_sha256` | 입력 원문의 canonical JSON(`sort_keys`, 구분자 `,` `:`, `ensure_ascii=False`) sha256. 원문은 `inputs/<sha>.json` |
| `verdict` | 판정 6종, 또는 `PREDICTED:<basis>`, `CREATED`, `DECISION:<decision>`, `FAILED` |
| `actor` | `api` \| `cli` \| `seed` \| `proxy:<ip>` |
| `prev_sha256` | 직전 행 `row_sha256`, 첫 행은 64개 `0` |
| `row_sha256` | `sha256(prev_sha256 ‖ canonical_json(row − row_sha256))` |

`settings.update` 는 키 원문을 입력 해시에 넣지 않는다(해시 대상에서 `api_key` 제거 후 `key_set: true/false` 만).

## 6. 측정 결과 JSON 계약 (사용자 → 앱)

사용자 측정 파이프라인이 만들어야 하는 유일한 산출물. 폼·붙여넣기·파일·CLI·API 가 전부 이 형식이다.

```json
{
  "schema": "pfl.measurement/1",
  "id": "my-reranker-v2",
  "title": "reranker v2 (bge-m3)",
  "type": "pipeline",
  "source_url": "https://github.com/example/reranker",
  "note": "top-20 → rerank → top-5",
  "cohort": {
    "dataset_sha256": "3b0c…(평가셋 파일 sha256)",
    "dataset_label": "qa-set-v3",
    "n_units": 200,
    "n_runs": 3,
    "evaluator": "grade_v3.py@a1b2c3d | claude-haiku-5-5"
  },
  "values": {
    "accuracy": {"value": 0.812, "ci": [0.771, 0.849], "ci_label": "bootstrap 95% (B=2000, seed=20260730, cluster=qid)"},
    "cost":     {"value": 1.42,  "ci": [1.38, 1.47],  "ci_label": "95% across runs"},
    "latency":  {"value": 2.1,   "ci": [1.9, 2.4]}
  },
  "targeting": { "schema": "pfl.targeting/1", "k": 2, "items": [ "…§3…" ] },
  "produced_by": {"tool": "my_eval.py", "revision": "a1b2c3d", "at": "2026-12-08T13:00:00+09:00"}
}
```

검증 순서와 결과:

1. 구조: `schema`, `id`, `cohort`, `values` 필수. 아니면 400(저장 안 함).
2. `values` 의 축 key 가 데이터셋 축에 없으면 무시 + `ignored_keys`. 데이터셋 축이 `values` 에 없으면 → `NOT_MEASURED`.
3. 각 값: 유한수. `ci` 있으면 `[lo, hi]` 유한수 ∧ `lo ≤ value ≤ hi`. 아니면 → `NOT_MEASURED`(이유에 축 key).
4. 값 범위 제한 없음(단위는 사용자 몫). `mh_front` 의 `[0,1]` 제한은 비율 축 전용이므로 범용판에서는 두지 않는다. 단 `direction=lower` 축은 부호 반전으로 정규화한다.
5. 코호트 → §1.1 → 불일치면 `INCOMPARABLE`.
6. `targeting` → §3.
7. 판정 → §4.

CLI 예:

```
python3 lab/server.py measure my-rag my-reranker-v2 --file m.json
```

### 6.1 예제 어댑터 (`lab/adapters/`)

| 파일 | 입력 | 출력 | Phase |
|---|---|---|---|
| `e4_archive.py` | `gate/scripts/mh_archive_*.jsonl` | Dataset + Config[] (§7 매핑) | 1 |
| `rows_bootstrap.py` | 문항별 CSV(`qid,run,pass_or_score,…`) | §6 JSON (stdlib `random` 클러스터 부트스트랩, B·seed 고정) | 3 |
| `harness_diet_json.py` | `harness_diet.py --json` 입력 형식(off/on 2점) | 2구성 Dataset(`quality` higher, `cost` lower) | 3 |

어댑터는 예시이며 판정기는 어댑터에 의존하지 않는다.

## 7. E4 원장 → lab 매핑

입력: `gate/scripts/mh_archive_e4_C2.jsonl` (append-only, 같은 `candidate_id` 여러 줄 → **마지막 줄이 최신**). `MH_EXP=E4` 축 = `(recall, specificity)`, 판정 CI = `ci_qid`.

| mh_archive 필드 | lab 필드 | 규칙 |
|---|---|---|
| `candidate_id` | `Config.id` | 그대로 |
| `origin == "baseline"` | `type = baseline`, 그 외 `type = harness` | |
| (전부) | `role = incumbent` | E4 는 "내 시스템" 예시 |
| `harness.edited_surface` | `title` | `"{id} · {', '.join(edited_surface) or '기준선'}"` |
| `harness.diff_from_parent` | `note` | |
| `objectives[axis].value` | `values[axis].value` | |
| `objectives[axis].ci_qid` | `values[axis].ci` | `ci_label = "ci_qid 95% (bootstrap B=2000 seed=20260730)"` |
| `objectives[axis].ci_claim` | (버림) | 판정에 쓰지 않음. `[NEEDS CLARIFICATION]` 보존 여부. 추천: `extra.ci_claim` 로 보존만 |
| `measurement.label_sheet_sha256` | `cohort.dataset_sha256` | |
| `measurement.n_units` / `n_runs` | `cohort.n_units` / `n_runs` | |
| `harness.model` | `cohort.evaluator` | |
| `sample_gate.passed == false` 또는 `objectives == null` | 제외(미측정 줄) | c000 첫 줄은 측정 전 스냅샷이라 건너뜀 |
| `status ∈ {INVALID, PRUNED, UNJUDGED, REJECTED_C0}` | 제외 | `mh_front.judgeable` 와 동일 |
| `reference_fields.*` | `extra.reference_fields` | 표시만(elapsed_median 등). 축이 아님 |
| (없음) | `targeting = null` → `targeting_flag = not_certified` | E4 는 겨냥 인증 데이터가 없다 |

Dataset 메타: `name="e4"`, `axes` 둘 다 `higher`, `cohort` 는 첫 측정 레코드에서, `source.archive_sha256` 는 파일 전체 sha256.

**패리티 기대값** (Phase 1 게이트):

```
front            == ["c000", "c301", "c302"]
dominated        == {}
relation(i, k)   == "unresolved"   for all i != k   (6쌍)
```

이는 `gate/scripts/mh_front_e4_C2.json` 의 `front`·`termination.all_axes_tied` 와 일치한다.

순차 등록 시 등록 시점 판정은 `c000: KEEP_ON_FRONT(첫 구성)`, `c301: UNRESOLVED`, `c302: UNRESOLVED` 가 된다(프로토타입 `lab/data/e4/ledger.jsonl` 실측과 같음).

## 8. 합성 3축 데모 (`demo`)

축: `quality`(higher, 점) · `cost`(lower, $/1k건) · `latency`(lower, 초). 코호트 `n_units=200, n_runs=3, evaluator="demo-evaluator"`. `synthetic: true` 배지 상시 표시.

구성 8개가 판정 6색을 모두 한 번씩 낸다: 기준선 A, 대형 판정기 B(트레이드오프), 경량 라우터 C, 중복 검색 단계 D(지배당함), 캐시+재정렬 E(ADOPT), 소표본 F(넓은 CI → UNRESOLVED), 다른 코호트 G(INCOMPARABLE), 지연 미측정 H(NOT_MEASURED). 예측 전용 가상 후보 1개(`example-fast-judge`, Phase 2 전에는 고정 JSON 으로 심는다). 겨냥 인증 예시로 E 에 `targeting`(reach 37, certified_gain 21)과 D 에 `reach=0` 변형 `D0` 를 둔다.

## 9. 상태 전이

```
(없음) ──intake(LLM)──▶ predicted ──measure──▶ measured
(없음) ──register/measure──────────────────▶ measured
measured ──(다른 후보 ADOPT)──▶ measured + displaced_by[]
measured ──decision──▶ measured + human_decision
```

`measured` 에서 나가는 전이는 없다. 삭제 전이도 없다.
