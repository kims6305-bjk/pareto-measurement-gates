#!/usr/bin/env python3
"""문서용 인포그래픽을 다시 만든다. 표준 라이브러리만 쓴다.

    python3 lab/docs/make_figures.py [overview] [cases] [--out lab/docs] [--browser PATH]
                                     [--tests N] [--text-dir DIR]

- overview: overview.template.html → overview.{ko,en,zh-CN}.png
  숫자는 손으로 적지 않는다. 테스트 건수는 lab/tests 를 실제로 돌려 읽고(실패하면 멈춘다. --tests N 을 주면
  돌리지 않고 그 값을 쓴다), 판정 종수와 레이더 축 수는 judge.py·radar.py 에서, 깨끗한 환경 기록은
  overview_facts.json 에서 읽는다.
- cases: cases_summary.template.html + cases_summary.json → cases-summary.{ko,en}.png
- 그림은 설치된 Chrome/Chromium 을 headless 로 띄워 찍는다(capture_screens.py 와 같은 방법).
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DOCS = Path(__file__).resolve().parent
LAB = DOCS.parent
sys.path.insert(0, str(DOCS))
sys.path.insert(0, str(LAB))
import capture_screens as cap  # noqa: E402
import judge  # noqa: E402
import radar  # noqa: E402

SLOT = "@@DATA@@"
WIDTH = 1280
FIGURES = {
    "overview": ("overview.template.html", "overview.{lang}.png", ("ko", "en", "zh-CN")),
    "cases": ("cases_summary.template.html", "cases-summary.{lang}.png", ("ko", "en")),
}


def count_tests() -> int:
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(LAB / "tests"), "-t", str(LAB)],
                       capture_output=True, text=True)
    m = re.search(r"^Ran (\d+) tests", r.stderr, re.M)
    if r.returncode != 0 or not m or int(m.group(1)) == 0:
        raise SystemExit("lab 테스트가 통과하지 않아 그림을 만들지 않는다:\n" + r.stderr[-800:])
    return int(m.group(1))


def overview_data(tests) -> dict:
    facts = json.loads((DOCS / "overview_facts.json").read_text("utf-8"))["freshbox"]
    return {"tests": tests if tests else count_tests(), "verdicts": len(judge.VERDICTS), "radar": len(radar.KEYS),
            "py_a": facts["python"][0], "py_b": facts["python"][1], "seconds": facts["seconds"]}


def cases_data() -> dict:
    data = json.loads((DOCS / "cases_summary.json").read_text("utf-8"))
    return {k: data[k] for k in ("source", "totals", "cases", "weak", "text")}     # screens 는 그림에 쓰지 않는다


def build(template: str, data: dict, tmp: Path) -> Path:
    page = (DOCS / template).read_text("utf-8")
    assert page.count(SLOT) == 1, f"{template}: 자료 자리표시가 정확히 하나여야 한다"
    built = tmp / template.replace(".template", "")
    built.write_text(page.replace(SLOT, json.dumps(data, ensure_ascii=False).replace("</", "<\\/")), encoding="utf-8")
    return built


def render(cdp, page: Path, lang: str, target: Path, text_dir) -> None:
    cdp.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=800, deviceScaleFactor=1, mobile=False)
    cdp.call("Page.navigate", url=page.as_uri() + "?lang=" + lang)
    cdp.js("new Promise((ok) => { const go = () => document.fonts.ready.then(() => setTimeout(ok, 300));"
           " document.readyState === 'complete' ? go() : addEventListener('load', go); })")
    left = cdp.js("document.querySelectorAll('[data-k]:empty').length")
    if left:
        raise SystemExit(f"{target.name}: 비어 있는 문구 자리 {left}개")
    height = cdp.js("Math.ceil(document.body.getBoundingClientRect().height)")
    png = base64.b64decode(cdp.call("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                                    clip={"x": 0, "y": 0, "width": WIDTH, "height": height, "scale": 1})["data"])
    target.write_bytes(png)
    print(f"{target.name} {WIDTH}x{height} {len(png) / 1024:.0f} KB")
    if text_dir:
        (text_dir / (target.stem + ".txt")).write_text(cdp.js("document.body.innerText") or "", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("which", nargs="*", choices=list(FIGURES) + [[]], help="기본은 전부")
    ap.add_argument("--out", default=str(DOCS))
    ap.add_argument("--browser")
    ap.add_argument("--tests", type=int, help="테스트를 돌리지 않고 이 건수를 쓴다")
    ap.add_argument("--text-dir")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    text_dir = Path(a.text_dir).resolve() if a.text_dir else None
    if text_dir:
        text_dir.mkdir(parents=True, exist_ok=True)
    which = a.which or list(FIGURES)
    data = {"overview": (lambda: overview_data(a.tests)), "cases": cases_data}
    tmp = Path(tempfile.mkdtemp(prefix="pfl-fig-"))
    proc = None
    try:
        pages = {}
        for name in which:
            d = data[name]()
            if name == "overview":
                print("개요 그림 숫자:", json.dumps(d, ensure_ascii=False))
            pages[name] = build(FIGURES[name][0], d, tmp)
        proc, cdp = cap.launch(cap.find_browser(a.browser), str(tmp / "profile"))
        cdp.call("Page.enable")
        for name in which:
            _, pattern, langs = FIGURES[name]
            for lang in langs:
                render(cdp, pages[name], lang, out / pattern.format(lang=lang), text_dir)
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
