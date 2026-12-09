"""원장, 해시 사슬, 계약 검증, 상태 전이, 기준선, 참고 필드, E4 매핑 (04 §7.5)."""
import ast
import copy
import json
import re
import unittest

import judge
import server
import store
from store import LabError
from tests import LAB, seeded, tmpdir
from tests.test_parity import ARCHIVE

DEMO_FRONT = ["A", "B", "C", "R3"]


def example(name: str) -> dict:
    return json.loads((LAB / "examples" / name).read_text(encoding="utf-8"))


def targeted() -> dict:
    """겨냥형 더하기 후보 예시 (가상 값). 데모 기준선 S0 와 두 축 모두 겹친다."""
    return example("measurement.targeted.json")


def row(cid: str) -> dict:
    return server.demo_measurement(next(r for r in server.DEMO_CONFIGS if r[0] == cid))


class WithDemo(unittest.TestCase):
    def setUp(self):
        self._tmp = tmpdir()
        self.addCleanup(self._tmp.cleanup)
        self.st, _ = seeded(self._tmp.name, only=("demo",))

    def submit(self, payload, **kw):
        return self.st.submit("demo", payload, "cli", **kw)

    def cfg(self, cid, ds="demo"):
        return next(c for c in self.st.view(ds)["configs"] if c["id"] == cid)

    def fails(self, status, code, fn, *args, **kw):
        with self.assertRaises(LabError) as cm:
            fn(*args, **kw)
        self.assertEqual((cm.exception.status, cm.exception.code), (status, code))
        return cm.exception


class Canonical(unittest.TestCase):
    def test_hash_ignores_key_order_and_whitespace(self):
        a = store.loads_strict('{"b": [1, 2.5], "a": {"y": "한글", "x": null}}')
        b = store.loads_strict('{"a":{"x":null,"y":"한글"},\n "b":[1,2.5]}')
        self.assertEqual(store.input_sha(a), store.input_sha(b))
        self.assertNotEqual(store.input_sha(a), store.input_sha(dict(a, b=[1, 2.6])))
        self.assertEqual(store.canonical(a), '{"a":{"x":null,"y":"한글"},"b":[1,2.5]}')

    def test_strict_json(self):
        """S13: 중복 키, NaN·Infinity, 깊이 32 초과를 거부한다."""
        for text in ('{"a": 1, "a": 2}', '{"a": NaN}', '{"a": Infinity}', '{"a": -Infinity}',
                     "[" * 40 + "]" * 40, "{bad"):
            with self.assertRaises(ValueError, msg=text):
                store.loads_strict(text)
        self.assertIsInstance(store.loads_strict("[" * 30 + "]" * 30), list)


class Chain(WithDemo):
    def test_seeded_ledgers_verify(self):
        """생성 1 + 측정 10 + 예측 1 + 참고 필드 1."""
        events, chain = self.st.load("demo")
        self.assertEqual(chain, {"ok": True, "events": 13, "broken_seq": None, "detail": ""})
        self.assertEqual([e["seq"] for e in events], list(range(1, 14)))
        self.assertEqual(events[0]["prev_sha256"], "0" * 64)
        self.assertRegex(events[0]["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+09:00$")
        self.assertEqual({e["actor"] for e in events}, {"seed"})
        kinds = [e["type"] for e in events]
        self.assertEqual((kinds.count("config_measured"), kinds.count("candidate_predicted"),
                          kinds.count("reference_recorded")), (10, 1, 1))

    def test_tampering_is_detected(self):
        """한 바이트 변경, 줄 삭제, 줄 순서 교환 → 끊긴 seq 를 보고한다 (SC-07)."""
        raw = self.st.raw("demo")
        lines = raw.split(b"\n")[:-1]
        at = raw.index(b'"value":0.75') + len(b'"value":0.')
        byte = raw[:at] + b"6" + raw[at + 1:]
        self.assertNotEqual(byte, raw)
        cases = {"byte": (byte, 2), "delete": (b"\n".join(lines[:4] + lines[5:]) + b"\n", 5),
                 "swap": (b"\n".join(lines[:6] + [lines[7], lines[6]] + lines[8:]) + b"\n", 7),
                 "truncated tail": (raw[:-40], 13), "empty": (b"", 1)}
        for name, (data, seq) in cases.items():
            events, chain = store.verify_chain(data)
            self.assertFalse(chain["ok"], name)
            self.assertEqual(chain["broken_seq"], seq, name)
            self.assertEqual(len(events), seq - 1, name)

    def test_corrupt_ledger_is_read_only_error(self):
        """FR-22: 깨진 원장의 Dataset 만 오류고 다른 Dataset 은 정상이다."""
        server.seed_e4(self.st, lambda line: None)
        with open(self.st.path("demo"), "ab") as fh:        # 덧붙이기로 깨진 줄을 만든다
            fh.write(b"{not json}\n")
        err = self.fails(500, "ledger_corrupt", self.st.view, "demo")
        self.assertIn("seq 14", err.message)
        self.fails(500, "ledger_corrupt", self.submit, targeted())
        self.fails(500, "ledger_corrupt", self.st.record_reference, "demo",
                   example("reference.sample.json"), "cli")
        rows = {r["id"]: r["chain_ok"] for r in self.st.listing()}
        self.assertEqual(rows, {"demo": False, "e4": True})
        self.assertEqual(self.st.view("e4")["front"], ["c000", "c301", "c302"])
        self.assertEqual(server.main(["--data", self._tmp.name, "verify", "demo"], out=lambda s: None), 1)

    def test_v1_ledger_is_refused_not_converted(self):
        """02 §1: v1 원장은 읽지 않는다. 그 Dataset 만 오류고, 앱은 옮기거나 지우지 않는다."""
        (self.st.dir / "old").mkdir()
        self.st._append("old", {"seq": 0, "event_sha256": store.ZERO_SHA}, "dataset_created", "seed",
                        {"id": "old", "title": "v1 Dataset", "axes": [], "cohort": {}})
        raw = self.st.raw("old")
        err = self.fails(500, "ledger_version", self.st.view, "old")
        self.assertIn("v1 원장", err.message)
        self.fails(500, "ledger_version", self.st.submit, "old", targeted(), "cli")
        rows = {r["id"]: r for r in self.st.listing()}
        self.assertEqual((rows["old"]["chain_ok"], rows["old"]["error"]), (True, "ledger_version"))
        self.assertEqual((rows["demo"]["n_configs"], "error" in rows["demo"]), (11, False))
        self.assertEqual(self.st.raw("old"), raw)
        self.assertEqual(server.main(["--data", self._tmp.name, "front", "old"], out=lambda s: None), 2)
        self.assertEqual(server.main(["--data", self._tmp.name, "verify", "old"], out=lambda s: None), 0)

    def test_replay_is_deterministic(self):
        a, b = self.st.view("demo"), self.st.view("demo")
        fresh = store.Store(self._tmp.name).view("demo")        # 서버 재시작과 같다
        self.assertEqual(a, b)
        self.assertEqual(a, fresh)
        self.assertEqual(sorted(p.name for p in (self.st.dir / "demo").iterdir()), ["ledger.jsonl"])


class Contract(WithDemo):
    """02 §3.3 과 §4.6 의 모든 행."""

    def mutated(self, fn, base=targeted):
        p = base()
        fn(p)
        return p

    def test_example_is_valid_and_matches_expected_verdict(self):
        res = self.submit(targeted(), dry_run=True)
        v = res["verdict"]
        self.assertEqual((v["verdict"], v["baseline_id"], v["stage"]), ("UNRESOLVED", "S0", "dominance"))
        self.assertEqual(v["relation"], {"relation": "unresolved",
                                         "axes": {"no_miss": "~", "no_false": "~"}})
        self.assertEqual(v["judge_version"], "pfl-judge/2")
        self.assertEqual(len(v["basis_sha256"]), 64)
        self.assertIsNone(res["diet"])
        self.assertTrue(any("자기 신고" in w for w in res["warnings"]))

    def test_violations_are_400_and_leave_no_trace(self):
        before = self.st.raw("demo")
        x = lambda p: p["values"]["no_miss"]
        cases = {
            "NaN": lambda p: x(p).update(value=float("nan")),
            "inf": lambda p: x(p).update(value=float("inf")),
            "bool": lambda p: x(p).update(value=True),
            "string": lambda p: x(p).update(value="0.86"),
            "lo>hi": lambda p: x(p).update(ci=[0.90, 0.82]),
            "value outside ci": lambda p: x(p).update(ci=[0.95, 0.99]),
            "ci of three": lambda p: x(p).update(ci=[0.8, 0.86, 0.9]),
            "value above 1": lambda p: x(p).update(value=1.2, ci=[1.1, 1.3]),
            "value below 0": lambda p: x(p).update(value=-0.1, ci=[-0.2, 0.0]),
            "ci above 1": lambda p: x(p).update(ci=[0.82, 1.2]),
            "n zero": lambda p: x(p).update(n=0),
            "n bool": lambda p: x(p).update(n=True),
            "n float": lambda p: x(p).update(n=120.0),
            "unknown axis": lambda p: p["values"].update(no_mis=x(p)),
            "reference key as axis": lambda p: p["values"].update(economy=x(p)),
            "unknown value field": lambda p: x(p).update(stderr=1),
            "value missing": lambda p: x(p).pop("value"),
            "reach negative": lambda p: p["target"].update(reach=-1),
            "reach float": lambda p: p["target"].update(reach=17.0),
            "reach bool": lambda p: p["target"].update(reach=True),
            "reach missing": lambda p: p["target"].pop("reach"),
            "effect.n != reach": lambda p: p["target"]["effect"].update(n=16),
            "effect over n": lambda p: p["target"]["effect"].update(on_pass=18),
            "target missing": lambda p: p.pop("target"),
            "scope": lambda p: p["target"].update(scope="some"),
            "contract v1": lambda p: p.update(contract="pfl.measurement/1"),
            "contract v3": lambda p: p.update(contract="pfl.measurement/3"),
            "extra top-level": lambda p: p.update(verdict="ADOPT"),
            "bad id": lambda p: p["config"].update(id="../x"),
            "bad type": lambda p: p["config"].update(type="model"),
            "kind missing": lambda p: p["config"].pop("kind"),
            "kind unknown": lambda p: p["config"].update(kind="swap"),
            "baseline type on a candidate id": lambda p: (p["config"].pop("kind"),
                                                          p["config"].update(type="baseline")),
            "control char": lambda p: p["config"].update(title="a\u202eb"),
            "values missing": lambda p: p.pop("values"),
        }
        for name, fn in cases.items():
            with self.subTest(name):
                self.fails(400, "contract_violation", self.submit, self.mutated(fn))
        self.assertEqual(self.st.raw("demo"), before)
        err = self.fails(400, "contract_violation", self.submit,
                         self.mutated(lambda p: x(p).update(ci=[0.95, 0.99])))
        self.assertEqual(err.message, "no_miss: value가 CI 밖")
        self.assertEqual(err.field, "values.no_miss.value")
        err = self.fails(400, "contract_violation", self.submit,
                         self.mutated(lambda p: p.update(contract="pfl.measurement/1")))
        self.assertIn("계약 v2로 다시 만드세요", err.message)

    def test_reference_violations_are_400(self):
        """02 §2.7: 건수·수집 시점·출처 없는 값(자기보고 점수)은 받지 않는다."""
        before = self.st.raw("demo")
        base = lambda: example("measurement.remove.json")
        r = lambda p, k="economy": p["reference"][k]
        cases = {
            "not an object": lambda p: p.update(reference=[1]),
            "no n": lambda p: r(p).pop("n"),
            "n zero": lambda p: r(p).update(n=0),
            "n float": lambda p: r(p).update(n=300.0),
            "no collected_at": lambda p: r(p).pop("collected_at"),
            "collected_at free text": lambda p: r(p).update(collected_at="지난주"),
            "collected_at three parts": lambda p: r(p).update(collected_at="2026-12-01/2026-12-02/2026-12-03"),
            "no source": lambda p: r(p).pop("source"),
            "empty source": lambda p: r(p).update(source=""),
            "ci key missing": lambda p: r(p).pop("ci"),
            "value outside ci": lambda p: r(p).update(ci=[4200, 4300]),
            "amount negative": lambda p: r(p).update(value=-1, ci=None),
            "ratio above 1": lambda p: r(p, "accuracy").update(value=1.2, ci=None),
            "ratio ci above 1": lambda p: r(p, "accuracy").update(ci=[0.83, 1.01]),
            "simplicity with ci": lambda p: r(p, "simplicity").update(ci=[37, 39]),
            "accuracy != (X+Y)/2": lambda p: r(p, "accuracy").update(value=0.87, ci=[0.83, 0.88]),
            "unknown field": lambda p: r(p).update(score=9),
            "catalog 밖 키": lambda p: p["reference"].update(latency=r(p)),
            "string value": lambda p: r(p).update(value="4100"),
        }
        for name, fn in cases.items():
            with self.subTest(name):
                p = self.mutated(fn, base)
                p["config"]["id"] = "R9"
                self.fails(400, "contract_violation", self.submit, p)
        self.assertEqual(self.st.raw("demo"), before)
        ok = base()
        ok["config"]["id"] = "R9"
        ok["reference"]["speed"] = None                       # null 은 '재지 않았다'는 신고다
        self.assertEqual(self.submit(ok)["verdict"]["verdict"], "UNRESOLVED")
        self.assertEqual(sorted(self.cfg("R9")["reference"]), ["accuracy", "economy", "simplicity"])

    def test_undeclared_reference_is_rejected(self):
        """02 §2.3: 선언하지 않은 참고 필드의 값은 받지 않는다. 선언은 생성 뒤에 못 바꾼다."""
        self.st.create_dataset(dict(server.DEMO_DATASET, id="part",
                                    reference_fields=[{"key": "economy", "unit": "tok"}]), "cli")
        p = row("S0")
        err = self.fails(400, "contract_violation", self.st.submit, "part", p, "cli")
        self.assertIn("선언하지 않은", err.message)
        p["reference"] = {"economy": p["reference"]["economy"]}
        self.assertEqual(self.st.submit("part", p, "cli")["verdict"]["verdict"], "BASELINE")
        spokes = {s["key"]: s["state"] for s in self.cfg("S0", "part")["radar"]["spokes"]}
        self.assertEqual(spokes["economy"], "measured")
        self.assertEqual(set(v for k, v in spokes.items() if k != "economy"), {"undeclared"})

    def test_absent_is_a_verdict_not_an_error(self):
        """02 §4.6: 값이 없는 것은 정직한 신고다 → 판정으로 원장에 남는다."""
        rows = [
            (lambda p: p.update(target={"scope": "targeted", "reach": 0}), "NOT_MEASURED", "도달 0"),
            (lambda p: p["values"].update(no_false=None), "NOT_MEASURED", "no_false 축을 재지 않았다"),
            (lambda p: p["values"].pop("no_false"), "NOT_MEASURED", "no_false 축을 재지 않았다"),
            (lambda p: p["values"].update(no_miss={"value": 0.86}), "NOT_MEASURED",
             "no_miss 축의 CI가 없다"),
            (lambda p: p["cohort"].update(n_units=150), "INCOMPARABLE", "n_units 150 ≠ 200"),
            (lambda p: p["cohort"].update(fixed={"model": "other-model", "ci": "bootstrap-95"}),
             "INCOMPARABLE", "fixed.model 불일치"),
            (lambda p: p.pop("cohort"), "INCOMPARABLE", "코호트 누락"),
        ]
        for n, (fn, verdict, phrase) in enumerate(rows):
            p = self.mutated(fn)
            p["config"]["id"] = f"row{n}"
            res = self.submit(p)
            self.assertEqual(res["verdict"]["verdict"], verdict, phrase)
            self.assertIn(phrase, res["verdict"]["reason"])
            self.assertEqual((res["verdict"]["basis_sha256"], res["verdict"]["relation"]), ("", None))
        view = self.st.view("demo")
        self.assertEqual(view["front"], DEMO_FRONT)
        self.assertEqual(len(view["shelf"]), 2 + len(rows))
        self.assertEqual((len(view["shelf_groups"]["not_measured"]),
                          len(view["shelf_groups"]["incomparable"])), (1 + 4, 1 + 3))
        self.assertTrue(self.st.load("demo")[1]["ok"])

    def test_cohort_is_never_inherited(self):
        """금지 3: 코호트 없는 제출이 Dataset 코호트를 물려받지 않는다."""
        p = targeted()
        del p["cohort"]
        res = self.submit(p)
        self.assertEqual(res["verdict"]["verdict"], "INCOMPARABLE")
        cfg = self.cfg("mem-skill-v2")
        self.assertNotIn("cohort", cfg["measurement"])
        self.assertFalse(cfg["in_pool"])

    def test_warnings(self):
        p = targeted()
        p["values"]["no_miss"] = {"value": 5e-7, "ci": [4e-7, 6e-7], "n": 120}
        res = self.submit(p, dry_run=True)
        self.assertTrue(any(w.startswith("no_miss: 값의 크기가 1e-6 미만") for w in res["warnings"]))
        p = targeted()
        del p["values"]["no_false"]["n"]
        res = self.submit(p, dry_run=True)
        self.assertIn("no_false: 분모 건수(n) 미기재", res["warnings"])
        self.assertEqual(res["verdict"]["verdict"], "UNRESOLVED")      # 경고는 판정을 바꾸지 않는다

    def test_dataset_definition_rules(self):
        """02 §2.1~2.3: 판정 축 2개(예외 3개), higher·interval, 분자·분모, 참고 필드는 카탈로그만."""
        base = dict(server.DEMO_DATASET, id="d2")
        x, y = base["axes"]
        third = dict(x, key="safe_rate", name="안전")
        cases = [
            ("invalid_axes", dict(base, axes=[x])),
            ("invalid_axes", dict(base, axes=[x, y, third, dict(x, key="k4")],
                                  third_axis_reason="네 번째 축은 어떤 사유로도 받지 않는다")),
            ("invalid_axes", dict(base, axes=[x, x])),
            ("invalid_axes", dict(base, axes=[x, dict(y, key="Bad")])),
            ("invalid_axes", dict(base, axes=[x, {k: v for k, v in y.items() if k != "direction"}])),
            ("invalid_axes", dict(base, axes=[x, dict(y, direction="lower")])),
            ("invalid_axes", dict(base, axes=[x, dict(y, noise="exact")])),
            ("invalid_axes", dict(base, axes=[x, dict(y, noise="fuzzy")])),
            ("invalid_axes", dict(base, axes=[x, {k: v for k, v in y.items() if k != "numerator"}])),
            ("invalid_axes", dict(base, axes=[x, dict(y, denominator="짧다")])),
            ("invalid_axes", dict(base, axes=[x, dict(y, key="accuracy")])),
            ("invalid_axes", dict(base, axes=[x, y, third])),                       # 사유 없는 3축
            ("invalid_axes", dict(base, axes=[x, y, third], third_axis_reason="짧은 사유")),
            ("invalid_axes", dict(base, third_axis_reason="두 축인데 사유를 적은 경우는 받지 않는다")),
            ("invalid_reference_fields", dict(base, reference_fields=[{"key": "latency"}])),
            ("invalid_reference_fields", dict(base, reference_fields=[{"key": "economy"},
                                                                      {"key": "economy"}])),
            ("invalid_reference_fields", dict(base, reference_fields=[{"key": "economy", "x": 1}])),
            ("invalid_reference_fields", dict(base, reference_fields="economy")),
            ("invalid_cohort", dict(base, cohort=dict(base["cohort"], eval_set_sha256="demo set"))),
            ("invalid_cohort", dict(base, cohort=dict(base["cohort"], n_units=0))),
            ("invalid_cohort", dict(base, cohort=dict(base["cohort"], n_runs=True))),
            ("invalid_cohort", dict(base, cohort=dict(base["cohort"], fixed={"model": ""}))),
            ("invalid_dataset", dict(base, id="Bad/Id")),
            ("invalid_dataset", dict(base, title="")),
            ("invalid_dataset", dict(base, extra=1)),
            ("invalid_dataset", {k: v for k, v in base.items() if k != "baseline_id"}),
            ("invalid_dataset", dict(base, baseline_id="../x")),
        ]
        for n, (code, defn) in enumerate(cases):
            with self.subTest(n):
                self.fails(400, code, self.st.create_dataset, defn, "cli")
        self.assertEqual(self.st.ids(), ["demo"])
        self.fails(409, "dataset_exists", self.st.create_dataset, dict(base, id="demo"), "cli")
        self.fails(404, "derived_from_not_found", self.st.create_dataset,
                   dict(base, derived_from="nope"), "cli")
        ok3 = dict(base, id="three", axes=[x, y, third], reference_fields=[],
                   third_axis_reason="위험 유도셋은 X·Y와 분모 문항 집합이 다른 실패 유형이다")
        self.st.create_dataset(ok3, "cli")
        ds = self.st.view("three")["dataset"]
        self.assertEqual((len(ds["axes"]), ds["reference_fields"]), (3, []))
        self.assertEqual(list(self.st.view("three")["stairs"]),
                         ["no_miss|no_false", "no_miss|safe_rate", "no_false|safe_rate"])

    def test_derived_dataset_copies_declarations_not_measurements(self):
        """FR-03: 축·참고 필드 선언은 복사, 측정은 복사 안 함."""
        bigger = dict(server.DEMO_COHORT, n_units=800)
        self.st.create_dataset({"id": "demo-800", "title": "더 큰 코호트", "cohort": bigger,
                                "derived_from": "demo"}, "cli")
        view, src = self.st.view("demo-800"), self.st.view("demo")["dataset"]
        self.assertEqual(view["dataset"]["axes"], src["axes"])
        self.assertEqual(view["dataset"]["reference_fields"], src["reference_fields"])
        self.assertEqual(view["dataset"]["baseline_id"], "S0")
        self.assertEqual(view["dataset"]["derived_from"], "demo")
        self.assertEqual((view["configs"], view["front"], view["baseline"]), ([], [], None))
        self.assertEqual(src["cohort"]["n_units"], 200)
        self.fails(400, "invalid_reference_fields", self.st.create_dataset,
                   {"id": "demo-801", "title": "선언을 바꾼 승계", "cohort": bigger,
                    "derived_from": "demo", "reference_fields": []}, "cli")


class Baseline(WithDemo):
    """02 §3.2 1단계와 NC-21: 기준선이 먼저고, 사람이 set_baseline 으로 바꾼다."""

    def decide(self, cid, action, reason="테스트로 남기는 사유"):
        return self.st.decide("demo", {"config_id": cid, "action": action, "reason": reason}, "ui")

    def test_baseline_comes_first(self):
        self.st.create_dataset(dict(server.DEMO_DATASET, id="fresh"), "cli")
        sub = lambda p, **kw: self.st.submit("fresh", p, "cli", **kw)
        before = self.st.raw("fresh")
        err = self.fails(409, "baseline_required", sub, row("A"))
        self.assertIn("S0", err.message)
        self.fails(409, "baseline_required", sub, row("A"), dry_run=True)
        self.assertEqual(self.st.raw("fresh"), before)
        bad = row("S0")
        bad["cohort"]["n_units"] = 150                         # 기준선도 닫힌 실패 검사를 받는다
        self.assertEqual(sub(bad)["verdict"]["verdict"], "INCOMPARABLE")
        view = self.st.view("fresh")
        self.assertEqual((view["baseline"], view["shelf"]), (None, ["S0"]))
        self.assertIn("판정 축 값이 없습니다", view["notices"][0])
        self.fails(409, "baseline_required", sub, row("A"))    # 원점이 아직 없다
        res = sub(row("S0"))
        self.assertEqual((res["verdict"]["verdict"], res["verdict"]["stage"], res["front"]),
                         ("BASELINE", "baseline", ["S0"]))
        self.assertEqual(sub(row("A"))["verdict"]["verdict"], "ADOPT")
        self.assertEqual(self.st.view("fresh")["baseline"]["id"], "S0")

    def test_baseline_id_and_type_must_agree(self):
        self.st.create_dataset(dict(server.DEMO_DATASET, id="fresh"), "cli")
        p = row("S0")
        p["config"].update(type="harness", kind="add")
        p["target"] = {"scope": "all"}
        self.fails(400, "contract_violation", self.st.submit, "fresh", p, "cli")
        p = row("S0")
        p["config"]["kind"] = "add"                            # 기준선에 kind → 400
        self.fails(400, "contract_violation", self.st.submit, "fresh", p, "cli")

    def test_set_baseline_recomputes_live_verdicts(self):
        """원점이 A 로 옮겨가면 현재 판정은 다시 계산되고 제출 당시 판정은 그대로다."""
        snap = {c["id"]: c["verdict"] for c in self.st.view("demo")["configs"] if "verdict" in c}
        self.decide("A", "set_baseline")
        view = self.st.view("demo")
        by_id = {c["id"]: c for c in view["configs"]}
        self.assertEqual((view["dataset"]["baseline_id"], view["dataset"]["baseline_id_now"],
                          view["baseline"]["id"]), ("S0", "A", "A"))
        live = {i: (c["live"]["verdict"], c["live"]["cell"], c["live"]["diet"])
                for i, c in by_id.items() if c["live"]}
        self.assertEqual(live, {
            "A": ("BASELINE", "origin", None), "S0": ("REJECT", "ll", None),
            "B": ("KEEP_ON_FRONT", "ul", None), "C": ("UNRESOLVED", "cross", None),
            "D": ("REJECT", "ll", None), "R1": ("REJECT", "ll", "KEEP"),
            "R2": ("REJECT", "ll", "KEEP"), "R3": ("KEEP_ON_FRONT", "ul", "TEST_THIN")})
        self.assertEqual({i: c["verdict"] for i, c in by_id.items() if "verdict" in c}, snap)
        self.assertEqual((by_id["A"]["is_baseline"], by_id["S0"]["is_baseline"]), (True, False))
        self.assertEqual(view["notices"], [])
        self.assertEqual((view["front"], view["dominated"]["S0"]), (DEMO_FRONT, ["A", "R3"]))
        # 레이더의 기준원도 A 로 바뀐다. A 가 가진 참고 필드는 accuracy·economy 둘뿐이다
        states = {s["key"]: s["state"] for s in by_id["S0"]["radar"]["spokes"]}
        self.assertEqual(sorted(k for k, v in states.items() if v == "measured"),
                         ["accuracy", "economy"])
        self.assertEqual(by_id["S0"]["radar"]["title"], "탈락 · 성능 ▼ · 운영 ▲")
        self.fails(409, "not_applicable", self.decide, "A", "set_baseline")
        self.fails(409, "not_applicable", self.decide, "G", "set_baseline")
        self.fails(409, "not_applicable", self.decide, "K", "set_baseline")
        res = self.submit(targeted(), dry_run=True)            # 새 후보는 새 기준선과 비교된다
        self.assertEqual((res["verdict"]["baseline_id"], res["verdict"]["verdict"]), ("A", "REJECT"))

    def test_losing_the_baseline_is_announced(self):
        self.decide("S0", "deactivate")
        view = self.st.view("demo")
        self.assertIsNone(view["dataset"]["baseline_id_now"])
        self.assertIsNone(view["baseline"])
        self.assertEqual(view["notices"], ["기준선이 지정되지 않았습니다 — 기준선을 지정하세요"])
        a = self.cfg("A")
        self.assertEqual((a["live"]["verdict"], a["live"]["cell"], a["on_map"]), (None, None, False))
        self.assertEqual(a["verdict"]["verdict"], "ADOPT")     # 원장의 판정은 그대로다
        self.fails(409, "baseline_required", self.submit, targeted())
        self.decide("A", "set_baseline")                       # 사람이 다시 지정한다
        self.assertEqual(self.st.view("demo")["baseline"]["id"], "A")


class Reference(WithDemo):
    """FR-29: 참고 필드 제출은 판정을 다시 돌리지 않는다."""

    def record(self, payload, **kw):
        return self.st.record_reference("demo", payload, "cli", **kw)

    def ref(self, cid, **fields):
        return {"contract": store.REF_CONTRACT, "config_id": cid, "reference": fields}

    def judged(self):
        view = self.st.view("demo")
        return (view["front"], view["dominated"], view["shelf"], store.pool_of(self.st.state("demo")),
                {c["id"]: (c.get("verdict"), c["live"]) for c in view["configs"]})

    def test_recording_never_judges(self):
        before, raw = self.judged(), self.st.raw("demo")
        res = self.record(example("reference.sample.json"), dry_run=True)
        self.assertEqual((res["config_id"], res["keys"], res["dry_run"]), ("S0", ["speed"], True))
        self.assertNotIn("verdict", res)
        self.assertNotIn("seq", res)
        self.assertEqual(self.st.raw("demo"), raw)
        eco = server.demo_ref("economy", 100, [90, 110], 300)   # 터무니없이 좋은 운영 값
        res = self.record(self.ref("D", economy=eco, simplicity=server.demo_ref("simplicity", 1, None, 1)))
        self.assertEqual((res["keys"], res["seq"]), (["economy", "simplicity"], 14))
        self.assertEqual(self.judged(), before)
        ev = self.st.load("demo")[0][-1]
        self.assertEqual((ev["type"], ev["config_id"], "verdict" in ev),
                         ("reference_recorded", "D", False))
        d = self.cfg("D")
        self.assertEqual((d["verdict"]["verdict"], d["live"]["verdict"]), ("REJECT", "REJECT"))
        self.assertEqual(d["radar"]["title"], "탈락 · 성능 — · 운영 ▲")
        self.assertEqual(d["bubble"], {"economy": {"value": 100, "vs_base": round(100 / 5200, 6)},
                                       "simplicity": {"value": 1, "diff": -41}})
        self.assertEqual(d["events"][-1]["keys"], ["economy", "simplicity"])

    def test_latest_value_wins_and_history_stays(self):
        self.record(self.ref("R1", economy=server.demo_ref("economy", 6000, [5900, 6100], 300)))
        r1 = self.cfg("R1")
        self.assertEqual(r1["reference"]["economy"]["value"], 6000)
        self.assertEqual(r1["reference"]["speed"]["value"], 7.2)       # 다른 축은 그대로
        eco = next(s for s in r1["radar"]["spokes"] if s["key"] == "economy")
        self.assertEqual(eco["symbol"], "▼")
        self.assertEqual(r1["radar"]["title"], "UNRESOLVED · 성능 ~ · 운영 ▲▼")
        self.assertEqual(r1["verdict"]["verdict"], "UNRESOLVED")
        raw = self.st.raw("demo")
        self.assertIn(b'"value":4100', raw)                            # 옛 값은 원장에 남는다
        self.assertIn(b'"value":6000', raw)

    def test_errors(self):
        before = self.st.raw("demo")
        speed = server.demo_ref("speed", 8.0, [7.5, 8.5], 300)
        self.fails(404, "config_not_found", self.record, self.ref("nope", speed=speed))
        self.fails(409, "not_applicable", self.record, self.ref("K", speed=speed))    # 예측 구성
        for bad in (self.ref("S0"), self.ref("S0", speed=None), self.ref("../x", speed=speed),
                    dict(self.ref("S0", speed=speed), contract=store.CONTRACT),
                    dict(self.ref("S0", speed=speed), verdict="ADOPT"),
                    self.ref("S0", speed={k: v for k, v in speed.items() if k != "source"}),
                    self.ref("S0", accuracy=server.demo_ref("accuracy", 0.99, [0.98, 1.0])), [1]):
            self.fails(400, "contract_violation", self.record, bad)
        self.st.decide("demo", {"config_id": "D", "action": "void", "reason": "측정 스크립트 버그"}, "ui")
        self.fails(409, "config_void", self.record, self.ref("D", speed=speed))
        self.assertEqual(len(self.st.raw("demo").split(b"\n")), len(before.split(b"\n")) + 1)

    def test_operations_only_config_sits_on_the_shelf_with_a_card(self):
        """운영 축만 먼저 잰 구성: 판정 축 값이 없어 NOT_MEASURED 지만 카드는 그려진다."""
        p = example("measurement.remove.json")
        p["config"]["id"] = "ops-only"
        p["values"] = {}
        del p["reference"]["accuracy"]                         # 판정 축 값 없이는 낼 수 없다
        res = self.submit(p)
        self.assertEqual((res["verdict"]["verdict"], res["diet"]), ("NOT_MEASURED", "NOT_MEASURED"))
        c = self.cfg("ops-only")
        self.assertEqual((c["shelf_group"], c["live"], c["on_map"]), ("not_measured", None, False))
        self.assertEqual(c["radar"]["title"], "NOT_MEASURED · 성능 — · 운영 ▲")
        with_acc = example("measurement.remove.json")
        with_acc["config"]["id"] = "ops-acc"
        with_acc["values"] = {}
        self.fails(400, "contract_violation", self.submit, with_acc)
        self.fails(400, "contract_violation", self.st.record_reference, "demo",
                   self.ref("ops-only", accuracy=server.demo_ref("accuracy", 0.85, [0.8, 0.9])), "cli")


class Transitions(WithDemo):
    """02 §2.5 전이표."""

    def test_pool_verdict_blocks_remeasurement(self):
        before = self.st.raw("demo")
        for cid in ("S0", "A", "B", "C", "D"):          # BASELINE, ADOPT, KEEP, UNRESOLVED, REJECT
            err = self.fails(409, "already_measured", self.submit, row(cid))
            self.assertEqual(err.message, f"already measured: {cid}")
            self.fails(409, "already_measured", self.submit, row(cid), dry_run=True)
        self.assertEqual(self.st.raw("demo"), before)

    def test_unmeasured_configs_can_be_resubmitted(self):
        for cid in ("G", "I"):
            p = row(cid)
            p["cohort"] = dict(server.DEMO_COHORT)
            p["target"] = {"scope": "all"}
            self.assertEqual(self.submit(p)["verdict"]["stage"], "dominance", cid)
        self.assertEqual(self.st.view("demo")["shelf"], [])
        self.fails(409, "already_measured", self.submit, row("G"))

    def test_predicted_is_promoted_and_keeps_prediction(self):
        p = targeted()
        p["config"] = {"id": "K", "type": "repo", "kind": "add", "title": "example/fast-judge (실측)"}
        p["values"] = {"no_miss": {"value": 0.90, "ci": [0.87, 0.93], "n": 120},
                       "no_false": {"value": 0.96, "ci": [0.94, 0.98], "n": 80}}
        p["target"] = {"scope": "all"}
        self.assertEqual(self.submit(p)["verdict"]["verdict"], "ADOPT")
        view = self.st.view("demo")
        k = next(c for c in view["configs"] if c["id"] == "K")
        self.assertEqual(k["status"], "measured")
        self.assertEqual(k["prediction"], server.DEMO_PREDICTED["prediction"])
        self.assertEqual(view["predicted"], [])
        self.assertIn("K", view["front"])
        self.assertIsNotNone(k["radar"])
        self.fails(409, "not_applicable", self.st.append_predicted, "demo", server.DEMO_PREDICTED, "seed")

    def test_prediction_cannot_exceed_max_configs(self):
        """02 §7: 예측도 구성 상한(500)을 넘기지 못한다. 꽉 찬 뒤의 예측은 409 이고 원장은 그대로다."""
        def predicted(cid):
            return dict(server.DEMO_PREDICTED, config=dict(server.DEMO_PREDICTED["config"], id=cid))
        n = len(self.st.state("demo")["configs"])
        for i in range(n, store.MAX_CONFIGS):
            self.st.append_predicted("demo", predicted(f"p{i}"), "agent")
        self.assertEqual(len(self.st.state("demo")["configs"]), 500)
        before, seq = self.st.raw("demo"), self.st.ledger("demo")["head"]["seq"]
        err = self.fails(409, "dataset_full", self.st.append_predicted, "demo", predicted("over"), "agent")
        self.assertIn("500", err.message)
        self.fails(409, "not_applicable", self.st.append_predicted, "demo", predicted("p499"), "agent")
        self.assertEqual(self.st.ledger("demo")["head"]["seq"], seq)     # 원장 길이 불변
        self.assertEqual(self.st.raw("demo"), before)
        self.assertEqual(len(self.st.state("demo")["configs"]), 500)

    def test_predictions_never_enter_pool_or_verdicts(self):
        """SC-06: K 의 범위는 기준선 S0 를 지배하지만 아무것도 밀어내지 않는다."""
        view = self.st.view("demo")
        k = next(c for c in view["configs"] if c["id"] == "K")
        self.assertNotIn("verdict", k)
        self.assertNotIn("verdict", k["provisional"])
        self.assertEqual(k["provisional"]["relation"]["relation"], "dominates")
        self.assertFalse(k["in_pool"])
        self.assertIsNone(k["live"])
        self.assertIsNone(k["radar"])
        self.assertNotIn("K", view["front"])
        self.assertNotIn("K", str(view["dominated"]))
        self.assertNotIn("K", store.pool_of(self.st.state("demo")))
        self.assertEqual(self.cfg("S0")["suggest_deactivate_by"], ["A", "R3"])
        self.fails(409, "not_applicable", self.st.decide, "demo",
                   {"config_id": "K", "action": "deactivate", "reason": "예측은 대상이 아니다"}, "ui")


class Decisions(WithDemo):
    def decide(self, cid, action, reason="테스트로 남기는 사유"):
        return self.st.decide("demo", {"config_id": cid, "action": action, "reason": reason}, "ui")

    def test_reason_is_required(self):
        before = self.st.raw("demo")
        for reason in ("", "   ", "짧다", None):
            self.fails(400, "reason_required", self.decide, "A", "deactivate", reason)
        self.fails(404, "config_not_found", self.decide, "nope", "note")
        self.fails(400, "invalid_decision", self.decide, "A", "delete")
        self.fails(400, "invalid_decision", self.decide, "A", "set_current")      # v1 이름은 없다
        self.assertEqual(self.st.raw("demo"), before)

    def test_deactivate_and_reactivate(self):
        """NC-08: 비활성 구성은 pool 에서 빠지고 되살릴 수 있다. 판정은 기준선 대비라 그대로다."""
        self.assertEqual(self.cfg("R1")["suggest_deactivate_by"], ["A", "R3"])
        self.decide("A", "deactivate")
        view = self.st.view("demo")
        self.assertEqual(view["front"], ["B", "C", "R3"])
        self.assertEqual(view["dominated"]["S0"], ["R3"])
        a = self.cfg("A")
        self.assertEqual((a["active"], a["in_pool"], a["on_map"], a["verdict"]["verdict"], a["live"]),
                         (False, False, True, "ADOPT", None))
        self.assertEqual(self.cfg("R3")["live"]["verdict"], "ADOPT")
        self.fails(409, "not_applicable", self.decide, "A", "deactivate")
        self.fails(409, "not_applicable", self.decide, "A", "set_baseline")
        self.decide("A", "reactivate")
        self.assertEqual(self.st.view("demo")["front"], DEMO_FRONT)
        self.fails(409, "not_applicable", self.decide, "A", "reactivate")

    def test_note_changes_nothing(self):
        """빼기 후보의 '제거를 승인함'도 메모로 남긴다. 앱은 아무것도 끄지 않는다."""
        before = {k: v for k, v in self.st.view("demo").items() if k != "ledger_head"}
        self.decide("R3", "note", "레이어 제거를 승인한다. 실제 제거는 사람이 한다.")
        self.decide("K", "note")
        after = self.st.view("demo")
        self.assertEqual(len(next(c for c in after["configs"] if c["id"] == "K")["events"]), 2)
        strip = lambda v: [dict(c, events=None) for c in v["configs"]]
        self.assertEqual(strip(before), strip(after))
        self.assertEqual((before["front"], before["dominated"]), (after["front"], after["dominated"]))

    def test_void_is_irreversible(self):
        self.decide("A", "void")
        view = self.st.view("demo")
        self.assertEqual(view["front"], ["B", "C", "R3"])
        self.assertEqual(view["shelf_groups"]["void"], ["A"])
        self.assertIn("A", view["shelf"])
        for action in ("reactivate", "deactivate", "set_baseline", "void"):
            self.fails(409, "not_applicable", self.decide, "A", action)
        self.decide("A", "note")
        err = self.fails(409, "config_void", self.submit, row("A"))
        self.assertEqual(err.message, "config void: A")
        _, chain = self.st.load("demo")
        self.assertEqual((chain["ok"], chain["events"]), (True, 15))


class E4Mapping(unittest.TestCase):
    """02 §6."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tmpdir()
        cls.st, cls.lines = seeded(cls._tmp.name, only=("e4",))
        cls.view = cls.st.view("e4")
        cls.raw = {}
        for line in ARCHIVE.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            cls.raw[rec["candidate_id"]] = rec             # 마지막 줄이 최신

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_expected_result(self):
        """§6.1: 기준선 c000, 두 후보는 두 축 모두 겹쳐 미결. 레이더 8축은 전부 미측정이다."""
        got = [(c["id"], c["verdict"]["verdict"], c["live"]["cell"], c["live"]["on_front"])
               for c in self.view["configs"]]
        self.assertEqual(got, [("c000", "BASELINE", "origin", True),
                               ("c301", "UNRESOLVED", "cross", True),
                               ("c302", "UNRESOLVED", "cross", True)])
        self.assertEqual((self.view["front"], self.view["dominated"]),
                         (["c000", "c301", "c302"], {}))
        ds = self.view["dataset"]
        self.assertEqual((ds["baseline_id"], ds["baseline_id_now"], ds["reference_fields"]),
                         ("c000", "c000", []))
        self.assertEqual(self.st.load("e4")[1]["events"], 4)
        unresolved = {"relation": "unresolved", "axes": {"recall": "~", "specificity": "~"}}
        for c in self.view["configs"][1:]:
            self.assertEqual(c["verdict"]["relation"], unresolved)
            self.assertEqual(c["live"]["vs_baseline"], unresolved)
            self.assertEqual(c["verdict"]["baseline_id"], "c000")
        for c in self.view["configs"]:
            self.assertEqual([s["state"] for s in c["radar"]["spokes"]], ["undeclared"] * 8)
            self.assertEqual([s["radius"] for s in c["radar"]["spokes"]], [None] * 8)
            self.assertEqual(c["reference"], {})
            self.assertEqual(c["bubble"], {"economy": None, "simplicity": None})
        self.assertEqual(self.view["configs"][2]["radar"]["title"], "미결 · 성능 — · 운영 —")
        self.assertEqual(server.front_line("e4", self.view),
                         "e4: configs=3 baseline=c000 front=['c000', 'c301', 'c302'] dominated={}")

    def test_field_mapping(self):
        """§6: v1 매핑 + kind, baseline_id, 분자·분모. 옛 reference_fields 는 evidence 에만 둔다."""
        self.assertEqual(len(self.raw), 3)
        ds = self.view["dataset"]
        self.assertEqual(ds["cohort"], {
            "eval_set_sha256": "90282de0f713bc5f9b04c56d4b884525853531952517fac63d540f9c67aec183",
            "n_units": 300, "n_runs": 3, "fixed": {"model": "claude-haiku-5-5"}})
        self.assertEqual(ds["source"]["archive"], "mh_archive_e4_C2.jsonl")
        self.assertEqual(ds["source"]["archive_sha256"], store.sha256_hex(ARCHIVE.read_bytes()))
        self.assertEqual([(a["key"], a["direction"], a["noise"]) for a in ds["axes"]],
                         [("recall", "higher", "interval"), ("specificity", "higher", "interval")])
        for a in ds["axes"]:
            self.assertGreaterEqual(len(a["numerator"]), 5)
            self.assertGreaterEqual(len(a["denominator"]), 5)
        for c in self.view["configs"]:
            rec, m = self.raw[c["id"]], c["measurement"]
            base = rec["origin"] == "baseline"
            self.assertEqual((c["type"], c["kind"]), ("baseline", None) if base else ("harness", "add"))
            self.assertEqual(c["source"]["artifact_sha256"], rec["harness"]["prompt_sha256"])
            self.assertEqual(c["source"]["lineage"], {"parent_ids": rec["parent_ids"],
                                                      "generation": rec["generation"],
                                                      "origin": rec["origin"]})
            for axis in ("recall", "specificity"):
                self.assertEqual(m["values"][axis]["value"], rec["objectives"][axis]["value"])
                self.assertEqual(m["values"][axis]["ci"], rec["objectives"][axis]["ci_qid"])
                self.assertEqual(m["evidence"]["ci_claim"][axis], rec["objectives"][axis]["ci_claim"])
                self.assertIn("B=2000", m["values"][axis]["ci_method"])
            self.assertEqual(m["cohort"], ds["cohort"])
            self.assertEqual(m["target"], {"scope": "all"})
            self.assertEqual([f["name"] for f in m["evidence"]["raw_files"]],
                             rec["measurement"]["raw_files"])
            self.assertEqual(m["evidence"]["measured_at"], rec["created_at"])
            self.assertEqual(m["evidence"]["reference_fields"], rec["reference_fields"])
            self.assertIn("elapsed_median", rec["reference_fields"])   # 있지만 속도 축으로 옮기지 않는다
            self.assertNotIn("status", json.dumps(m))
        titles = {c["id"]: c["title"] for c in self.view["configs"]}
        self.assertEqual(titles, {"c000": "c000 · 기준선", "c301": "c301 · JUDGE.def_insufficient",
                                  "c302": "c302 · JUDGE.def_supported"})

    def test_import_conditions(self):
        """mh_front.judgeable 과 같은 조건."""
        rec = self.raw["c301"]
        self.assertEqual(store.mh_skip_reason(rec), "")
        for patch in ({"status": "INVALID"}, {"status": "PRUNED"}, {"status": "UNJUDGED"},
                      {"status": "REJECTED_C0"}, {"objectives": None},
                      {"sample_gate": {"passed": False, "violations": ["미측정"]}},
                      {"sample_gate": None}):
            self.assertNotEqual(store.mh_skip_reason(dict(rec, **patch)), "", patch)

    def test_exactly_one_baseline_record(self):
        recs = list(self.raw.values())
        self.assertEqual(store.mh_dataset("x", "x", recs, "a", "b")["baseline_id"], "c000")
        for bad in ([r for r in recs if r["origin"] != "baseline"],
                    recs + [dict(self.raw["c000"], candidate_id="c001")]):
            with self.assertRaises(ValueError):
                store.mh_dataset("x", "x", bad, "a", "b")

    def test_mixed_cohort_stops_seed_with_exit_3(self):
        with tmpdir() as tmp:
            lines = ARCHIVE.read_text(encoding="utf-8").splitlines()
            rec = json.loads(lines[-1])
            rec["measurement"]["n_units"] = 299
            mixed = store.Store(tmp).dir / "mixed.jsonl"
            mixed.parent.mkdir(parents=True, exist_ok=True)
            mixed.write_text("\n".join(lines[:-1] + [json.dumps(rec, ensure_ascii=False)]) + "\n",
                             encoding="utf-8")
            st = store.Store(str(mixed.parent / "data"))
            with self.assertRaises(LabError) as cm:
                server.seed_e4(st, lambda s: None, archive=mixed)
            self.assertEqual(cm.exception.code, "cohort_mixed")
            self.assertEqual(st.ids(), [])                  # 아무것도 쓰지 않았다
            broken = mixed.parent / "broken.jsonl"
            broken.write_text("{not json\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                server.seed_e4(st, lambda s: None, archive=broken)
            self.assertEqual(st.ids(), [])


class SourceRules(unittest.TestCase):
    def test_store_opens_ledger_for_read_and_append_only(self):
        """S11."""
        src = (LAB / "store.py").read_text(encoding="utf-8")
        self.assertGreater(len(src), 1000)
        for banned in ("truncate", "os.remove", "unlink", "rmtree", "rename", "os.replace",
                       "shutil", "write_text", "write_bytes"):
            self.assertNotIn(banned, src)
        modes = re.findall(r"open\([^)]*?,\s*[\"']([a-z+]+)[\"']", src)
        self.assertEqual(sorted(modes), ["ab", "rb"])
        self.assertEqual(len(re.findall(r"\bopen\(", src)), 2)

    def test_judge_is_pure(self):
        """NFR-05: judge.py 의 import 는 math 와 __future__ 뿐이다."""
        tree = ast.parse((LAB / "judge.py").read_text(encoding="utf-8"))
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                mods.add(node.module)
        self.assertEqual(mods, {"math", "__future__"})

    def test_examples_are_valid_contracts(self):
        for name in ("measurement.e4_c302.json", "measurement.targeted.json",
                     "measurement.remove.json"):
            p = store.loads_strict((LAB / "examples" / name).read_bytes())
            self.assertEqual(p["contract"], store.CONTRACT)
        ref = store.loads_strict((LAB / "examples" / "reference.sample.json").read_bytes())
        self.assertEqual(ref["contract"], store.REF_CONTRACT)
        e4 = example("measurement.e4_c302.json")
        with tmpdir() as tmp:
            st, _ = seeded(tmp)
            seeded_c302 = copy.deepcopy(st.view("e4")["configs"][2]["measurement"])
            self.assertEqual(e4["values"]["recall"]["ci"], seeded_c302["values"]["recall"]["ci"])
            self.assertEqual(e4["cohort"], seeded_c302["cohort"])
            with self.assertRaises(LabError) as cm:
                st.submit("e4", e4, "cli", dry_run=True)
            self.assertEqual(cm.exception.message, "already measured: c302")
            removed = example("measurement.remove.json")       # 데모의 R1 과 같은 후보다
            r1 = next(c for c in st.view("demo")["configs"] if c["id"] == "R1")
            self.assertEqual(removed["values"], r1["measurement"]["values"])
            with self.assertRaises(LabError) as cm:
                st.submit("demo", removed, "cli", dry_run=True)
            self.assertEqual(cm.exception.message, "already measured: R1")
            removed["config"]["id"] = "R1-again"
            res = st.submit("demo", removed, "cli", dry_run=True)
            self.assertEqual((res["verdict"]["verdict"], res["diet"]), ("UNRESOLVED", "UNRESOLVED"))
            self.assertEqual(st.record_reference("demo", ref, "cli", dry_run=True)["keys"], ["speed"])
        self.assertIsNotNone(judge.JUDGE_VERSION)


if __name__ == "__main__":
    unittest.main()
