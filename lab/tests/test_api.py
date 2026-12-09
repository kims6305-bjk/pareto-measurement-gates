"""HTTP 경로, Host·Origin 가드, 오류 코드, CLI (04 §7.6). 임시 원장과 임의 포트를 쓴다."""
import http.client
import json
import threading
import unittest
from pathlib import Path

import server
import store
from examples import adapter_csv
from tests import LAB, seeded, tmpdir

EXAMPLE = LAB / "examples" / "measurement.targeted.json"


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tmpdir()
        cls.data = cls._tmp.name
        cls.seed_lines = seeded(cls.data)[1]
        cls.httpd = server.make_server(cls.data, 0, quiet=True)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(5)
        cls._tmp.cleanup()

    def call(self, method, path, body=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdr = dict(headers or {})
        data = raw
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        if data is not None:
            hdr.setdefault("Content-Type", "application/json")
        try:
            conn.request(method, path, body=data, headers=hdr)
            res = conn.getresponse()
            payload = res.read()
            return res.status, dict((k.lower(), v) for k, v in res.getheaders()), payload
        finally:
            conn.close()

    def get(self, path, **kw):
        status, headers, payload = self.call("GET", path, **kw)
        return status, json.loads(payload)

    def post(self, path, body=None, **kw):
        status, headers, payload = self.call("POST", path, body=body, **kw)
        return status, json.loads(payload)

    def cli(self, *argv):
        lines = []
        code = server.main(["--data", self.data] + list(argv), out=lines.append)
        return code, lines

    def new_dataset(self, ds_id):
        status, body = self.post("/api/datasets", dict(server.DEMO_DATASET, id=ds_id, synthetic=False))
        self.assertEqual((status, body), (201, {"id": ds_id}))

    def example(self, cid="mem-skill-v2"):
        p = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        p["config"]["id"] = cid
        return p

    # ── 읽기 ────────────────────────────────────────────────────────────────
    def test_health_and_listing(self):
        status, body = self.get("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual((body["ok"], body["judge_version"], body["radar_gain"]),
                         (True, "pfl-judge/2", 0.5))
        self.assertGreaterEqual(body["datasets"], 2)
        status, rows = self.get("/api/datasets")
        by_id = {r["id"]: r for r in rows}
        self.assertEqual(by_id["e4"], {"id": "e4", "title": "E4 인용판정 하네스", "synthetic": False,
                                       "n_configs": 3, "baseline_id": "c000", "n_axes": 2,
                                       "chain_ok": True})
        self.assertEqual((by_id["demo"]["synthetic"], by_id["demo"]["n_configs"],
                          by_id["demo"]["baseline_id"]), (True, 11, "S0"))

    def test_dataset_view(self):
        status, view = self.get("/api/datasets/e4")
        self.assertEqual(status, 200)
        self.assertEqual(view["front"], ["c000", "c301", "c302"])
        self.assertEqual((view["baseline"]["id"], view["dataset"]["baseline_id_now"]), ("c000", "c000"))
        # JSON 으로 나가도 미측정 축의 반지름은 null 이다 (값을 끼워 넣지 않는다)
        self.assertEqual([s["radius"] for s in view["configs"][1]["radar"]["spokes"]], [None] * 8)
        self.assertEqual(view["ledger_head"]["seq"], 4)
        self.assertTrue(view["ledger_head"]["chain_ok"])
        # 점추정 투영에서 c301 은 c000 보다 두 축 모두 낮아 계단에서 빠진다 (전선 구성원인 것은 그대로다)
        self.assertEqual(view["stairs"], {"recall|specificity": ["c000", "c302"]})
        status, body = self.get("/api/datasets/nope")
        self.assertEqual((status, body["error"]["code"]), (404, "dataset_not_found"))

    def test_ledger_pages_and_download(self):
        status, body = self.get("/api/datasets/demo/ledger?after=10&limit=1")
        self.assertEqual(status, 200)
        self.assertEqual([e["seq"] for e in body["events"]], [11])
        self.assertGreaterEqual(body["head"]["seq"], 12)
        self.assertTrue(body["head"]["chain_ok"])
        status, headers, raw = self.call("GET", "/api/datasets/e4/ledger.jsonl")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["content-disposition"])
        self.assertEqual(raw, Path(self.data, "e4", "ledger.jsonl").read_bytes())
        self.assertEqual(store.verify_chain(raw)[1]["events"], 4)
        self.assertEqual(self.get("/api/datasets/nope/ledger")[0], 404)
        self.assertEqual(self.call("GET", "/api/datasets/nope/ledger.jsonl")[0], 404)
        self.assertEqual(self.get("/api/datasets/demo/ledger?after=x")[0], 400)

    def test_static_files_are_a_fixed_list(self):
        """S6: 고정 목록 3개만. 경로 탐색은 404."""
        for path, ctype in (("/", "text/html"), ("/index.html", "text/html"),
                            ("/static/app.js", "text/javascript"), ("/static/app.css", "text/css")):
            status, headers, body = self.call("GET", path)
            self.assertEqual(status, 200, path)
            self.assertTrue(headers["content-type"].startswith(ctype))
            self.assertGreater(len(body), 500)
        for path in ("/static/../server.py", "/static/..%2fserver.py", "/server.py", "/static/",
                     "/static/app.js/", "/data/e4/ledger.jsonl", "/static/app.js/../../server.py", "/api/",
                     "/static/index.html", "/PRD/README.md"):
            self.assertEqual(self.call("GET", path)[0], 404, path)

    def test_security_headers(self):
        for path in ("/", "/api/health", "/api/datasets/nope", "/static/app.js"):
            _, headers, _ = self.call("GET", path)
            self.assertEqual(headers["content-security-policy"], server.CSP)
            self.assertEqual(headers["x-content-type-options"], "nosniff")
            self.assertEqual(headers["cache-control"], "no-store")
            self.assertEqual(headers["referrer-policy"], "no-referrer")
            self.assertNotIn("access-control-allow-origin", headers)
        self.assertIn("script-src 'self'", server.CSP)
        self.assertNotIn("unsafe", server.CSP)

    # ── 가드 ────────────────────────────────────────────────────────────────
    def test_host_and_origin_guards(self):
        """S1 / V1-7."""
        self.assertEqual(self.call("GET", "/api/health")[0], 200)
        self.assertEqual(self.call("GET", "/api/health", headers={"Host": f"localhost:{self.port}"})[0], 200)
        for host in ("evil.example", f"evil.example:{self.port}", "127.0.0.1.evil.example",
                     "[::1]:5190", ""):
            status, _, body = self.call("GET", "/api/health", headers={"Host": host})
            self.assertEqual(status, 403, host)
            self.assertEqual(json.loads(body)["error"]["code"], "host_not_allowed")
        ok = f"http://127.0.0.1:{self.port}"
        self.assertEqual(self.call("GET", "/api/health", headers={"Origin": ok})[0], 200)
        for origin in ("http://evil.example", f"http://localhost:{self.port}", "null",
                       "http://127.0.0.1:1"):
            status, _, body = self.call("POST", "/api/datasets", body={}, headers={"Origin": origin})
            self.assertEqual(status, 403, origin)
            self.assertEqual(json.loads(body)["error"]["code"], "origin_not_allowed")
        self.assertEqual(server.BIND, "127.0.0.1")
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")

    def test_write_requests_must_be_json(self):
        """S2: 415, 413, CORS 무응답."""
        status, body = self.post("/api/datasets", raw=b"{}", headers={"Content-Type": "text/plain"})
        self.assertEqual((status, body["error"]["code"]), (415, "unsupported_media_type"))
        status, body = self.post("/api/datasets", raw=b"a=1",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 415)
        status, body = self.post("/api/datasets", raw=b"", headers={"Content-Type": "application/json"})
        self.assertEqual((status, body["error"]["code"]), (413, "too_large"))
        big = b'{"pad": "' + b"x" * (256 * 1024) + b'"}'
        status, body = self.post("/api/datasets", raw=big)
        self.assertEqual((status, body["error"]["code"]), (413, "too_large"))
        for raw in (b"{not json", b'{"id": "a", "id": "b"}', b'{"n": NaN}'):
            status, body = self.post("/api/datasets", raw=raw)
            self.assertEqual((status, body["error"]["code"]), (400, "invalid_json"))
        status, headers, _ = self.call("OPTIONS", "/api/datasets", headers={
            "Origin": f"http://127.0.0.1:{self.port}", "Access-Control-Request-Method": "POST"})
        self.assertEqual(status, 405)
        self.assertFalse([h for h in headers if h.startswith("access-control")])

    def test_no_delete_or_update_methods(self):
        for method in ("DELETE", "PUT", "PATCH"):
            for path in ("/api/datasets/demo", "/api/datasets/demo/ledger", "/"):
                status, _, body = self.call(method, path, body={})
                self.assertEqual(status, 405, (method, path))
                self.assertEqual(json.loads(body)["error"]["code"], "method_not_allowed")
        self.assertEqual(self.post("/api/datasets/demo", {})[0], 404)
        self.assertEqual(self.post("/api/datasets/demo/ledger", {})[0], 404)

    def test_errors_carry_no_paths_or_traces(self):
        """S14."""
        for status, _, body in (self.call("GET", "/api/datasets/nope"),
                                self.call("POST", "/api/datasets", raw=b"{not json"),
                                self.call("POST", "/api/datasets/demo/measurements", body={"x": 1}),
                                self.call("GET", "/static/../server.py")):
            text = body.decode("utf-8")
            err = json.loads(text)["error"]
            self.assertEqual(set(err) - {"field"}, {"code", "message", "message_en"})
            for leak in ("Traceback", self.data, str(LAB), ".py", "File \""):
                self.assertNotIn(leak, text)

    # ── 쓰기 ────────────────────────────────────────────────────────────────
    def test_create_dataset_errors(self):
        base = dict(server.DEMO_DATASET, id="api-new")
        status, body = self.post("/api/datasets", dict(base, axes=base["axes"][:1]))
        self.assertEqual((status, body["error"]["code"], body["error"]["field"]),
                         (400, "invalid_axes", "axes"))
        status, body = self.post("/api/datasets", dict(base, cohort=dict(base["cohort"], n_units=0)))
        self.assertEqual((status, body["error"]["code"]), (400, "invalid_cohort"))
        status, body = self.post("/api/datasets", dict(base, id="demo"))
        self.assertEqual((status, body["error"]["code"]), (409, "dataset_exists"))
        status, body = self.post("/api/datasets", dict(base, derived_from="nope"))
        self.assertEqual((status, body["error"]["code"]), (404, "derived_from_not_found"))
        status, body = self.post("/api/datasets", dict(base, id="../x"))
        self.assertEqual(status, 400)
        self.assertEqual(self.get("/api/datasets/api-new")[0], 404)

    def test_measurement_flow(self):
        """새 Dataset: 기준선이 먼저고, 후보는 기준선 대비 판정을 받는다."""
        self.new_dataset("flow")
        path = "/api/datasets/flow/measurements"
        first, second = (server.demo_measurement(server.DEMO_CONFIGS[n]) for n in (0, 1))
        status, body = self.post(path, second)
        self.assertEqual((status, body["error"]["code"]), (409, "baseline_required"))
        status, body = self.post(path, first)
        self.assertEqual(status, 201)
        self.assertEqual((body["config_id"], body["verdict"]["verdict"], body["front"], body["warnings"]),
                         ("S0", "BASELINE", ["S0"], []))
        status, body = self.post(path, second)
        self.assertEqual((status, body["verdict"]["verdict"], body["verdict"]["baseline_id"],
                          body["diet"], body["front"]), (201, "ADOPT", "S0", None, ["A"]))
        status, body = self.post(path, server.demo_measurement(server.DEMO_CONFIGS[7]))
        self.assertEqual((status, body["verdict"]["verdict"], body["diet"]), (201, "ADOPT", "REMOVE"))
        status, body = self.post(path, first)
        self.assertEqual((status, body["error"]["code"]), (409, "already_measured"))
        status, body = self.post(path, dict(first, values={"no_mis": {"value": 1}}))
        self.assertEqual((status, body["error"]["code"], body["error"]["field"]),
                         (400, "contract_violation", "values.no_mis"))
        self.assertEqual(self.post("/api/datasets/nope/measurements", first)[0], 404)
        status, view = self.get("/api/datasets/flow")
        self.assertEqual((view["front"], view["dominated"], view["dataset"]["baseline_id_now"]),
                         (["A", "R3"], {"S0": ["A", "R3"]}, "S0"))
        self.assertEqual(view["ledger_head"]["seq"], 4)

    def test_reference_flow(self):
        """04 §2.2: references 는 판정 함수를 부르지 않는다. 응답에 verdict 가 없다."""
        self.new_dataset("refs")
        self.post("/api/datasets/refs/measurements", server.demo_measurement(server.DEMO_CONFIGS[0]))
        self.post("/api/datasets/refs/measurements", server.demo_measurement(server.DEMO_CONFIGS[4]))
        path = "/api/datasets/refs/references"
        ledger = Path(self.data, "refs", "ledger.jsonl")
        before = ledger.read_bytes()
        body = {"contract": store.REF_CONTRACT, "config_id": "D",
                "reference": {"economy": server.demo_ref("economy", 10, [9, 11], 300)}}
        status, res = self.post(path + "?dry_run=1", body)
        self.assertEqual((status, res["keys"], res["dry_run"]), (200, ["economy"], True))
        self.assertNotIn("verdict", res)
        self.assertEqual(ledger.read_bytes(), before)
        status, res = self.post(path, body)
        self.assertEqual((status, res["config_id"], res["keys"], res["seq"]), (201, "D", ["economy"], 4))
        self.assertNotIn("verdict", res)
        view = self.get("/api/datasets/refs")[1]
        d = next(c for c in view["configs"] if c["id"] == "D")
        self.assertEqual((d["verdict"]["verdict"], d["live"]["verdict"]), ("REJECT", "REJECT"))
        self.assertEqual(d["radar"]["ops"], "▲")
        status, res = self.post(path, dict(body, config_id="nope"))
        self.assertEqual((status, res["error"]["code"]), (404, "config_not_found"))
        status, res = self.post(path, dict(body, reference={"latency": body["reference"]["economy"]}))
        self.assertEqual((status, res["error"]["code"], res["error"]["field"]),
                         (400, "contract_violation", "reference.latency"))
        self.assertEqual(self.post("/api/datasets/nope/references", body)[0], 404)

    def test_dry_run_leaves_ledger_untouched(self):
        ledger = Path(self.data, "e4", "ledger.jsonl")
        before = ledger.read_bytes()
        p = json.loads((LAB / "examples" / "measurement.e4_c302.json").read_text(encoding="utf-8"))
        p["config"]["id"] = "c999"
        status, body = self.post("/api/datasets/e4/measurements?dry_run=1", p)
        self.assertEqual(status, 200)
        self.assertEqual((body["verdict"]["verdict"], body["dry_run"]), ("UNRESOLVED", True))
        self.assertNotIn("seq", body)
        self.assertEqual(ledger.read_bytes(), before)
        self.assertEqual(len(before), ledger.stat().st_size)

    def test_decisions(self):
        self.new_dataset("dec")
        for row in (0, 1, 4):                               # S0, A, D
            self.post("/api/datasets/dec/measurements", server.demo_measurement(server.DEMO_CONFIGS[row]))
        path = "/api/datasets/dec/decisions"
        status, body = self.post(path, {"config_id": "D", "action": "deactivate", "reason": ""})
        self.assertEqual((status, body["error"]["code"]), (400, "reason_required"))
        status, body = self.post(path, {"config_id": "Z", "action": "note", "reason": "없는 구성에 메모"})
        self.assertEqual((status, body["error"]["code"]), (404, "config_not_found"))
        status, body = self.post(path, {"config_id": "D", "action": "reactivate",
                                        "reason": "이미 활성인 구성"})
        self.assertEqual((status, body["error"]["code"]), (409, "not_applicable"))
        status, body = self.post(path, {"config_id": "D", "action": "set_current",
                                        "reason": "v1 의 결정 이름은 더 받지 않는다"})
        self.assertEqual((status, body["error"]["code"]), (400, "invalid_decision"))
        status, body = self.post(path, {"config_id": "D", "action": "deactivate",
                                        "reason": "기준선이 지배한다. 운영에서 내린다."})
        self.assertEqual((status, body), (201, {"seq": 5}))
        view = self.get("/api/datasets/dec")[1]
        d = next(c for c in view["configs"] if c["id"] == "D")
        self.assertEqual((d["active"], d["in_pool"], view["dominated"]), (False, False, {"S0": ["A"]}))
        status, body = self.post(path, {"config_id": "A", "action": "set_baseline",
                                        "reason": "A를 도입했다. 이제 A가 현재 시스템이다."})
        self.assertEqual(status, 201)
        view = self.get("/api/datasets/dec")[1]
        self.assertEqual(view["dataset"]["baseline_id_now"], "A")
        s0 = next(c for c in view["configs"] if c["id"] == "S0")
        self.assertEqual((s0["verdict"]["verdict"], s0["live"]["verdict"]), ("BASELINE", "REJECT"))
        status, body = self.post(path, {"config_id": "D", "action": "void", "reason": "측정 스크립트 버그"})
        self.assertEqual(status, 201)
        status, body = self.post("/api/datasets/dec/measurements",
                                 server.demo_measurement(server.DEMO_CONFIGS[4]))
        self.assertEqual((status, body["error"]["code"]), (409, "config_void"))

    def test_api_and_cli_agree(self):
        """FR-15: 같은 계약을 API 와 CLI 로 넣으면 input_sha256 과 판정이 같다."""
        for ds in ("via-api", "via-cli"):
            self.new_dataset(ds)
            self.post(f"/api/datasets/{ds}/measurements", server.demo_measurement(server.DEMO_CONFIGS[0]))
        status, body = self.post("/api/datasets/via-api/measurements", self.example())
        self.assertEqual(status, 201)
        code, lines = self.cli("submit", "via-cli", str(EXAMPLE))
        self.assertEqual(code, 0, lines)
        a, b = (store.Store(self.data).load(ds)[0][-1] for ds in ("via-api", "via-cli"))
        self.assertEqual(a["input_sha256"], b["input_sha256"])
        self.assertEqual(a["input_sha256"], body["input_sha256"])
        self.assertEqual(a["verdict"], b["verdict"])
        self.assertEqual((a["actor"], b["actor"]), ("ui", "cli"))
        self.assertIn(f"input_sha256={a['input_sha256']} front=['S0', 'mem-skill-v2']", lines)
        self.assertEqual(lines[0], "verdict=UNRESOLVED baseline=S0 axes={'no_miss': '~', 'no_false': '~'}")

    def test_concurrent_submissions_keep_the_chain(self):
        self.new_dataset("race")
        self.post("/api/datasets/race/measurements", server.demo_measurement(server.DEMO_CONFIGS[0]))
        results = []

        def submit(n):
            p = self.example(f"cfg-{n:02d}")
            mid = round(0.60 + 0.02 * n, 2)                 # 뒤 번호일수록 두 축 모두 확실히 낫다
            iv = {"value": mid, "ci": [round(mid - 0.005, 3), round(mid + 0.005, 3)], "n": 100}
            p["values"] = {"no_miss": dict(iv), "no_false": dict(iv)}
            results.append(self.post("/api/datasets/race/measurements", p)[0])

        threads = [threading.Thread(target=submit, args=(n,)) for n in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(results, [201] * 20)
        events, chain = store.Store(self.data).load("race")
        self.assertEqual(chain["ok"], True)
        self.assertEqual([e["seq"] for e in events], list(range(1, 23)))
        self.assertEqual(self.get("/api/datasets/race")[1]["front"], ["cfg-19"])

    # ── CLI (V1R-4 ~ V1R-6) ─────────────────────────────────────────────────
    def test_cli_seed_output_matches_expected_table(self):
        """V1R-4 / SC-05: seed 출력에 구성별 판정이 한 줄씩 있다. 빼기 후보에는 diet= 가 붙는다."""
        import re
        from tests.test_judge import DEMO_EXPECTED
        rows = [line for line in self.seed_lines if re.match(r"^demo +\d+ ", line)]
        self.assertEqual([tuple(r.split()[2:4]) for r in rows[:10]],
                         [(cid, verdict) for cid, verdict, _, _ in DEMO_EXPECTED])
        for line, (cid, _, diet, _) in zip(rows, DEMO_EXPECTED):
            self.assertEqual(line.endswith(f" diet={diet}"), diet is not None, cid)
            self.assertEqual("diet=" in line, diet is not None, cid)
        self.assertEqual(rows[10].split()[2:4], ["K", "(예측)"])
        self.assertIn("추정: 채택 가능성", rows[10])
        self.assertEqual(self.seed_lines[-1], "demo 참고 필드 A keys=['economy'] — 판정 없음")
        e4 = [line.split()[2:4] for line in self.seed_lines if line.startswith("e4 ")]
        self.assertEqual(e4, [["c000", "BASELINE"], ["c301", "UNRESOLVED"], ["c302", "UNRESOLVED"]])
        code, lines = self.cli("seed")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(all("이미 있다" in line for line in lines))

    def test_cli_front_verify_hash(self):
        """V1R-4, V1R-6 의 기대 출력 그대로."""
        with tmpdir() as tmp:                               # 다른 테스트가 건드리지 않은 시드 직후 상태
            seeded(tmp)
            out = []
            run = lambda *argv: server.main(["--data", tmp] + list(argv), out=out.append)
            self.assertEqual([run("front", "e4"), run("front", "demo"), run("verify", "e4"),
                              run("verify", "demo")], [0, 0, 0, 0])
            self.assertEqual(out, [
                "e4: configs=3 baseline=c000 front=['c000', 'c301', 'c302'] dominated={}",
                "demo: configs=11 baseline=S0 front=['A', 'B', 'C', 'R3'] dominated={'D': ['A', 'R1', "
                "'R3', 'S0'], 'R1': ['A', 'R3'], 'R2': ['A', 'C', 'R1', 'R3', 'S0'], 'S0': ['A', 'R3']} "
                "shelf=['G', 'I'] predicted=['K']",
                "e4: OK events=4", "demo: OK events=13"])
            del out[:]
            self.assertEqual(run("front", "demo", "--json"), 0)
            self.assertEqual(json.loads(out[0])["front"], ["A", "B", "C", "R3"])
            self.assertEqual(run("front", "nope"), 2)
            self.assertEqual(run("verify", "nope"), 1)
            del out[:]
            self.assertEqual(run("hash", str(EXAMPLE)), 0)
            self.assertEqual(out, [store.sha256_hex(EXAMPLE.read_bytes())])
            self.assertEqual(run("hash", str(EXAMPLE) + ".missing"), 2)

    def test_cli_submit_dry_run(self):
        """V1R-5."""
        with tmpdir() as tmp:
            seeded(tmp)
            out = []
            run = lambda *argv: server.main(["--data", tmp] + list(argv), out=out.append)
            sizes = lambda: [Path(tmp, ds, "ledger.jsonl").stat().st_size for ds in ("e4", "demo")]
            before = sizes()
            code = run("submit", "e4", str(LAB / "examples" / "measurement.e4_c302.json"), "--dry-run")
            self.assertEqual((code, out), (4, ["409 already measured: c302"]))
            del out[:]
            code = run("submit", "demo", str(EXAMPLE), "--dry-run")
            self.assertEqual(code, 0)
            self.assertEqual(out[0], "verdict=UNRESOLVED baseline=S0 axes={'no_miss': '~', 'no_false': '~'}")
            self.assertEqual(out[-1], "dry-run: ledger unchanged")
            del out[:]
            code = run("submit", "demo", str(LAB / "examples" / "measurement.remove.json"), "--dry-run")
            self.assertEqual((code, out), (4, ["409 already measured: R1"]))
            del out[:]
            ref = str(LAB / "examples" / "reference.sample.json")
            self.assertEqual(run("reference", "demo", ref, "--dry-run"), 0)
            self.assertEqual(out, ["reference: config=S0 keys=['speed'] verdict untouched",
                                   "dry-run: ledger unchanged"])
            self.assertEqual(sizes(), before)
            bad = Path(tmp, "bad.json")
            bad.write_text('{"contract": "pfl.measurement/1"}', encoding="utf-8")
            self.assertEqual(run("submit", "demo", str(bad)), 2)
            self.assertEqual(run("reference", "demo", str(bad)), 2)
            self.assertEqual(run("submit", "demo", str(bad) + ".missing"), 2)
            self.assertEqual(run("reference", "demo", str(bad) + ".missing"), 2)
            self.assertEqual(sizes(), before)
            self.assertEqual(run("submit", "demo", str(EXAMPLE)), 0)
            self.assertEqual(run("reference", "demo", ref), 0)
            self.assertEqual(out[-1], "recorded: seq=15")
            self.assertEqual(run("verify", "demo"), 0)
            self.assertEqual(out[-1], "demo: OK events=15")

    def test_adapter_output_submits(self):
        """FR-17: 예제 어댑터 출력을 그대로 submit 하면 통과한다."""
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = adapter_csv.main([
                str(LAB / "examples" / "runs.sample.csv"), "--id", "sample-skill", "--type", "skill",
                "--kind", "add", "--title", "샘플 스킬", "--axis", "no_miss", "--axis", "no_false",
                "--eval-set-sha256", server.DEMO_EVAL_SHA, "--fixed", "model=demo-model",
                "--fixed", "ci=bootstrap-95", "--bootstrap", "400"])
        self.assertEqual(code, 0)
        payload = store.loads_strict(buf.getvalue())
        self.assertEqual((payload["contract"], payload["config"]["kind"]), (store.CONTRACT, "add"))
        self.assertEqual(payload["cohort"], server.DEMO_COHORT)
        for v in payload["values"].values():
            self.assertLess(v["ci"][0], v["value"])
            self.assertLess(v["value"], v["ci"][1])
            self.assertEqual(v["n"], 200)
        status, body = self.post("/api/datasets/demo/measurements?dry_run=1", payload)
        self.assertEqual(status, 200, body)
        self.assertEqual((body["verdict"]["stage"], body["warnings"]), ("dominance", []))
        base = [str(LAB / "examples" / "runs.sample.csv"), "--id", "x", "--type", "skill",
                "--eval-set-sha256", server.DEMO_EVAL_SHA]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = adapter_csv.main(base + ["--kind", "add", "--axis", "accuracy"])
        self.assertEqual(code, 2)
        self.assertIn("accuracy", err.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = adapter_csv.main(base + ["--axis", "no_miss"])              # 기준선이 아닌데 kind 없음
        self.assertEqual(code, 2)
        self.assertIn("--kind", err.getvalue())


if __name__ == "__main__":
    unittest.main()
