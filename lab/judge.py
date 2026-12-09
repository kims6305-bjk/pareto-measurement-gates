"""N축 건전 구간 지배 판정기. 순수 함수 — 파일·시계·네트워크·난수를 모른다.

정본: lab/PRD/04_PROJECT_SPEC.md §3 (의사코드, mh_front 동치 포인트 EP-1~11),
      lab/PRD/02_DATA_MODEL.md §3.2 (판정 순서), §3.4 (판정 어휘).

규칙 (닫힌 쪽으로 실패):
- x 가 y 를 지배 ⟺ 모든 축에서 x.lo ≥ y.hi (접촉 허용) 이고 한 축 이상에서 x.lo > y.hi.
- CI 가 걸쳐 겹치면 그 축은 미결이다. 동률로 세지 않는다 (부속서 4).
- 코호트가 다르거나 없으면 INCOMPARABLE, reach 0·축 값 없음·CI 없음은 NOT_MEASURED.
  검사 순서는 코호트 → 측정 여부 → 기준선과의 쌍별 관계.
- 후보의 판정은 기준선(현재 시스템) 하나와의 쌍별 관계다. 입력은 판정 축 값뿐이다.

이 모듈에 규칙을 끄는 스위치는 없다. 음성대조는 테스트가 함수를 바꿔 끼워서 한다.
"""
from __future__ import annotations

import math

JUDGE_VERSION = "pfl-judge/2"
EPS = 1e-9                                   # mh_front.EPS 와 같은 값 (NC-09)

VERDICTS = ("INCOMPARABLE", "NOT_MEASURED", "REJECT", "ADOPT", "UNRESOLVED", "KEEP_ON_FRONT")
DOMINANCE_VERDICTS = ("REJECT", "ADOPT", "UNRESOLVED", "KEEP_ON_FRONT")
BASELINE = "BASELINE"                        # 판정이 아니라 표식. VERDICTS 6종에 세지 않는다
POOL_VERDICTS = DOMINANCE_VERDICTS + (BASELINE,)
COHORT_FIELDS = ("eval_set_sha256", "n_units", "n_runs", "fixed")

VERDICT_OF = {"dominates": "ADOPT", "dominated": "REJECT", "unresolved": "UNRESOLVED",
              "tradeoff": "KEEP_ON_FRONT", "tie": "KEEP_ON_FRONT"}
SCREEN = {"ADOPT": "채택", "REJECT": "탈락", "KEEP_ON_FRONT": "전선 위 보존", "UNRESOLVED": "미결",
          "NOT_MEASURED": "미측정", "INCOMPARABLE": "비교불가", BASELINE: "기준선"}
DIET = {"ADOPT": "REMOVE", "REJECT": "KEEP", "UNRESOLVED": "UNRESOLVED",
        "NOT_MEASURED": "NOT_MEASURED", "INCOMPARABLE": "INCOMPARABLE"}   # 02 §3.4

PROVISIONAL = {                              # 02 §2.8 — 잠정 라벨. Verdict 가 아니다
    "ADOPT": ("adopt", "추정: 채택 가능성"),
    "KEEP_ON_FRONT": ("keep", "추정: 상충 가능성"),
    "REJECT": ("reject", "추정: 탈락 가능성"),
    "UNRESOLVED": ("unres", "추정: 미결 (예측 범위가 기준선과 겹침)"),
}
PROVISIONAL_UNKNOWN = ("unknown", "추정 불가 (일부 축 예측 없음)")
PROVISIONAL_NO_BASELINE = ("unknown", "추정 불가 (기준선 없음)")


def _num(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


# ── 구간 비교 ────────────────────────────────────────────────────────────────
def interval(v: dict, axis: dict) -> tuple:
    """(lo, hi). 큰 쪽이 항상 좋도록 정규화한다. v 는 검증을 통과한 AxisValue.

    예측 범위는 {"range": [lo, hi]} 로 들어오며 축의 noise 와 무관하게 구간으로 본다.
    """
    if "range" in v:
        lo, hi = v["range"]
    elif axis["noise"] == "exact":
        lo = hi = v["value"]
    else:
        lo, hi = v["ci"]
    if axis["direction"] == "lower":
        return (-hi, -lo)
    return (lo, hi)


def no_worse(x: tuple, y: tuple) -> bool:
    """x 가 y 이상임이 확정. 접촉 허용. 걸쳐 겹치면 양방향 모두 False."""
    return x[0] >= y[1] - EPS


def better(x: tuple, y: tuple) -> bool:
    """x 가 y 보다 확실히 낫다."""
    return x[0] > y[1] + EPS


def _pairs(X: dict, Y: dict, axes: list) -> list:
    return [(interval(X[a["key"]], a), interval(Y[a["key"]], a)) for a in axes]


def dominates(X: dict, Y: dict, axes: list) -> bool:
    ivs = _pairs(X, Y, axes)
    return all(no_worse(x, y) for x, y in ivs) and any(better(x, y) for x, y in ivs)


def relation(X: dict, Y: dict, axes: list) -> str:
    """X 기준 'dominates'|'dominated'|'tradeoff'|'unresolved'|'tie'. 판별 순서가 의미다."""
    if dominates(X, Y, axes):
        return "dominates"
    if dominates(Y, X, axes):
        return "dominated"
    ivs = _pairs(X, Y, axes)
    if any(better(x, y) for x, y in ivs) and any(better(y, x) for x, y in ivs):
        return "tradeoff"
    if any(not no_worse(x, y) and not no_worse(y, x) for x, y in ivs):
        return "unresolved"
    return "tie"


def axis_symbols(X: dict, Y: dict, axes: list) -> dict:
    """축별 기호 (X 기준, 방향 정규화 후): '>' '<' '=' '~'  (02 §2.10)."""
    out = {}
    for a, (x, y) in zip(axes, _pairs(X, Y, axes)):
        if better(x, y):
            out[a["key"]] = ">"
        elif better(y, x):
            out[a["key"]] = "<"
        elif no_worse(x, y) or no_worse(y, x):
            out[a["key"]] = "="
        else:
            out[a["key"]] = "~"
    return out


def pair(X: dict, Y: dict, axes: list) -> dict:
    return {"relation": relation(X, Y, axes), "axes": axis_symbols(X, Y, axes)}


def front(pool: dict, axes: list) -> dict:
    """pool = {id: values}. 지배자 목록은 pool 전체에서, id 정렬 (mh_front.compute_front)."""
    ids = sorted(pool)
    dominated = {i: [j for j in ids if j != i and dominates(pool[j], pool[i], axes)]
                 for i in ids}
    dominated = {i: by for i, by in dominated.items() if by}
    return {"front": [i for i in ids if i not in dominated], "dominated": dominated}


def projection_stair(pool: dict, front_ids: list, ax: dict, ay: dict) -> list:
    """지도의 계단: 전체 축 전선 구성원 중 이 두 축 투영의 점추정에서도 비지배인 것.

    그리기용이다. 판정에 쓰지 않는다. 반환은 정규화 x 오름차순 id 목록.
    """
    def pt(i):
        out = []
        for a in (ax, ay):
            v = pool[i][a["key"]]["value"]
            out.append(-v if a["direction"] == "lower" else v)
        return out

    pts = {i: pt(i) for i in front_ids}
    keep = []
    for i, p in pts.items():
        beaten = any(q[0] >= p[0] - EPS and q[1] >= p[1] - EPS
                     and (q[0] > p[0] + EPS or q[1] > p[1] + EPS)
                     for j, q in pts.items() if j != i)
        if not beaten:
            keep.append(i)
    return sorted(keep, key=lambda i: (pts[i][0], i))


# ── 닫힌 실패 검사 ───────────────────────────────────────────────────────────
def _cohort_format(c) -> str:
    if not isinstance(c, dict):
        return "코호트 누락"
    extra = sorted(set(c) - set(COHORT_FIELDS))
    if extra:
        return "모르는 코호트 필드 " + ", ".join(str(k) for k in extra)
    sha = c.get("eval_set_sha256")
    if not (isinstance(sha, str) and len(sha) == 64
            and all(ch in "0123456789abcdefABCDEF" for ch in sha)):
        return "eval_set_sha256 누락 또는 형식 오류"
    for k in ("n_units", "n_runs"):
        if type(c.get(k)) is not int or c[k] < 1:
            return f"{k} 누락 또는 형식 오류"
    fixed = c.get("fixed")
    if not isinstance(fixed, dict):
        return "fixed 누락 또는 형식 오류"
    for k, v in fixed.items():
        if not (isinstance(v, str) and v.strip()) and not _num(v):
            return f"fixed.{k} 누락 또는 형식 오류"
    return ""


def cohort_problem(c, ref) -> str:
    """'' 이면 비교 가능. 아니면 사유. 빠진 필드를 '같음'으로 치지 않는다 (02 §2.4)."""
    bad = _cohort_format(c)
    if bad:
        return bad
    if _cohort_format(ref):
        return "기준 코호트 형식 오류"
    if c["eval_set_sha256"].lower() != ref["eval_set_sha256"].lower():
        return "eval_set_sha256 불일치"
    for k in ("n_units", "n_runs"):
        if c[k] != ref[k]:
            return f"{k} {c[k]} ≠ {ref[k]}"
    if set(c["fixed"]) != set(ref["fixed"]):
        return ("fixed 키 집합 불일치 (" + ", ".join(sorted(c["fixed"])) + " ≠ "
                + ", ".join(sorted(ref["fixed"])) + ")")
    for k in sorted(ref["fixed"]):
        a, b = c["fixed"][k], ref["fixed"][k]
        if isinstance(a, str) != isinstance(b, str) or a != b:
            return f"fixed.{k} 불일치 ({a!r} ≠ {b!r})"
    return ""


def reach(candidate: dict, dataset: dict) -> int:
    """겨냥 문항 도달 수. scope all(또는 target 없는 baseline)은 코호트 전체로 본다."""
    target = candidate.get("target")
    if not isinstance(target, dict) or target.get("scope") != "targeted":
        return dataset["cohort"]["n_units"]
    return target["reach"]


def missing_axis(values, axes: list) -> str:
    """'' 이면 모든 축이 측정됐다. 아니면 사유 (02 §3.3)."""
    for a in axes:
        v = values.get(a["key"]) if isinstance(values, dict) else None
        if v is None:
            return f"{a['key']} 축을 재지 않았다"
        if a["noise"] == "interval" and v.get("ci") is None:
            return f"{a['key']} 축의 CI가 없다"
    return ""


# ── 기준선 대비 판정 ─────────────────────────────────────────────────────────
_BATCHIM_DIGITS = "013678"                   # 영·일·삼·육·칠·팔 은 받침으로 끝난다
_BATCHIM_LATIN = "lmnr"                      # 엘·엠·엔·알


def josa(word: str, with_batchim: str, without: str) -> str:
    """근거 문장의 조사 선택 (을/를, 과/와, 이/가). 문구 전용이다. 판정과 무관하다."""
    last = word[-1:] if isinstance(word, str) else ""
    if "가" <= last <= "힣":
        return with_batchim if (ord(last) - 0xAC00) % 28 else without
    if last.isdigit():
        return with_batchim if last in _BATCHIM_DIGITS else without
    return with_batchim if last.lower() in _BATCHIM_LATIN else without


def _blank(verdict: str, stage: str, reason: str) -> dict:
    return {"verdict": verdict, "stage": stage, "reason": reason, "baseline_id": "",
            "relation": None, "judge_version": JUDGE_VERSION}


def admit(candidate: dict, dataset: dict, baseline, baseline_id: str = "",
          is_baseline: bool = False) -> dict:
    """후보의 판정 (02 §3.2). candidate 는 계약 검증을 통과한 측정, baseline 은 기준선의 values.

    is_baseline 이면 후보가 기준선 자신이다 (코호트·측정 여부 검사 뒤 BASELINE 표식).
    기준선이 없는 상태의 후보 제출은 store 가 409 로 막는다. 여기까지 오면 호출 오류다.
    """
    axes = dataset["axes"]
    if not is_baseline and baseline is None:
        raise ValueError("baseline required")
    prob = cohort_problem(candidate.get("cohort"), dataset["cohort"])
    if prob:
        return _blank("INCOMPARABLE", "cohort",
                      f"비교불가 — {prob}. 같은 평가셋·같은 조건에서 다시 재야 한다.")
    if reach(candidate, dataset) == 0:
        return _blank("NOT_MEASURED", "measured",
                      "미측정 — 겨냥 문항 도달 0. 겨냥 실패와 순효과 0을 구분할 수 없다.")
    miss = missing_axis(candidate.get("values"), axes)
    if miss:
        return _blank("NOT_MEASURED", "measured",
                      f"미측정 — {miss}. 0이나 동률로 메우지 않는다.")
    if is_baseline:
        return _blank(BASELINE, "baseline", "기준선 — 현재 시스템. 비교의 원점이다.")

    rel = pair(candidate["values"], baseline, axes)
    verdict = VERDICT_OF[rel["relation"]]
    who = f"기준선 {baseline_id}" if baseline_id else "기준선"
    obj, wa = josa(who, "을", "를"), josa(who, "과", "와")
    if verdict == "ADOPT":
        reason = f"채택 — {who}{obj} 지배한다."
    elif verdict == "REJECT":
        reason = f"탈락 — {who}에게 지배당한다."
    elif verdict == "UNRESOLVED":
        over = ", ".join(a.get("name") or a["key"] for a in axes if rel["axes"][a["key"]] == "~")
        reason = (f"미결 — {who}{wa} CI가 걸쳐 겹친다 ({over}). "
                  "더 큰 코호트로 다시 재야 한다.")
    elif rel["relation"] == "tie":
        reason = f"전선 위 보존 — {who}{wa} 동률 (전 축 맞닿음)."
    else:
        reason = f"전선 위 보존 — {who}{wa} 상충이 확정됐다. 사람이 결정한다."
    out = _blank(verdict, "dominance", reason + " (구간이 참값을 포함한다는 가정 아래)")
    out.update(baseline_id=baseline_id, relation=rel)
    return out


def cell(verdict, rel, axes: list):
    """그리기 위치 (04 §3.1). 판정에서 나온다. 2축은 ur·ll·ul·lr·cross·origin, 3축은 부호 3글자."""
    if verdict == BASELINE:
        return "origin"
    if verdict not in DOMINANCE_VERDICTS or not rel:
        return None
    three = len(axes) != 2
    if verdict == "ADOPT":
        return "+" * len(axes) if three else "ur"
    if verdict == "REJECT":
        return "-" * len(axes) if three else "ll"
    if verdict == "UNRESOLVED":
        return "cross"
    if rel["relation"] == "tie":
        return "origin"
    signs = "".join({">": "+", "=": "+", "<": "-"}.get(rel["axes"][a["key"]], "~") for a in axes)
    return signs if three else {"-+": "ul", "+-": "lr"}[signs]


def diet_word(verdict, relation=None):
    """빼기 후보의 화면 이름 (02 §3.4). gate/harness_diet.py 의 판정어와 글자가 같다."""
    if verdict == "KEEP_ON_FRONT":
        return "EQUAL" if relation == "tie" else "TEST_THIN"
    return DIET.get(verdict)


def screen_name(verdict, relation=None, kind=None) -> str:
    """화면 이름. 빼기(kind == 'remove')는 diet_word, 그 밖은 한국어 이름."""
    if kind == "remove" and diet_word(verdict, relation):
        return diet_word(verdict, relation)
    name = SCREEN.get(verdict, "")
    return name + " (동률)" if verdict == "KEEP_ON_FRONT" and relation == "tie" else name


def provisional(ranges: dict, axes: list, baseline) -> dict:
    """예측 범위의 잠정 라벨. 기준선 대비다. 확정 판정 필드를 만들지 않는다 (P3)."""
    if any(ranges.get(a["key"]) is None for a in axes):
        kind, label = PROVISIONAL_UNKNOWN
        return {"kind": kind, "label": label, "relation": None}
    if baseline is None:
        kind, label = PROVISIONAL_NO_BASELINE
        return {"kind": kind, "label": label, "relation": None}
    values = {a["key"]: {"range": [ranges[a["key"]]["lo"], ranges[a["key"]]["hi"]]} for a in axes}
    rel = pair(values, baseline, axes)
    kind, label = PROVISIONAL[VERDICT_OF[rel["relation"]]]
    return {"kind": kind, "label": label, "relation": rel}
