# Pareto Frontier Lab — PRD 모음 (`lab/PRD/`)

작성일 2026-12-08 (KST). 코드 없음. `lab/` 웹앱을 짜기 전에 읽는 문서다.

## 한 줄

사용자가 루브릭으로 축을 정하고 자기 하네스 구성들을 측정해 **자기 파레토 전선 지도**를 만든 뒤, 새로 들어오는 레포·스킬·파이프라인·하네스 변경을 후보로 올려 **채택 / 전선 위 보존 / 탈락 / 미결 / 비교불가 / 미측정** 판정을 눈으로 보고 사람이 결정한다. `gate/scripts/mh_front.py` 건전 구간 지배(부속서4)의 운영·시각화판이며 새 이론은 없다.

## 읽는 순서

| 문서 | 무엇 | 누가 먼저 읽나 |
|---|---|---|
| [01_PRD.md](01_PRD.md) | 문제·사용자·7단계 여정·요구사항(FR/NFR, 정상·예외·중단)·하지 않는 것·성공 기준 | 모두 |
| [02_DATA_MODEL.md](02_DATA_MODEL.md) | Dataset·Config·Targeting·Verdict·LedgerEvent 스키마, **측정 결과 JSON 계약**, E4 원장 매핑, 데모 데이터 | 백엔드·어댑터 작성자, 외부 사용자 |
| [03_PHASES.md](03_PHASES.md) | Phase 1(세로 흐름+패리티) → 2(LLM 예측) → 3(커맨드센터 탭·겨냥 보조·공개). 단계별 **실행 가능한 완료 검증 명령과 기대 결과** | 구현자·검수자 |
| [04_PROJECT_SPEC.md](04_PROJECT_SPEC.md) | 파일 구조, API, 판정 의사코드와 mh_front 동치 증명 포인트, UI 화면·색 토큰·모바일·접근성, LLM 프롬프트 계약, 보안, "절대 하지 마", 테스트 계획, **부록 A 프로토타입 재사용/폐기 판정** | 구현자 |

## 확정된 결정 (요약 — 재질문 금지)

1. 위치 `lab/`. `lab/` 밖 동결. 판정 의미 = `mh_front.dominates/relation`. E4 원장 패리티 필수.
2. 도메인 무관. 축·방향·단위는 사용자 정의. 측정은 사용자 몫, 앱은 계약과 예제 어댑터만.
3. LLM 위치는 **예측**(속 빈 점·'추정' 배지·범위 박스·잠정 라벨). 실측 제출 뒤에만 확정.
4. LLM 은 OpenAI 호환 `/chat/completions` 하나. 키는 서버 파일(0600, gitignore).
5. 운영 커맨드센터(:8899) `/pareto/` 프록시 탭, `/farm/` 패턴. 상대 URL.
6. 다크 기본·라이트 토글·갤럭시 반응형·접근성. 계단 전선·CI 박스·판정 색·툴팁·착지 애니메이션.
7. 레포 코드 실행 금지, 이스케이프, 127.0.0.1, 삭제 없음, 밀려난 구성은 비활성 **제안**만.
8. append-only 원장(입력 sha256·판정·KST, 해시 체인).
9. Python stdlib + vanilla JS/SVG. 빌드·CDN·pip 없음.
10. 후보별 겨냥 문제셋 인증. reach=0 → NOT_MEASURED. CI 겹침 → UNRESOLVED(동률 아님). 코호트 다름 → INCOMPARABLE.

## 정본 참조 (읽기 전용)

- `gate/scripts/mh_front.py` — `dominates / relation / validate_comparability / validate_axes`
- `gate/PARETO_META_HARNESS_PREREG_ADDENDUM4.md` — CI 겹침 = 미결(동률 아님), 추이성 실측
- `gate/harness_diet.py` — 판정 어휘 KEEP/REMOVE/TEST_THIN/EQUAL/UNRESOLVED/NOT_MEASURED/INCOMPARABLE
- `gate/scripts/frontier_map.py` — 2축 MVP `admit()`
- `gate/scripts/mh_archive_e4_C2.jsonl`, `mh_front_e4_C2.json` — 패리티 실데이터와 기대 전선
- `docs/TARGETING_REACH_NOTE.md`, `gate/reach_check.py` — 도달 분모
- `DECISIONS.md` — 리뷰 거부 기록(custody KEEP ↔ diet EQUAL 비치환 등)

## `[NEEDS CLARIFICATION]` 목록 (추천 기본값 포함, 위치)

| # | 항목 | 추천 기본값 | 위치 |
|---|---|---|---|
| 1 | 논문 "Section 3" 의 레포 내 대응 | DESIGN §4·§4.4·§5.3 + 부속서4 + harness_diet 독스트링 + TARGETING_REACH_NOTE 를 §3 정본으로 간주 | 01 §0 |
| 2 | 축 상한 | 6 (6축이면 경고) | 01 FR-01 |
| 3 | 겨냥 인증 분모 | 분모 = reach(개입 기회 문항), 분자 = certified_gain(ON k/k pass ∧ OFF k/k fail). 전선 축은 전체 코호트 | 01 FR-41 |
| 4 | `require_targeting` 기본값 | false(우리 데이터셋은 true) | 01 FR-41 |
| 5 | 트레이드오프+미결 혼합 시 판정 | UNRESOLVED 우선(fail-closed) | 01 FR-50 |
| 6 | 데모 데이터 커밋 여부 | 커밋하지 않고 `seed` 생성 | 02 §0 |
| 7 | 코호트 필드명 | `evaluator` (`model` 대체) | 02 §1.1 |
| 8 | E4 `ci_claim` 보존 | `extra.ci_claim` 로 보존만 | 02 §7 |
| 9 | 포트 | 5190 (`PFL_PORT`) | 04 §1 |
| 10 | 프록시 업스트림 env | `PARETO_UPSTREAM=127.0.0.1:5190` | 04 §7 |

닫는 시점은 [03_PHASES.md](03_PHASES.md) 마지막 표.
