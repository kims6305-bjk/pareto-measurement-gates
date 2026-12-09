"""Pareto Frontier Lab — HTTP 서버와 CLI.

    python3 lab/server.py serve [--port 5190]
    python3 lab/server.py seed [--only e4|demo]
    python3 lab/server.py submit DATASET FILE [--dry-run]
    python3 lab/server.py reference DATASET FILE [--dry-run]
    python3 lab/server.py front DATASET [--json]
    python3 lab/server.py verify DATASET
    python3 lab/server.py hash FILE

정본: lab/PRD/04_PROJECT_SPEC.md §2. 127.0.0.1 에만 바인드한다. 판정은 judge.py,
원장은 store.py, LLM 투입은 intake.py 가 한다. 이 파일은 받은 문자열을 HTML 로 조립하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import intake
import judge
import radar
import store
from store import LabError

LAB = Path(__file__).resolve().parent
DEFAULT_DATA = LAB / "data"
E4_ARCHIVE = LAB.parent / "gate" / "scripts" / "mh_archive_e4_C2.jsonl"
BIND = "127.0.0.1"
DEFAULT_PORT = 5190

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
STATIC = {                                   # 고정 목록 3개. 요청 경로를 파일 경로에 잇지 않는다
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/static/app.css": ("app.css", "text/css; charset=utf-8"),
}
DS = r"(?P<ds>[a-z0-9][a-z0-9_-]{0,39})"
GET_ROUTES = [(re.compile(p), name) for p, name in (
    (r"^/api/health$", "health"),
    (r"^/api/datasets$", "datasets"),
    (rf"^/api/datasets/{DS}$", "dataset"),
    (rf"^/api/datasets/{DS}/ledger$", "ledger"),
    (rf"^/api/datasets/{DS}/ledger\.jsonl$", "ledger_raw"),
    (r"^/api/settings$", "settings"),
    (rf"^/api/datasets/{DS}/candidates/preview$", "preview"),
    (r"^/api/jobs/(?P<job>[0-9a-f]{16})$", "job"),
    (rf"^/api/datasets/{DS}/estimates/brief$", "brief"),
)]
POST_ROUTES = [(re.compile(p), name) for p, name in (
    (r"^/api/datasets$", "create"),
    (rf"^/api/datasets/{DS}/measurements$", "measure"),
    (rf"^/api/datasets/{DS}/references$", "reference"),
    (rf"^/api/datasets/{DS}/decisions$", "decide"),
    (r"^/api/settings$", "settings"),
    (r"^/api/settings/test$", "settings_test"),
    (rf"^/api/datasets/{DS}/candidates$", "candidate"),
    (rf"^/api/datasets/{DS}/estimates$", "estimate"),     # 에이전트 직접 추정 (LLM 호출 없음)
    (rf"^/api/datasets/{DS}/targetsets$", "targetset"),   # 겨냥셋 등록 (판정 없음)
)]
PROXY_HEADERS = ("X-Forwarded-For", "X-Forwarded-Host", "Forwarded", "Via")


class Handler(BaseHTTPRequestHandler):
    server_version = "pfl"
    sys_version = ""

    def log_message(self, fmt, *args):
        if not getattr(self.server, "quiet", False):
            sys.stderr.write("%s %s\n" % (store.now_kst(), fmt % args))

    # ── 응답 ────────────────────────────────────────────────────────────────
    def _send(self, status: int, body, ctype="application/json; charset=utf-8", extra=()):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(data))),
                     ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                     ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", CSP)) + tuple(extra):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status: int, code: str, message: str):
        self._send(status, LabError(status, code, message).body())

    # ── 가드 ────────────────────────────────────────────────────────────────
    def _guard(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        name = host.rsplit(":", 1)[0] if ":" in host else host
        if name not in ("127.0.0.1", "localhost"):
            self._error(403, "host_not_allowed", "이 Host로는 접속할 수 없다")
            return False
        origin = self.headers.get("Origin")
        if origin is not None and urllib.parse.urlsplit(origin).netloc.lower() != host:
            self._error(403, "origin_not_allowed", "다른 출처의 요청은 받지 않는다")
            return False
        return True

    def _handle(self, method: str):
        try:
            if not self._guard():
                return
            parts = urllib.parse.urlsplit(self.path)
            query = urllib.parse.parse_qs(parts.query)
            if method == "GET":
                return self._get(parts.path, query)
            if method == "POST":
                return self._post(parts.path, query)
            self._error(405, "method_not_allowed", "GET과 POST만 받는다. 삭제·수정 경로는 없다")
        except LabError as e:
            self._send(e.status, e.body())
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001 — 스택·경로를 응답에 싣지 않는다 (S14)
            sys.stderr.write(f"error: {type(e).__name__}\n")
            self._error(500, "internal", "서버 오류")

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = do_PUT

    # ── GET ─────────────────────────────────────────────────────────────────
    def _get(self, path: str, query: dict):
        st = self.server.store
        if path in STATIC:
            name, ctype = STATIC[path]
            return self._send(200, (LAB / "static" / name).read_bytes(), ctype)
        for rx, name in GET_ROUTES:
            m = rx.match(path)
            if not m:
                continue
            ds = m.groupdict().get("ds")
            if name == "health":
                return self._send(200, {"ok": True, "judge_version": judge.JUDGE_VERSION,
                                        "radar_gain": radar.GAIN, "datasets": len(st.ids())})
            if name == "datasets":
                return self._send(200, st.listing())
            if name == "dataset":
                return self._send(200, st.view(ds))
            if name == "ledger":
                try:
                    after = int(query.get("after", ["0"])[0])
                    limit = int(query.get("limit", ["200"])[0])
                except ValueError:
                    raise store.bad("invalid_query", "after·limit는 정수여야 한다")
                return self._send(200, st.ledger(ds, after, limit))
            if name == "settings":               # 키는 마스킹된 꼴로만 나간다 (S8)
                return self._send(200, self.server.intake.settings.public())
            if name == "preview":
                return self._send(200, self.server.intake.preview(ds))
            if name == "brief":
                return self._send(200, self.server.intake.brief(ds))
            if name == "job":
                return self._send(200, self.server.intake.job(m.group("job")))
            return self._send(200, st.raw(ds), "application/x-ndjson; charset=utf-8",
                              (("Content-Disposition", f'attachment; filename="{ds}-ledger.jsonl"'),))
        self._error(404, "not_found", "그런 경로가 없다")

    # ── POST ────────────────────────────────────────────────────────────────
    def _body(self):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise LabError(415, "unsupported_media_type", "application/json만 받는다")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if not 0 < n <= store.MAX_BODY:
            if 0 < n <= 4 * store.MAX_BODY:
                self.rfile.read(n)               # 응답을 읽을 수 있게 조금 큰 본문은 비운다
            raise LabError(413, "too_large", "본문은 1바이트~256KB여야 한다")
        try:
            return store.loads_strict(self.rfile.read(n))
        except (ValueError, UnicodeDecodeError):
            raise store.bad("invalid_json", "JSON으로 읽을 수 없다 (중복 키·NaN·깊은 중첩 포함)")

    def _post(self, path: str, query: dict):
        st = self.server.store
        for rx, name in POST_ROUTES:
            m = rx.match(path)
            if not m:
                continue
            body = self._body()
            ds = m.groupdict().get("ds")
            if name == "create":
                return self._send(201, st.create_dataset(body, "ui"))
            if name in ("measure", "reference"):
                dry = query.get("dry_run", ["0"])[0] == "1"
                fn = st.submit if name == "measure" else st.record_reference
                return self._send(200 if dry else 201, fn(ds, body, "ui", dry_run=dry))
            if name in ("settings", "settings_test"):
                if any(self.headers.get(k) for k in PROXY_HEADERS):      # NC-11: LLM 설정은 로컬만
                    raise LabError(403, "local_only", "LLM 설정은 이 기기에서 직접 열었을 때만 바꾼다")
                it = self.server.intake
                return self._send(200, it.settings.save(body) if name == "settings" else it.test())
            if name == "candidate":              # 비동기다. 결과는 api/jobs/{id} 로 묻는다
                return self._send(202, self.server.intake.start(ds, body))
            if name == "estimate":
                return self._send(201, self.server.intake.record(ds, body))
            if name == "targetset":
                return self._send(201, st.certify(ds, body, "ui"))
            return self._send(201, st.decide(ds, body, "ui"))
        self._error(404, "not_found", "그런 경로가 없다")


class LabServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64                  # 기본 5로는 동시 제출 20건에서 연결이 끊긴다


def make_server(data_dir, port: int, quiet: bool = False) -> LabServer:
    httpd = LabServer((BIND, port), Handler)
    httpd.store = store.Store(data_dir)
    httpd.intake = intake.Intake(httpd.store)
    httpd.quiet = quiet
    return httpd


# ── 시드 ─────────────────────────────────────────────────────────────────────
DEMO_EVAL_SHA = "de" * 32                    # 합성 데모의 가짜 평가셋 해시
DEMO_COHORT = {"eval_set_sha256": DEMO_EVAL_SHA, "n_units": 200, "n_runs": 3,
               "fixed": {"model": "demo-model", "ci": "bootstrap-95"}}
DEMO_AXES = [
    {"key": "no_miss", "name": "놓치지 않기", "numerator": "해낸 과제 수",
     "denominator": "해야 할 과제 수", "direction": "higher", "unit": "", "noise": "interval",
     "rubric": "해야 할 일을 빠뜨리지 않은 비율 (가상 값)."},
    {"key": "no_false", "name": "헛잡지 않기",
     "numerator": "하지 말아야 할 행동을 안 한 문항 수",
     "denominator": "그런 기회가 있는 문항 수", "direction": "higher", "unit": "",
     "noise": "interval", "rubric": "환각·틀린 단정·잘못된 실행을 하지 않은 비율 (가상 값)."},
]
DEMO_UNITS = {"simplicity": "개", "economy": "tok", "speed": "초"}
DEMO_DATASET = {
    "id": "demo", "title": "합성 데모 (가상 값)", "synthetic": True,
    "description": "6종 판정과 빼기 어휘를 보여주는 합성 데이터. 모든 값은 가상이고 실측이 아니다.",
    "axes": DEMO_AXES,
    "reference_fields": [dict({"key": k, "how": "가상 값"},
                              **({"unit": DEMO_UNITS[k]} if k in DEMO_UNITS else {}))
                         for k in radar.KEYS],
    "baseline_id": "S0",
    "cohort": DEMO_COHORT,
}
# (id, 제목, type, kind, no_miss, no_false, 특이사항). 값은 (중심, 반폭). 03 Phase 1R 기대표의 순서.
DEMO_CONFIGS = [
    # 값은 지도에서 서로 떨어져 보이게 벌려 뒀다(우상의 A·R3·K, 원점의 S0·R1·C). 판정과 전선 관계는 03 기대표 그대로다.
    ("S0", "현재 시스템", "baseline", None, (0.70, 0.04), (0.80, 0.03), None),
    ("A", "검색 스킬 추가", "skill", "add", (0.92, 0.02), (0.88, 0.02), None),
    ("B", "공격적 차단 필터", "pipeline", "add", (0.55, 0.04), (0.93, 0.02), None),
    ("C", "소표본 실험 프롬프트", "repo", "add", (0.70, 0.09), (0.83, 0.08), None),
    ("D", "중복 검증 단계", "harness", "add", (0.60, 0.03), (0.72, 0.02), None),
    ("R1", "이중 확인 훅 끄기", "harness", "remove", (0.73, 0.04), (0.78, 0.03), None),
    ("R2", "안전 필터 끄기", "harness", "remove", (0.55, 0.03), (0.72, 0.03), None),
    ("R3", "낡은 재시도 래퍼 끄기", "harness", "remove", (0.80, 0.02), (0.95, 0.02), None),
    ("G", "다른 평가셋에서 잰 구성", "repo", "add", (0.95, 0.01), (0.97, 0.01), "n_units"),
    ("I", "도달 0 메모리 스킬", "skill", "add", (0.70, 0.04), (0.79, 0.03), "reach0"),
]
DEMO_WHEN_PERF, DEMO_WHEN_OPS = "2026-12-08T10:00:00+09:00", "2026-12-01/2026-12-07"


def demo_ref(key: str, value, ci=None, n: int = 200) -> dict:
    """참고 필드 값 한 건 (가상 값)."""
    perf = key in ("accuracy", "stability", "safety", "decisiveness")
    return {"value": value, "ci": ci, "n": n,
            "collected_at": DEMO_WHEN_PERF if perf else DEMO_WHEN_OPS, "source": "가상 값"}


# 참고 필드 (가상 값). S0·R1 은 8축 전부, A 는 accuracy 만 계약에 싣고 economy 는 따로 낸다.
DEMO_REFERENCE = {
    "S0": {"accuracy": demo_ref("accuracy", 0.75, [0.725, 0.775]),
           "stability": demo_ref("stability", 0.88, [0.84, 0.92]),
           "safety": demo_ref("safety", 0.98, [0.95, 1.0], 50),
           "decisiveness": demo_ref("decisiveness", 0.93, [0.90, 0.96], 180),
           "simplicity": demo_ref("simplicity", 42, None, 1),
           "economy": demo_ref("economy", 5200, [5000, 5400], 300),
           "speed": demo_ref("speed", 9.0, [8.6, 9.4], 300),
           "autonomy": demo_ref("autonomy", 0.80, [0.72, 0.88], 40)},
    "R1": {"accuracy": demo_ref("accuracy", 0.755, [0.73, 0.78]),
           "stability": demo_ref("stability", 0.872, [0.83, 0.91]),
           "safety": demo_ref("safety", 0.98, [0.95, 1.0], 50),
           "decisiveness": demo_ref("decisiveness", 0.936, [0.905, 0.965], 180),
           "simplicity": demo_ref("simplicity", 38, None, 1),
           "economy": demo_ref("economy", 4100, [3950, 4250], 300),
           "speed": demo_ref("speed", 7.2, [6.9, 7.5], 300),
           "autonomy": demo_ref("autonomy", 0.80, [0.72, 0.88], 40)},
    "A": {"accuracy": demo_ref("accuracy", 0.90, [0.88, 0.92])},
}
DEMO_REFERENCE_LATER = {
    "contract": store.REF_CONTRACT, "config_id": "A",
    "reference": {"economy": demo_ref("economy", 6900, [6600, 7200], 300)},
}
DEMO_PREDICTED = {
    "config": {"id": "K", "type": "repo", "kind": "add", "title": "example/fast-judge (가상)"},
    "prediction": {
        "ranges": {"no_miss": {"lo": 0.84, "hi": 0.88}, "no_false": {"lo": 0.89, "hi": 0.93}},
        "analysis": {"summary": "합성 데모용 가상 예측이다. LLM을 호출하지 않았다."},
        "model": "seed-synthetic", "intake_sha256": store.input_sha({"seed": "demo/K"}),
    },
}


def demo_measurement(row) -> dict:
    cid, title, ctype, kind, x, y, quirk = row
    values = {}
    for key, cw, n in (("no_miss", x, 120), ("no_false", y, 80)):
        mid, half = cw
        values[key] = {"value": mid, "ci": [round(mid - half, 6), round(mid + half, 6)], "n": n}
    cohort = dict(DEMO_COHORT, n_units=150) if quirk == "n_units" else dict(DEMO_COHORT)
    config = {"id": cid, "type": ctype, "title": title + " (가상)"}
    if kind:
        config["kind"] = kind
    out = {"contract": store.CONTRACT, "config": config, "cohort": cohort, "values": values}
    if quirk == "reach0":
        out["target"] = {"scope": "targeted", "reach": 0}
    elif ctype != "baseline":
        out["target"] = {"scope": "all"}
    if cid in DEMO_REFERENCE:
        out["reference"] = json.loads(json.dumps(DEMO_REFERENCE[cid]))    # 상수를 건드리지 않게 복사
    return out


def seed_demo(st: store.Store, out) -> None:
    st.create_dataset(DEMO_DATASET, "seed")
    for n, row in enumerate(DEMO_CONFIGS, 1):
        res = st.submit("demo", demo_measurement(row), "seed")
        diet = f" diet={res['diet']}" if res["diet"] else ""
        out(f"demo {n:>2} {row[0]:<5} {res['verdict']['verdict']:<14} "
            f"{res['verdict']['reason']}{diet}")
    st.append_predicted("demo", DEMO_PREDICTED, "seed")
    k = next(c for c in st.view("demo")["configs"] if c["id"] == "K")
    out(f"demo 11 K     (예측)         {k['provisional']['label']}")
    ref = st.record_reference("demo", DEMO_REFERENCE_LATER, "seed")
    out(f"demo 참고 필드 {ref['config_id']} keys={ref['keys']} — 판정 없음")


def seed_e4(st: store.Store, out, archive: Path = E4_ARCHIVE) -> None:
    """E4 원장을 02 §6 매핑으로 가져온다. 전부 읽고 검증한 뒤에야 쓴다."""
    raw = archive.read_bytes()
    latest = store.load_mh_archive(raw.decode("utf-8"))
    keep = []
    for cid in sorted(latest):
        why = store.mh_skip_reason(latest[cid])
        if why:
            out(f"e4 건너뜀 {cid}: {why}")
        else:
            keep.append(latest[cid])
    if not keep:
        raise ValueError("가져올 레코드가 없다")
    defn = store.mh_dataset("e4", "E4 인용판정 하네스", keep, archive.name, store.sha256_hex(raw))
    payloads = [store.from_mh_archive(r) for r in keep]
    store.validate_dataset(defn)
    for p in payloads:
        store.validate_measurement(p, defn)
    st.create_dataset(defn, "seed")
    for n, p in enumerate(payloads, 1):
        res = st.submit("e4", p, "seed")
        out(f"e4 {n:>2} {p['config']['id']:<5} {res['verdict']['verdict']:<14} "
            f"{res['verdict']['reason']}")


def front_line(ds: str, view: dict) -> str:
    line = (f"{ds}: configs={len(view['configs'])} baseline={view['dataset']['baseline_id_now']} "
            f"front={view['front']} dominated={view['dominated']}")
    if view["shelf"]:
        line += f" shelf={view['shelf']}"
    if view["predicted"]:
        line += f" predicted={view['predicted']}"
    return line


# ── CLI ──────────────────────────────────────────────────────────────────────
def cmd_serve(a, st, out) -> int:
    httpd = make_server(st.dir, a.port)
    out(f"Pareto Frontier Lab: http://{BIND}:{a.port}/  (Ctrl-C로 종료)")
    sys.stdout.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def cmd_seed(a, st, out) -> int:
    for ds, fn in (("e4", seed_e4), ("demo", seed_demo)):
        if a.only and a.only != ds:
            continue
        if (st.dir / ds).exists():
            out(f"{ds}: 이미 있다 — 건드리지 않는다. 다시 만들려면 사람이 "
                f"{st.dir / ds} 를 옮긴 뒤 seed를 돌린다")
            continue
        try:
            fn(st, out)
        except LabError as e:
            out(f"{ds}: {e.message}")
            return 3 if e.code == "cohort_mixed" else 2
        except (OSError, ValueError) as e:
            out(f"{ds}: 입력 오류 — {type(e).__name__}: {e}")
            return 2
        out(front_line(ds, st.view(ds)))
    return 0


def cmd_submit(a, st, out) -> int:
    try:
        raw = Path(a.file).read_bytes()
        if len(raw) > store.MAX_BODY:
            raise ValueError("파일이 256KB를 넘는다")
        payload = store.loads_strict(raw)
    except (OSError, ValueError) as e:
        out(f"400 입력 오류: {e}")
        return 2
    try:
        res = st.submit(a.dataset, payload, "cli", dry_run=a.dry_run)
    except LabError as e:
        out(f"{e.status} {e.message}")
        return 4 if e.status == 409 else 2
    v = res["verdict"]
    line = f"verdict={v['verdict']}"
    if v["relation"]:
        line += f" baseline={v['baseline_id']} axes={v['relation']['axes']}"
    if res["diet"]:
        line += f" diet={res['diet']}"
    out(line)
    out(f"reason: {v['reason']}")
    out(f"input_sha256={res['input_sha256']} front={res['front']}")
    for w in res["warnings"]:
        out(f"warning: {w}")
    out("dry-run: ledger unchanged" if a.dry_run else f"recorded: seq={res['seq']}")
    return 0


def cmd_reference(a, st, out) -> int:
    try:
        raw = Path(a.file).read_bytes()
        if len(raw) > store.MAX_BODY:
            raise ValueError("파일이 256KB를 넘는다")
        payload = store.loads_strict(raw)
    except (OSError, ValueError) as e:
        out(f"400 입력 오류: {e}")
        return 2
    try:
        res = st.record_reference(a.dataset, payload, "cli", dry_run=a.dry_run)
    except LabError as e:
        out(f"{e.status} {e.message}")
        return 4 if e.status == 409 else 2
    out(f"reference: config={res['config_id']} keys={res['keys']} verdict untouched")
    out("dry-run: ledger unchanged" if a.dry_run else f"recorded: seq={res['seq']}")
    return 0


def cmd_front(a, st, out) -> int:
    try:
        view = st.view(a.dataset)
    except LabError as e:
        out(f"{e.status} {e.message}")
        return 2
    if a.json:
        out(json.dumps({k: view[k] for k in ("front", "dominated", "shelf", "predicted")},
                       ensure_ascii=False))
    else:
        out(front_line(a.dataset, view))
    return 0


def cmd_verify(a, st, out) -> int:
    try:
        _, chain = st.load(a.dataset)
    except LabError as e:
        out(f"{e.status} {e.message}")
        return 1
    if chain["ok"]:
        out(f"{a.dataset}: OK events={chain['events']}")
        return 0
    out(f"{a.dataset}: BROKEN seq={chain['broken_seq']} — {chain['detail']}")
    return 1


def cmd_hash(a, st, out) -> int:
    try:
        out(store.sha256_hex(Path(a.file).read_bytes()))
    except OSError as e:
        out(f"읽을 수 없다: {type(e).__name__}")
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="server.py", description="Pareto Frontier Lab")
    ap.add_argument("--data", default=os.environ.get("PFL_DATA", str(DEFAULT_DATA)),
                    help="원장 디렉터리 (기본 lab/data, 환경변수 PFL_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("serve", help="서버 시작 (127.0.0.1 전용)")
    p.add_argument("--port", type=int, default=int(os.environ.get("PFL_PORT", DEFAULT_PORT)))
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("seed", help="시드 Dataset 생성 (e4, demo)")
    p.add_argument("--only", choices=("e4", "demo"))
    p.set_defaults(fn=cmd_seed)
    p = sub.add_parser("submit", help="측정 결과 JSON 계약 제출")
    p.add_argument("dataset")
    p.add_argument("file")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_submit)
    p = sub.add_parser("reference", help="참고 필드 계약 제출 (판정을 돌리지 않는다)")
    p.add_argument("dataset")
    p.add_argument("file")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_reference)
    p = sub.add_parser("front", help="전선·지배 맵·선반 출력")
    p.add_argument("dataset")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_front)
    p = sub.add_parser("verify", help="원장 해시 사슬 검사")
    p.add_argument("dataset")
    p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("hash", help="파일 sha256")
    p.add_argument("file")
    p.set_defaults(fn=cmd_hash)
    return ap


def main(argv=None, out=print) -> int:
    a = build_parser().parse_args(argv)
    return a.fn(a, store.Store(a.data), out)


if __name__ == "__main__":
    raise SystemExit(main())
