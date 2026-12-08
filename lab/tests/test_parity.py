"""mh_front 패리티 (04 §7.2). gate/scripts 는 읽기 전용으로 import 만 한다."""
import copy
import os
import random
import sys
import unittest

import judge
import store
from tests import LAB

GATE = LAB.parent / "gate"
SCRIPTS = GATE / "scripts"
ARCHIVE = SCRIPTS / "mh_archive_e4_C2.jsonl"
LABEL = {"x 지배": "dominates", "y 지배": "dominated", "트레이드오프(비지배)": "tradeoff",
         "미결(CI 겹침)": "unresolved", "동률(병존)": "tie"}
AXES = store.MH_AXES
EXACT_AXES = [dict(a, noise="exact") for a in AXES]
GRID = [round(k * 0.05, 2) for k in range(21)]
SHA = "ab" * 32


def gate_snapshot() -> dict:
    return {str(p): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in GATE.rglob("*") if p.is_file()}


SNAPSHOT = gate_snapshot()                   # 어떤 테스트보다 먼저 (모듈 import 시점)
_MH = None


def mh():
    """mh_front 를 MH_EXP=E4 로 import 한다. .pyc 를 쓰지 않게 막는다."""
    global _MH
    if _MH is None:
        os.environ["MH_EXP"] = "E4"          # import 전에 설정해야 한다 (mh_exp 가 import 때 읽는다)
        prev, before = sys.dont_write_bytecode, list(sys.path)
        sys.dont_write_bytecode = True
        sys.path.append(str(SCRIPTS))
        try:
            import mh_front
        finally:
            sys.dont_write_bytecode = prev
            sys.path[:] = before
        assert mh_front.AXES == ("recall", "specificity"), mh_front.AXES
        assert mh_front.EPS == judge.EPS
        _MH = mh_front
    return _MH


# ── 생성기 ───────────────────────────────────────────────────────────────────
def rand_iv(rng, grid):
    lo, hi = sorted((rng.choice(grid), rng.choice(grid)))
    if rng.random() < 0.3:
        hi = lo
    return (rng.choice([g for g in grid if lo <= g <= hi]), lo, hi)


def sub_grid(rng):
    """접촉·동일이 자주 나오게 좁은 격자를 절반의 확률로 쓴다."""
    if rng.random() < 0.5:
        return GRID
    k = rng.randrange(0, len(GRID) - 4)
    return GRID[k:k + 5]


def mh_rec(cid: str, ivs: dict) -> dict:
    """mh_front 레코드 형식 (objectives·measurement·harness·sample_gate 포함)."""
    return {
        "candidate_id": cid, "created_at": "2026-12-08T00:00:00+09:00", "parent_ids": [],
        "generation": 1, "origin": "front_pair", "origin_reason": "synthetic",
        "harness": {"model": "claude-haiku-5-5", "prompt_sha256": SHA, "edited_surface": [],
                    "diff_from_parent": ""},
        "measurement": {"label_sheet_sha256": SHA, "n_units": 300, "n_runs": 3, "raw_files": []},
        "objectives": {a: {"value": v, "ci_qid": [lo, hi], "ci_claim": [lo, hi]}
                       for a, (v, lo, hi) in ivs.items()},
        "reference_fields": {"search_cost_calls": 0},
        "sample_gate": {"passed": True, "violations": []},
        "status": "ON_FRONT", "status_history": [],
    }


def rand_rec(rng, cid: str, grid) -> dict:
    return mh_rec(cid, {a["key"]: rand_iv(rng, grid) for a in AXES})


def lab_values(rec: dict) -> dict:
    return store.from_mh_archive(rec)["values"]


def point_values(rec: dict) -> dict:
    return {a["key"]: {"value": rec["objectives"][a["key"]]["value"]} for a in AXES}


# ── 대조 (음성대조도 이 함수들을 쓴다) ───────────────────────────────────────
def pair_parity(n: int, seed: int, point: bool = False) -> dict:
    m, rng = mh(), random.Random(seed)
    ci_key, axes, conv = (None, EXACT_AXES, point_values) if point else ("ci_qid", AXES, lab_values)
    out = {"n": 0, "mismatches": 0, "first": None, "labels": dict.fromkeys(LABEL.values(), 0)}
    for _ in range(n):
        grid = sub_grid(rng)
        x, y = rand_rec(rng, "c001", grid), rand_rec(rng, "c002", grid)
        want = (m.dominates(x, y, ci_key), m.dominates(y, x, ci_key),
                LABEL[m.relation(x, y, ci_key)])
        X, Y = conv(x), conv(y)
        got = (judge.dominates(X, Y, axes), judge.dominates(Y, X, axes),
               judge.relation(X, Y, axes))
        out["n"] += 1
        out["labels"][want[2]] += 1
        if want != got:
            out["mismatches"] += 1
            out["first"] = out["first"] or {"x": x["objectives"], "y": y["objectives"],
                                            "mh_front": want, "lab": got}
    return out


def pool_parity(n: int, seed: int) -> dict:
    m, rng = mh(), random.Random(seed)
    out = {"n": 0, "mismatches": 0, "first": None, "dominated": 0}
    for _ in range(n):
        grid = sub_grid(rng)
        recs = {f"c{k:03d}": rand_rec(rng, f"c{k:03d}", grid)
                for k in range(rng.randint(2, 8))}
        want = m.compute_front(recs, "ci_qid")
        got = judge.front({i: lab_values(r) for i, r in recs.items()}, AXES)
        out["n"] += 1
        out["dominated"] += len(want["dominated"])
        if want["front"] != got["front"] or want["dominated"] != got["dominated"]:
            out["mismatches"] += 1
            out["first"] = out["first"] or {
                "pool": {i: r["objectives"] for i, r in recs.items()},
                "mh_front": (want["front"], want["dominated"]), "lab": got}
    return out


def coverage(n: int, seed: int, with_mh: bool = True) -> dict:
    rng = random.Random(seed)
    out = {"n": 0, "uncovered": 0, "mh_uncovered": 0, "dominated": 0}
    for _ in range(n):
        grid = sub_grid(rng)
        recs = {f"c{k:03d}": rand_rec(rng, f"c{k:03d}", grid) for k in range(3)}
        got = judge.front({i: lab_values(r) for i, r in recs.items()}, AXES)
        out["n"] += 1
        out["dominated"] += len(got["dominated"])
        out["uncovered"] += sum(1 for by in got["dominated"].values()
                                if not set(by) & set(got["front"]))
        if with_mh:
            out["mh_uncovered"] += len(mh().compute_front(recs, "ci_qid")["uncovered"])
    return out


def e4_latest() -> dict:
    return mh().load_archive(ARCHIVE)[1]


def e4_parity() -> dict:
    m, latest = mh(), e4_latest()
    want = m.compute_front(latest, "ci_qid")
    ours = store.load_mh_archive(ARCHIVE.read_text(encoding="utf-8"))
    vals = {i: store.from_mh_archive(r)["values"] for i, r in ours.items()
            if not store.mh_skip_reason(r)}
    got = judge.front(vals, AXES)
    out = {"front": got["front"], "dominated": got["dominated"], "ordered": 0, "mismatches": 0,
           "relations": []}
    if want["front"] != got["front"] or want["dominated"] != got["dominated"]:
        out["mismatches"] += 1
    for i in sorted(vals):
        for j in sorted(vals):
            if i == j:
                continue
            a = LABEL[m.relation(want["pool"][i], want["pool"][j], "ci_qid")]
            b = judge.relation(vals[i], vals[j], AXES)
            out["ordered"] += 1
            out["relations"].append(b)
            out["mismatches"] += a != b
    return out


def tearDownModule():
    after = gate_snapshot()
    assert len(SNAPSHOT) > 0 and after == SNAPSHOT, "gate/ 아래 파일이 바뀌었다"
    print(f"gate untouched: files={len(after)} changed=0", flush=True)


class Parity(unittest.TestCase):
    def test_e4(self):
        r = e4_parity()
        self.assertEqual(r["front"], ["c000", "c301", "c302"])
        self.assertEqual(r["dominated"], {})
        self.assertEqual(r["ordered"], 6)
        self.assertEqual(r["relations"], ["unresolved"] * 6)
        self.assertEqual(r["mismatches"], 0)
        print(f"parity e4: front={r['front']} dominated={r['dominated']} "
              f"pairs={r['ordered'] // 2} ordered={r['ordered']} "
              f"unresolved={r['relations'].count('unresolved')} mismatches={r['mismatches']}",
              flush=True)

    def test_pools(self):
        r = pool_parity(600, seed=20261208)
        self.assertGreaterEqual(r["n"], 500)
        self.assertGreater(r["dominated"], 0, "지배가 한 번도 안 나오면 공허한 통과다")
        self.assertEqual(r["mismatches"], 0, r["first"])
        print(f"parity pools: n={r['n']} mismatches={r['mismatches']} "
              f"(dominated entries={r['dominated']})", flush=True)

    def test_pairs(self):
        r = pair_parity(6000, seed=4)
        self.assertGreaterEqual(r["n"], 5000)
        self.assertEqual(r["mismatches"], 0, r["first"])
        for label, count in r["labels"].items():
            self.assertGreater(count, 0, f"{label} 가 한 번도 안 나왔다")
        labels = ", ".join(f"{k}:{v}" for k, v in r["labels"].items())
        print(f"parity pairs: n={r['n']} mismatches={r['mismatches']} labels={{{labels}}}",
              flush=True)

    def test_point_mode(self):
        """EP-7: ci_key=None 과 lab 의 exact 축."""
        r = pair_parity(6000, seed=7, point=True)
        self.assertEqual(r["mismatches"], 0, r["first"])
        self.assertGreater(r["labels"]["dominates"], 0)
        self.assertGreater(r["labels"]["tie"], 0)
        self.assertEqual(r["labels"]["unresolved"], 0, "점 비교에는 미결이 없다")
        print(f"parity point mode: n={r['n']} mismatches={r['mismatches']}", flush=True)

    def test_mirror(self):
        """EP-9: 한 축의 부호와 방향을 함께 뒤집어도 모든 관계가 같다."""
        rng, n, seen = random.Random(9), 0, set()
        flipped = [dict(AXES[0], direction="lower"), AXES[1]]

        def flip(v):
            r = v["recall"]
            return dict(v, recall={"value": -r["value"], "ci": [-r["ci"][1], -r["ci"][0]]})

        for _ in range(3000):
            grid = sub_grid(rng)
            X, Y = (lab_values(rand_rec(rng, c, grid)) for c in ("c001", "c002"))
            a = judge.pair(X, Y, AXES)
            self.assertEqual(a, judge.pair(flip(X), flip(Y), flipped))
            seen.add(a["relation"])
            n += 1
        self.assertEqual(len(seen), 5)
        print(f"parity mirror: n={n} mismatches=0", flush=True)

    def test_cohort(self):
        """EP-10: validate_comparability 가 거부하는 경우와 cohort_problem 이 사유를 내는 경우."""
        m, latest = mh(), e4_latest()
        base = latest["c000"]
        drop = object()
        muts = [("measurement", "label_sheet_sha256", v) for v in
                (SHA, base["measurement"]["label_sheet_sha256"].upper(), "9028", 12, None, drop)]
        muts += [("measurement", k, v) for k in ("n_units", "n_runs")
                 for v in (299, 0, -1, True, "300", 300.0, None, drop)]
        muts += [("harness", "model", v) for v in
                 ("claude-opus-5-5", "claude-haiku-5-5 ", "", "  ", None, 5, drop)]
        muts.append(("measurement", "n_units", 300))          # 바꾸지 않음 → 양쪽 통과
        rejected = accepted = 0
        for block, key, val in muts:
            rec = copy.deepcopy(latest["c301"])
            if val is drop:
                del rec[block][key]
            else:
                rec[block][key] = val
            try:
                m.validate_comparability({"c000": base, "c301": rec})
                theirs = False
            except ValueError:
                theirs = True
            ours = bool(judge.cohort_problem(store.mh_cohort(rec), store.mh_cohort(base)))
            self.assertEqual(theirs, ours, (block, key, val))
            rejected += theirs
            accepted += not theirs
        self.assertGreater(rejected, 20)
        self.assertGreaterEqual(accepted, 2)
        print(f"parity cohort: cases={len(muts)} rejected={rejected} accepted={accepted} "
              "mismatches=0", flush=True)

    def test_coverage(self):
        r = coverage(20000, seed=3)
        self.assertEqual(r["n"], 20000)
        self.assertGreater(r["dominated"], 0)
        self.assertEqual(r["uncovered"], 0)
        self.assertEqual(r["mh_uncovered"], 0)
        print(f"coverage: triples={r['n']} uncovered={r['uncovered']} "
              f"(dominated entries={r['dominated']})", flush=True)


if __name__ == "__main__":
    unittest.main()
