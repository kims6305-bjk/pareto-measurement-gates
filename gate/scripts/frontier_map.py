#!/usr/bin/env python3
"""파레토 전선 지도 + 신규 후보 입장 판정 — HTML 한 장. LLM 호출 0콜.

내 시스템의 측정된 구성들(원장 jsonl)로 전선을 그리고, 새로 들어온 후보
(외부 레포·스킬·파이프라인을 같은 평가셋에서 잰 결과)가 어디 찍히는지,
그리고 채택/보존/탈락/미결 중 무엇인지 표시한다.
지배 판정은 mh_front.dominates/relation(건전 구간 지배, CI 겹침=미결)을 그대로 쓴다.

usage:
    MH_EXP=E4 python3 frontier_map.py --archive mh_archive_e4_C2.jsonl \
        --candidate c302 --out frontier_map.html
    (--candidate: 원장 안 id 또는 같은 레코드 형식의 json 파일 경로)
    python3 frontier_map.py --selftest
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MH_EXP", "E4")      # 축 = (recall, specificity)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mh_front as F  # noqa: E402

CI = "ci_qid"


def admit(cand: dict, incumbents: dict[str, dict], ci=CI) -> dict:
    """후보 1개 vs 현 전선. 판정 = ADOPT / KEEP_ON_FRONT / REJECT / UNRESOLVED."""
    front = [c for c in incumbents if not any(
        F.dominates(incumbents[o], incumbents[c], ci) for o in incumbents if o != c)]
    rel = {c: F.relation(cand, incumbents[c], ci) for c in front}
    beaten_by = [c for c, r in rel.items() if r == "y 지배"]
    beats = [c for c, r in rel.items() if r == "x 지배"]
    if beaten_by:
        v, why = "REJECT", f"탈락 — {', '.join(beaten_by)}에 지배당함"
    elif beats:
        v, why = "ADOPT", f"채택 — 전선 확장, 밀려나는 구성: {', '.join(beats)} (삭제 아님, 운영자 승인 후 비활성화)"
    elif any(r == "트레이드오프(비지배)" for r in rel.values()):
        v, why = "KEEP_ON_FRONT", "전선 위 — 장단점이 달라 병존·보존"
    else:
        v, why = "UNRESOLVED", "미결 — CI가 겹쳐 지배도 상충도 확정 불가, 표본 늘려 재측정"
    return {"verdict": v, "reason": why, "front": front, "relations": rel}


def _svg(pool: dict[str, dict], front: list[str], cand_id: str, ci=CI) -> str:
    ax, ay = F.AXES
    vals = [(F._ci(r, a, ci) or [F._pt(r, a)] * 2) for r in pool.values() for a in (ax, ay)]
    lo = max(0.0, min(v[0] for v in vals) - 0.03)
    hi = min(1.0, max(v[1] for v in vals) + 0.03)
    W, P = 520, 50
    sx = lambda v: P + (v - lo) / (hi - lo) * (W - 2 * P)
    sy = lambda v: W - P - (v - lo) / (hi - lo) * (W - 2 * P)
    out = [f'<svg width="{W}" height="{W}" font-family="sans-serif" font-size="12">',
           f'<rect x="{P}" y="{P}" width="{W-2*P}" height="{W-2*P}" fill="#FAF9F6" stroke="#ccc"/>',
           f'<text x="{W/2}" y="{W-12}" text-anchor="middle">{ax} → (높을수록 좋음)</text>',
           f'<text x="14" y="{W/2}" transform="rotate(-90 14 {W/2})" text-anchor="middle">{ay} →</text>']
    for t in range(6):
        v = lo + (hi - lo) * t / 5
        out += [f'<text x="{sx(v)}" y="{W-P+16}" text-anchor="middle" fill="#888">{v:.2f}</text>',
                f'<text x="{P-6}" y="{sy(v)+4}" text-anchor="end" fill="#888">{v:.2f}</text>']
    fr = sorted(front, key=lambda c: F._pt(pool[c], ax))
    pts = " ".join(f"{sx(F._pt(pool[c], ax))},{sy(F._pt(pool[c], ay))}" for c in fr)
    out.append(f'<polyline points="{pts}" fill="none" stroke="#1E7A62" stroke-width="2" stroke-dasharray="6 4"/>')
    for cid, r in pool.items():
        x, y = F._pt(r, ax), F._pt(r, ay)
        cx, cy = F._ci(r, ax, ci), F._ci(r, ay, ci)
        col = "#B84A10" if cid == cand_id else ("#141F38" if cid in front else "#9AA3B2")
        if cx and cy:   # CI 십자 = 이 폭이 겹치면 미결
            out.append(f'<line x1="{sx(cx[0])}" y1="{sy(y)}" x2="{sx(cx[1])}" y2="{sy(y)}" stroke="{col}" opacity=".5"/>')
            out.append(f'<line x1="{sx(x)}" y1="{sy(cy[0])}" x2="{sx(x)}" y2="{sy(cy[1])}" stroke="{col}" opacity=".5"/>')
        shape = (f'<rect x="{sx(x)-7}" y="{sy(y)-7}" width="14" height="14" fill="{col}" transform="rotate(45 {sx(x)} {sy(y)})"/>'
                 if cid == cand_id else f'<circle cx="{sx(x)}" cy="{sy(y)}" r="6" fill="{col}"/>')
        out += [shape, f'<text x="{sx(x)+10}" y="{sy(y)-8}" fill="{col}">{html.escape(cid)}</text>']
    out.append("</svg>")
    return "\n".join(out)


def render(pool, cand_id, res, title) -> str:
    color = {"ADOPT": "#1E7A62", "KEEP_ON_FRONT": "#2B5FA8", "REJECT": "#B0302A", "UNRESOLVED": "#B07A10"}[res["verdict"]]
    rows = "".join(f"<tr><td>{html.escape(c)}</td><td>{html.escape(r)}</td></tr>" for c, r in res["relations"].items())
    return f"""<!doctype html><meta charset="utf-8"><title>{html.escape(title)}</title>
<body style="font-family:sans-serif;word-break:keep-all;max-width:900px;margin:24px auto;color:#141F38">
<h2>{html.escape(title)}</h2>
<div style="display:flex;gap:24px;align-items:flex-start">
{_svg(pool, res['front'], cand_id)}
<div><div style="background:{color};color:#fff;padding:14px 18px;border-radius:8px;font-size:20px;font-weight:700">
{res['verdict']}</div><p>{html.escape(res['reason'])}</p>
<table border="1" cellpadding="6" style="border-collapse:collapse"><tr><th>전선 구성</th><th>후보 대비 관계</th></tr>{rows}</table>
<p style="font-size:12px;color:#666">● 남색=현재 전선 · ● 회색=지배당한 구성 · ◆ 주황=신규 후보 · 십자=95% CI(겹치면 미결)<br>
판정 규칙: mh_front 건전 구간 지배(부속서4). 실제 삭제는 하지 않는다.</p></div></div></body>"""


def selftest() -> None:
    def rec(cid, r, s, w=0.01):
        return {"candidate_id": cid, "objectives": {
            "recall": {"value": r, CI: [r - w, r + w]}, "specificity": {"value": s, CI: [s - w, s + w]}}}
    inc = {"a": rec("a", .80, .90), "b": rec("b", .90, .80)}
    assert admit(rec("n", .95, .95), inc)["verdict"] == "ADOPT"
    assert admit(rec("n", .70, .70), inc)["verdict"] == "REJECT"
    assert admit(rec("n", .85, .85), inc)["verdict"] == "KEEP_ON_FRONT"
    assert admit(rec("n", .81, .91, w=.1), inc)["verdict"] == "UNRESOLVED"
    print("frontier_map selftest OK - 4 cases")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", type=Path)
    ap.add_argument("--candidate")
    ap.add_argument("--out", type=Path, default=Path("frontier_map.html"))
    ap.add_argument("--selftest", action="store_true")
    ns = ap.parse_args()
    if ns.selftest:
        selftest(); return 0
    _, latest = F.load_archive(ns.archive)
    pool = {c: r for c, r in latest.items() if (r.get("objectives") or {})}
    p = Path(ns.candidate)
    cand = json.loads(p.read_text(encoding="utf-8")) if p.exists() else pool[ns.candidate]
    cid = cand["candidate_id"]
    incumbents = {c: r for c, r in pool.items() if c != cid}
    F.validate_comparability({**incumbents, cid: cand})   # 평가셋 다르면 여기서 중단
    for r in (*incumbents.values(), cand):
        F.validate_axes(r, CI)
    res = admit(cand, incumbents)
    ns.out.write_text(render({**incumbents, cid: cand}, cid, res,
                             f"파레토 전선 지도 — 후보 {cid} 입장 판정"), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print(f"wrote {ns.out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
