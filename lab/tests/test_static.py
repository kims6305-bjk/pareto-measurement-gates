"""정적 파일 금지 패턴, 색 토큰 대비, 소스 import 검사 (04 §7.7).

'0건이 정답'인 검사라서 파일을 실제로 읽었는지(바이트 수 > 0)를 함께 단언한다.
"""
import ast
import re
import unittest

from tests import LAB

STATIC = LAB / "static"
FILES = ("index.html", "app.js", "app.css")
ALLOWED_IMPORTS = {
    "__future__", "argparse", "csv", "datetime", "hashlib", "http", "json", "math", "os", "pathlib",
    "random", "re", "sys", "threading", "urllib", "ipaddress", "secrets",
    "judge", "store", "radar", "intake",     # lab 내부 모듈
}
BANNED_MODULES = {"subprocess", "importlib", "pickle", "zipfile", "tarfile", "shutil", "socket",
                  "ctypes", "marshal", "runpy"}
VERDICT_TOKENS = ("--v-adopt", "--v-keep", "--v-reject", "--v-unres", "--v-incomp", "--v-notm")


def read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def luminance(hex_color: str) -> float:
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def tokens(block_re: str) -> dict:
    block = re.search(block_re + r"\s*\{([^}]*)\}", read("app.css")).group(1)
    return dict(re.findall(r"(--[a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})\s*;", block))


class StaticFiles(unittest.TestCase):
    def test_three_files_exist_and_are_not_empty(self):
        self.assertEqual(sorted(p.name for p in STATIC.iterdir()), sorted(FILES))
        sizes = {name: len((STATIC / name).read_bytes()) for name in FILES}
        for name, size in sizes.items():
            self.assertGreater(size, 1000, name)
        print("static files: " + " ".join(f"{k}={v}B" for k, v in sizes.items()), flush=True)

    def test_no_string_to_html_sinks(self):
        """NFR-03 / S4: 문자열을 HTML 로 해석시키는 경로가 없다."""
        banned = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(",
                  "new Function", "DOMParser", "createContextualFragment", "srcdoc", "javascript:")
        checked = 0
        for name in FILES:
            text = read(name)
            self.assertGreater(len(text), 1000)
            for pat in banned:
                self.assertNotIn(pat, text, f"{name}: {pat}")
                checked += 1
        self.assertEqual(checked, len(FILES) * len(banned))
        self.assertGreater(read("app.js").count("textContent"), 3)

    def test_no_inline_script_style_or_handlers(self):
        """CSP script-src 'self'; style-src 'self' 를 지키려면 인라인이 하나도 없어야 한다."""
        html, js = read("index.html"), read("app.js")
        scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.S)
        self.assertEqual(len(scripts), 1)
        self.assertIn('src="static/app.js"', scripts[0][0])
        self.assertEqual(scripts[0][1].strip(), "")
        self.assertNotIn("<style", html)
        for name, text in (("index.html", html), ("app.js", js)):
            self.assertIsNone(re.search(r"\bstyle\s*=", text), name)
            self.assertIsNone(re.search(r"[\s\"']on[a-z]+\s*=\s*[\"']", text), name)
        self.assertNotIn('"style"', js)
        self.assertNotIn("cssText", js)

    def test_no_external_or_absolute_urls(self):
        """SC-08 / FR-24: 외부 URL 0건(SVG 네임스페이스 제외), 절대 경로 URL 0건."""
        urls = []
        for name in FILES:
            urls += re.findall(r"https?://[^\s\"'`)<]+", read(name))
            for pat in (r"(?:href|src|action)\s*=\s*[\"']/", r"fetch\(\s*[\"'`]/", r"[\"'`]/api",
                        r"(?:href|src|action):\s*[\"'`]/", r"url\(\s*[\"']?/", r"@import"):
                self.assertIsNone(re.search(pat, read(name)), f"{name}: {pat}")
        self.assertEqual(urls, ["http://www.w3.org/2000/svg"])
        self.assertGreaterEqual(read("app.js").count('api("api/') + read("app.js").count("api(`api/"), 6)

    def test_browser_does_not_judge(self):
        """P1: app.js 는 지배·전선·판정을 계산하지 않는다 (식별자 표지 검사)."""
        js = read("app.js")
        code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
        code = re.sub(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'", '""', code)
        self.assertGreater(len(code), 5000)
        for ident in ("dominates", "no_worse", "noWorse", "isDominated", "computeFront", "admit"):
            self.assertIsNone(re.search(r"\b" + ident + r"\b", code), ident)
        self.assertNotIn("EPS", code)
        for field in ("live.on_front", "live.dominated_by", "verdict.verdict", "view.stairs",
                      "live.verdict", "live.cell", "live.diet", "live.vs_baseline", "cfg.radar",
                      ".radius_ci", "bubble.economy", "bubble.simplicity", "view.shelf_groups",
                      "baseline_id_now", "is_baseline"):
            self.assertIn(field, js)                       # 서버가 준 값을 읽는다
        for gone in ("is_current", "vs_current", "current_id", "set_current", "unresolved_with",
                     "live.relations", "pfl.measurement/1"):
            self.assertNotIn(gone, js)                     # v1 API 의 필드는 더 없다

    def test_browser_does_not_scale_or_summarise_the_radar(self):
        """04 §7.7: 레이더 눈금(Δ·반지름)과 모양 요약을 app.js 가 계산하지 않는다 (표지 검사)."""
        js = read("app.js")
        code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
        self.assertGreater(len(code), 5000)
        for ident in ("shoelace", "polygonArea", "areaOf", "meanRadius", "perimeter"):
            self.assertNotIn(ident, code)
        self.assertIsNone(re.search(r"function\s+(delta|radius)\b", code))
        self.assertIsNone(re.search(r"\b(const|let|var)\s+(delta|radius)\s*=", code))
        self.assertIsNone(re.search(r"radius\s*(\|\||\?\?)", code))        # 빈 축에 기본값을 넣지 않는다
        self.assertIsNone(re.search(r"1\s*-\s*c\b|/\s*\(1\s*-", code))     # 여지 대비 공식의 흔적
        self.assertIn("a.radius", js)                                      # 서버가 준 반지름만 쓴다
        self.assertIn("card.gain", js)

    def test_js_brackets_and_quotes_balance(self):
        """JS 엔진 없이 하는 구조 검사: 괄호·따옴표·템플릿이 짝이 맞는다. 문법 검증의 대체물은 아니다."""
        src, stack, i, n, prev = read("app.js"), [], 0, 0, ""
        pairs = {")": "(", "]": "[", "}": "{"}
        while i < len(src):
            ch, two = src[i], src[i:i + 2]
            if stack and stack[-1][0] == "`":                # 템플릿 글자 구간
                if ch == "\\":
                    i += 2
                    continue
                if two == "${":
                    stack.append(("${", i))
                    i += 2
                    continue
                if ch == "`":
                    stack.pop()
                    prev = "x"
                i += 1
                continue
            if two == "//":
                i = src.index("\n", i)
                continue
            if two == "/*":
                i = src.index("*/", i) + 2
                continue
            if ch in "\"'" or (ch == "/" and prev in "(,=:[!&|?{};"):   # 문자열 또는 정규식 리터럴
                j = i + 1
                while src[j] != ch:
                    self.assertNotEqual(src[j], "\n", f"줄 안에서 닫히지 않은 리터럴 (offset {i})")
                    j += 2 if src[j] == "\\" else 1
                i, prev = j + 1, "x"
                continue
            if ch == "`":
                stack.append(("`", i))
            elif ch in "([{":
                stack.append((ch, i))
            elif ch in ")]}":
                self.assertTrue(stack, f"남는 닫는 괄호 (offset {i})")
                top, at = stack.pop()
                want = "${" if ch == "}" and top == "${" else pairs[ch]
                self.assertEqual(top, want, f"짝이 안 맞는 괄호: {at} 과 {i} ({src[at:at + 30]!r})")
                n += 1
            if not ch.isspace():
                prev = ch
            i += 1
        self.assertEqual(stack, [])
        self.assertGreater(n, 1500)

    def test_map_resize_observer_is_single_and_disconnected(self):
        """회귀: Dataset 을 옮긴 뒤 옛 지도의 ResizeObserver 가 옛 view 로 다시 그리며 죽었다.

        감시는 모듈 변수 하나에만 담기고, render()·renderMap() 이 시작할 때 끊겨야 한다.
        """
        js = read("app.js")
        self.assertEqual(len(re.findall(r"new ResizeObserver\(", js)), 1)
        self.assertEqual(len(re.findall(r"mapObserver = new ResizeObserver\(", js)), 1)
        self.assertEqual(js.count("mapObserver.disconnect()"), 1)
        self.assertEqual(js.count("mapObserver.observe(wrap)"), 1)
        for opener in ("function renderMap() {", "async function render() {"):
            start = js.index(opener)
            head = js[start:start + 200]
            self.assertIn("stopMapObserver();", head, opener)
        body = js[js.index("function renderMap() {"):js.index("// ── 상세 패널")]
        self.assertLess(body.index("stopMapObserver();"), body.index("new ResizeObserver("))

    def test_document_basics(self):
        html = read("index.html")
        self.assertIn('<html lang="ko" data-theme="dark">', html)
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', html)
        self.assertNotIn("user-scalable", html)
        self.assertIn('aria-live="polite"', html)
        self.assertIn("prefers-reduced-motion", read("app.css"))
        self.assertIn("prefers-reduced-motion", read("app.js"))

    def test_token_contrast(self):
        """04 §4.6: 판정 색 × 바탕 3개 ≥ 4.5, 배너 글자 조합 ≥ 4.5 (WCAG 상대 휘도)."""
        themes = {"dark": tokens(r":root"), "light": tokens(r'\[data-theme="light"\]')}
        checked, lowest = 0, 99.0
        for name, t in themes.items():
            for v in VERDICT_TOKENS:
                for bg in ("--bg", "--surface", "--raised"):
                    ratio = contrast(t[v], t[bg])
                    self.assertGreaterEqual(ratio, 4.5, f"{name} {v} on {bg}: {ratio:.2f}")
                    lowest, checked = min(lowest, ratio), checked + 1
                ratio = contrast(t["--on-verdict"], t[v])
                self.assertGreaterEqual(ratio, 4.5, f"{name} banner text on {v}: {ratio:.2f}")
                lowest, checked = min(lowest, ratio), checked + 1
            for bg in ("--bg", "--surface", "--raised"):
                self.assertGreaterEqual(contrast(t["--ink"], t[bg]), 12)
                self.assertGreaterEqual(contrast(t["--ink-2"], t[bg]), 4.5)   # CI 의 text-muted #5C6675 (AA)
                checked += 2
            self.assertGreaterEqual(contrast(t["--on-accent"], t["--accent"]), 4.5)
            self.assertGreaterEqual(contrast(t["--focus"], t["--surface"]), 3.0)
            checked += 2
        self.assertEqual(checked, 2 * (6 * 4 + 6 + 2))
        print(f"token contrast: pairs={checked} lowest={lowest:.2f}", flush=True)


class MapPolish(unittest.TestCase):
    """Chrome 검수(2026-12-08)에서 나온 지도 화면 회귀. 정적 검사라 배치 결과 자체는 못 본다."""

    def rule(self, selector: str) -> str:
        m = re.search(r"^" + re.escape(selector) + r"\s*\{([^}]*)\}", read("app.css"), re.M)
        self.assertIsNotNone(m, selector)
        return m.group(1)

    def phone_css(self) -> str:
        css = read("app.css")
        start = css.index("@media (max-width: 699px)")
        return css[start:css.index("@media (prefers-reduced-motion", start)]

    def test_labels_avoid_collisions_and_stay_inside_plot(self):
        js = read("app.js")
        self.assertEqual(js.count("function placeLabels("), 1)
        self.assertEqual(js.count("placeLabels(wanted, [L, T, R, B], blocked)"), 1)
        body = js[js.index("function placeLabels("):js.index("function drawMap(")]
        self.assertIn("boxesHit(box, b)", body)                # 표식·먼저 놓인 이름표와의 충돌 검사
        self.assertIn("right - 2 - w", body)                   # 플롯 안으로 당김
        self.assertIn("bottom - 2 - tall", body)
        self.assertGreaterEqual(len(re.findall(r"\[it\.x [+-] ", body)), 8)   # 8방향 후보
        self.assertNotIn("continue", body)                     # 겹친다고 이름표를 숨기지 않는다
        self.assertIn('class: "leader"', js)
        self.assertIn(".labels .leader", read("app.css"))
        self.assertFalse('class: "badge"' in js)               # '추정'은 이름표에 합쳐 같이 배치한다
        self.assertIn('c.id + tr(" · 추정")', js)

    def test_scale_pads_in_pixels(self):
        """좁은 화면에서 8% 여백이 몇 px 밖에 안 돼 고리·예측 박스 이름표가 테두리에 잘렸다."""
        js = read("app.js")
        pad = int(re.search(r"const MAP_PAD_PX = (\d+);", js).group(1))
        self.assertGreaterEqual(pad, 24)                       # 고리 반지름 12 + 이름표 자리
        body = js[js.index("function makeScale("):js.index("// ── 이름표 배치")]
        self.assertIn("MAP_PAD_PX / (plotPx - 2 * MAP_PAD_PX)", body)
        self.assertIn("ghost(c, axis.key)", body)              # 예측 범위·옛 예측 박스도 도메인에 든다
        self.assertIn("Math.floor(plotPx / tickGapPx)", body)  # 눈금 수는 폭에 맞춘다

    def test_phone_has_no_floating_button_over_the_map(self):
        for name in FILES:
            self.assertIsNone(re.search(r"\bfab\b", read(name)), name)
        self.assertIn("sheet-add", read("app.js"))
        phone = self.phone_css()
        self.assertIn(".sheet-add { display: inline-flex", phone)
        self.assertGreaterEqual(phone.count("env(safe-area-inset-bottom, 0px)"), 4)
        app_rule = re.search(r"#app \{ padding: ([^}]*)\}", phone).group(1)
        self.assertIn("calc(72px + 2rem + env(safe-area-inset-bottom, 0px))", app_rule)
        self.assertIn("scroll-padding-bottom", phone)
        self.assertNotIn("position: fixed; right:", phone)

    def test_axis_and_meta_text_is_readable(self):
        """축 제목·눈금·메타 글씨: 14px 이상, 두 테마 모두 4.5:1 이상인 토큰만 쓴다."""
        themes = {"dark": tokens(r":root"), "light": tokens(r'\[data-theme="light"\]')}
        checked = 0
        for selector in (".map .tick", ".map .axis-title", ".map .empty"):
            rule = self.rule(selector)
            self.assertGreaterEqual(int(re.search(r"font-size: (\d+)px", rule).group(1)), 14, selector)
            token = re.search(r"fill: var\((--[a-z0-9-]+)\)", rule).group(1)
            self.assertIn(token, ("--ink", "--ink-2"), selector)
            for name, t in themes.items():
                self.assertGreaterEqual(contrast(t[token], t["--surface"]), 4.5, (selector, name))
                checked += 1
        for selector in (".cohort", ".dim"):
            rule = self.rule(selector)
            self.assertGreaterEqual(float(re.search(r"font-size: ([\d.]+)rem", rule).group(1)), 0.9375)
            token = re.search(r"color: var\((--[a-z0-9-]+)\)", rule).group(1)
            for name, t in themes.items():
                for bg in ("--bg", "--surface", "--raised"):
                    self.assertGreaterEqual(contrast(t[token], t[bg]), 4.5, (selector, name, bg))
                    checked += 1
        self.assertEqual(checked, 3 * 2 + 2 * 2 * 3)
        js = read("app.js")
        self.assertIn("const narrow = W < 520;", js)           # 좁으면 y축 제목을 돌리지 않는다
        narrow_title = re.search(r"narrow\s*\?\s*sv\(\"text\", \{([^}]*)\}\)\s*:\s*sv\(\"text\", \{([^}]*)\}\)", js)
        self.assertIsNotNone(narrow_title)
        self.assertNotIn("rotate", narrow_title.group(1))
        self.assertIn("rotate(-90", narrow_title.group(2))


class V2Screens(unittest.TestCase):
    """Phase 1R 화면 (04 §4.2~4.8). 정적 검사라 실제 그림은 못 본다. 03 V1R-10 은 사람이 본다."""

    def rule(self, selector: str) -> str:
        m = re.search(r"^" + re.escape(selector) + r"\s*\{([^}]*)\}", read("app.css"), re.M)
        self.assertIsNotNone(m, selector)
        return m.group(1)

    def test_quadrant_map(self):
        js = read("app.js")
        self.assertIn('class: "quad q-adopt"', js)             # 우상 = 채택
        self.assertIn('class: "quad q-reject"', js)            # 좌하 = 탈락
        for corner in ('"채택"', '"탈락"', '"상충(보존)"'):
            self.assertIn(corner, js)                          # 뜻은 색이 아니라 글자가 전한다
        self.assertIn("base.values[ax.key].ci", js)            # 십자는 선이 아니라 기준선의 CI 띠다
        self.assertIn("base.values[ay.key].ci", js)
        self.assertIn('class: "band-fill"', js)
        self.assertIn('class: "crosshair"', js)
        self.assertIn("if (c.is_baseline) continue;", js)      # 기준선의 CI 는 띠로만 그린다
        self.assertIn("stairs: false", js)                     # 전선 계단은 기본 꺼짐
        self.assertIn("if (S.stairs && stair.length)", js)
        self.assertNotIn("axis-pick", js)                      # 판정 축은 2개 고정이라 축 선택이 없다
        self.assertNotIn("축 반전", js)
        self.assertIn("vs_base", js)                           # 버블 크기 = 건당 토큰 (서버 값)
        for cls in (".mk.parts-less .shape:not(.open)", ".mk.parts-more .shape:not(.open)"):
            self.assertIn("stroke-width", self.rule(cls))      # 테두리 = 부품 수

    def test_chrome_review_regressions(self):
        """Chrome 검수(Phase 1R)에서 나온 3건. 정적 표지 검사라 실제 배치는 사람이 다시 본다."""
        js, css = read("app.js"), read("app.css")
        # 1 눈금 0 이 +6.939e-18 로 찍혔다: 눈금을 0 으로 맞추고, 포맷은 지수 표기를 내지 않는다
        ticks = js[js.index("function niceTicks("):js.index("const MAP_PAD_PX")]
        self.assertIn("Math.abs(v) < 1e-12 ? 0 :", ticks)
        fmt = js[js.index("function fmt("):js.index("const enc =")]
        self.assertIn('if (Math.abs(v) < 1e-12) return "0";', fmt)
        self.assertIn('if (!s.includes("e")) return s;', fmt)
        self.assertIn("toFixed(", fmt)                          # 지수 표기가 나오면 고정 소수로 바꾼다
        self.assertIn('s !== "0" ? "+" + s : s', fmt)           # 0 에 부호를 붙이지 않는다
        self.assertNotIn("toExponential", js)
        # 2 돌려 세운 Y축 제목이 긴 눈금 글자(+0.05)와 겹쳤다: 왼쪽 여백을 눈금 글자 폭에서 구한다
        self.assertIn("const tickW = Math.max(...Y.ticks.map((t) => textWidth(signed(t))));", js)
        self.assertIn("if (!narrow) L = Math.max(58, tickW + 34);", js)
        self.assertLess(js.index("const tickW ="), js.index("const X = makeScale(view, ax, L, R, 70);"))
        # 3 레이더 표의 행 머리와 구성 표의 id·판정 칸이 글자 단위로 끊겼다
        self.assertIn("nowrap", self.rule('.radar-table th[scope="row"]'))
        self.assertIn("nowrap", self.rule('.configs th[scope="row"], .configs .col-verdict'))
        self.assertIn("white-space: nowrap", self.rule(".rowbtn"))
        self.assertIn('"data-label": tr("판정"), class: "col-verdict v-"', js)   # CSS 는 언어와 무관한 class 로 고른다
        self.assertIn(".table-wrap { overflow-x: auto; }", css)  # 넘치면 표 안에서만 가로로 넘긴다

    def test_design_round_three(self):
        """시각 품질 3라운드의 회귀 검사."""
        js, css, html = read("app.js"), read("app.css"), read("index.html")
        # 1 범례 둘째 줄: 표식에 덧붙는 부호의 칩은 지도에 실제로 나온 것만 (칩마다 데이터 조건이 붙는다)
        legend = js[js.index("function legend("):js.index("function configTable(")]
        marks = re.findall(r"^  if \((.+?)\) mark\(\"([a-z]+)\", tr\(\"([^\"]+)\"\)\);$", legend, re.M)
        self.assertEqual([kind for _, kind, _ in marks], ["unknown", "minus", "ring", "faded", "band", "errbar"])
        self.assertEqual(legend.count("mark(\""), len(marks))  # 조건 없는 칩이 없다
        for cond, kind, _ in marks:
            self.assertTrue(cond.startswith("shown.some(") or cond == "view.baseline", kind)
        self.assertIn('class: "legend-marks"', legend)
        self.assertIn(".legend-marks li", css)
        for kind in ("unknown", "minus", "ring", "faded", "band", "errbar"):
            self.assertIn(f'kind === "{kind}"', js)            # 칩마다 작은 그림이 있다
        # 2 지도 이름표에 '−' 접두가 없다 (음수처럼 읽힌다). 빼기는 표식 안 가로줄과 범례가 말한다
        wanted = js[js.index("const wanted = "):js.index("for (const lb of placeLabels(")]
        self.assertNotIn("−", wanted.split("text:")[1])
        self.assertIn('text: c.status === "predicted" ? (narrow ? c.id : c.id + tr(" · 추정")) : c.id + (', wanted)
        self.assertIn('class: "minus"', js)
        # 3 좁은 화면도 id 이름표를 보이고 겹치는 것만 숨긴다. 표식의 히트 영역은 반지름 24px 이상
        self.assertIn("if (narrow && lb.clash && lb.id !== base.id && !(sel && sel.id === lb.id)) continue;", js)
        self.assertIn('c.live.verdict === "ADOPT" ? 2 : c.live && c.live.verdict === "UNRESOLVED" ? 3 : 4', js)
        self.assertIn('sv("circle", { class: "hit", r: Math.max(24, r * 1.25 + 6) })', js)
        self.assertIn("fill: transparent", self.rule(".mk .hit"))
        # 4 이름표 비용에 남의 오차막대 위에 앉는 경우가 들어 있다. 비선택 오차막대는 옅다
        body = js[js.index("function placeLabels("):js.index("function drawMap(")]
        self.assertIn("onBars * 30", body)
        self.assertIn("barsHit(box, o.bars)", body)
        self.assertLessEqual(float(re.search(r"opacity: ([\d.]+)", self.rule(".ci line")).group(1)), 0.35)
        # 5 "(가상)" 접미사는 화면 표시에서만 뗀다: 있으면 떼고, 없으면 그대로
        pattern = re.search(r"const SYNTH_SUFFIX = /(.+)/;", js).group(1)
        strip = lambda text: re.sub(pattern, "", text)
        self.assertEqual(strip("검색 스킬 추가 (가상)"), "검색 스킬 추가")
        self.assertEqual(strip("합성 데모 (가상 값)"), "합성 데모")
        self.assertEqual(strip("c302 · JUDGE.def_supported"), "c302 · JUDGE.def_supported")
        self.assertEqual(strip("(가상) 이라는 낱말이 중간에 있는 제목"), "(가상) 이라는 낱말이 중간에 있는 제목")
        self.assertGreaterEqual(js.count("plain("), 8)
        for raw in ("text: d.title }", "text: c.title }", "text: view.dataset.title }", '+ ds.title }'):
            self.assertNotIn(raw, js)
        # 6 선택된 후보의 CI 상자는 옅게 채우고 테두리만 또렷하게
        box = self.rule(".ci .box")
        self.assertLessEqual(float(re.search(r"fill-opacity: ([\d.]+)", box).group(1)), 0.08)
        self.assertGreaterEqual(float(re.search(r"stroke-opacity: ([\d.]+)", box).group(1)), 0.8)
        # 7 구간 막대에 숫자 눈금과 '겹침' 글자
        lane = js[js.index("function lane("):js.index("function decisionForm(")]
        self.assertIn('class: "lane-tick"', lane)
        self.assertIn('text: tr("겹침")', lane)
        # 8 머리 띠의 select 는 버튼과 같은 틀(네이티브 동작 유지, 화살표는 선 아이콘)
        self.assertIn("appearance: none", self.rule(".ds-pick select"))
        self.assertIn('<select id="ds-select"></select>', html)
        self.assertIn('<path d="M6 9l6 6 6-6"/>', html)
        self.assertNotEqual(tokens(r":root")["--btn"], "#E8ECF4")   # 다크의 주 버튼은 앰버 유지

    def test_design_round_four(self):
        """4라운드(지도 밖 화면, 3축 뷰)의 회귀 검사."""
        js, css = read("app.js"), read("app.css")
        code = js[:js.index("// ── 영어 사전")]              # 사전(파일 끝)의 키는 세지 않는다
        # 7 버그: Y 축(헛잡지 않기) 입력에 X 축의 예시가 나왔다. 예시는 축마다 다르고 셋째 축은 비어 있다
        examples = dict(re.findall(r'^    ([xyz]): \[(.*)\],$', js, re.M))
        self.assertEqual(sorted(examples), ["x", "y", "z"])
        self.assertIn('tr("예: 해낸 과제 수"), tr("예: 해야 할 과제 수")', examples["x"])
        self.assertIn('tr("예: 안 한 문항 수"), tr("예: 기회 문항 수")', examples["y"])
        self.assertNotIn("해낸 과제 수", examples["y"])
        self.assertEqual(examples["z"], '"", "", "", ""')
        self.assertIn("reachField.hidden = scope.value !== \"targeted\"", js)   # 전체 적용이면 reach 숨김
        self.assertIn("rows[i - 1].at.slice(0, 19)", js)                      # 같은 초면 흐리게
        self.assertIn("구간이 겹치는 축이 있으면 지배가 아닙니다", js)
        self.assertIn('cfg.status === "predicted") : null; }));', js)   # 예측 구간은 추정 표기
        self.assertIn(".lane .mine.est line { stroke-dasharray", css)
        self.assertEqual(code.count("해낸 과제 수"), 1)            # 공통 틀에 박힌 예시가 없다
        self.assertIn('tr("Y — 헛잡지 않기"), tr("하지 말아야 할 행동을 안 한 문항 ÷ 그런 기회가 있는 문항. 0~1 비율, 높을수록 좋음, CI 필수."), AXIS_EXAMPLES.y)', js)
        self.assertIn("AXIS_EXAMPLES.x)", js)
        self.assertIn("AXIS_EXAMPLES.z)", js)
        # 12 버그: 3축 Dataset 의 요약이 2축 문구(우상·좌하, 사분면)였다
        place = js[js.index("const PLACE = {"):js.index("function summaryPanel(")]
        two, three = re.findall(r"^  ([23]): \{(.*)\},$", place, re.M)
        self.assertEqual((two[0], three[0]), ("2", "3"))
        for word in ("채택(세 축 모두 우세)", "탈락(세 축 모두 열세)", "상충(우열이 엇갈림)", "판정은 세 축 전체 기준입니다."):
            self.assertIn(word, three[1])
        for word in ("우상", "좌하", "사분면"):
            self.assertNotIn(word, three[1])
            self.assertIn(word, two[1])
        panel = js[js.index("function summaryPanel("):js.index("function sheetHead(")]
        self.assertIn("three = view.dataset.axes.length === 3 ? 3 : 2", panel)
        self.assertEqual(panel.count("PLACE[three]"), 4)
        self.assertNotIn("좌하", panel)
        # 13·15 투영: 안 보이는 축 때문에 판정이 다른 표식의 딱지, 이유 한 줄, 포개진 표식 비켜 놓기
        self.assertIn('class: "off-axis"', js)
        self.assertIn("function whyText(c, view)", js)
        self.assertIn("에서 기준선보다 못해 상충입니다.", js)
        self.assertIn("if (k) pos.set(c.id, [p[0] + 12 * k, p[1] - 12 * k]);", js)
        self.assertIn('"상충·미결의 이유"', js)
        # 14 8칸 두 층이 같은 격자 틀, 캡션은 그림 묶음 위 한 번
        self.assertEqual(js.count('class: "oct-grid"'), 1)
        self.assertIn("grid-template-columns: 9rem minmax(0, 1fr) minmax(0, 1fr)", self.rule(".oct-grid"))
        self.assertEqual(code.count("두 축만 본 투영입니다"), 1)
        self.assertIn("Math.max(300, Math.floor((width - 24) / 3))", js)   # 투영을 제 폭으로 그려 눈금이 작아지지 않는다
        # 1~6·8~10 폼: 섹션 머리, 도움말은 입력 아래, 숫자 묶음, 펼침 화살표, 붙어 다니는 액션 바, 명령 복사
        self.assertIn("float: left", self.rule("legend"))
        self.assertIn("display: block", self.rule(".field small"))
        self.assertIn("align-items: start", self.rule(".axis-row"))
        self.assertIn("repeat(4, minmax(0, 8.5rem))", self.rule(".axis-row.vals"))
        self.assertIn("rotate(-45deg)", self.rule("summary::before"))
        self.assertIn("rotate(45deg)", self.rule("details[open] > summary::before"))
        self.assertIn("position: sticky", self.rule(".actions"))
        self.assertEqual(js.count('class: "btn-row actions"'), 5)   # 측정 제출, 겨냥셋(P3), 새 Dataset, 후보 투입, LLM 설정
        self.assertEqual(js.count('cli("python3 lab/server.py hash FILE"'), 2)
        self.assertIn("function checkRow(r, ratio)", js)
        self.assertIn('inputmode: "decimal", class: "short"', js)
        self.assertIn('r.more = h("div", { class: "ref-more", hidden: true }', js)
        self.assertIn("cursor: not-allowed", self.rule(".btn.off, .btn.primary.off"))
        self.assertIn('node.setAttribute("aria-disabled"', js)
        # 11 원장은 표 그리드. 해시는 작은 글자, 사슬은 이전 → 이 줄
        self.assertIn('["#", tr("시각 (KST)"), tr("종류"), tr("구성"), tr("판정"), tr("사슬 (이전 → 이 줄)"), tr("입력 해시")]', js)
        self.assertIn('"원장 내려받기 (JSONL)"', js)
        self.assertIn("min-height: 28px", self.rule(".hash"))
        self.assertNotIn('class: "timeline"', js)

    def test_phase_two_screens(self):
        """Phase 2: 후보 투입·LLM 설정 화면. 키는 화면에 돌아오지 않고, 원격 전송 확인은 서버 값만 따른다."""
        js = read("app.js")
        self.assertIn('if (p[0] === "settings") return { page: "settings" };', js)
        self.assertIn('if (p[2] === "intake") return { page: "intake", ds: p[1] };', js)
        settings = js[js.index("async function renderSettings("):js.index("// ── 기준 정의 화면")]
        self.assertGreater(len(settings), 2000)
        # 키 입력 칸은 password 이고 값을 채우지 않는다. 서버가 준 가린 꼴만 placeholder 로 보인다
        self.assertIn('const key = h("input", { type: "password", maxlength: 400, autocomplete: "off", placeholder: s.key_set ? tr("저장됨 ") + s.key_masked', settings)
        self.assertIsNone(re.search(r"\bs\.api_key|value: s\.key", js))   # 응답에서 키를 읽는 곳이 없다
        self.assertEqual(js.count("localStorage"), 4)              # 테마와 화면 언어뿐이다. 키·설정을 브라우저에 두지 않는다
        self.assertEqual(sorted(set(re.findall(r'Item\("(pfl-[a-z]+)"', js))), ["pfl-lang", "pfl-theme"])
        self.assertNotIn("sessionStorage", js)
        # 원격 전송 확인: 체크는 서버가 확인됐다고 한 때만 켜져 있다 (기본값 거부)
        self.assertIn('confirm = h("input", { type: "checkbox", checked: s.remote_confirmed })', settings)
        self.assertIn("confirm_remote: confirm.checked", settings)
        intake = js[js.index("async function renderIntake("):js.index("// ── LLM 설정 화면")]
        self.assertIn("llm.remote && !llm.remote_confirmed", intake)
        self.assertIn("if (busy || blocked) return;", intake)
        self.assertIn("pv.examples.github", intake)                # 주소 예시도 서버가 준다 (정적 파일에 외부 URL 0건)
        self.assertIn("api(`api/jobs/${enc(id)}`)", intake)
        self.assertIn("if (!form.isConnected) return null;", intake)   # 화면을 떠나면 그만 묻는다
        self.assertIn("kind: kind.value", intake)
        # 예측 분석 카드는 서버가 준 글을 글자로만 넣고, 판정어를 만들지 않는다
        card = js[js.index("function analysisCard("):js.index("// ── 원장 화면")]
        self.assertIn("모델 자기 평가", card)
        self.assertIn("참고 필드(레이더)는 예측하지 않습니다.", card)
        for word in ("VERDICT", "live.", "verdictOf"):
            self.assertNotIn(word, card)

    def test_agent_estimate_guide_and_key_drop_notice(self):
        """에이전트 직접 추정 안내(투입 화면)와 원격 주소 변경 시 키 삭제 안내(설정 화면)."""
        js = read("app.js")
        intake = js[js.index("async function renderIntake("):js.index("// ── LLM 설정 화면")]
        self.assertIn("new URL(`api/datasets/${enc(S.ds)}/estimates`, document.baseURI).href", intake)
        self.assertIn('"GET " + estimates + "/brief"', intake)     # 두 경로를 그 Dataset id 로 채워 보인다
        self.assertIn('"POST " + estimates', intake)
        self.assertIn("기본값이 없으니", intake)                    # 추정 모델은 사용자의 에이전트 모델
        self.assertIn('open: !llm.configured', intake)             # LLM 미설정이면 펼쳐서 보인다
        blocked = intake[intake.index("const blocked = !llm.configured ?"):intake.index(": llm.remote &&")]
        self.assertIn("에이전트로 직접 추정 넣기", blocked)          # 막힌 문구에 대안이 함께 나온다
        self.assertEqual(intake.count("에이전트로 직접 추정 넣기"), 2)
        self.assertIn('(e.actor === "agent" ? tr("에이전트") : e.actor)', js)
        settings = js[js.index("async function renderSettings("):js.index("// ── 기준 정의 화면")]
        self.assertIn("이 기기 밖의 다른 주소로 바꾸면 저장된 키는 지워지니, 그 주소용 키를 아래에 같이 적으세요.", settings)
        self.assertIn('s.sources.api_key === "file" && !saved.key_set && !("api_key" in body)', settings)

    def test_octant_view_is_only_for_three_axes(self):
        js = read("app.js")
        self.assertIn("three ? octantView(view, w) : drawMap(view, w, axes[0], axes[1], false)", js)
        self.assertEqual(js.count("octantView("), 2)           # 정의 1 + 호출 1
        self.assertIn("three = axes.length === 3", js)         # 2축 Dataset 은 이 경로에 들어가지 않는다

    def test_radar_card(self):
        js, css = read("app.js"), read("app.css")
        wheel = re.search(r"const WHEEL = \[([^\]]*)\];", js).group(1)
        self.assertEqual(re.findall(r'"([a-z]+)"', wheel),
                         ["accuracy", "stability", "safety", "decisiveness",          # 위 반원 성능 4
                          "autonomy", "speed", "economy", "simplicity"])             # 아래 반원 운영 4
        degs = dict(re.findall(r'(\w+): \{ name: tr\("[^"]+"\), deg: (-?[\d.]+) \}', js))
        self.assertEqual(len(degs), 8)
        self.assertTrue(all(float(degs[k]) > 0 for k in ("accuracy", "stability", "safety", "decisiveness")))
        self.assertTrue(all(float(degs[k]) < 0 for k in ("autonomy", "speed", "economy", "simplicity")))
        self.assertIn('class: "radar-base", cx, cy, r: U', js)                        # 기준원 = 반지름 1
        self.assertIn('"미측정"', js)
        self.assertIn('if (a.state !== "measured") return;', js)                      # 빈 축은 그리지 않는다
        self.assertIn('if (b.state === "measured")', js)                              # 빈 축에서 선이 끊긴다
        self.assertNotIn('"polygon", { class: "radar-cand"', js)                      # 다각형을 채우지 않는다
        self.assertNotIn("fill", self.rule(".radar-cand"))
        for token in ("--v-adopt", "--v-reject", "--v-keep", "--v-unres"):            # 판정 색을 쓰지 않는다
            self.assertNotIn(token, self.rule(".radar-cand"))
            self.assertNotIn(token, self.rule(".radar-dot"))
        self.assertIn("stroke-dasharray", self.rule(".radar .spoke.missing"))         # 색이 아니라 점선으로
        self.assertIn("면적과 모양은 판정이 아닙니다", js)
        self.assertIn('id: "radar-table"', js)                                        # 그림의 대체 표
        self.assertIn('data-skip="radar-table"', read("index.html"))
        self.assertIn("--radar-base: var(--ink-2);", css)
        self.assertIn("--radar-cand: var(--accent);", css)
        for name, t in (("dark", tokens(r":root")), ("light", tokens(r'\[data-theme="light"\]'))):
            for token in ("--ink-2", "--accent"):                                     # 그래픽 요소 3:1
                for bg in ("--bg", "--surface", "--raised"):
                    self.assertGreaterEqual(contrast(t[token], t[bg]), 3.0, (name, token, bg))

    def test_synthetic_values_are_badged(self):
        js, html = read("app.js"), read("index.html")
        """배지는 두 곳에만 둔다: 모든 화면 위에 뜨는 상단 띠(index.html)와 레이더 카드."""
        self.assertIn('const SYNTH = tr("가상 값");', js)
        self.assertIn('<div id="synthetic" class="strip" hidden><span class="synth-badge">가상 값</span>', html)
        self.assertIn('$("synthetic").hidden = !(S.view && S.view.dataset.synthetic);', js)
        card = js[js.index("function radarCard("):js.index("function lane(")]
        self.assertEqual(card.count("synthBadge(view)"), 2)    # 레이더 카드의 두 모양(펼친 카드, 접힌 한 줄)
        self.assertEqual(js.count("synthBadge(view)"), 2)      # 그 밖의 화면에서는 반복하지 않는다
        self.assertIn(".synth-badge", read("app.css"))

    def test_design_round(self):
        """시각 품질 라운드(Yooseong CI)의 회귀 검사."""
        import judge
        js, css, html = read("app.js"), read("app.css"), read("index.html")
        # 조사 선택: 받침 있음 / 없음 (한글, 숫자, 영문)
        self.assertEqual((judge.josa("기준선", "을", "를"), judge.josa("후보", "을", "를")), ("을", "를"))
        self.assertEqual((judge.josa("S0", "과", "와"), judge.josa("c302", "과", "와")), ("과", "와"))
        self.assertEqual((judge.josa("R3", "이", "가"), judge.josa("A", "이", "가")), ("이", "가"))
        v = judge.admit({"cohort": {"eval_set_sha256": "ab" * 32, "n_units": 1, "n_runs": 1, "fixed": {}},
                         "values": {"x": {"value": .5, "ci": [.4, .6]}}, "target": {"scope": "all"}},
                        {"axes": [{"key": "x", "name": "놓치지 않기", "direction": "higher", "noise": "interval"}],
                         "cohort": {"eval_set_sha256": "ab" * 32, "n_units": 1, "n_runs": 1, "fixed": {}}},
                        {"x": {"value": .5, "ci": [.45, .65]}}, "S0")
        self.assertIn("기준선 S0과 CI가 걸쳐 겹친다 (놓치지 않기)", v["reason"])   # 조사 해결 + 축 화면 이름
        self.assertNotIn("(과)", v["reason"])
        self.assertNotIn("(를)", (LAB / "judge.py").read_text(encoding="utf-8"))
        body = js[js.index("function josa("):js.index("const nameOf")]
        self.assertIn("% 28 ? withBatchim : without", body)    # app.js 의 같은 규칙
        self.assertIn('"013678"', body)
        for unresolved in ("이(가)", "을(를)", "와(과)"):
            self.assertNotIn(unresolved, js)
        # 이모지·글리프 아이콘이 없다. 아이콘은 선 SVG 다
        for name, text in (("app.js", js), ("index.html", html), ("app.css", css)):
            self.assertIsNone(re.search("[☾☀◣✕✓✗⚑◎⊕←★☀-⛿✀-➿\U0001F300-\U0001FAFF]", text), name)
        self.assertGreaterEqual(html.count('<svg class="ico'), 3)
        self.assertIn("stroke: currentColor", self.rule(".ico"))
        self.assertIn("const ICONS = {", js)
        # CI 토큰: 라이트의 앰버·웜 페이퍼·잉크, 다크의 밤하늘 네이비
        light, dark = tokens(r'\[data-theme="light"\]'), tokens(r":root")
        self.assertEqual((light["--accent"], light["--bg"], light["--line"], light["--ink"], light["--ink-2"]),
                         ("#B84A10", "#FAF9F6", "#E4E1D8", "#1C2430", "#5C6675"))
        self.assertEqual((light["--btn"], light["--v-adopt"], light["--v-reject"]), ("#141F38", "#1E7A55", "#B3382F"))
        self.assertEqual(dark["--surface"], "#141F38")
        self.assertIn('"Pretendard Variable", Pretendard, -apple-system', css)
        self.assertNotIn("system-ui", css)
        self.assertNotIn("Inter", css)
        for banned in ("gradient", "backdrop-filter", "blur(", "text-shadow"):
            self.assertNotIn(banned, css)
        # 한글이 음절 단위로 끊기지 않는다
        self.assertIn("word-break: keep-all", self.rule("body"))
        self.assertIn("white-space: nowrap", self.rule("thead th"))
        self.assertIn('g.classList.toggle("on"', js)
        self.assertIn('h("details", { class: "howto" }', js)
        self.assertIn("radar-empty", js)                       # 8축 전부 미측정이면 안내문
        self.assertNotIn('text: "제출"', js)                    # 버튼은 무엇을 하는지 말한다

    def test_design_round_two(self):
        """시각 품질 2라운드의 회귀 검사."""
        js, css = read("app.js"), read("app.css")
        light, dark = tokens(r'\[data-theme="light"\]'), tokens(r":root")
        # 1 상태 색: 원장 정상은 positive(초록 체크), 끊김만 negative. 콜아웃 틀은 판정 색이고 앰버를 쓰지 않는다
        self.assertIn('class: "chain " + (head.chain_ok ? "positive" : "negative")', js)
        self.assertIn("var(--v-adopt)", self.rule(".chain.positive .ico"))
        self.assertIn("var(--v-reject)", self.rule(".chain.negative"))
        self.assertIn("text-decoration: none", self.rule(".cohort .chain"))
        for selector in (".cohort .chain", ".notice", ".notice .ico"):
            self.assertNotIn("--accent", self.rule(selector), selector)
        self.assertIn("var(--v-adopt)", self.rule(".notice.tone-adopt"))
        self.assertIn("var(--v-unres)", self.rule(".notice.tone-unres"))
        for tone in ('line("adopt"', 'line("unres"', 'line("plain"'):
            self.assertIn(tone, js)
        for t in (light, dark):                                # 옅은 바탕 위 본문 대비
            for tint in ("--tint-adopt", "--tint-unres"):
                self.assertGreaterEqual(contrast(t["--ink"], t[tint]), 7.0)
        # 2 CI 상자는 선택·호버·초점된 후보(.on)의 것만 그려진다. 나머지는 가는 오차막대만
        self.assertIn("display: none", self.rule(".ci .box"))
        self.assertIn("display: block", self.rule(".ci.on .box"))
        self.assertIn("stroke-width: 1;", self.rule(".ci line"))
        self.assertIn('(sel && sel.id === c.id ? " on" : "")', js)     # 처음부터 .on 인 것은 선택된 후보뿐
        self.assertIn("const layer = (c) => (sel && c.id === sel.id ? 2 : c.is_baseline ? 0 : 1);", js)   # 기준선이 맨 아래
        body = js[js.index("function placeLabels("):js.index("function drawMap(")]
        for term in ("crossed * 60", "stolen * 25", "segGap(o.x, o.y, it.x, it.y, nx, ny) < o.r"):
            self.assertIn(term, body)                          # 리더선이 남의 표식을 지나는 자리는 비싸다
        self.assertIn("crowded.add(a.id)", js)
        self.assertIn("var(--surface)", self.rule(".mk.crowded .shape:not(.open)"))
        # 3 범례 첫 줄 칩은 판정 모양뿐이다: 많아야 판정 종류 수(기준선·채택·상충·탈락·미결·추정 = 6)
        shapes = re.search(r"const SHAPES = \[(.*)\];", js).group(1)
        self.assertEqual(re.findall(r'\["([A-Z_]+)"', shapes),
                         ["BASELINE", "ADOPT", "KEEP_ON_FRONT", "REJECT", "UNRESOLVED", "PREDICTED"])
        self.assertIn("const chips = SHAPES.filter(", js)
        self.assertNotIn("chips.push(", js)                    # 다른 부호는 둘째 줄(작은 회색 칩)로 간다
        # 4 패널 머리는 id + 제목. 레이더 카드 제목의 큰 글자는 반원 요약
        self.assertIn("return [sheetHead(nameOf(cfg), cfg), body];", js)
        self.assertIn("if (cfg.radar && hollow) add(body, radarCard(view, cfg));", js)
        # 5 다크의 주 버튼은 순백 블록이 아니다. 두 테마 모두 4.5:1
        self.assertNotEqual(dark["--btn"], "#E8ECF4")
        for t in (light, dark):
            self.assertGreaterEqual(contrast(t["--on-btn"], t["--btn"]), 4.5)
            self.assertGreaterEqual(contrast(t["--on-btn"], t["--btn-hover"]), 4.5)
        # 6 구석 이름에 빼기 어휘를 붙이지 않고 아랫줄에 푼다  7 띠는 옅게, 경계선만 또렷하게
        self.assertIn('tr("빼기라면 → {0} {1}", DIET_KO[word], word)', js)
        self.assertIn('class: "quad-sub"', js)
        self.assertIn('class: "band-edge"', js)
        self.assertLessEqual(float(re.search(r"fill-opacity: ([\d.]+)", self.rule(".band-fill")).group(1)), 0.03)
        # 8 구성 카드는 2열 키값 그리드
        phone = css[css.index("@media (max-width: 699px)"):]
        self.assertIn(".configs tr { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);", phone)
        self.assertIn(".mini td { overflow-wrap: anywhere; }", css)    # 1라운드 실측에서 넣은 넘침 수정을 지킨다

    def test_vocabulary_matches_the_api(self):
        js = read("app.js")
        for word in ('"BASELINE"', "set_baseline", "pfl.measurement/2", "reference_recorded",
                     "REMOVE", "TEST_THIN", "numerator", "denominator", "reference_fields",
                     "third_axis_reason", "baseline_id"):
            self.assertIn(word, js)

    def test_retired_phrases_are_gone(self):
        """결정 19: '품질 vs 비용'류 문구와 합성 3축 데모의 흔적이 lab/ 에 없다 (PRD·테스트 제외)."""
        files = sorted(LAB.glob("*.py")) + sorted(STATIC.iterdir()) + [LAB / "README.md"]
        files += [p for p in sorted((LAB / "examples").iterdir()) if p.is_file()]
        self.assertGreater(len(files), 12)
        total = 0
        for path in files:
            text = path.read_text(encoding="utf-8")
            total += len(text)
            self.assertIsNone(re.search(r"품질 vs|quality vs|3축 데모|latency", text, re.I), path.name)
        self.assertGreater(total, 100000)


class PythonSources(unittest.TestCase):
    def sources(self):
        files = [p for p in sorted(LAB.glob("*.py")) + sorted((LAB / "examples").glob("*.py"))
                 if not p.name.startswith("test_")]
        self.assertGreaterEqual({p.name for p in files}, {"judge.py", "store.py", "server.py",
                                                         "adapter_csv.py"})
        return files

    def test_imports_are_stdlib_or_internal(self):
        """NFR-01 / S9: pip 의존 없음, 코드 실행·압축 해제 모듈 없음."""
        seen = set()
        for path in self.sources():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    self.assertEqual(node.level, 0, path.name)
                    mods = [node.module]
                for mod in mods:
                    top = mod.split(".")[0]
                    self.assertIn(top, ALLOWED_IMPORTS, f"{path.name}: import {mod}")
                    self.assertNotIn(top, BANNED_MODULES)
                    seen.add(top)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, ("exec", "eval", "compile", "__import__"),
                                     path.name)
        self.assertGreater(len(seen), 8)
        self.assertFalse(ALLOWED_IMPORTS & BANNED_MODULES)

    def test_no_dependency_manifests(self):
        names = [p.name for p in LAB.rglob("*") if ".tmp" not in p.parts]
        self.assertGreater(len(names), 15)
        for name in names:
            self.assertFalse(name.startswith("requirements"), name)
            self.assertNotIn(name, ("package.json", "node_modules", "Pipfile", "pyproject.toml",
                                    "package-lock.json"))

    def test_server_binds_loopback_only(self):
        src = (LAB / "server.py").read_text(encoding="utf-8")
        self.assertNotIn("0.0.0.0", src)
        self.assertNotIn('"::"', src)
        self.assertNotIn("Access-Control", src)
        self.assertIn('BIND = "127.0.0.1"', src)
        self.assertEqual(src.count("Server(("), 1)
        self.assertIn("LabServer((BIND, port)", src)

    def test_gitignore_keeps_runtime_data_out(self):
        lines = (LAB / ".gitignore").read_text(encoding="utf-8").split()
        self.assertIn("data/", lines)


if __name__ == "__main__":
    unittest.main()
