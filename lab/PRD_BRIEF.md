# PRD 작성 지시 — Pareto Frontier Lab (lab/)

너는 이 레포(pareto-measurement-gates)의 `lab/` 웹앱 기획자다. **코드는 쓰지 말고 PRD 문서만** `lab/PRD/`에 써라. 한국어로 쓰고, 코드 식별자는 영어로 둔다.

## 제품 한 줄
사용자가 루브릭(평가 기준)으로 축을 정하고, **자기 시스템의 하네스 구성들을 측정해 자기 파레토 전선 지도**를 만든다. 그 뒤에 새로 들어오는 것(외부 레포·스킬·파이프라인·하네스 변경)을 후보로 넣으면 전선 위 위치가 시각적으로 찍히고, 현재 시스템 대비 판정이 나온다. 판정 종류는 채택 / 전선 위 보존 / 탈락 / 미결 / 비교불가 / 미측정이다. 사람은 그 화면을 보고 결정한다. 이 앱은 논문(`gate/`, 루트 README, PAPER 관련 문서) **Section 3 판정 규칙의 운영·시각화판**이다. 새 이론이 아니다.

## 확정된 결정 (재질문 금지)
1. 위치: 이 공개 레포의 `lab/` 폴더. `lab/` 밖 기존 파일은 동결이다(논문 재현성). 판정은 `gate/scripts/mh_front.py`의 건전 구간 지배와 **의미가 동일해야** 한다. E4 원장(`gate/scripts/mh_archive_e4_C2.jsonl`)으로 패리티 테스트를 해서 같은 전선·쌍별 관계가 나와야 한다.
2. 범용성: 판정기와 지도는 도메인 무관하다. 축(이름·방향·단위)은 사용자가 정의한다. 측정 자체는 사용자 몫이다: "측정 결과 JSON 계약"과 예제 어댑터만 제공한다. 레포 URL만으로 자동 실측은 하지 않는다.
3. 예측 vs 확정: LLM이 레포·스킬 설명을 읽고 낸 위치는 **예측**이다. 지도에 속 빈 점 + '추정' 배지 + 범위 박스로 표시하고, 판정은 잠정 라벨만 붙인다. 실측값과 CI, 코호트를 제출하면 채운 점과 확정 판정으로 승격된다. LLM만으로 채택이나 탈락을 확정하지 않는다.
4. LLM 연결: OpenAI 호환 `/chat/completions` 엔드포인트 하나(URL, 모델, 키). Ollama·로컬·OpenRouter·Hermes api_server 모두 이 경로로 붙는다. 키는 서버에만 두고 gitignore 처리한다.
5. 운영 커맨드센터(:8899, `workspace/scripts/fleet_dashboard_server.py`)에 `/pareto/` 프록시 탭을 붙인다. 기존 `/farm/` 패턴을 따른다. 앱은 `/pareto/` 접두 아래에서도 동작해야 한다(상대 URL).
6. UI 품질이 핵심이다. 다크 기본에 라이트 토글, 갤럭시 폰 반응형, 접근성을 갖춘다. 지도에는 계단형 전선, CI 십자 또는 박스, 판정 색, 툴팁, 착지 애니메이션이 있어야 한다.
7. 안전: 제출된 레포 코드는 절대 실행하지 않는다(메타·README·트리만 읽기). 받은 텍스트는 이스케이프한다. 127.0.0.1에 바인드한다. 삭제는 하지 않는다. 밀려난 구성은 '비활성 제안'만 하고 결정은 사람이 한다.
8. 원장: append-only ledger에 입력 sha256, 판정, KST 시각을 남긴다(custody-lite).
9. 스택 지향: Python stdlib 백엔드와 vanilla JS + SVG를 쓴다. 빌드 단계·CDN·pip 의존성은 없다(오프라인 동작). 근거가 있으면 반론해도 된다.
10. 차별점(논문 연결): 후보마다 **겨냥 문제셋 인증**을 둔다. DolphinBench식 "후보 ON이면 통과, OFF면 실패"인 문항만 효과 측정 분모로 쓴다. reach=0이면 NOT_MEASURED로 처리한다. CI가 겹치면 UNRESOLVED로 두고 동률로 처리하지 않는다. 코호트가 다르면 INCOMPARABLE이다.

## 읽어야 할 것
- `gate/scripts/mh_front.py`: dominates / relation / validate_comparability / validate_axes
- `gate/harness_diet.py`: 판정 어휘
- `gate/scripts/frontier_map.py`: 2축 MVP와 admit()
- `gate/scripts/mh_archive_e4_C2.jsonl`: 실데이터
- 루트 README.md와 논문 관련 md(파일 목록은 직접 확인)
- `lab/judge.py`, `lab/server.py`, `lab/index.html`, `lab/test_judge.py`: **중단된 이전 프로토타입(미커밋·미검증)**. 재사용할 것과 버릴 것을 PRD 부록에 판정해라. 이 프로토타입을 정본으로 가정하지 마라.
- DolphinBench 참고 요약: 3축(정확도·비용·응답시간). 문항 인증은 메모리 있으면 2/2 통과, 없으면 2/2 실패. 웹 `paretoFront()`는 2D 점추정 계단이고 노이즈 처리와 판정 기능은 없다.

## 산출물 (lab/PRD/)
- `01_PRD.md`: 문제, 대상 사용자(우리 + 외부 하네스 운영자), 사용자 여정. 여정은 1) 기준 정의 2) 내 시스템 등록 3) 후보 투입 4) 예측 지도 5) 측정 제출 6) 확정 판정 7) 원장이다. 요구사항은 ID를 붙이고 각각 정상·예외·중단 판정 기준을 적는다. 하지 않는 것도 쓴다. 성공 기준은 측정 가능하게 쓴다.
- `02_DATA_MODEL.md`: Dataset(axes, cohort), Config(status: measured/predicted, values, CI, type: baseline|repo|skill|pipeline|harness), TargetSet 인증, Verdict, LedgerEvent, 측정 결과 JSON 계약 스키마와 예시를 넣는다. E4 원장을 변환하는 매핑도 넣는다.
- `03_PHASES.md`: Phase 1은 최소 세로 흐름이다(E4 + 합성 3축 데모, 기준 정의·등록, 지도, 측정 제출, 확정 판정, 패리티 테스트). Phase 2는 LLM 투입·예측이다. Phase 3은 커맨드센터 탭, 겨냥셋 인증 보조, 공개 준비다. Phase마다 완료 검증(실행 가능한 명령과 기대 결과)을 적는다.
- `04_PROJECT_SPEC.md`: 파일 구조(최소 파일), API 엔드포인트, 판정 알고리즘 의사코드(mh_front 동치 증명 포인트), UI 화면 명세(화면별 와이어 서술, 색 토큰, 모바일 배치, 접근성), LLM 프롬프트 계약(엄격 JSON 스키마, 파싱 실패 시 1회 재시도), 보안 규칙, "절대 하지 마" 목록, 테스트 계획(음성대조: 겹침=동률 규칙으로 되돌리면 테스트가 실패해야 함)을 담는다.
- `README.md`: 네비게이션.
- 미정 항목은 `[NEEDS CLARIFICATION]`으로 표시하되 내 추천 기본값을 같이 적어라.

출력 마지막에 각 파일의 줄 수와 [NEEDS CLARIFICATION] 목록을 요약해라.
