"""예제 어댑터: 러너 출력 CSV → 측정 결과 JSON 계약 `pfl.measurement/2`.

CSV 한 줄 = 문항 한 개의 한 번 실행. 필수 열은 `unit_id`, `run`, 그리고 판정 축마다 열 하나다.
칸의 값은 그 실행의 성공 여부(1 또는 0, 또는 [0,1] 점수)다. 축 값은 전체 줄의 평균(비율)이고,
CI 는 문항(unit_id) 단위로 다시 뽑는 백분위 부트스트랩이다.
이것은 CI 를 내는 한 가지 방법의 예시일 뿐이다. 표본 구조가 다르면 자기 방법을 써야 한다.
샘플 CSV 의 값은 가상 값이다.

    python3 lab/examples/adapter_csv.py lab/examples/runs.sample.csv \
        --id my-skill --type skill --kind add --title "내 스킬" \
        --axis no_miss --axis no_false \
        --eval-set-sha256 "$(python3 lab/server.py hash my_evalset.jsonl)" \
        --fixed model=demo-model --fixed ci=bootstrap-95 > my-skill.json
    python3 lab/server.py submit demo my-skill.json --dry-run

이 스크립트는 CSV 를 읽고 계산할 뿐이다. 사용자 시스템이나 다른 레포의 코드를 실행하지 않는다.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys

TYPES = ("baseline", "repo", "skill", "pipeline", "harness")


def fail(message: str) -> int:
    print(f"adapter_csv: {message}", file=sys.stderr)
    return 2


def bootstrap(by_unit: dict, rng: random.Random, b: int) -> list:
    """문항 단위 백분위 부트스트랩 95% CI. by_unit = {unit_id: [값…]}."""
    units = sorted(by_unit)
    means = []
    for _ in range(b):
        total = count = 0
        for u in rng.choices(units, k=len(units)):
            total += sum(by_unit[u])
            count += len(by_unit[u])
        means.append(total / count)
    means.sort()
    return [means[int(0.025 * (b - 1))], means[int(round(0.975 * (b - 1)))]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="CSV → pfl.measurement/2")
    ap.add_argument("csv")
    ap.add_argument("--id", required=True)
    ap.add_argument("--type", required=True, choices=TYPES)
    ap.add_argument("--kind", choices=("add", "remove"),
                    help="더하기(add) 또는 빼기(remove). 기준선(baseline)이 아니면 필수")
    ap.add_argument("--title", default="")
    ap.add_argument("--axis", action="append", required=True, metavar="KEY",
                    help="판정 축 key = CSV 열 이름. 값은 [0,1]")
    ap.add_argument("--eval-set-sha256", required=True)
    ap.add_argument("--fixed", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--reach", type=int, help="겨냥형이면 인증 문항 수. 없으면 scope all")
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261208)
    a = ap.parse_args(argv)

    if (a.type == "baseline") == bool(a.kind):
        return fail("--kind 는 기준선이 아니면 필수이고, 기준선이면 넣지 않는다")
    axes = list(a.axis)
    try:
        with open(a.csv, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            missing = [c for c in ["unit_id", "run"] + axes
                       if c not in (reader.fieldnames or [])]
            if missing:
                return fail("CSV에 열이 없다: " + ", ".join(missing))
            rows = list(reader)
    except OSError as e:
        return fail(f"CSV를 읽을 수 없다: {type(e).__name__}")
    if not rows:
        return fail("CSV에 데이터 줄이 없다")

    fixed = {}
    for item in a.fixed:
        if "=" not in item:
            return fail(f"--fixed 는 KEY=VALUE 형식이다: {item}")
        k, v = item.split("=", 1)
        fixed[k] = v
    units = sorted({r["unit_id"] for r in rows})
    runs = sorted({r["run"] for r in rows})
    if len(rows) != len(units) * len(runs):
        return fail(f"줄 수 {len(rows)} ≠ 문항 {len(units)} × 반복 {len(runs)} — 빠진 실행이 있다")

    rng = random.Random(a.seed)
    values = {}
    for key in axes:
        by_unit = {}
        try:
            for r in rows:
                by_unit.setdefault(r["unit_id"], []).append(float(r[key]))
        except ValueError:
            return fail(f"{key} 열에 수가 아닌 값이 있다")
        if any(not 0 <= x <= 1 for v in by_unit.values() for x in v):
            return fail(f"{key} 열에 [0,1] 밖의 값이 있다 — 판정 축은 비율이다")
        mean = sum(sum(v) for v in by_unit.values()) / len(rows)
        lo, hi = bootstrap(by_unit, rng, a.bootstrap)
        values[key] = {"value": round(mean, 6), "ci": [round(lo, 6), round(hi, 6)],
                       "n": len(units),
                       "ci_method": f"percentile bootstrap B={a.bootstrap}, cluster=unit_id"}

    config = {"id": a.id, "type": a.type, "title": a.title or a.id}
    if a.kind:
        config["kind"] = a.kind
    out = {"contract": "pfl.measurement/2",
           "config": config,
           "cohort": {"eval_set_sha256": a.eval_set_sha256, "n_units": len(units),
                      "n_runs": len(runs), "fixed": fixed},
           "values": values,
           "evidence": {"raw_files": [{"name": a.csv.replace("\\", "/").rsplit("/", 1)[-1]}],
                        "adapter": "lab/examples/adapter_csv.py"}}
    if a.reach is not None:
        out["target"] = {"scope": "targeted", "reach": a.reach}
    elif a.type != "baseline":
        out["target"] = {"scope": "all"}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
