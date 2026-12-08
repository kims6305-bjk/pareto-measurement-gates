"""8각 레이더 카드의 표시 계산. 순수 함수 — 판정하지 않는다.

정본: lab/PRD/04_PROJECT_SPEC.md §3.4 (상대 눈금 공식), lab/PRD/02_DATA_MODEL.md §2.3·§3.5.

- 기준선은 반지름 1의 기준원이고, 후보는 기준선 대비 상대 눈금이다. 8축 모두 바깥이 좋다.
- 값이 없는 축은 radius 가 None 이다. 0·기준선 값·평균으로 채우지 않는다.
- 이 모듈은 Verdict 를 만들거나 고치지 않는다. 받는 것은 참고 필드 값과 이미 정해진 판정의 이름이다.
  판정에 쓰일 수 있는 다각형 요약값(넓이·둘레·평균 반지름·기호 개수)을 계산하는 함수를 두지 않는다.
"""
from __future__ import annotations

import os

import judge

# (key, 이름, 반원, scale). 순서 = 바퀴살 순서 (04 §4.3). ratio 는 높을수록, amount 는 낮을수록 좋다.
CATALOG = (
    ("accuracy", "정확성", "perf", "ratio"),
    ("stability", "안정성", "perf", "ratio"),
    ("safety", "안전성", "perf", "ratio"),
    ("decisiveness", "결정률", "perf", "ratio"),
    ("autonomy", "자동성", "ops", "ratio"),
    ("speed", "속도", "ops", "amount"),
    ("economy", "경제성", "ops", "amount"),
    ("simplicity", "간결성", "ops", "amount"),
)
KEYS = tuple(c[0] for c in CATALOG)
SCALE = {c[0]: c[3] for c in CATALOG}
EXACT = ("simplicity",)                      # 결정적 값. CI 를 받지 않고 점 비교한다
SYMBOL = {">": "▲", "<": "▼", "~": "~", "=": "="}


def _gain() -> float:
    """보정 손잡이(설정값). 환경변수 PFL_RADAR_GAIN, 0 < GAIN < 1. 틀리면 기본 0.5."""
    try:
        g = float(os.environ.get("PFL_RADAR_GAIN", "0.5"))
    except ValueError:
        return 0.5
    return g if 0 < g < 1 else 0.5


GAIN = _gain()


def delta(scale: str, c, x) -> float:
    """c = 기준선 값, x = 후보 값. Δ ∈ [-1, 1]. 양수가 개선이다."""
    if scale == "ratio":
        if x >= c:
            return 0.0 if c >= 1 else (x - c) / (1 - c)      # 남은 여지 대비 개선
        return (x - c) / c                                    # 악화. x < c 이므로 c > 0
    m = max(c, x)
    return 0.0 if m == 0 else (c - x) / m


def radius(d: float) -> float:
    """기준원 = 1. 범위 [1 - GAIN, 1 + GAIN]."""
    return 1 + GAIN * d


def _symbol(key: str, base: dict, cand: dict) -> str:
    """판정 축의 기호와 같은 구간 규칙 (바깥이 좋도록 정규화). 걸쳐 겹치면 '~'."""
    axis = {"key": key, "direction": "higher" if SCALE[key] == "ratio" else "lower",
            "noise": "interval"}
    return SYMBOL[judge.axis_symbols({key: cand}, {key: base}, [axis])[key]]


def spoke(key: str, declared, base, cand) -> dict:
    """바퀴살 하나. base·cand 는 RefValue 또는 None."""
    out = {"key": key, "state": "measured", "value": cand["value"] if cand else None,
           "base": base["value"] if base else None, "delta": None, "radius": None,
           "radius_ci": None, "symbol": None}
    if key not in declared:
        return dict(out, state="undeclared", reason="선언 안 함")
    if base is None or cand is None:
        which = [w for w, v in (("기준선", base), ("후보", cand)) if v is None]
        return dict(out, state="unmeasured", reason="·".join(which) + " 값 없음")
    scale = SCALE[key]
    d = delta(scale, base["value"], cand["value"])
    out.update(delta=round(d, 6), radius=round(radius(d), 6),
               collected_at=cand.get("collected_at"), source=cand.get("source"))
    if base.get("ci") and cand.get("ci"):
        (blo, bhi), (clo, chi) = base["ci"], cand["ci"]
        worst, best = ((bhi, clo), (blo, chi)) if scale == "ratio" else ((blo, chi), (bhi, clo))
        out["radius_ci"] = [round(radius(delta(scale, *worst)), 6),
                            round(radius(delta(scale, *best)), 6)]
        out["symbol"] = _symbol(key, base, cand)
    elif key in EXACT:
        out["symbol"] = "▲" if d > 0 else "▼" if d < 0 else "="
    else:
        out["symbol"] = "·"                  # CI 없음 → 이김·짐을 말하지 않는다
    return out


def _summary(spokes: list, half: str) -> str:
    """반원 요약 기호 (02 §3.5). 미측정 축은 세지 않는다. 판정이 아니다."""
    halves = {c[0]: c[2] for c in CATALOG}
    syms = {s["symbol"] for s in spokes if s["state"] == "measured" and halves[s["key"]] == half}
    if not syms:
        return "—"
    up, down = "▲" in syms, "▼" in syms
    return "▲▼" if up and down else "▲" if up else "▼" if down else "~"


def card(declared, base_ref: dict, cand_ref: dict, head: str) -> dict:
    """후보 한 건의 카드. head 는 이미 정해진 판정의 화면 이름이다 (여기서 정하지 않는다)."""
    spokes = [spoke(k, declared, base_ref.get(k), cand_ref.get(k)) for k, _, _, _ in CATALOG]
    perf, ops = _summary(spokes, "perf"), _summary(spokes, "ops")
    return {"gain": GAIN, "title": f"{head} · 성능 {perf} · 운영 {ops}", "perf": perf, "ops": ops,
            "spokes": spokes}


def base_card(declared, base_ref: dict) -> dict:
    """기준선 자신의 카드: 기준원(반지름 1)과 값뿐이다. 이김·짐 기호가 없다."""
    spokes = []
    for k, _, _, _ in CATALOG:
        v = base_ref.get(k)
        s = {"key": k, "state": "measured", "value": v["value"] if v else None,
             "base": v["value"] if v else None, "delta": None, "radius": None, "radius_ci": None,
             "symbol": None}
        if k not in declared:
            s.update(state="undeclared", reason="선언 안 함")
        elif v is None:
            s.update(state="unmeasured", reason="기준선 값 없음")
        else:
            s.update(delta=0.0, radius=1.0, collected_at=v.get("collected_at"),
                     source=v.get("source"))
        spokes.append(s)
    return {"gain": GAIN, "title": "기준선 · 성능 — · 운영 —", "perf": "—", "ops": "—",
            "spokes": spokes}
