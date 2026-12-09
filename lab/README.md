# Pareto Frontier Lab

[English](README.en.md) | **한국어**

![Pareto Frontier Lab 개요: 기준선을 원점에 둔 사분면 판정 지도, 측정 → 판정 → 원장 흐름, 겨냥셋, 판정 6종](docs/overview.ko.png)

<sub>그림의 숫자는 테스트 실행 결과와 아래 검증 기록에서 채운다. 다시 만들기: `python3 lab/docs/make_figures.py`</sub>

**"이 후보를 넣거나 빼면 현재 시스템보다 나아지나?"** 에 답하는 로컬 웹앱이다. 현재 시스템(기준선)을
원점으로 한 사분면 지도에 후보가 찍히고 판정(채택 / 전선 위 보존 / 탈락 / 미결 / 비교불가 / 미측정)이
나온다. 후보를 누르면 8각 레이더 카드가 어디서 이기고 지는지 보여준다. 판정 규칙은
`gate/scripts/mh_front.py`의 건전 구간 지배와 같다. 기획 문서는 [`PRD/`](PRD/README.md).

구현된 범위: 사분면 지도와 판정, 8각 레이더 카드, 해시 사슬 원장(Phase 1R), LLM·에이전트 추정(Phase 2),
겨냥셋 인증 보조와 앞단 서버의 `/pareto/` 탭(Phase 3). 3축 등각 큐브는 없다(3축 Dataset이 생기면 만든다).

| 하고 싶은 일 | 볼 곳 |
|---|---|
| 5분 안에 띄워 보기 | [빠른 시작](#빠른-시작) |
| 그림을 읽는 법 | [화면 읽는 법](#화면-읽는-법) |
| 내 측정값을 넣기 | [내 시스템 넣기](#내-시스템-넣기), [계약 요약](#계약-요약) |
| 겨냥형 후보의 도달 문항을 검증받기 | [겨냥셋](#겨냥셋-겨냥형-후보의-도달-검증) |
| 재기 전에 범위를 가늠하기 | [후보 투입](#후보-투입-llm-추정-phase-2), [에이전트 직접 추정](#에이전트-직접-추정-llm-설정-없이) |
| 다른 대시보드의 탭으로 붙이기 | [`/pareto/` 탭](#pareto-탭-앞단-서버-아래에-붙이기) |
| 실제로 재 본 결과 보기 | [실측 사례 4건](CASES.md) — 판정 확정 1건, 미결 2건, 판정에 못 올린 1건과 한계 |

## 빠른 시작

Python 3.9 이상의 표준 라이브러리만 쓴다. pip 설치, 빌드 단계, CDN이 없다. 명령은 레포 루트에서 실행한다.

```bash
python3 lab/server.py seed                 # E4 원장과 합성 데모(가상 값)를 lab/data/ 에 만든다
python3 lab/server.py serve --port 5190    # http://127.0.0.1:5190/  (127.0.0.1 전용, Ctrl-C로 종료)
```

첫 화면은 `e4`다. 합성 데모(`demo`)의 숫자는 전부 **가상 값**이고, 모든 화면 위의 상단 띠와 레이더 카드에
"가상 값" 배지가 붙는다. 실측은 E4의 두 축뿐이다.

서버를 띄운 채 다른 터미널에서 후보 하나를 넣어 본다(예시 파일의 값은 가상 값이다).

```bash
python3 lab/server.py submit demo lab/examples/measurement.targeted.json --dry-run   # 판정만 본다
python3 lab/server.py submit demo lab/examples/measurement.targeted.json             # 원장에 기록
python3 lab/server.py front demo                                                     # 전선·선반 한 줄
python3 lab/server.py verify demo                                                    # 해시 사슬 검사
```

브라우저에서 Dataset을 `demo`로 바꾸면 방금 넣은 후보가 지도에 찍혀 있다. 합성 데모의 지도는 대략 이렇게
읽힌다(가상 값, 원점 = 기준선 S0).

```
  헛잡지 않기 Δ ↑
   상충(보존)        │        채택
        B            │   R3      A
  ───────────────── S0 ─────────────────→ 놓치지 않기 Δ
     D               │
        R2           │
   탈락              │        상충(보존)
  선반(지도 밖): G 비교불가 · I 미측정(도달 0)      K = 추정(속 빈 점)
```

화면은 Yooseong CI 토큰을 쓴다(잉크 네이비, 강조는 앰버 한 색, 라이트는 웜 페이퍼). 다크가 기본이고
머리 띠의 버튼으로 바꾼다. 그 옆의 `EN`/`한` 버튼은 화면 언어를 한국어(기본)와 영어 사이에서 바꾼다. 고른 값은
브라우저에 남고, 주소에 `?lang=en`을 붙여 강제할 수도 있다. 직접 입력한 글(Dataset·구성 이름)과 원장에 이미 저장된
문장은 번역하지 않는다. 글꼴은 설치된 Pretendard를 먼저 쓰고 없으면 시스템 한글 글꼴로 내려간다
(웹폰트를 내려받지 않는다).

| 명령 | 동작 |
|---|---|
| `seed [--only e4\|demo]` | 시드 Dataset 생성. 이미 있으면 건드리지 않는다 |
| `submit DATASET FILE [--dry-run]` | 측정 계약 제출. 종료코드 0 / 2 계약 위반 / 4 충돌(409) |
| `reference DATASET FILE [--dry-run]` | 참고 필드 계약 제출. 판정을 돌리지 않는다 |
| `front DATASET [--json]` | 기준선·전선·지배 맵·선반 한 줄 |
| `verify DATASET` | 원장 해시 사슬 검사. 끊기면 종료코드 1 |
| `hash FILE` | 파일 sha256 (코호트의 `eval_set_sha256`에 넣는다) |

원장 위치는 `--data DIR`(하위 명령 앞) 또는 환경변수 `PFL_DATA`로 바꾼다. 포트는 `PFL_PORT`, 레이더 눈금
배율은 `PFL_RADAR_GAIN`(기본 0.5). 앱은 원장을 지우거나 덮어쓰지 않는다. 시드를 다시 만들려면 사람이
`lab/data/{id}`를 옮긴 뒤 `seed`를 돌린다. 옛(v1) 원장은 읽지 않고 같은 안내를 낸다.

## 화면 읽는 법

### 사분면 지도 (판정은 여기서만 한다)

![합성 데모의 사분면 지도 화면](docs/screen-map-demo.png)

<sub>합성 데모(`demo`, 가상 값)에 겨냥형 예시 후보 `mem-skill-v2`를 넣은 화면. 다크 테마, 폭 1280px.</sub>

- **원점 = 기준선**(현재 시스템). 축은 기준선 대비 차이다. X = 놓치지 않기(해낸 것 ÷ 해야 할 것),
  Y = 헛잡지 않기(하지 말아야 할 행동을 안 한 비율). 둘 다 높을수록 좋고 CI가 필수다.
- **빗금 십자 띠 = 기준선의 95% CI.** 후보의 CI 박스가 띠에 걸치면 미결이다.

| 위치 | 판정 | 빼기 후보의 이름 |
|---|---|---|
| 우상 (띠 밖) | 채택 | `REMOVE` — 끄는 편이 낫다 |
| 좌하 (띠 밖) | 탈락 | `KEEP` — 레이어 유지 |
| 좌상·우하 (띠 밖) | 상충, 전선 위 보존. 사람이 결정 | `TEST_THIN` |
| 박스가 띠에 걸침 | 미결. 더 큰 코호트로 재측정 | `UNRESOLVED` |
| 지도 밖 선반 | 미측정(도달 0 포함) / 비교불가 | `NOT_MEASURED` / `INCOMPARABLE` |

- 버블 **크기 = 건당 토큰**(클수록 많이 쓴다), **테두리 굵기 = 부품 수**(가늘면 줄고 굵으면 늚), `?` = 값
  없음. 크기와 테두리는 판정에 쓰지 않는다. 비용은 판정 축이 아니다.
- 후보마다 가는 십자 오차막대(95% CI)가 있고, CI 상자는 표식에 올리거나 선택한 후보의 것만 그려진다.
  이름표는 id만 적는다(폰에서는 서로 겹치는 이름표만 숨긴다).
- 지도 위 한 줄 요약의 틀 색은 내용을 따른다(채택 후보 있음 = 초록, 미결뿐 = 황색, 그 밖 = 중립).
- 빼기 후보의 판정어는 한국어 뜻(제거 권고·유지·조건부 검토)이 주 라벨이고 영문(`REMOVE`·`KEEP`·
  `TEST_THIN`)은 옆의 작은 태그다.
- 범례는 두 줄이다. 첫 줄은 그 Dataset에 실제로 나온 판정 모양, 둘째 줄은 지도에 실제로 나온 부호의 작은
  칩(물음표 = 토큰 값 없음, 가로줄 = 빼기 후보, 고리, 흐림, 빗금 = 기준선 95% CI, 십자선 = 후보 95% CI)이다.
  긴 설명은 "지도 읽는 법"에 접혀 있다.
- 이름 끝의 "(가상)"은 화면에서만 뗀다. 가상 값 표시는 상단 띠와 레이더 카드 배지가 맡는다.
- 고리 = 서로 지배당하지 않는 구성(전선). "전선 계단" 토글은 기본으로 꺼져 있고 판정이 아니다.
- 속 빈 점과 점선 박스 = 예측. 실측을 제출해야 판정이 난다.

<img src="docs/screen-phone-demo.png" width="300" alt="폰 세로 폭의 사분면 지도 화면">

<sub>같은 화면을 폰 세로 폭(390px)으로 연 모습. 상세 패널은 아래의 시트로 내려간다.</sub>

### 8각 레이더 카드 (보여주기만 한다)

![후보 R1을 고른 상세 패널: 판정 배너와 8각 레이더 카드](docs/screen-detail-demo.png)

<sub>합성 데모의 빼기 후보 R1(가상 값). 오른쪽 패널에 판정 배너, 반원 요약 "성능 ~ · 운영 ▲", 축마다 기호가 보인다.</sub>

![R1의 8각 레이더 카드 확대](docs/screen-radar-demo.png)

<sub>같은 카드의 확대(2배율). 위 반원은 성능 4축, 아래 반원은 운영 4축이고 점선 원이 기준선이다. 면적과 모양은 판정이 아니다. 카드 아래 축별 표는 이 그림에서 감췄다(위의 패널 그림에 보인다).</sub>

- 점선 원이 기준선(반지름 1)이고 후보는 기준선 대비 상대 눈금이다. 8축 모두 바깥이 좋다.
- 위 반원은 성능 4축(정확성·안정성·안전성·결정률), 아래 반원은 운영 4축(자동성·속도·경제성·간결성).
- 축 옆 기호: `▲` 이김, `▼` 짐, `~` 구간이 겹침, `=` 맞닿음, `·` CI가 없어 비교 보류.
- **면적과 모양은 판정이 아니다.** 다각형은 채우지 않는다. 값이 없는 축은 회색 점선 "미측정"이고 그
  축에서 선이 끊긴다. 값을 끼워 넣지 않는다.
- 카드 제목의 큰 글자는 `성능 요약 · 운영 요약`이고, 사분면 판정은 그 아래 작은 글자다(판정은 위 콜아웃이
  한 번만 크게 말한다). 예: 합성 데모의 R1은 운영 축이 좋아졌어도 성능 구간이 겹쳐 "성능 ~ · 운영 ▲" /
  "사분면 판정: 미결 `UNRESOLVED`"다.
- 8축이 전부 미측정이면 카드가 한 줄("레이더 8축 — 전부 미측정")로 접혀 구간 블록 아래에 놓인다.
- 카드 아래의 표가 그림의 대체 표현이다(값, CI, 수집 시점, 출처).

### 3축 Dataset, 입력 폼, 원장

- 3축 Dataset의 판정은 **세 축 전체** 기준이다(채택 = 세 축 모두 우세, 탈락 = 모두 열세, 상충 = 엇갈림).
  투영 그림은 두 축만 보여 주므로, 그림에서 우상에 있어도 안 보이는 축에서 지면 상충이다. 그런 표식에는
  느낌표 딱지가 붙고, 툴팁과 구성 표의 "이유" 칸이 어느 축 때문인지 한 줄로 말한다.
- 입력 폼의 범위 안내(0~1, 하한 ≤ 값 ≤ 상한)는 미리 알려 주는 힌트일 뿐이고, 검증은 서버가 한다.
- 원장 화면은 표다(#, 시각, 종류, 구성, 판정, 사슬 `이전 → 이 줄`, 입력 해시). 해시는 눌러서 복사한다.

![원장 화면: 이벤트마다 종류, 구성, 판정, 해시 사슬이 한 줄](docs/screen-ledger-demo.png)

<sub>합성 데모의 원장(이벤트 15건). 시드, 겨냥셋 인증, 측정 제출이 덧붙여진 순서대로 남는다.</sub>

### 빼기 후보 (하네스 덜어내기)

기준선은 레이어를 켠 현재 시스템이고, 빼기 후보는 레이어 하나를 끈 시스템이다. 계약의 `config.kind`를
`"remove"`로 낸다. 판정 계산은 더하기와 같고 화면 이름만 `gate/harness_diet.py`의 어휘로 바뀐다.
`REMOVE`가 나와도 앱은 아무것도 끄거나 지우지 않는다. 제거 승인은 사람이 "메모" 결정으로 사유와 함께
남긴다. lab은 운영비를 판정 축으로 쓰지 않으므로, 성능이 겹치고 운영만 좋아진 후보는 `harness_diet`와 달리
`UNRESOLVED`다.

## 내 시스템 넣기

측정은 사용자의 러너가 한다. lab과의 접점은 계약 두 개다([PRD/02_DATA_MODEL.md §4](PRD/02_DATA_MODEL.md)).
예시는 `examples/`에 있다.

1. **Dataset을 만든다**(웹의 "새 Dataset"). 판정 축 2개(분자·분모 정의 필수), 수집할 참고 필드(레이더
   8축 중 선택), 기준선 id, 코호트를 적는다. 만든 뒤에는 바꿀 수 없다.
2. **기준선을 먼저 낸다.** `config.type`이 `baseline`인 `pfl.measurement/2`. 기준선이 없으면 후보는 409
   `baseline_required`로 거부된다.
3. **후보를 낸다.** `config.kind`가 `add`(더하기) 또는 `remove`(빼기).
4. **참고 필드는 같은 계약의 `reference`에 싣거나** `pfl.reference/1`로 나중에 따로 낸다. 값마다 건수
   `n`, 수집 시점 `collected_at`, 출처 `source`가 필수다.

```bash
python3 lab/examples/adapter_csv.py lab/examples/runs.sample.csv \
    --id my-skill --type skill --kind add --title "내 스킬" --axis no_miss --axis no_false \
    --eval-set-sha256 dededededededededededededededededededededededededededededededede \
    --fixed model=demo-model --fixed ci=bootstrap-95 > my-skill.json
python3 lab/server.py submit demo my-skill.json --dry-run     # 판정만 보고 원장은 그대로
python3 lab/server.py submit demo my-skill.json
python3 lab/server.py reference demo lab/examples/reference.sample.json --dry-run
```

어댑터는 CSV(`unit_id`, `run`, 판정 축마다 0~1 값의 열 하나)를 읽어 문항 단위 부트스트랩 CI를 붙인다.
CI를 내는 한 가지 방법의 예시일 뿐이고, 샘플 CSV의 값은 가상 값이다.

닫힌 쪽으로 실패한다. 코호트가 없거나 다르면 `INCOMPARABLE`, 축 값·CI가 없거나 reach가 0이면
`NOT_MEASURED`, CI가 걸쳐 겹치면 `UNRESOLVED`다. 형식이 틀린 값(NaN, `lo > hi`, [0,1] 밖, 모르는 축,
선언하지 않은 참고 필드)은 400이고 원장에 남지 않는다. 판정을 받은 구성은 같은 코호트에서 다시 제출할 수
없다(409). 기준선은 사람이 "기준선으로 지정" 결정으로 바꾸고, 그러면 현재 판정이 새 기준선 대비로 다시
계산된다(제출 당시 판정은 원장에 그대로 남는다).

## 계약 요약

정본은 [PRD/02_DATA_MODEL.md](PRD/02_DATA_MODEL.md)다. 아래는 손으로 쓸 때 필요한 최소다.

| 계약 | 어디로 | 필수 | 판정 |
|---|---|---|---|
| `pfl.measurement/2` | `POST api/datasets/{id}/measurements`, CLI `submit` | `config{id,type,kind}`, `cohort`, `values{축: {value, ci[lo,hi]}}`, 기준선이 아니면 `target` | 한다 |
| `pfl.reference/1` | `POST api/datasets/{id}/references`, CLI `reference` | `config_id`, `reference{축: {value, ci, n, collected_at, source}}` | 안 한다 |
| TargetSet | `POST api/datasets/{id}/targetsets` | `id`, `config_id`, `certifier`, `rule{k:2}`, `n_tried`, `n_certified`, `items` 또는 `items_sha256` | 안 한다 |
| 추정 | `POST api/datasets/{id}/estimates` | `title`, `type`, `kind`, `text`, `model`, `estimate` | 안 한다 (추정 라벨만) |

- 판정 축 값은 0~1 비율이고 CI가 필수다. 높을수록 좋다.
- `cohort`는 `eval_set_sha256`·`n_units`·`n_runs`·`fixed{}`이고 Dataset과 한 글자라도 다르면 비교불가다.
- `target`은 `{"scope": "all"}` 또는 `{"scope": "targeted", "reach": N, "target_set_id"?, "effect"?}`.
- 모든 쓰기는 `Content-Type: application/json`, 본문 256KB 이하다. 오류는 `{"error": {"code", "message", "field"?}}`.
- `measurements`와 `references`는 `?dry_run=1`을 붙이면 원장에 쓰지 않는다.

## 겨냥셋 (겨냥형 후보의 도달 검증)

일부 문항만 겨냥하는 후보(`target.scope: "targeted"`)는 "겨냥한 문항에 실제로 닿았는가"를 먼저 보여야 한다.
닿지 않은 후보의 순효과 0은 "효과 없음"이 아니라 "재지 못함"이기 때문이다.

- **인증 규칙.** 문항마다 후보를 켠(ON) 2회, 끈(OFF) 2회를 돌린다. ON `[1,1]`이고 OFF `[0,0]`인 문항만
  인증된다. 한 번이라도 엇갈리면 인증이 아니다.
- **서버가 다시 센다.** 문항별 결과(`items`)를 내면 서버가 인증 문항 수를 세고, 적어 낸 `n_tried`·
  `n_certified`와 다르면 400 `count_mismatch`로 거부한다. 문항을 내지 않고 `items_sha256`만 낼 수도 있지만
  그러면 화면에 "서버가 세지 못한 신고값"으로 표시된다.
- **reach 대조.** 측정의 `target.target_set_id`가 등록된 겨냥셋을 가리키면 `reach`가 인증 문항 수와 같아야
  한다(다르면 400). 인증 문항이 0개면 reach도 0이고 판정은 미측정이다. 등록되지 않은 id면 reach는 자기
  신고로 남고 경고가 붙는다.
- **인증 주체.** `certifier`는 `oracle`(후보와 독립된 채점기) 또는 `candidate`(후보 자신). 후보 자신이면
  `self_certified: true`가 되어 "자기 인증" 딱지가 붙는다.
- **판정에 쓰지 않는다.** 겨냥셋과 '겨냥 효과' 패널(문항 분류, 측정에서의 ON·OFF 통과 수)은 상세 패널에
  보이기만 한다. 판정 축 값은 언제나 전체 코호트에서 잰 값이고, 겨냥셋은 그 분모가 아니다.

```bash
curl -s -X POST -H "Content-Type: application/json" \
    --data-binary @lab/examples/targetset.sample.json \
    http://127.0.0.1:5190/api/datasets/demo/targetsets
```

예시는 20문항을 시도해 17문항이 인증된 겨냥셋이고(가상 값), `measurement.targeted.json`의 reach 17과 짝이다.
등록은 측정 제출보다 먼저 하는 것이 순서다. 화면에서는 원장 화면의 "겨냥셋" 버튼이나 `#/d/{id}/targets`에서
문항을 한 줄씩(`문항id ON1 ON2 OFF1 OFF2`) 적어 등록한다. 겨냥셋은 고치거나 지울 수 없고, 다시 인증했으면
새 id로 등록한다.

![상세 패널의 겨냥 효과 상자](docs/screen-target-effect.png)

<sub>위 예시(가상 값)를 등록하고 측정을 제출한 뒤 상세 패널에 나오는 "겨냥 효과" 상자. 판정에는 쓰지 않는다.</sub>

## 후보 투입 (LLM 추정, Phase 2)

아직 재지 않은 후보의 **판정 축 범위**를 LLM에게 추정시킨다. 추정은 지도에 속 빈 점과 "추정"으로 시작하는
라벨로만 놓이고, 전선·판정·비활성 제안·레이더에 들어가지 않는다. 같은 구성 id로 실측을 제출하면 판정은
실측만으로 나고 예측은 기록("예측 대비 실측")으로 남는다.

1. **LLM 설정**(Dataset 목록 아래의 "LLM 설정", 또는 `#/settings`). OpenAI 호환 `chat/completions`
   엔드포인트의 주소와 모델, 필요하면 API 키를 적는다. 저장 위치는 `lab/data/settings.json`(권한 0600,
   커밋 대상 아님)이고 환경변수 `PFL_LLM_BASE_URL`·`PFL_LLM_MODEL`·`PFL_LLM_API_KEY`가 있으면 그쪽이
   우선한다. 키는 화면·응답·원장·로그에 돌아오지 않는다(저장 여부와 가린 꼴만 보인다).
   주소를 이 기기 밖의 다른 주소로 바꾸면 저장된 키는 지워진다(환경변수 키는 그대로). 그 주소용 키를 같이 적는다.
2. **이 기기 밖의 엔드포인트**(주소가 `localhost`·루프백 IP가 아님)는 https만 받고, 설정 화면에서 전송을
   확인하기 전에는 연결 테스트도 투입도 409 `egress_unconfirmed`로 거부한다. 확인은 그 주소에만 유효하다.
   나가는 것은 판정 축 정의, 문항 수·반복 횟수, 기준선·전선 구성의 판정 축 값, 후보 자료뿐이다. 평가셋
   해시, 고정 조건, 원장, 참고 필드 값, 다른 Dataset은 보내지 않는다.
3. **투입**(Dataset 요약 패널의 "후보 투입", 또는 `#/d/{id}/intake`). 글을 붙여넣거나 공개 GitHub 레포
   주소(`https://github.com/{owner}/{repo}`)를 넣고 더하기·빼기를 고른다. 레포는 설명·README(40KB)·파일
   목록(300개)·정해진 이름의 설정 파일(각 6KB)만 읽는다. 내려받거나 실행하지 않는다.
4. 추정은 job으로 돈다(한 번에 한 건). LLM 응답이 스키마를 어기면 사유를 붙여 한 번만 다시 묻고, 또
   어기면 구성을 만들지 않고 원장에 `intake_failed`를 남긴다. 네트워크·HTTP 오류는 다시 묻지 않는다.

LLM 설정 변경과 연결 테스트는 프록시를 거친 요청(`X-Forwarded-For` 등)이면 403 `local_only`다.

### 에이전트 직접 추정 (LLM 설정 없이)

이미 에이전트(Claude Code, Hermes, Codex 등)를 쓰고 있다면 lab이 LLM을 부를 필요가 없다. 에이전트가
지시를 읽고 추정 JSON을 직접 만들어 넣는다. 주소·키·원격 전송 확인이 필요 없고, 추정 모델은 **사용자가
쓰는 에이전트의 모델**이다(기본값 없음).

1. `GET /api/datasets/{id}/estimates/brief` — LLM 경로와 같은 지시(`system`)·출력 스키마(`schema`)·자료(`send`).
2. `POST /api/datasets/{id}/estimates` — `{title, type, kind, text, model, estimate}`. `model`은 추정을 만든
   모델 이름(필수, 1~120자), `estimate`는 스키마를 따른 객체다. 검증·CI 폭 넓히기·원장 기록은 LLM 경로와
   같고, 원장 actor는 `agent`, 구성 `source.mode`는 `agent`다. 스키마 위반은 400 `invalid_estimate`(재질문 없음).

## `/pareto/` 탭 (앞단 서버 아래에 붙이기)

lab은 127.0.0.1에만 바인드한다. 다른 기기(폰)에서 보려면 이미 쓰는 대시보드나 리버스 프록시가
`/pareto/` 아래로 넘겨 주면 된다. 정적 파일과 API 호출이 전부 상대 URL이고 화면 이동은 해시(`#/…`)라서
lab은 접두를 몰라도 된다. 프록시가 지킬 규칙은 [PRD/04_PROJECT_SPEC.md §2.4](PRD/04_PROJECT_SPEC.md)에 있다.

| 항목 | 규칙 |
|---|---|
| 업스트림 | `127.0.0.1:5190` (lab을 다른 포트로 띄웠으면 그 주소) |
| `/pareto` | 302 → `/pareto/` |
| 경로 | 접두 `/pareto`를 떼고 넘긴다 (`/pareto/api/x` → `/api/x`). `Host`는 업스트림 주소로 바꾸고 `Origin`은 넘기지 않는다 |
| 읽기(GET) | 그대로 넘긴다 |
| 쓰기(POST) | `api/datasets`, `…/measurements`, `…/references`, `…/decisions`, `…/candidates`, `…/targetsets`만. 같은 출처의 페이지에서 온 요청이고 소유자 기기일 때만 넘긴다 |
| 막는 것 | `api/settings`, `api/settings/test`의 POST는 403. LLM 설정은 lab을 띄운 기기에서 직접 열어 바꾼다 |
| 한도 | 본문 256KB, 응답 대기 15초 |
| lab이 꺼져 있을 때 | 502와 "서버가 꺼져 있다"는 안내. 앞단 서버의 다른 화면은 영향받지 않는다 |

탭으로 열면 LLM 설정 화면은 읽기 전용으로 보인다. 에이전트 직접 추정의 POST(`…/estimates`)는 허용 목록에
없으므로 lab 주소(`127.0.0.1:5190`)로 직접 보낸다. "소유자 기기"를 어떻게 가리는지는 앞단 서버의 몫이다
(예: 사설망의 기기 신원). lab은 인증 기능이 없으므로 가드 없는 프록시 뒤에 두지 않는다.

## 테스트

```bash
python3 -m unittest discover -s lab/tests -t lab
python3 -m unittest discover -s lab/tests -t lab -p "test_parity.py" -v
python3 -m unittest discover -s lab/tests -t lab -p "test_targetset.py" -v
python3 -m unittest discover -s lab/tests -t lab -k NegativeControl -v
node --check lab/static/app.js             # 선택. 프런트 문법 검사 (Node가 있을 때)
```

패리티 테스트는 `gate/scripts/mh_front.py`를 읽기 전용으로 import해 E4 원장, 합성 pool, 무작위 구간
쌍에서 전선·지배 맵·쌍별 관계를 대조한다. 음성대조는 규칙을 일부러 망가뜨려(겹침 = 동률, 레이더 면적으로
판정, 미측정 축 채우기 등) 테스트가 실패하는지 본다. 테스트의 임시 원장은 `lab/.tmp/` 아래에 만들고 지운다.

## 구조

| 파일 | 역할 |
|---|---|
| `judge.py` | 순수 판정 함수 (import는 `math`뿐). 판정 축 2~3개, 기준선 대비 6종 판정, 빼기 어휘 |
| `radar.py` | 레이더 카드의 표시 계산 (상대 눈금, 기호). 판정을 만들지 않는다 |
| `store.py` | 원장 덧붙이기·재생, 정규 JSON 해시 사슬, 계약 검증, `mh_archive` 매핑 |
| `intake.py` | LLM 설정, 공개 레포 읽기, LLM 호출과 응답 검증, 투입 job. 원장에는 예측과 투입 실패만 쓴다 |
| `server.py` | HTTP 서버(127.0.0.1, Host·Origin 가드, CSP `script-src 'self'`)와 CLI |
| `static/` | `index.html`, `app.js`, `app.css`. 브라우저는 서버가 준 판정과 눈금을 그리기만 한다 |
| `examples/` | 예제 어댑터, 샘플 CSV, 계약 예시 4개, 겨냥셋 예시 1개. 값은 전부 가상 값 (E4 c302 예시만 공개 원장의 값) |
| `data/` | 런타임 원장 (`{dataset}/ledger.jsonl`). 커밋하지 않는다 |
| `docs/` | 이 문서와 [CASES.md](CASES.md)의 그림. 인포그래픽 원본(HTML 틀, 자료 JSON)과 다시 만드는 스크립트 `make_figures.py`·`capture_screens.py` |

## 구현 메모와 한계

- **PRD와 다르게 한 곳.**
  - 지도의 계단에 넣을 구성은 서버가 `stairs`로 내려준다(브라우저에 지배 계산을 두지 않는다).
  - 레이더의 후보 다각형은 **채우지 않고**, 축 이름표에는 이름과 기호만 싣는다(값은 아래 표). 면적이 판정처럼
    읽히는 것과 380px 패널에서 글자가 넘치는 것을 피하려는 선택이다(PRD 04 §4.3도 이에 맞췄다).
  - 3축 Dataset의 8칸 표와 투영 3장은 코드만 있고 시드에 3축 Dataset이 없어 화면으로 확인하지 못했다.
    등각 큐브는 없다(판정 축이 3개인 Dataset이 실제로 생기면 만든다).
  - TargetSet의 문항 형식(`items[{id, on[2], off[2]}]`)과 문항 분류 4종(인증·역효과·효과 없음·흔들림)은
    PRD 02 §2.9에 있다. `items` 없이 `items_sha256`만 내는 등록도 받는다(검증 안 됨으로 표시).
- **Python 버전.** 테스트는 3.9와 3.14에서 돌렸다.
- **겨냥셋은 실행하지 않는다.** lab은 문항을 돌리지 않고 제출된 ON·OFF 결과를 다시 셀 뿐이다. 결과 자체가
  정직한지는 인증 주체(`certifier`)의 몫이다. 겨냥셋을 등록하지 않은 측정의 reach는 여전히 자기 신고다.
  측정의 `target.effect`도 자기 신고다. 겨냥셋을 측정보다 늦게 등록하면 reach는 거슬러 검증되지 않고,
  상세 패널에 대조 결과만 표시된다.
- **`/pareto/` 탭**은 한 대시보드의 프록시 구현으로 확인했다(302/200/403/502, 폰 세로 화면 포함).
- **LLM 투입**은 가짜 엔드포인트(테스트 안의 stdlib 서버)로만 시험했다. 실제 LLM·실제 GitHub로는 한 번도
  돌리지 않았다. 투입 job의 상태는 메모리에만 있어 서버를 끄면 진행 중이던 job은 사라진다(원장에는 끝난
  결과만 남는다). 테스트의 가짜 서버가 붙는 주소는 127.0.0.1뿐이다.
- **하단 시트**는 버튼으로 접힘 → 반 → 전체를 바꾼다. 끌기 제스처는 없다.
- **브라우저 자동 검증이 없다.** 지도·레이더·시트·키보드·대비의 실제 화면 확인은 PRD 03의 V1R-10
  체크리스트를 사람이 걸어야 한다. 아래 기록에 남긴다.
- 해시 사슬은 실수와 단순 변조를 드러낼 뿐, 파일을 직접 고칠 수 있는 공격자를 막지 못한다.

## 검증 기록

| 날짜 | 항목 | 결과 |
|---|---|---|
| 2026-12-08 | Phase 1R 자동 검증 (unittest, 패리티, 음성대조) | 테스트로 실행. 건수는 구현 보고 참조 |
| — | V1R-10 화면 체크리스트 (사람) | 미실시 |
| 2026-12-08 | Phase 2 자동 검증 V2-1 (`test_intake.py`, 가짜 엔드포인트) | 테스트로 실행. 건수는 구현 보고 참조 |
| — | V2-2 실제 로컬 엔드포인트로 연결 테스트·투입 (사람) | 미실시 |
| 2026-12-09 | Phase 3 V3-1 프록시 경로 (사본 서버), V3-3 `test_targetset.py` | 실행. 건수는 구현 보고 참조 |
| 2026-12-09 | V3-2 폰에서 탭 확인 (사람) | 통과 |
| 2026-12-09 | SC-11 깨끗한 환경 재현: `python:3.12-slim`·`python:3.9-slim`, 네트워크 없음, pip 0회. 빠른 시작 → 어댑터 → 자기 후보 판정 | 둘 다 exit 0, 판정까지 1~2초, unittest 215 OK (`188a9e7` 기준 재실행) |
| 2026-12-09 | 문서용 화면 캡처 8장 (`docs/capture_screens.py`, headless Chrome, 임시 원장) | 그림으로 남김. 화면을 찍었을 뿐 V1R-10 체크리스트를 대신하지 않는다 |
