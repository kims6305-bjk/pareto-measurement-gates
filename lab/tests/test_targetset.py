"""겨냥셋(TargetSet) 인증 보조 (03 Phase 3 V3-3, 02 §2.9).

ON [1,1] / OFF [0,0] 인 문항만 인증된다(NC-06). 인증 수는 서버가 다시 세고, 겨냥셋은 reach 대조와
'겨냥 효과' 패널에만 쓰인다. 판정 축 값이나 판정에는 닿지 않는다(NC-05).
"""
import copy
import http.client
import itertools
import json
import threading
import unittest

import server
import store
from store import LabError
from tests import LAB, seeded, tmpdir

EXAMPLE_SET = LAB / "examples" / "targetset.sample.json"
EXAMPLE_MEASUREMENT = LAB / "examples" / "measurement.targeted.json"
CERT, NOISY, BOTH, REGRESS = ([1, 1], [0, 0]), ([1, 0], [0, 0]), ([1, 1], [1, 1]), ([0, 0], [1, 1])


def target_set(runs, ts_id="ts-x", config_id="mem-skill-v2", certifier="oracle", **over) -> dict:
    """runs: (on, off) 쌍의 목록. n_certified 는 일부러 호출자가 정한다(기본은 맞는 값)."""
    items = [{"id": f"q{n:02d}", "on": list(on), "off": list(off)} for n, (on, off) in enumerate(runs, 1)]
    out = {"id": ts_id, "config_id": config_id, "certifier": certifier, "rule": {"k": 2},
           "n_tried": len(items), "n_certified": sum(r == CERT for r in runs), "items": items}
    out.update(over)
    return out


def measurement(cid="mem-skill-v2", reach=17, ts_id="ts-x", effect=None) -> dict:
    p = json.loads(EXAMPLE_MEASUREMENT.read_text(encoding="utf-8"))
    p["config"]["id"] = cid
    p["target"] = {"scope": "targeted", "reach": reach}
    if ts_id:
        p["target"]["target_set_id"] = ts_id
    if effect:
        p["target"]["effect"] = dict(effect, n=reach)
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tmpdir()
        self.addCleanup(self._tmp.cleanup)
        self.st = seeded(self._tmp.name, only=("demo",))[0]

    def refused(self, fn, *args, **kw) -> LabError:
        with self.assertRaises(LabError) as cm:
            fn(*args, **kw)
        return cm.exception


class Certification(Base):
    def test_only_on_all_pass_and_off_all_fail_is_certified(self):
        """NC-06: 16가지 실행 결과 중 ON [1,1] / OFF [0,0] 하나만 인증이다."""
        combos = [(list(c[:2]), list(c[2:])) for c in itertools.product((0, 1), repeat=4)]
        self.assertEqual(len(combos), 16)
        certified = [c for c in combos
                     if store.item_class({"on": c[0], "off": c[1]}, 2) == "certified"]
        self.assertEqual(certified, [([1, 1], [0, 0])])
        res = self.st.certify("demo", target_set(combos), "cli")
        self.assertEqual((res["n_tried"], res["n_certified"]), (16, 1))
        self.assertEqual(res["breakdown"], {"certified": 1, "regression": 1, "no_effect": 2, "noisy": 12})
        self.assertEqual(sum(res["breakdown"].values()), 16)

    def test_server_recounts_and_refuses_wrong_counts(self):
        runs = [CERT, CERT, NOISY, BOTH]
        for field, value in (("n_certified", 3), ("n_certified", 4), ("n_certified", 0), ("n_tried", 5)):
            e = self.refused(self.st.certify, "demo", target_set(runs, **{field: value}), "cli")
            self.assertEqual((e.status, e.code, e.field), (400, "count_mismatch", field))
        self.assertEqual(self.st.view("demo")["target_sets"], [])       # 400 은 원장에 남지 않는다
        self.assertEqual(self.st.certify("demo", target_set(runs), "cli")["n_certified"], 2)

    def test_malformed_sets_are_refused(self):
        cases = {
            "k 3": lambda p: p.update(rule={"k": 3}),
            "k float": lambda p: p.update(rule={"k": 2.0}),
            "run bool": lambda p: p["items"][0].update(on=[True, True]),
            "run 2": lambda p: p["items"][0].update(on=[2, 1]),
            "three runs": lambda p: p["items"][0].update(off=[0, 0, 0]),
            "one run": lambda p: p["items"][0].update(on=[1]),
            "dup item": lambda p: p["items"][1].update(id="q01"),
            "certifier": lambda p: p.update(certifier="judge"),
            "unknown field": lambda p: p.update(effect={"n": 1}),
            "bad hash": lambda p: p.update(items_sha256="00" * 32),
            "bad id": lambda p: p.update(id="ts x"),
        }
        for name, mutate in cases.items():
            p = target_set([CERT, NOISY])
            mutate(p)
            e = self.refused(self.st.certify, "demo", p, "cli")
            self.assertEqual((e.status, e.code), (400, "invalid_targetset"), name)
        self.assertEqual(len(cases), 11)

    def test_candidate_certifier_is_self_certified(self):
        own = self.st.certify("demo", target_set([CERT], ts_id="ts-own", certifier="candidate"), "cli")
        ind = self.st.certify("demo", target_set([CERT], ts_id="ts-ind", certifier="oracle"), "cli")
        self.assertIs(own["self_certified"], True)
        self.assertIs(ind["self_certified"], False)
        by_id = {t["id"]: t for t in self.st.view("demo")["target_sets"]}
        self.assertEqual({k: v["self_certified"] for k, v in by_id.items()},
                         {"ts-own": True, "ts-ind": False})
        res = self.st.submit("demo", measurement(reach=1, ts_id="ts-own"), "cli", dry_run=True)
        self.assertTrue(any("self_certified" in w for w in res["warnings"]))

    def test_event_has_no_verdict_and_survives_restart(self):
        before = self.st.view("demo")
        res = self.st.certify("demo", target_set([CERT, CERT, REGRESS]), "cli")
        ev = self.st.ledger("demo", after=res["seq"] - 1)["events"][0]
        self.assertEqual((ev["type"], ev["config_id"], ev["actor"]),
                         ("target_set_certified", "mem-skill-v2", "cli"))
        self.assertNotIn("verdict", ev)
        self.assertEqual(ev["payload"]["items_sha256"], store.input_sha(ev["payload"]["items"]))
        self.assertTrue(self.st.load("demo")[1]["ok"])
        again = store.Store(self._tmp.name).view("demo")                 # 원장을 처음부터 다시 읽는다
        self.assertEqual([t["id"] for t in again["target_sets"]], ["ts-x"])
        for key in ("front", "dominated", "shelf", "summary"):          # 등록은 판정·전선을 건드리지 않는다
            self.assertEqual(again[key], before[key], key)
        e = self.refused(self.st.certify, "demo", target_set([CERT]), "cli")
        self.assertEqual((e.status, e.code), (409, "targetset_exists"))

    def test_items_may_be_withheld_but_then_nothing_is_verified(self):
        p = target_set([CERT, CERT])
        sha = store.input_sha(p.pop("items"))
        e = self.refused(self.st.certify, "demo", copy.deepcopy(p), "cli")
        self.assertEqual((e.code, e.field), ("invalid_targetset", "items_sha256"))
        e = self.refused(self.st.certify, "demo", dict(p, items_sha256=sha, n_certified=3), "cli")
        self.assertEqual(e.code, "count_mismatch")
        res = self.st.certify("demo", dict(p, items_sha256=sha), "cli")
        self.assertEqual((res["items_verified"], res["breakdown"], res["n_certified"]), (False, None, 2))
        out = self.st.submit("demo", measurement(reach=2), "cli", dry_run=True)
        self.assertTrue(any("세지 못했다" in w for w in out["warnings"]))


class ReachGate(Base):
    def test_zero_certified_items_is_not_measured(self):
        """인증 0문항 → reach 0 → NOT_MEASURED. 축 값이 아무리 좋아도 탈락·채택이 아니다."""
        self.st.certify("demo", target_set([NOISY, BOTH, REGRESS]), "cli")
        p = measurement(reach=0)
        p["values"] = {"no_miss": {"value": 0.95, "ci": [0.94, 0.96], "n": 120},
                       "no_false": {"value": 0.97, "ci": [0.96, 0.98], "n": 80}}
        res = self.st.submit("demo", p, "cli")
        self.assertEqual((res["verdict"]["verdict"], res["verdict"]["stage"]), ("NOT_MEASURED", "measured"))
        view = self.st.view("demo")
        self.assertIn("mem-skill-v2", view["shelf_groups"]["not_measured"])
        self.assertNotIn("mem-skill-v2", view["front"])
        cfg = next(c for c in view["configs"] if c["id"] == "mem-skill-v2")
        self.assertEqual((cfg["target_set"]["n_certified"], cfg["target_set"]["reach_matches"]), (0, True))

    def test_reach_must_equal_the_server_count(self):
        self.st.certify("demo", target_set([CERT] * 17 + [NOISY] * 3), "cli")
        for reach in (0, 16, 18, 20):
            e = self.refused(self.st.submit, "demo", measurement(reach=reach), "cli")
            self.assertEqual((e.status, e.code, e.field), (400, "count_mismatch", "target.reach"), reach)
        self.assertNotIn("mem-skill-v2", [c["id"] for c in self.st.view("demo")["configs"]])
        res = self.st.submit("demo", measurement(reach=17), "cli")
        self.assertEqual(res["verdict"]["verdict"], "UNRESOLVED")
        self.assertFalse(any("자기 신고" in w for w in res["warnings"]))

    def test_set_of_another_config_is_refused(self):
        self.st.certify("demo", target_set([CERT], config_id="other-skill"), "cli")
        e = self.refused(self.st.submit, "demo", measurement(reach=1), "cli")
        self.assertEqual((e.status, e.code, e.field), (400, "contract_violation", "target.target_set_id"))

    def test_unregistered_set_stays_self_reported(self):
        res = self.st.submit("demo", measurement(reach=17, ts_id="ts-nowhere"), "cli")
        self.assertTrue(any("자기 신고" in w for w in res["warnings"]))
        cfg = next(c for c in self.st.view("demo")["configs"] if c["id"] == "mem-skill-v2")
        self.assertIsNone(cfg["target_set"])


class EffectIsDisplayOnly(Base):
    def verdict(self, st, **kw):
        res = st.submit("demo", measurement(**kw), "cli", dry_run=True)
        return res["verdict"], res["front"], res["input_sha256"]

    def test_effect_values_do_not_change_the_verdict(self):
        """NC-05: 겨냥 효과(on_pass·off_pass)와 겨냥셋의 문항 분류를 어떻게 바꿔도 판정은 같다."""
        self.st.certify("demo", target_set([CERT] * 17), "cli")
        base_verdict, base_front, _ = self.verdict(self.st, reach=17, ts_id="")
        self.assertEqual(base_verdict["verdict"], "UNRESOLVED")
        seen = set()
        for on_pass, off_pass in ((17, 0), (0, 17), (9, 9), (0, 0), (17, 17)):
            v, front, sha = self.verdict(self.st, reach=17,
                                         effect={"on_pass": on_pass, "off_pass": off_pass})
            self.assertEqual((v, front), (base_verdict, base_front), (on_pass, off_pass))
            seen.add(sha)
        self.assertEqual(len(seen), 5)                                   # 입력은 정말로 달랐다
        v, front, _ = self.verdict(self.st, reach=17, ts_id="ts-x")
        self.assertEqual((v, front), (base_verdict, base_front))

    def test_set_composition_does_not_change_the_verdict(self):
        verdicts = []
        for n, extra in enumerate(([], [REGRESS] * 30, [NOISY] * 5 + [BOTH] * 5)):
            tmp = tmpdir()
            self.addCleanup(tmp.cleanup)
            st = seeded(tmp.name, only=("demo",))[0]
            st.certify("demo", target_set([CERT] * 17 + extra,
                                          certifier="candidate" if n else "oracle"), "cli")
            verdicts.append(self.verdict(st, reach=17)[:2])
        self.assertEqual(len(verdicts), 3)
        self.assertEqual(verdicts[0], verdicts[1])
        self.assertEqual(verdicts[0], verdicts[2])

    def test_judge_and_radar_never_see_target_sets(self):
        for name in ("judge.py", "radar.py"):
            src = (LAB / name).read_text(encoding="utf-8")
            self.assertGreater(len(src), 2000)
            for word in ("target_set", "effect", "certif"):
                self.assertNotIn(word, src, f"{name}: {word}")


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tmpdir()
        seeded(cls._tmp.name, only=("demo",))
        cls.httpd = server.make_server(cls._tmp.name, 0, quiet=True)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(5)
        cls._tmp.cleanup()

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
            conn.request(method, path, body=data,
                         headers={"Content-Type": "application/json"} if data else {})
            res = conn.getresponse()
            return res.status, json.loads(res.read())
        finally:
            conn.close()

    def test_example_files_round_trip_over_http(self):
        ts = json.loads(EXAMPLE_SET.read_text(encoding="utf-8"))
        m = json.loads(EXAMPLE_MEASUREMENT.read_text(encoding="utf-8"))
        self.assertEqual((ts["id"], ts["n_certified"]),
                         (m["target"]["target_set_id"], m["target"]["reach"]))
        status, body = self.call("POST", "/api/datasets/demo/targetsets", dict(ts, n_certified=18))
        self.assertEqual((status, body["error"]["code"]), (400, "count_mismatch"))
        status, body = self.call("POST", "/api/datasets/demo/targetsets", ts)
        self.assertEqual(status, 201)
        self.assertEqual((body["n_tried"], body["n_certified"], body["self_certified"]), (20, 17, False))
        self.assertNotIn("verdict", body)
        self.assertNotIn("items", body)
        status, body = self.call("POST", "/api/datasets/demo/targetsets", ts)
        self.assertEqual((status, body["error"]["code"]), (409, "targetset_exists"))
        status, body = self.call("POST", "/api/datasets/demo/measurements",
                                 dict(m, target=dict(m["target"], reach=16, effect={"n": 16, "on_pass": 15, "off_pass": 1})))
        self.assertEqual((status, body["error"]["code"]), (400, "count_mismatch"))
        status, body = self.call("POST", "/api/datasets/demo/measurements", m)
        self.assertEqual((status, body["verdict"]["verdict"]), (201, "UNRESOLVED"))
        status, view = self.call("GET", "/api/datasets/demo")
        cfg = next(c for c in view["configs"] if c["id"] == "mem-skill-v2")
        self.assertEqual(cfg["target_set"]["breakdown"],
                         {"certified": 17, "regression": 1, "no_effect": 1, "noisy": 1})
        self.assertTrue(cfg["target_set"]["reach_matches"])
        status, body = self.call("POST", "/api/datasets/nope/targetsets", ts)
        self.assertEqual((status, body["error"]["code"]), (404, "dataset_not_found"))

    def test_screen_reads_server_counts(self):
        js = (LAB / "static" / "app.js").read_text(encoding="utf-8")
        for word in ("api/datasets/${enc(S.ds)}/targetsets", "function renderTargets", "function effectPanel",
                     "cfg.target_set", "ts.breakdown", "ts.self_certified", "이 값은 판정에 쓰지 않습니다"):
            self.assertIn(word, js)
        panel = js.split("function effectPanel")[1].split("\n}\n")[0]
        self.assertGreater(len(panel), 500)
        for word in ("verdict", "live.", "/ t.effect", "/ ts."):      # 패널은 판정을 읽지도, 비율을 만들지도 않는다
            self.assertNotIn(word, panel)


if __name__ == "__main__":
    unittest.main()
