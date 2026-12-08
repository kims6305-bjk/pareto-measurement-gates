"""레이더 눈금·기호, '레이더는 판정하지 않는다', '미측정은 미측정이다', 음성대조 (04 §3.4, §7.4)."""
import inspect
import json
import math
import random
import re
import unittest

import judge
import radar
import server
import store
from store import LabError
from tests import LAB, seeded, tmpdir

ALL = list(radar.KEYS)
approx = lambda a, b: abs(a - b) < 1e-6


def ref(value, ci=None, n=10):
    return {"value": value, "ci": ci, "n": n, "collected_at": "2026-12-08", "source": "가상 값"}


def by_key(card: dict) -> dict:
    return {s["key"]: s for s in card["spokes"]}


def cfg(view: dict, cid: str) -> dict:
    return next(c for c in view["configs"] if c["id"] == cid)


def random_reference(rng, accuracy=None) -> dict:
    """계약을 통과하는 무작위 참고 필드 값. accuracy 는 (X+Y)/2 여야 해서 따로 받는다."""
    out = {}
    for key in ALL:
        if rng.random() < 0.25:
            continue
        if key == "accuracy":
            if accuracy is not None:
                out[key] = ref(accuracy, [max(0.0, accuracy - 0.02), min(1.0, accuracy + 0.02)])
        elif key in radar.EXACT:
            out[key] = ref(rng.randint(0, 90))
        elif radar.SCALE[key] == "ratio":
            v = rng.random()
            out[key] = ref(v, [v * rng.random(), v + (1 - v) * rng.random()])
        else:
            v = rng.uniform(0, 20000)
            out[key] = ref(v, [v * rng.random(), v * (1 + rng.random())])
    return out


class Scale(unittest.TestCase):
    def test_prd_asserts(self):
        """04 §3.4 의 assert 예시 그대로 (숫자는 합성 데모의 가상 값)."""
        delta, radius, spoke = radar.delta, radar.radius, radar.spoke
        self.assertTrue(approx(delta("amount", 5200, 4100), 0.211538) and approx(radius(0.211538), 1.105769))
        self.assertTrue(approx(delta("amount", 9.0, 7.2), 0.2))
        self.assertTrue(approx(delta("amount", 42, 38), 0.095238))
        self.assertTrue(approx(delta("ratio", 0.88, 0.872), -0.009091))        # 악화: (x - c) / c
        self.assertTrue(approx(delta("ratio", 0.93, 0.936), 0.085714))         # 개선: 여지 0.07 중 0.006
        self.assertEqual(delta("ratio", 1.0, 1.0), 0.0)                        # 여지 0. 0으로 안 나눈다
        self.assertEqual((delta("ratio", 0.5, 1.0), delta("ratio", 0.5, 0.0)), (1.0, -1.0))
        self.assertEqual((delta("amount", 0, 0), delta("amount", 0, 5), delta("amount", 5, 0)),
                         (0.0, -1.0, 1.0))
        self.assertEqual((radius(-1.0), radius(1.0)), (0.5, 1.5))
        s = spoke("economy", ALL, ref(5200, [5000, 5400]), ref(4100, [3950, 4250]))
        self.assertEqual(s["symbol"], "▲")
        self.assertTrue(approx(s["radius_ci"][0], 1.075) and approx(s["radius_ci"][1], 1.134259))
        self.assertIsNone(spoke("safety", ALL, ref(0.98, [0.95, 1.0]), None)["radius"])
        self.assertEqual(spoke("speed", [], ref(9.0, [8.6, 9.4]), ref(7.2, [6.9, 7.5]))["state"],
                         "undeclared")
        self.assertEqual(spoke("autonomy", ALL, ref(0.8), ref(0.9))["symbol"], "·")

    def test_gain_is_a_setting(self):
        self.assertEqual(radar.GAIN, 0.5)
        original = radar.GAIN
        self.addCleanup(setattr, radar, "GAIN", original)
        radar.GAIN = 0.3
        self.assertTrue(approx(radar.radius(-1.0), 0.7) and approx(radar.radius(1.0), 1.3))
        self.assertEqual(radar.card(ALL, {}, {}, "x")["gain"], 0.3)

    def test_delta_stays_in_range(self):
        rng, n = random.Random(20261208), 0
        for _ in range(5000):
            c, x = rng.random(), rng.random()
            for d in (radar.delta("ratio", c, x), radar.delta("amount", c * 9000, x * 9000)):
                self.assertTrue(-1.0 <= d <= 1.0, (c, x, d))
                n += 1
            self.assertEqual(radar.delta("ratio", c, x) > 0, x > c)        # 높을수록 좋음
            self.assertEqual(radar.delta("amount", c, x) > 0, x < c)       # 낮을수록 좋음
        print(f"radar delta range: pairs={n} out_of_range=0", flush=True)


class Symbols(unittest.TestCase):
    def test_interval_rule(self):
        base = ref(0.5, [0.4, 0.6])
        rows = [(ref(0.8, [0.7, 0.9]), "▲"), (ref(0.2, [0.1, 0.3]), "▼"),
                (ref(0.6, [0.5, 0.7]), "~"), (ref(0.7, [0.6, 0.8]), "=")]      # 분리·분리·걸침·맞닿음
        for cand, want in rows:
            self.assertEqual(radar.spoke("stability", ALL, base, cand)["symbol"], want)
        slow = radar.spoke("speed", ALL, ref(9.0, [8.6, 9.4]), ref(12.0, [11.0, 13.0]))
        self.assertEqual((slow["symbol"], slow["radius"] < 1), ("▼", True))    # 낮을수록 좋은 축은 뒤집는다

    def test_no_ci_means_no_claim(self):
        self.assertEqual(radar.spoke("economy", ALL, ref(5200), ref(100))["symbol"], "·")
        self.assertEqual(radar.spoke("economy", ALL, ref(5200, [5000, 5400]), ref(100))["symbol"], "·")
        self.assertIsNone(radar.spoke("economy", ALL, ref(5200), ref(100))["radius_ci"])

    def test_simplicity_is_a_point_comparison(self):
        sym = lambda c, x: radar.spoke("simplicity", ALL, ref(c), ref(x))["symbol"]
        self.assertEqual((sym(42, 38), sym(42, 45), sym(42, 42)), ("▲", "▼", "="))

    def test_straddle_iff_band_crosses_the_base_circle(self):
        """`~` ⟺ 후보 CI 와 기준선 CI 가 걸쳐 겹침 ⟺ radius_ci 가 1 을 걸친다."""
        rng, seen = random.Random(7), {"▲": 0, "▼": 0, "~": 0, "=": 0}

        def iv(scale):
            lo, hi = sorted(rng.randrange(0, 21) for _ in range(2))
            v = rng.randint(lo, hi)
            k = 20.0 if scale == "ratio" else 1.0
            return ref(v / k, [lo / k, hi / k])
        for _ in range(2000):
            key = rng.choice(["stability", "safety", "autonomy", "economy", "speed"])
            s = radar.spoke(key, ALL, iv(radar.SCALE[key]), iv(radar.SCALE[key]))
            lo, hi = s["radius_ci"]
            self.assertLessEqual(lo, hi)
            self.assertEqual(s["symbol"] == "~", lo < 1 < hi, s)
            self.assertEqual(s["symbol"] == "▲", lo > 1, s)
            self.assertEqual(s["symbol"] == "▼", hi < 1, s)
            seen[s["symbol"]] += 1
        for sym, n in seen.items():
            self.assertGreater(n, 0, sym)
        print("radar symbols: " + " ".join(f"{k}={v}" for k, v in seen.items()), flush=True)

    def test_half_summary(self):
        base = {k: ref(0.5, [0.4, 0.6]) if radar.SCALE[k] == "ratio" else ref(50, [40, 60])
                for k in ALL}
        up, down = ref(0.8, [0.7, 0.9]), ref(0.2, [0.1, 0.3])
        card = lambda **cand: radar.card(ALL, base, cand, "미결")
        self.assertEqual((card()["perf"], card()["ops"], card()["title"]),
                         ("—", "—", "미결 · 성능 — · 운영 —"))
        self.assertEqual(card(stability=up)["perf"], "▲")
        self.assertEqual(card(stability=up, safety=down)["perf"], "▲▼")
        self.assertEqual(card(stability=down, safety=ref(0.5, [0.4, 0.6]))["perf"], "▼")
        self.assertEqual(card(stability=ref(0.55, [0.45, 0.65]), safety=ref(0.5))["perf"], "~")
        self.assertEqual(card(stability=up, economy=ref(80, [70, 90]))["ops"], "▼")


class RadarNeverJudges(unittest.TestCase):
    """SC-13. 음성대조(면적·반지름으로 판정)가 이 묶음을 안에서 다시 돌린다."""

    def setUp(self):
        self._tmp = tmpdir()
        self.addCleanup(self._tmp.cleanup)
        self.st, _ = seeded(self._tmp.name, only=("demo",))

    def judged(self):
        view = self.st.view("demo")
        return (view["front"], view["dominated"], view["shelf"], store.pool_of(self.st.state("demo")),
                {c["id"]: (c.get("verdict"), c["live"]) for c in view["configs"]})

    def test_operations_bulge_does_not_move_the_verdict(self):
        """03 기대표: R1 은 운영 3축이 ▲ 인데도 UNRESOLVED 다."""
        r1 = cfg(self.st.view("demo"), "R1")
        self.assertEqual((r1["verdict"]["verdict"], r1["live"]["verdict"], r1["live"]["diet"]),
                         ("UNRESOLVED", "UNRESOLVED", "UNRESOLVED"))
        self.assertEqual(r1["radar"]["title"], "UNRESOLVED · 성능 ~ · 운영 ▲")
        want = {"accuracy": (1.01, "~"), "stability": (0.995455, "~"), "safety": (1.0, "~"),
                "decisiveness": (1.042857, "~"), "simplicity": (1.047619, "▲"),
                "economy": (1.105769, "▲"), "speed": (1.1, "▲"), "autonomy": (1.0, "~")}
        got = by_key(r1["radar"])
        for key, (radius, symbol) in want.items():
            self.assertTrue(approx(got[key]["radius"], radius), (key, got[key]["radius"]))
            self.assertEqual(got[key]["symbol"], symbol, key)
        a = cfg(self.st.view("demo"), "A")
        self.assertEqual(a["radar"]["title"], "채택 · 성능 ▲ · 운영 ▼")
        self.assertTrue(approx(by_key(a["radar"])["accuracy"]["radius"], 1.3))
        self.assertTrue(approx(by_key(a["radar"])["economy"]["radius"], 0.876812))
        self.assertTrue(approx(a["bubble"]["economy"]["vs_base"], 6900 / 5200))

    def test_best_possible_card_does_not_rescue_a_rejected_candidate(self):
        p = server.demo_measurement(next(r for r in server.DEMO_CONFIGS if r[0] == "D"))
        p["config"]["id"] = "D-best"
        p["reference"] = {"accuracy": ref(0.66, [0.64, 0.68]), "stability": ref(1.0, [0.99, 1.0]),
                          "safety": ref(1.0, [1.0, 1.0]), "decisiveness": ref(1.0, [0.99, 1.0]),
                          "simplicity": ref(0), "economy": ref(1, [1, 1]), "speed": ref(0.1, [0.1, 0.1]),
                          "autonomy": ref(1.0, [0.99, 1.0])}
        res = self.st.submit("demo", p, "cli")
        self.assertEqual(res["verdict"]["verdict"], "REJECT")
        d = cfg(self.st.view("demo"), "D-best")
        self.assertEqual((d["live"]["verdict"], d["live"]["cell"], d["radar"]["ops"]), ("REJECT", "ll", "▲"))

    def test_verdict_is_invariant_to_reference_values(self):
        rng = random.Random(13)
        base = json.loads((LAB / "examples" / "measurement.targeted.json").read_text(encoding="utf-8"))
        plain = self.st.submit("demo", base, "cli", dry_run=True)
        changed = 0
        for n in range(200):
            p = json.loads(json.dumps(base))
            p["config"]["kind"] = rng.choice(["add", "remove"])
            p["reference"] = random_reference(rng, accuracy=0.78)
            res = self.st.submit("demo", p, "cli", dry_run=True)
            changed += res["verdict"] != plain["verdict"] or res["front"] != plain["front"]
            self.assertEqual(judge.admit(p, self.st.state("demo")["dataset"],
                                         store.baseline_values(self.st.state("demo")), "S0"),
                             {k: v for k, v in plain["verdict"].items() if k != "basis_sha256"})
        self.assertEqual(changed, 0)
        print(f"radar never judges: random reference trials=200 verdict changes={changed}", flush=True)

    def test_recording_reference_changes_no_judgment(self):
        rng, before = random.Random(5), self.judged()
        for n, cid in enumerate(("S0", "A", "B", "C", "D", "R1", "R2", "R3", "G", "I")):
            values = self.st.state("demo")["configs"][cid]["measurement"]["values"]
            acc = (values["no_miss"]["value"] + values["no_false"]["value"]) / 2
            body = {"contract": store.REF_CONTRACT, "config_id": cid,
                    "reference": random_reference(rng, accuracy=acc) or {"speed": ref(1.0, [0.9, 1.1])}}
            res = self.st.record_reference("demo", body, "cli")
            self.assertNotIn("verdict", res)
            ev = self.st.load("demo")[0][-1]
            self.assertEqual((ev["type"], "verdict" in ev), ("reference_recorded", False))
        self.assertEqual(self.judged(), before)

    def test_spoke_order_carries_no_meaning(self):
        view = self.st.view("demo")
        before = {c["id"]: (c["radar"]["title"], by_key(c["radar"]), c.get("verdict"))
                  for c in view["configs"] if c["radar"]}
        original = radar.CATALOG
        self.addCleanup(setattr, radar, "CATALOG", original)
        shuffled = list(original)
        random.Random(3).shuffle(shuffled)
        self.assertNotEqual(shuffled, list(original))
        radar.CATALOG = tuple(shuffled)
        view = self.st.view("demo")
        after = {c["id"]: (c["radar"]["title"], by_key(c["radar"]), c.get("verdict"))
                 for c in view["configs"] if c["radar"]}
        self.assertEqual(after, before)
        self.assertEqual(len(before), 10)


class MissingStaysMissing(unittest.TestCase):
    """SC-14. 음성대조(빈 축에 값 채우기)가 이 묶음을 안에서 다시 돌린다."""

    def test_spoke_without_a_value_has_no_radius(self):
        base, cand = ref(0.98, [0.95, 1.0]), ref(0.9, [0.85, 0.95])
        rows = [("후보 값 없음", ALL, base, None, "unmeasured", (None, 0.98)),
                ("기준선 값 없음", ALL, None, cand, "unmeasured", (0.9, None)),
                ("기준선·후보 값 없음", ALL, None, None, "unmeasured", (None, None)),
                ("선언 안 함", [], base, cand, "undeclared", (0.9, 0.98))]
        for reason, declared, b, c, state, (value, base_value) in rows:
            s = radar.spoke("safety", declared, b, c)
            self.assertEqual((s["state"], s["reason"]), (state, reason))
            self.assertEqual((s["radius"], s["delta"], s["radius_ci"], s["symbol"]),
                             (None, None, None, None), reason)
            self.assertEqual((s["value"], s["base"]), (value, base_value), reason)   # 지어내지 않는다

    def test_e4_is_all_unmeasured(self):
        """E4 는 참고 필드를 선언한 적이 없다. 옛 elapsed_median 을 속도 축으로 옮기지 않는다."""
        with tmpdir() as tmp:
            st, _ = seeded(tmp, only=("e4",))
            view = st.view("e4")
        for c in view["configs"]:
            self.assertEqual([(s["state"], s["radius"], s["value"]) for s in c["radar"]["spokes"]],
                             [("undeclared", None, None)] * 8)
            self.assertEqual((c["radar"]["perf"], c["radar"]["ops"]), ("—", "—"))

    def test_demo_cards_keep_their_gaps(self):
        with tmpdir() as tmp:
            st, _ = seeded(tmp, only=("demo",))
            view = json.loads(json.dumps(st.view("demo"), ensure_ascii=False))    # API 가 내보내는 모양
        a = by_key(cfg(view, "A")["radar"])
        self.assertEqual(sorted(k for k, s in a.items() if s["state"] == "measured"),
                         ["accuracy", "economy"])
        for key, s in a.items():
            if key not in ("accuracy", "economy"):
                self.assertEqual((s["state"], s["radius"], s["value"], s["reason"]),
                                 ("unmeasured", None, None, "후보 값 없음"), key)
        b = cfg(view, "B")
        self.assertEqual(b["radar"]["title"], "전선 위 보존 · 성능 — · 운영 —")     # 미측정 축은 세지 않는다
        self.assertEqual(b["bubble"], {"economy": None, "simplicity": None})
        drawn = {c["id"]: sum(1 for s in c["radar"]["spokes"] if s["radius"] is not None)
                 for c in view["configs"] if c["radar"]}
        self.assertEqual(drawn, {"S0": 8, "A": 2, "B": 0, "C": 0, "D": 0, "R1": 8, "R2": 0, "R3": 0,
                                 "G": 0, "I": 0})
        self.assertIsNone(cfg(view, "K")["radar"])                                # 예측 구성에는 카드가 없다

    def test_baseline_card_keeps_its_gaps_too(self):
        card = radar.base_card(["economy", "speed"], {"economy": ref(5200, [5000, 5400])})
        got = {k: (s["state"], s["radius"]) for k, s in by_key(card).items()}
        self.assertEqual(got["economy"], ("measured", 1.0))
        self.assertEqual(got["speed"], ("unmeasured", None))
        self.assertEqual(got["safety"], ("undeclared", None))


class Contract(unittest.TestCase):
    def test_accuracy_must_be_the_mean_of_the_two_judgment_axes(self):
        """02 §2.7: 5e-4 안에서 (X + Y) ÷ 2 와 같아야 한다 (반올림 여유)."""
        ds = server.DEMO_DATASET
        values = {"no_miss": {"value": 0.81}, "no_false": {"value": 0.90}}
        ok = lambda v: store.validate_ref_block({"accuracy": ref(v)}, ds, values, "x", True)
        ok(0.855), ok(0.8554), ok(0.8546)
        for v in (0.856, 0.854, 0.5):
            with self.assertRaises(LabError):
                ok(v)
        with self.assertRaises(LabError):
            store.validate_ref_block({"accuracy": ref(0.855)}, ds, {"no_miss": {"value": 0.81}}, "x", True)

    def test_catalog(self):
        self.assertEqual(len(radar.CATALOG), 8)
        self.assertEqual([c[0] for c in radar.CATALOG if c[2] == "perf"],
                         ["accuracy", "stability", "safety", "decisiveness"])
        self.assertEqual(sorted(k for k, s in radar.SCALE.items() if s == "amount"),
                         ["economy", "simplicity", "speed"])                  # 낮을수록 좋은 축


class Boundary(unittest.TestCase):
    """모듈 경계: 판정기는 참고 필드를 모르고, 레이더는 판정을 만들지 않는다."""

    def test_judge_does_not_know_the_card(self):
        src = (LAB / "judge.py").read_text(encoding="utf-8")
        self.assertGreater(len(src), 1000)
        for word in ("radar", "reference"):
            self.assertNotIn(word, src)
        self.assertNotIn("reference", inspect.signature(judge.admit).parameters)

    def test_radar_has_no_shape_summaries(self):
        src = (LAB / "radar.py").read_text(encoding="utf-8")
        names = {n.lower() for n in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", src)}
        self.assertGreater(len(names), 30)
        for banned in ("area", "perimeter", "shoelace", "mean_radius"):
            self.assertFalse([n for n in names if banned in n], banned)
        for word in ("admit", "VERDICT_OF", "verdict="):
            self.assertNotIn(word, src)
        public = {n for n, f in vars(radar).items() if inspect.isfunction(f) and not n.startswith("_")}
        self.assertEqual(public, {"delta", "radius", "spoke", "card", "base_card"})

    def test_reference_path_never_calls_the_judge(self):
        src = inspect.getsource(store.Store.record_reference)
        self.assertNotIn("admit", src)
        self.assertNotIn("judge.", src)


def polygon(radii) -> float:
    """8각형 넓이 (이웃 꼭짓점 사이 45°). 음성대조 전용 — 제품 코드에는 이런 함수가 없다."""
    n = len(radii)
    return sum(radii[i] * radii[(i + 1) % n] for i in range(n)) * math.sin(2 * math.pi / n) / 2


class NegativeControl(unittest.TestCase):
    """틀린 규칙을 끼우면 묶음이 실패해야 한다 (04 §7.4). 끝나면 되돌린다."""

    def run_bundle(self, *cases) -> int:
        loader = unittest.TestLoader()       # 새 로더: 바깥의 -k 필터가 안쪽 묶음을 비우지 않게
        suite = unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in cases)
        result = unittest.TestResult()
        suite.run(result)
        self.assertGreater(result.testsRun, 0)
        return len(result.failures) + len(result.errors)

    def swap(self, module, name, replacement):
        original = getattr(module, name)
        setattr(module, name, replacement)
        self.addCleanup(setattr, module, name, original)
        return original

    def shape_judge(self, score):
        """레이더 모양의 요약값(score)이 기준원보다 크면 채택, 작으면 탈락이라고 판정하는 가짜."""
        original, base_ref = judge.admit, server.DEMO_REFERENCE["S0"]

        def fake(candidate, dataset, baseline, baseline_id="", is_baseline=False):
            if is_baseline:
                return original(candidate, dataset, baseline, baseline_id, True)
            mine = {k: v for k, v in (candidate.get("reference") or {}).items() if v}
            radii = [1.0 if s["radius"] is None else s["radius"]
                     for s in radar.card(ALL, base_ref, mine, "")["spokes"]]
            got, ring = score(radii), score([1.0] * len(radii))
            verdict = "ADOPT" if got > ring + 1e-9 else "REJECT" if got < ring - 1e-9 else "KEEP_ON_FRONT"
            out = judge._blank(verdict, "dominance", "모양으로 판정 (틀린 규칙)")
            out.update(baseline_id=baseline_id,
                       relation=judge.pair(candidate["values"], baseline, dataset["axes"]))
            return out
        return fake

    def test_sane_baseline(self):
        self.assertEqual(self.run_bundle(RadarNeverJudges, MissingStaysMissing), 0)

    def test_shape_as_verdict(self):
        """면적으로, 또는 평균 반지름으로 판정하게 바꾸면 RadarNeverJudges 가 실패한다."""
        failures = {}
        for name, score in (("area", polygon), ("mean radius", lambda r: sum(r) / len(r))):
            original = self.swap(judge, "admit", self.shape_judge(score))
            failures[name] = self.run_bundle(RadarNeverJudges)
            with tmpdir() as tmp:                           # 지정 사례: R1 이 미결에서 채택으로 뒤집힌다
                st, _ = seeded(tmp, only=("demo",))
                r1 = cfg(st.view("demo"), "R1")["verdict"]["verdict"]
            judge.admit = original
            self.assertGreaterEqual(failures[name], 1, name)
            self.assertEqual(r1, "ADOPT", name)
        # 면적은 축 순서만 바꿔도 달라진다: 같은 반지름 8개가 순서에 따라 기준원보다 크기도 작기도 하다
        rng, flips = random.Random(11), 0
        ring = polygon([1.0] * 8)
        for _ in range(2000):
            radii = [rng.choice([0.5, 0.7, 1.0, 1.3, 1.5]) for _ in range(8)]
            mixed = list(radii)
            rng.shuffle(mixed)
            flips += (polygon(radii) > ring) != (polygon(mixed) > ring)
        self.assertGreaterEqual(flips, 1)
        print(f"negative control radar area judges: core failures={failures['area']} "
              f"order flips={flips}", flush=True)
        print(f"negative control radar mean radius judges: core failures={failures['mean radius']}",
              flush=True)

    def test_missing_spoke_filled(self):
        """미측정 축을 기준선 값(반지름 1.0)이나 0 으로 채우면 MissingStaysMissing 이 실패한다."""
        original, failures = radar.spoke, {}
        for name, fill in (("baseline value", lambda s: dict(s, value=s["base"], radius=1.0, delta=0.0)),
                           ("zero", lambda s: dict(s, value=0, radius=1 - radar.GAIN, delta=-1.0))):
            def filled(key, declared, base, cand, fill=fill):
                s = original(key, declared, base, cand)
                return s if s["state"] == "measured" else fill(s)
            radar.spoke = filled
            self.addCleanup(setattr, radar, "spoke", original)
            failures[name] = self.run_bundle(MissingStaysMissing)
            radar.spoke = original
            self.assertGreaterEqual(failures[name], 1, name)
        print("negative control missing spoke filled: core failures="
              f"{failures['baseline value']} (zero fill: {failures['zero']})", flush=True)


if __name__ == "__main__":
    unittest.main()
