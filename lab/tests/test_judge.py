"""판정 규칙, 성질 검사, 음성대조 (04 §7.1, §7.3)."""
import copy
import random
import unittest

import judge
from tests import seeded, tmpdir


def ax(key, direction="higher", noise="interval"):
    return {"key": key, "name": key, "direction": direction, "unit": "", "noise": noise}


A2 = [ax("a"), ax("b")]
A3 = [ax("a"), ax("b"), ax("c")]


def V(*ivs, keys="abc"):
    """구간 목록 → values. (lo, hi) 는 구간, 수 하나는 exact 값."""
    out = {}
    for k, iv in zip(keys, ivs):
        if isinstance(iv, tuple):
            out[k] = {"value": (iv[0] + iv[1]) / 2, "ci": [iv[0], iv[1]]}
        else:
            out[k] = {"value": iv}
    return out


# 01 §5.3 — E4 실측 (판정용 CI = ci_qid)
E4 = {
    "c000": {"recall": {"value": 0.8442, "ci": [0.7716, 0.9103]},
             "specificity": {"value": 0.9247, "ci": [0.8778, 0.9660]}},
    "c301": {"recall": {"value": 0.8182, "ci": [0.7597, 0.8759]},
             "specificity": {"value": 0.8973, "ci": [0.8365, 0.9481]}},
    "c302": {"recall": {"value": 0.8506, "ci": [0.7929, 0.9070]},
             "specificity": {"value": 0.8836, "ci": [0.8155, 0.9392]}},
}
E4_AXES = [ax("recall"), ax("specificity")]

# 03 Phase 1R — 합성 데모 기대표 (전부 가상 값). (id, 판정, 빼기 어휘, 사분면)
DEMO_EXPECTED = [
    ("S0", "BASELINE", None, "origin"), ("A", "ADOPT", None, "ur"),
    ("B", "KEEP_ON_FRONT", None, "ul"), ("C", "UNRESOLVED", None, "cross"),
    ("D", "REJECT", None, "ll"), ("R1", "UNRESOLVED", "UNRESOLVED", "cross"),
    ("R2", "REJECT", "KEEP", "ll"), ("R3", "ADOPT", "REMOVE", "ur"),
    ("G", "INCOMPARABLE", None, None), ("I", "NOT_MEASURED", None, None),
]


class CoreRules(unittest.TestCase):
    """핵심 묶음. 음성대조가 이 묶음을 안에서 다시 돌린다."""

    def test_dominates_two_axes(self):
        x, y = V((0.6, 0.7), (0.6, 0.7)), V((0.3, 0.5), (0.3, 0.5))
        self.assertTrue(judge.dominates(x, y, A2))
        self.assertFalse(judge.dominates(y, x, A2))
        self.assertEqual(judge.relation(x, y, A2), "dominates")
        self.assertEqual(judge.relation(y, x, A2), "dominated")

    def test_dominates_three_axes(self):
        x, y = V((6, 7), (6, 7), (6, 7)), V((3, 5), (3, 5), (3, 5))
        self.assertEqual(judge.relation(x, y, A3), "dominates")
        self.assertEqual(judge.relation(y, x, A3), "dominated")
        z = V((6, 7), (6, 7), (1, 2))                      # 셋째 축에서 뒤진다
        self.assertEqual(judge.relation(z, y, A3), "tradeoff")

    def test_tradeoff(self):
        x, y = V((0.6, 0.7), (0.1, 0.2)), V((0.3, 0.5), (0.4, 0.5))
        self.assertEqual(judge.relation(x, y, A2), "tradeoff")
        self.assertEqual(judge.relation(y, x, A2), "tradeoff")

    def test_separated_plus_straddle_is_unresolved(self):
        """지정 사례: 한 축은 분리돼 앞서고 다른 축은 걸쳐 겹친다 → 지배가 아니라 미결."""
        x, y = V((0.6, 0.7), (0.3, 0.6)), V((0.3, 0.5), (0.4, 0.7))
        self.assertFalse(judge.dominates(x, y, A2))
        self.assertEqual(judge.relation(x, y, A2), "unresolved")
        self.assertEqual(judge.relation(y, x, A2), "unresolved")
        self.assertEqual(judge.axis_symbols(x, y, A2), {"a": ">", "b": "~"})

    def test_identical_intervals_are_unresolved(self):
        x = V((0.4, 0.6), (0.4, 0.6))
        self.assertEqual(judge.relation(x, copy.deepcopy(x), A2), "unresolved")

    def test_touching_counts_as_no_worse(self):
        """접촉 허용: x.lo == y.hi 인 축 + 다른 축 엄격 우세 → 지배."""
        x, y = V((0.5, 0.7), (0.6, 0.7)), V((0.3, 0.5), (0.3, 0.5))
        self.assertTrue(judge.dominates(x, y, A2))
        self.assertEqual(judge.axis_symbols(x, y, A2), {"a": "=", "b": ">"})

    def test_touching_only_is_tie(self):
        """EP-5: 접촉만 있고 엄격 우세가 없으면 동률. '약하게 낫다'가 아니다."""
        x, y = V((0.5, 0.7), (0.5, 0.7)), V((0.3, 0.5), (0.3, 0.5))
        self.assertFalse(judge.dominates(x, y, A2))
        self.assertEqual(judge.relation(x, y, A2), "tie")
        p = V((0.5, 0.5), (0.5, 0.5))
        self.assertEqual(judge.relation(p, copy.deepcopy(p), A2), "tie")

    def test_lower_direction(self):
        axes = [ax("a"), ax("b", "lower")]
        cheap, dear = V((0.6, 0.7), (1.0, 1.2)), V((0.3, 0.5), (2.0, 2.5))
        self.assertEqual(judge.relation(cheap, dear, axes), "dominates")
        self.assertEqual(judge.axis_symbols(cheap, dear, axes), {"a": ">", "b": ">"})
        self.assertEqual(judge.interval({"value": 1.1, "ci": [1.0, 1.2]}, axes[1]), (-1.2, -1.0))

    def test_exact_axis(self):
        axes = [ax("a"), ax("b", "lower", "exact")]
        x, y = V((0.6, 0.7), 100), V((0.3, 0.5), 120)
        self.assertEqual(judge.relation(x, y, axes), "dominates")
        same = V((0.3, 0.5), 100)
        self.assertEqual(judge.axis_symbols(x, same, axes), {"a": ">", "b": "="})
        self.assertEqual(judge.relation(x, same, axes), "dominates")
        self.assertEqual(judge.relation(V((0.3, 0.6), 100), V((0.4, 0.7), 100), axes), "unresolved")

    def test_front_and_dominated_map(self):
        pool = {"p": V((6, 7), (6, 7)), "q": V((3, 5), (3, 5)), "r": V((1, 2), (8, 9)),
                "s": V((0, 1), (0, 1))}
        self.assertEqual(judge.front(pool, A2),
                         {"front": ["p", "r"], "dominated": {"q": ["p"], "s": ["p", "q", "r"]}})

    def test_e4_all_unresolved(self):
        res = judge.front(E4, E4_AXES)
        self.assertEqual(res, {"front": ["c000", "c301", "c302"], "dominated": {}})
        rel = [judge.relation(E4[i], E4[j], E4_AXES) for i in E4 for j in E4 if i != j]
        self.assertEqual(rel, ["unresolved"] * 6)

    def test_demo_table(self):
        """03 Phase 1R 기대표 11행과 시드 후 상태 (SC-05)."""
        with tmpdir() as tmp:
            st, lines = seeded(tmp, only=("demo",))
            view = st.view("demo")
        got = [(c["id"], c["verdict"]["verdict"], (c["live"] or {}).get("diet"),
                (c["live"] or {}).get("cell")) for c in view["configs"] if "verdict" in c]
        self.assertEqual(got, DEMO_EXPECTED)
        by_id = {c["id"]: c for c in view["configs"]}
        sym = lambda cid: by_id[cid]["verdict"]["relation"]["axes"]
        self.assertEqual(sym("A"), {"no_miss": ">", "no_false": ">"})
        self.assertEqual(sym("B"), {"no_miss": "<", "no_false": ">"})
        self.assertEqual(sym("C"), {"no_miss": "~", "no_false": "~"})
        self.assertEqual(sym("D"), {"no_miss": "<", "no_false": "<"})
        self.assertEqual(sym("R1"), {"no_miss": "~", "no_false": "~"})
        for cid in ("A", "B", "C", "D", "R1", "R2", "R3"):
            v = by_id[cid]["verdict"]
            self.assertEqual((v["baseline_id"], v["stage"]), ("S0", "dominance"))
            self.assertEqual(by_id[cid]["live"]["verdict"], v["verdict"])      # 기준선이 그대로다
            self.assertEqual(by_id[cid]["live"]["vs_baseline"], v["relation"])
        self.assertIsNone(by_id["S0"]["verdict"]["relation"])
        self.assertEqual(by_id["K"]["status"], "predicted")
        self.assertEqual(by_id["K"]["provisional"]["label"], "추정: 채택 가능성")
        self.assertEqual(by_id["K"]["provisional"]["relation"]["relation"], "dominates")
        self.assertEqual(view["front"], ["A", "B", "C", "R3"])
        self.assertEqual(view["dominated"], {"D": ["A", "R1", "R3", "S0"], "R1": ["A", "R3"],
                                             "R2": ["A", "C", "R1", "R3", "S0"],
                                             "S0": ["A", "R3"]})
        self.assertEqual(view["shelf"], ["G", "I"])
        self.assertEqual(view["shelf_groups"], {"not_measured": ["I"], "incomparable": ["G"],
                                                "unknown": [], "void": []})
        self.assertEqual(view["predicted"], ["K"])
        self.assertEqual(view["dataset"]["baseline_id_now"], "S0")
        self.assertEqual(view["baseline"]["id"], "S0")
        self.assertEqual(view["notices"], ["기준선 S0를 A·R3가 지배합니다"])
        # C 는 R2 를 지배한다: C 의 no_false 하한 0.83 과 R2 의 상한 0.83 이 맞닿는다 (접촉 허용)
        self.assertIn("C", by_id["R2"]["suggest_deactivate_by"])
        self.assertEqual(len(lines), 12)
        self.assertEqual({v for _, v, _, _ in DEMO_EXPECTED} - {"BASELINE"}, set(judge.VERDICTS))


class DemoInvariants(unittest.TestCase):
    """데모 값을 지도에서 보기 좋게 벌려도 판정과 전선 관계는 03 기대표 그대로여야 한다.

    원장을 거치지 않고 server 의 DEMO_* 상수에서 judge 로 직접 다시 계산한다.
    """

    def test_demo_values_keep_verdicts_and_front(self):
        import server
        axes = server.DEMO_AXES
        vals = {r[0]: server.demo_measurement(r)["values"] for r in server.DEMO_CONFIGS}
        base = vals["S0"]
        verdicts = {i: judge.VERDICT_OF[judge.relation(v, base, axes)]
                    for i, v in vals.items() if i not in ("S0", "G", "I")}
        self.assertEqual(verdicts, {"A": "ADOPT", "B": "KEEP_ON_FRONT", "C": "UNRESOLVED", "D": "REJECT",
                                    "R1": "UNRESOLVED", "R2": "REJECT", "R3": "ADOPT"})
        self.assertEqual(judge.relation(vals["B"], base, axes), "tradeoff")
        pool = {i: v for i, v in vals.items() if i not in ("G", "I")}      # 선반의 G·I 는 pool 밖
        self.assertEqual(judge.front(pool, axes), {
            "front": ["A", "B", "C", "R3"],
            "dominated": {"D": ["A", "R1", "R3", "S0"], "R1": ["A", "R3"],
                          "R2": ["A", "C", "R1", "R3", "S0"], "S0": ["A", "R3"]}})
        quirks = {r[0]: r[6] for r in server.DEMO_CONFIGS}
        self.assertEqual({i for i, q in quirks.items() if q}, {"G", "I"})   # 선반 구성도 그대로
        k = server.DEMO_PREDICTED["prediction"]["ranges"]
        self.assertEqual(judge.provisional(k, axes, base)["label"], "추정: 채택 가능성")
        # C 가 R2 를 지배하는 것은 접촉 덕분이다 (C 의 no_false 하한 = R2 의 상한)
        self.assertEqual(vals["C"]["no_false"]["ci"][0], vals["R2"]["no_false"]["ci"][1])
        # 벌린 보람: 우상의 A·R3·K 와 원점의 S0·R1·C 는 중심이 서로 0.03 이상 떨어져 있다
        mid = {i: (v["no_miss"]["value"], v["no_false"]["value"]) for i, v in vals.items()}
        mid["K"] = tuple((k[a]["lo"] + k[a]["hi"]) / 2 for a in ("no_miss", "no_false"))
        for group in (("A", "R3", "K"), ("S0", "R1", "C")):
            for n, i in enumerate(group):
                for j in group[n + 1:]:
                    gap = max(abs(mid[i][0] - mid[j][0]), abs(mid[i][1] - mid[j][1]))
                    self.assertGreaterEqual(gap, 0.03 - 1e-9, (i, j))


COHORT = {"eval_set_sha256": "ab" * 32, "n_units": 200, "n_runs": 3,
          "fixed": {"model": "m1", "ci": "bootstrap-95"}}
DATASET = {"axes": [ax("a"), ax("b", "lower")], "cohort": COHORT}
BASE = V((0.4, 0.5), (1.0, 1.2), keys="ab")
WINNER = V((0.8, 0.9), (0.2, 0.3), keys="ab")              # BASE 를 지배할 값
LOSER = V((0.1, 0.2), (2.0, 2.2), keys="ab")               # BASE 에게 지배당할 값
TRADE = V((0.8, 0.9), (2.0, 2.2), keys="ab")               # a 는 앞서고 b 는 뒤진다
OVERLAP = V((0.45, 0.6), (1.0, 1.2), keys="ab")            # BASE 와 걸쳐 겹친다


def cand(values, cohort=COHORT, target=None, drop_cohort=False, kind="add"):
    out = {"config": {"id": "x", "type": "skill", "kind": kind}, "values": values,
           "target": target or {"scope": "all"}}
    if not drop_cohort:
        out["cohort"] = copy.deepcopy(cohort)
    return out


class Admission(unittest.TestCase):
    """기준선 대비 판정 (02 §3.2). 비교 상대는 기준선 하나다."""

    def verdict(self, values, base=BASE, **kw):
        return judge.admit(cand(values, **kw), DATASET, base, "base")

    def test_baseline_marker(self):
        v = judge.admit(cand(BASE), DATASET, None, "x", True)
        self.assertEqual((v["verdict"], v["stage"], v["relation"], v["baseline_id"]),
                         ("BASELINE", "baseline", None, ""))
        self.assertNotIn("BASELINE", judge.VERDICTS)
        self.assertEqual(judge.cell("BASELINE", None, DATASET["axes"]), "origin")

    def test_baseline_gets_the_same_closed_checks(self):
        """기준선 자신도 코호트·측정 여부 검사를 받는다. 통과 못 하면 원점이 생기지 않는다."""
        self.assertEqual(judge.admit(cand(BASE, drop_cohort=True), DATASET, None, "x", True)["verdict"],
                         "INCOMPARABLE")
        self.assertEqual(judge.admit(cand({"a": BASE["a"]}), DATASET, None, "x", True)["verdict"],
                         "NOT_MEASURED")

    def test_candidate_without_baseline_is_a_caller_error(self):
        with self.assertRaises(ValueError):
            judge.admit(cand(WINNER), DATASET, None)

    def test_adopt(self):
        v = self.verdict(WINNER)
        self.assertEqual((v["verdict"], v["stage"], v["baseline_id"]), ("ADOPT", "dominance", "base"))
        self.assertEqual(v["relation"], {"relation": "dominates", "axes": {"a": ">", "b": ">"}})
        self.assertEqual(judge.cell(v["verdict"], v["relation"], DATASET["axes"]), "ur")

    def test_reject(self):
        v = self.verdict(LOSER)
        self.assertEqual((v["verdict"], v["relation"]["relation"]), ("REJECT", "dominated"))
        self.assertEqual(judge.cell(v["verdict"], v["relation"], DATASET["axes"]), "ll")

    def test_keep_on_tradeoff(self):
        v = self.verdict(TRADE)
        self.assertEqual(v["verdict"], "KEEP_ON_FRONT")
        self.assertEqual(v["relation"], {"relation": "tradeoff", "axes": {"a": ">", "b": "<"}})
        self.assertEqual(judge.cell(v["verdict"], v["relation"], DATASET["axes"]), "lr")
        up = self.verdict(V((0.1, 0.2), (0.2, 0.3), keys="ab"))
        self.assertEqual(judge.cell(up["verdict"], up["relation"], DATASET["axes"]), "ul")

    def test_unresolved_on_any_straddle(self):
        """한 축이 분리돼 앞서도 다른 축이 걸치면 미결이다 (박스가 띠에 걸침)."""
        v = self.verdict(V((0.8, 0.9), (1.1, 1.3), keys="ab"))
        self.assertEqual((v["verdict"], v["relation"]["axes"]), ("UNRESOLVED", {"a": ">", "b": "~"}))
        self.assertEqual(judge.cell(v["verdict"], v["relation"], DATASET["axes"]), "cross")
        self.assertIn("(b)", v["reason"])
        self.assertEqual(self.verdict(OVERLAP)["verdict"], "UNRESOLVED")

    def test_tie_is_kept_at_origin(self):
        v = self.verdict(V((0.5, 0.6), (0.9, 1.0), keys="ab"), V((0.4, 0.5), (1.0, 1.1), keys="ab"))
        self.assertEqual((v["verdict"], v["relation"]["relation"]), ("KEEP_ON_FRONT", "tie"))
        self.assertEqual(judge.cell(v["verdict"], v["relation"], DATASET["axes"]), "origin")

    def test_three_axes(self):
        """3축: > < ~ 는 상충 확정이다 (mh_front.relation 과 같다). 칸은 부호 3글자."""
        ds = {"axes": A3, "cohort": COHORT}
        base = V((0.4, 0.5), (0.4, 0.5), (0.4, 0.5))
        rows = [(V((0.6, 0.7), (0.6, 0.7), (0.6, 0.7)), "ADOPT", "+++"),
                (V((0.1, 0.2), (0.1, 0.2), (0.1, 0.2)), "REJECT", "---"),
                (V((0.6, 0.7), (0.1, 0.2), (0.45, 0.6)), "KEEP_ON_FRONT", "+-~"),
                (V((0.6, 0.7), (0.1, 0.2), (0.6, 0.7)), "KEEP_ON_FRONT", "+-+"),
                (V((0.6, 0.7), (0.6, 0.7), (0.45, 0.6)), "UNRESOLVED", "cross")]
        for values, want, where in rows:
            v = judge.admit(cand(values), ds, base, "base")
            self.assertEqual(v["verdict"], want, where)
            self.assertEqual(judge.cell(v["verdict"], v["relation"], A3), where)

    def test_verdict_depends_on_the_baseline_only(self):
        """같은 값이라도 기준선이 바뀌면 판정이 바뀐다. 다른 구성은 입력이 아니다."""
        self.assertEqual(self.verdict(BASE, LOSER)["verdict"], "ADOPT")
        self.assertEqual(self.verdict(BASE, WINNER)["verdict"], "REJECT")

    def test_kind_does_not_enter_the_verdict(self):
        """FR-30: kind 만 다른 두 후보의 판정은 같다. 화면 이름만 다르다."""
        for values in (WINNER, LOSER, TRADE, OVERLAP):
            self.assertEqual(self.verdict(values, kind="add"), self.verdict(values, kind="remove"))

    def test_all_six_verdicts_reachable(self):
        seen = {self.verdict(v)["verdict"] for v in (WINNER, LOSER, TRADE, OVERLAP)}
        seen |= {judge.admit(cand(WINNER, drop_cohort=True), DATASET, BASE)["verdict"],
                 judge.admit(cand({"a": BASE["a"]}), DATASET, BASE)["verdict"]}
        self.assertEqual(seen, set(judge.VERDICTS))


class Vocabulary(unittest.TestCase):
    """02 §3.4 — 빼기 어휘는 gate/harness_diet.py 의 판정어와 글자가 같다."""

    ROWS = [("ADOPT", "dominates", "REMOVE"), ("REJECT", "dominated", "KEEP"),
            ("KEEP_ON_FRONT", "tradeoff", "TEST_THIN"), ("KEEP_ON_FRONT", "tie", "EQUAL"),
            ("UNRESOLVED", "unresolved", "UNRESOLVED"), ("NOT_MEASURED", None, "NOT_MEASURED"),
            ("INCOMPARABLE", None, "INCOMPARABLE")]

    def test_diet_word_table(self):
        for verdict, relation, want in self.ROWS:
            self.assertEqual(judge.diet_word(verdict, relation), want)
        self.assertIsNone(judge.diet_word("BASELINE"))

    def test_words_exist_in_harness_diet(self):
        import re
        from tests import LAB
        src = (LAB.parent / "gate" / "harness_diet.py").read_text(encoding="utf-8")
        used = set(re.findall(r'Verdict\(\s*"([A-Z_]+)"', src))
        self.assertEqual(used, {want for _, _, want in self.ROWS})

    def test_screen_names(self):
        self.assertEqual(judge.screen_name("ADOPT", "dominates", "add"), "채택")
        self.assertEqual(judge.screen_name("ADOPT", "dominates", "remove"), "REMOVE")
        self.assertEqual(judge.screen_name("REJECT", "dominated", "remove"), "KEEP")
        self.assertEqual(judge.screen_name("KEEP_ON_FRONT", "tie", "add"), "전선 위 보존 (동률)")
        self.assertEqual(judge.screen_name("UNRESOLVED", "unresolved", "add"), "미결")


class FailClosed(unittest.TestCase):
    """닫힌 실패 묶음. 코호트·reach 음성대조가 이 묶음을 안에서 다시 돌린다."""
    POOL = BASE                                  # 기준선의 values

    def test_cohort_field_differs(self):
        for key, val in (("eval_set_sha256", "cd" * 32), ("n_units", 150), ("n_runs", 5),
                         ("fixed", {"model": "other", "ci": "bootstrap-95"}),
                         ("fixed", {"model": "m1"}),
                         ("fixed", {"model": "m1", "ci": "bootstrap-95", "extra": 1})):
            v = judge.admit(cand(WINNER, dict(COHORT, **{key: val})), DATASET, self.POOL)
            self.assertEqual((v["verdict"], v["stage"]), ("INCOMPARABLE", "cohort"), (key, val))
            self.assertIsNone(v["relation"])

    def test_cohort_field_missing(self):
        """빠진 필드를 '같음'으로 치지 않는다. 지배할 값이어도 비교불가."""
        for key in judge.COHORT_FIELDS:
            c = {k: v for k, v in COHORT.items() if k != key}
            v = judge.admit(cand(WINNER, c), DATASET, self.POOL)
            self.assertEqual(v["verdict"], "INCOMPARABLE", key)
        self.assertEqual(judge.admit(cand(WINNER, drop_cohort=True), DATASET, self.POOL)["verdict"],
                         "INCOMPARABLE")
        self.assertEqual(judge.admit(cand(WINNER, {}), DATASET, self.POOL)["verdict"],
                         "INCOMPARABLE")

    def test_cohort_field_malformed(self):
        for key, val in (("eval_set_sha256", "abc"), ("eval_set_sha256", 5), ("n_units", True),
                         ("n_units", "200"), ("n_units", 200.0), ("n_units", 0), ("n_runs", None),
                         ("fixed", None), ("fixed", {"model": None, "ci": "bootstrap-95"}),
                         ("fixed", {"model": "", "ci": "bootstrap-95"})):
            v = judge.admit(cand(WINNER, dict(COHORT, **{key: val})), DATASET, self.POOL)
            self.assertEqual(v["verdict"], "INCOMPARABLE", (key, val))

    def test_sha_compares_case_insensitively(self):
        v = judge.admit(cand(WINNER, dict(COHORT, eval_set_sha256="AB" * 32)), DATASET, self.POOL)
        self.assertEqual(v["verdict"], "ADOPT")

    def test_reach_zero_is_not_measured(self):
        """reach 0 은 탈락도 채택도 아니다 (FR-16)."""
        zero = {"scope": "targeted", "reach": 0}
        for values in (LOSER, WINNER, BASE):
            v = judge.admit(cand(values, target=zero), DATASET, self.POOL)
            self.assertEqual((v["verdict"], v["stage"]), ("NOT_MEASURED", "measured"))
            self.assertIsNone(v["relation"])
        one = judge.admit(cand(LOSER, target={"scope": "targeted", "reach": 1}), DATASET, self.POOL)
        self.assertEqual(one["verdict"], "REJECT")

    def test_missing_axis_or_ci(self):
        for values in ({"a": WINNER["a"]}, {"a": WINNER["a"], "b": None},
                       {"a": WINNER["a"], "b": {"value": 0.2}}):
            v = judge.admit(cand(values), DATASET, self.POOL)
            self.assertEqual((v["verdict"], v["stage"]), ("NOT_MEASURED", "measured"), values)

    def test_cohort_checked_before_reach(self):
        v = judge.admit(cand(WINNER, dict(COHORT, n_units=150),
                             target={"scope": "targeted", "reach": 0}), DATASET, self.POOL)
        self.assertEqual(v["verdict"], "INCOMPARABLE")


class Properties(unittest.TestCase):
    """04 §3.3 의 8개 성질. 무작위 3축 pool 2,000개, 고정 시드."""

    def test_properties(self):
        rng = random.Random(20261208)
        axes = [ax("a"), ax("b", "lower"), ax("c")]
        grid = [k / 4 for k in range(9)]
        checks = dict.fromkeys(("irreflexive", "asymmetric", "transitive", "coverage", "symmetric",
                                "order", "exclusive", "irrelevant_axis"), 0)
        for _ in range(2000):
            def iv():
                lo, hi = sorted((rng.choice(grid), rng.choice(grid)))
                return (lo, lo if rng.random() < 0.3 else hi)
            pool = {f"p{k}": V(iv(), iv(), iv()) for k in range(rng.randint(2, 6))}
            ids = sorted(pool)
            dom = {(i, j): judge.dominates(pool[i], pool[j], axes) for i in ids for j in ids}
            for i in ids:
                self.assertFalse(dom[i, i])
                checks["irreflexive"] += 1
                for j in ids:
                    if dom[i, j]:
                        self.assertFalse(dom[j, i])
                        checks["asymmetric"] += 1
                        for k in ids:
                            if dom[j, k]:
                                self.assertTrue(dom[i, k], (pool[i], pool[j], pool[k]))
                                checks["transitive"] += 1
                    if i < j:
                        a, b = judge.relation(pool[i], pool[j], axes), judge.relation(pool[j], pool[i], axes)
                        self.assertEqual(b, {"dominates": "dominated", "dominated": "dominates"}.get(a, a))
                        checks["symmetric"] += 1
                        wider = axes + [ax("z", noise="exact")]
                        x, y = dict(pool[i], z={"value": 7}), dict(pool[j], z={"value": 7})
                        self.assertEqual(judge.relation(x, y, wider), a)
                        checks["irrelevant_axis"] += 1
            res = judge.front(pool, axes)
            for i, by in res["dominated"].items():
                self.assertTrue(set(by) & set(res["front"]), (i, pool))
                checks["coverage"] += 1
            shuffled = list(pool.items())
            rng.shuffle(shuffled)
            self.assertEqual(judge.front(dict(shuffled), axes), res)
            checks["order"] += 1
            for i in ids:
                rest = {j: pool[j] for j in ids if j != i}
                kinds = {judge.relation(pool[i], rest[f], axes)
                         for f in judge.front(rest, axes)["front"]}
                self.assertFalse({"dominates", "dominated"} <= kinds)
                checks["exclusive"] += 1
        for name, n in checks.items():
            self.assertGreater(n, 0, name)
        print("properties: " + " ".join(f"{k}={v}" for k, v in checks.items()), flush=True)


class Prediction(unittest.TestCase):
    AXES = DATASET["axes"]

    def label(self, a, b, base=BASE):
        ranges = {"a": {"lo": a[0], "hi": a[1]}, "b": {"lo": b[0], "hi": b[1]}}
        return judge.provisional(ranges, self.AXES, base)

    def test_five_labels(self):
        self.assertEqual(self.label((0.8, 0.9), (0.2, 0.3))["label"], "추정: 채택 가능성")
        self.assertEqual(self.label((0.1, 0.2), (2.0, 2.2))["label"], "추정: 탈락 가능성")
        self.assertEqual(self.label((0.8, 0.9), (2.0, 2.2))["label"], "추정: 상충 가능성")
        self.assertEqual(self.label((0.45, 0.6), (1.0, 1.2))["label"],
                         "추정: 미결 (예측 범위가 기준선과 겹침)")
        unknown = judge.provisional({"a": {"lo": 0.8, "hi": 0.9}, "b": None}, self.AXES, BASE)
        self.assertEqual(unknown["label"], "추정 불가 (일부 축 예측 없음)")
        self.assertIsNone(unknown["relation"])
        self.assertEqual(self.label((0.8, 0.9), (0.2, 0.3), None)["label"], "추정 불가 (기준선 없음)")

    def test_never_a_verdict(self):
        for out in (self.label((0.8, 0.9), (0.2, 0.3)), self.label((0.8, 0.9), (0.2, 0.3), None),
                    judge.provisional({"a": None, "b": None}, self.AXES, None)):
            self.assertNotIn("verdict", out)
            self.assertNotIn("stage", out)
            self.assertTrue(out["label"].startswith("추정"))

    def test_range_on_exact_axis_is_an_interval(self):
        axes = [ax("a"), ax("b", "lower", "exact")]
        base = V((0.4, 0.5), 100, keys="ab")
        out = judge.provisional({"a": {"lo": 0.8, "hi": 0.9}, "b": {"lo": 90, "hi": 110}}, axes, base)
        self.assertEqual(out["relation"]["axes"], {"a": ">", "b": "~"})
        self.assertEqual(out["kind"], "unres")


class NegativeControl(unittest.TestCase):
    """규칙 하나를 일부러 망가뜨리면 묶음이 실패해야 한다 (SC-04, 04 §7.3).

    제품 코드에는 스위치가 없다. 여기서 함수를 바꿔 끼우고 끝나면 되돌린다.
    """

    def run_bundle(self, *cases) -> int:
        loader = unittest.TestLoader()       # 새 로더: 바깥의 -k 필터가 안쪽 묶음을 비우지 않게
        suite = unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in cases)
        result = unittest.TestResult()
        suite.run(result)
        self.assertGreater(result.testsRun, 0)
        return len(result.failures) + len(result.errors)

    def swap(self, name, replacement):
        original = getattr(judge, name)
        setattr(judge, name, replacement)
        self.addCleanup(setattr, judge, name, original)
        return original

    def test_sane_baseline(self):
        """망가뜨리지 않은 판정기에서는 두 묶음이 전부 통과한다."""
        self.assertEqual(self.run_bundle(CoreRules, FailClosed), 0)

    def test_overlap_as_tie(self):
        """부속서 4 이전 규칙: 겹침 = 동률."""
        from tests import test_parity
        better = judge.better
        self.swap("no_worse", lambda x, y: not better(y, x))
        core = self.run_bundle(CoreRules)
        x, y = V((0.6, 0.7), (0.3, 0.6)), V((0.3, 0.5), (0.4, 0.7))
        self.assertEqual(judge.relation(x, y, A2), "dominates")       # 지정 사례가 뒤집힌다
        parity = test_parity.pair_parity(6000, seed=4)["mismatches"]
        uncovered = test_parity.coverage(20000, seed=3, with_mh=False)["uncovered"]
        self.assertGreaterEqual(core, 1)
        self.assertGreaterEqual(parity, 1)
        self.assertGreaterEqual(uncovered, 1)
        print(f"negative control overlap=tie: core failures={core} parity mismatches={parity} "
              f"uncovered={uncovered}", flush=True)

    def test_cohort_wildcard(self):
        def wildcard(c, ref):                              # 빠진 필드를 '같음'으로 친다
            if not isinstance(c, dict):
                return ""
            for k in ("eval_set_sha256", "n_units", "n_runs"):
                if k in c and c[k] != ref[k]:
                    return "다름"
            fixed = c.get("fixed") if isinstance(c.get("fixed"), dict) else {}
            return "다름" if any(k in ref["fixed"] and v != ref["fixed"][k]
                               for k, v in fixed.items()) else ""
        self.swap("cohort_problem", wildcard)
        failures = self.run_bundle(FailClosed)
        self.assertGreaterEqual(failures, 1)
        print(f"negative control cohort wildcard: core failures={failures}", flush=True)

    def test_reach_ignored(self):
        self.swap("reach", lambda candidate, dataset: 1)
        failures = self.run_bundle(FailClosed)
        self.assertGreaterEqual(failures, 1)
        print(f"negative control reach ignored: core failures={failures}", flush=True)

    def test_point_estimate_dominance(self):
        original = judge.interval

        def point(v, axis):                                # CI 를 버린다
            if "value" not in v:
                return original(v, axis)
            sign = -1 if axis["direction"] == "lower" else 1
            return (sign * v["value"], sign * v["value"])
        self.swap("interval", point)
        failures = self.run_bundle(CoreRules)
        self.assertGreaterEqual(failures, 1)
        self.assertNotEqual([judge.relation(E4[i], E4[j], E4_AXES) for i in E4 for j in E4 if i != j],
                            ["unresolved"] * 6)
        print(f"negative control point estimate: core failures={failures}", flush=True)

    def test_direction_ignored(self):
        original = judge.interval
        self.swap("interval", lambda v, axis: original(v, dict(axis, direction="higher")))
        failures = self.run_bundle(CoreRules)
        self.assertGreaterEqual(failures, 1)
        print(f"negative control direction ignored: core failures={failures}", flush=True)


if __name__ == "__main__":
    unittest.main()
