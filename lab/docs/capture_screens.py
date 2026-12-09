#!/usr/bin/env python3
"""문서용 스크린샷을 다시 찍는다. 표준 라이브러리만 쓴다.

    python3 lab/docs/capture_screens.py --data DIR [--port 5290] [--out lab/docs] [--lang ko|en]
                                        [--browser PATH] [--text-dir DIR] [--only 이름,이름]

- DIR 은 비어 있는 임시 폴더여야 한다(lab/data 를 쓰지 않는다). 이 스크립트가 그 안에 시드(e4, demo),
  겨냥셋 예시, lab/docs/cases_summary.json 의 `screens` 에 적힌 사례 Dataset 을 만든다.
- lab 서버는 이 프로세스 안의 스레드로 띄우고 끝나면 닫는다. 브라우저는 설치된 Chrome/Chromium 을
  headless 로 띄워 DevTools 프로토콜로 조종한다(주소창 없이 페이지 영역만 찍는다).
- --text-dir 을 주면 그림마다 화면에 보이는 글자(DOM innerText)를 .txt 로 남긴다.
- --lang en 이면 같은 화면들을 영어 UI(주소의 ?lang=en)로 찍어 `이름.en.png` 로 남긴다. 사례 Dataset 의 이름·설명은
  cases_summary.json 의 `screens[].en` 문자열 짝으로 바꿔 넣는다(수치는 그대로). 한국어와 영어는 DIR 을 따로 준다.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DOCS = Path(__file__).resolve().parent
LAB = DOCS.parent
sys.path.insert(0, str(LAB))
import server  # noqa: E402  (lab/server.py)

BROWSERS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium", "chromium-browser", "chrome",
)

# (파일 이름, 폭, 높이, 배율, 해시 경로, 찍을 요소 선택자 또는 None=보이는 화면, 찍기 전 실행할 JS)
# 레이더 확대 그림: 8각 그림과 범례만 보이게 카드 아래 축별 표는 감춘다(표까지 넣으면 그림이 세로로 두 배가 넘는다).
# 표는 상세 패널 그림(screen-detail-demo, screen-case4-detail)에 보인다. 앱 코드는 그대로.
HIDE_RADAR_TABLE = "document.querySelector('section.radar-card .table-wrap').style.display = 'none'"

SHOTS = (
    ("screen-map-demo", 1280, 860, 1, "#/d/demo", None, ""),
    ("screen-detail-demo", 1280, 930, 1, "#/d/demo/c/R1", None, ""),
    ("screen-ledger-demo", 1280, 860, 1, "#/d/demo/ledger", None, ""),
    ("screen-target-effect", 1280, 1400, 1, "#/d/demo/c/mem-skill-v2", "section.effect", ""),
    ("screen-phone-demo", 390, 844, 2, "#/d/demo", None, ""),
    ("screen-case4-map", 1280, 860, 1, "#/d/case4-memory-injection", None, ""),
    ("screen-case4-detail", 1280, 898, 1, "#/d/case4-memory-injection/c/memory-off", None, ""),
    ("screen-case3-map", 1280, 830, 1, "#/d/case3-rewrite-skill", None, ""),
    ("screen-radar-demo", 1280, 1400, 2, "#/d/demo/c/R1", "section.radar-card", HIDE_RADAR_TABLE),
    ("screen-case4-radar", 1280, 1400, 2, "#/d/case4-memory-injection/c/memory-off", "section.radar-card", HIDE_RADAR_TABLE),
)


# ── DevTools 프로토콜 (웹소켓, 표준 라이브러리) ──────────────────────────────────
class CDP:
    def __init__(self, ws_url: str):
        u = urllib.parse.urlsplit(ws_url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        self.buf = b""
        while b"\r\n\r\n" not in self.buf:
            self.buf += self._more()
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError("웹소켓 연결 실패: " + head[:80].decode("latin-1"))
        self.seq = 0

    def _more(self) -> bytes:
        chunk = self.sock.recv(65536)
        if not chunk:
            raise RuntimeError("브라우저가 연결을 끊었다")
        return chunk

    def _take(self, n: int) -> bytes:
        while len(self.buf) < n:
            self.buf += self._more()
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        n = len(payload)
        head = bytes([0x80 | opcode]) + (bytes([0x80 | n]) if n < 126 else
                                         bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else
                                         bytes([0x80 | 127]) + struct.pack(">Q", n))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _recv(self) -> str:
        data = b""
        while True:
            b0, b1 = self._take(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._take(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._take(8))[0]
            payload = self._take(n)
            op = b0 & 0x0F
            if op == 9:                       # ping
                self._send(10, payload)
                continue
            if op == 8:
                raise RuntimeError("브라우저가 웹소켓을 닫았다")
            data += payload
            if b0 & 0x80:
                return data.decode("utf-8")

    def call(self, method: str, **params):
        self.seq += 1
        self._send(1, json.dumps({"id": self.seq, "method": method, "params": params}).encode())
        while True:
            msg = json.loads(self._recv())
            if msg.get("id") == self.seq:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg["result"]

    def js(self, expr: str):
        res = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in res:
            raise RuntimeError("JS 오류: " + json.dumps(res["exceptionDetails"], ensure_ascii=False)[:300])
        return res["result"].get("value")


def find_browser(arg) -> str:
    for cand in ([arg] if arg else []) + [os.environ.get("PFL_BROWSER")] + list(BROWSERS):
        if not cand:
            continue
        path = cand if os.path.sep in cand else shutil.which(cand)
        if path and os.path.exists(path):
            return path
    raise SystemExit("Chrome/Chromium 을 찾지 못했다. --browser PATH 또는 PFL_BROWSER 로 알려 준다")


def launch(browser: str, profile: str):
    proc = subprocess.Popen([browser, "--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + profile,
                             "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--disable-gpu",
                             "--disable-extensions", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_file = Path(profile) / "DevToolsActivePort"
    for _ in range(200):
        if port_file.exists() and port_file.read_text().strip():
            break
        if proc.poll() is not None:
            raise SystemExit("브라우저가 바로 끝났다")
        time.sleep(0.1)
    else:
        proc.terminate()
        raise SystemExit("브라우저의 DevTools 포트를 읽지 못했다")
    port = int(port_file.read_text().split("\n")[0])
    with urllib.request.urlopen(f"http://localhost:{port}/json/list", timeout=10) as r:
        pages = [t for t in json.load(r) if t.get("type") == "page"]
    return proc, CDP(pages[0]["webSocketDebuggerUrl"])


# ── lab 에 자료 넣기 (제출 경로 그대로) ─────────────────────────────────────────
def post(base: str, path: str, body: dict) -> str:
    req = urllib.request.Request(base + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.load(r)
            v = res.get("verdict")
            return "%d %s" % (r.status, v.get("verdict") if isinstance(v, dict) else "")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        if e.code == 409:                    # 다시 돌렸을 때: 이미 있다
            return "409 이미 있음"
        raise SystemExit(f"POST {path} -> {e.code} {detail[:300]}")


def swap(node, pairs: dict):
    """문자열 값이 pairs 의 키와 같으면 바꾼다 (영어 캡처용 이름·설명). 수와 키는 건드리지 않는다."""
    if isinstance(node, dict):
        return {k: swap(v, pairs) for k, v in node.items()}
    if isinstance(node, list):
        return [swap(v, pairs) for v in node]
    return pairs.get(node, node) if isinstance(node, str) else node


def fill(base: str, data_dir: Path, lang: str = "ko") -> None:
    server.main(["--data", str(data_dir), "seed"], out=lambda s: None)
    ex = LAB / "examples"
    print("demo 겨냥셋:", post(base, "api/datasets/demo/targetsets", json.loads((ex / "targetset.sample.json").read_text("utf-8"))))
    print("demo 겨냥형 후보:", post(base, "api/datasets/demo/measurements", json.loads((ex / "measurement.targeted.json").read_text("utf-8"))))
    screens = json.loads((DOCS / "cases_summary.json").read_text("utf-8"))["screens"]
    for ds in screens:
        if lang == "en":
            ds = swap({k: ds[k] for k in ("dataset", "measurements")}, ds["en"])
        print(ds["dataset"]["id"], "Dataset:", post(base, "api/datasets", ds["dataset"]))
        for m in ds["measurements"]:
            body = dict(m, contract="pfl.measurement/2", cohort=ds["dataset"]["cohort"])
            print("  ", m["config"]["id"], post(base, f"api/datasets/{ds['dataset']['id']}/measurements", body))


WAIT = """new Promise((ok) => { const t0 = Date.now(); (function poll() {
  const app = document.getElementById('app');
  if ((app && app.children.length && !document.querySelector('.loading')) || Date.now() - t0 > 8000) setTimeout(ok, 600);
  else setTimeout(poll, 100); })(); })"""


def shoot(cdp: CDP, base: str, shot, out: Path, text_dir, lang: str = "ko") -> None:
    name, w, h, scale, route, selector, before = shot
    if lang != "ko":
        name, route = f"{name}.{lang}", f"?lang={lang}{route}"
    cdp.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=scale, mobile=w < 600)
    cdp.call("Page.navigate", url="about:blank")
    cdp.call("Page.navigate", url=base + route)
    cdp.js(WAIT)
    if before:
        cdp.js(before)
        time.sleep(0.4)
    clip = {"x": 0, "y": 0, "width": w, "height": h, "scale": 1}
    text_expr = "document.body.innerText"
    if selector:
        sel = json.dumps(selector)
        box = cdp.js(f"(() => {{ const e = document.querySelector({sel}); if (!e) return null; e.scrollIntoView({{block: 'center'}});"
                     " const r = e.getBoundingClientRect(); return [r.left + window.scrollX, r.top + window.scrollY, r.width, r.height]; })()")
        if not box:
            raise SystemExit(f"{name}: 화면에 {selector} 가 없다")
        pad = 12
        clip = {"x": max(0, box[0] - pad), "y": max(0, box[1] - pad), "width": box[2] + 2 * pad, "height": box[3] + 2 * pad, "scale": 1}
        text_expr = f"document.querySelector({sel}).innerText"
        time.sleep(0.3)
    png = base64.b64decode(cdp.call("Page.captureScreenshot", format="png", clip=clip, captureBeyondViewport=bool(selector))["data"])
    (out / (name + ".png")).write_bytes(png)
    print(f"{name}.png {len(png) / 1024:.0f} KB")
    if text_dir:
        (text_dir / (name + ".txt")).write_text(cdp.js(text_expr) or "", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True, help="임시 원장 폴더 (lab/data 를 쓰지 않는다)")
    ap.add_argument("--port", type=int, default=5290)
    ap.add_argument("--out", default=str(DOCS))
    ap.add_argument("--browser")
    ap.add_argument("--text-dir")
    ap.add_argument("--only", help="쉼표로 나눈 그림 이름")
    ap.add_argument("--lang", choices=("ko", "en"), default="ko", help="화면 언어. en 이면 이름.en.png 로 남긴다")
    a = ap.parse_args()
    data_dir = Path(a.data).resolve()
    if data_dir == (LAB / "data").resolve():
        raise SystemExit("lab/data 는 쓰지 않는다. 임시 폴더를 준다")
    data_dir.mkdir(parents=True, exist_ok=True)
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    text_dir = Path(a.text_dir).resolve() if a.text_dir else None
    if text_dir:
        text_dir.mkdir(parents=True, exist_ok=True)
    only = set(a.only.split(",")) if a.only else None
    shots = [s for s in SHOTS if not only or s[0] in only]

    httpd = server.make_server(data_dir, a.port, quiet=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://localhost:{a.port}/"
    profile = tempfile.mkdtemp(prefix="pfl-shot-")
    proc = None
    try:
        fill(base, data_dir, a.lang)
        proc, cdp = launch(find_browser(a.browser), profile)
        cdp.call("Page.enable")
        for shot in shots:
            shoot(cdp, base, shot, out, text_dir, a.lang)
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        httpd.shutdown()
        httpd.server_close()
        shutil.rmtree(profile, ignore_errors=True)
    print(f"그림 {len(shots)}장 -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
