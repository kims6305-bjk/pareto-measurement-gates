"""화면 언어(한/영) 누락 검사. 영어 화면에 한글이 남는 길을 정적으로 막는다.

app.js 의 한글 문자열은 전부 tr("…") 의 첫 인자여야 하고, 그 키는 파일 끝의 영어 사전(enDict)에 있어야 한다.
index.html 의 글자, 서버가 글자로만 주는 닫힌 어휘, 시드 Dataset 의 이름·설명, 오류 코드, 서버의 `*_en` 문장도
같은 방식으로 짝을 확인한다. '0건이 정답'인 검사라서 읽은 건수(> 0)를 함께 단언한다.
"""
import json
import re
import unittest

import judge
import radar
import store
from tests import LAB, seeded, tmpdir

HANGUL = re.compile(r"[가-힣ㄱ-ㅎㅏ-ㅣ]")
JOSA = {"이", "가", "을", "를", "은", "는", "과", "와"}          # josa() 에 넘기는 조사. 영어 문장은 그 자리를 쓰지 않는다
LANG_SWITCH = {"한", "한국어 화면으로 전환"}                    # 영어 화면에서 한국어로 돌아가는 버튼의 글자
DATA_REGEX = (r"/\s*\((가상|가상 값)\)\s*$/", r"/ · (기준선|baseline)$/")   # 데이터(이름 끝)를 다듬는 정규식


def read(name: str) -> str:
    return (LAB / "static" / name).read_text(encoding="utf-8")


def scan(src: str) -> list:
    """(kind, 시작, 끝) 목록. kind = str | tpl | comment | regex. 템플릿은 가장 바깥 것 하나로 센다."""
    out, i, prev = [], 0, ""
    while i < len(src):
        ch, two = src[i], src[i:i + 2]
        if two == "//":
            j = src.index("\n", i)
            out.append(("comment", i, j))
            i = j
            continue
        if two == "/*":
            j = src.index("*/", i) + 2
            out.append(("comment", i, j))
            i = j
            continue
        if ch in "\"'" or (ch == "/" and prev in "(,=:[!&|?{};"):
            j = i + 1
            while src[j] != ch:
                j += 2 if src[j] == "\\" else 1
            out.append(("regex" if ch == "/" else "str", i, j + 1))
            i, prev = j + 1, "x"
            continue
        if ch == "`":
            j, depth = i + 1, 0
            while depth or src[j] != "`":
                if src[j] == "\\":
                    j += 1
                elif src[j:j + 2] == "${" and not depth:
                    depth, j = 1, j + 1
                elif depth and src[j] in "{}":
                    depth += 1 if src[j] == "{" else -1
                elif depth and src[j] in "\"'`":
                    k = j + 1
                    while src[k] != src[j]:
                        k += 2 if src[k] == "\\" else 1
                    j = k
                j += 1
            out.append(("tpl", i, j + 1))
            i, prev = j + 1, "x"
            continue
        if not ch.isspace():
            prev = ch
        i += 1
    return out


def js_object(js: str, opener: str) -> dict:
    """app.js 끝의 사전 블록(opener 다음 줄부터 닫는 줄까지)을 JSON 으로 읽는다. 중복 키는 실패다."""
    start = js.index(opener) + len(opener)
    body = js[start:js.index("\n  };", start)]

    def pairs(items):
        keys = [k for k, _ in items]
        assert len(keys) == len(set(keys)), "사전에 중복 키: %r" % sorted(k for k in set(keys) if keys.count(k) > 1)
        return dict(items)
    return json.loads("{" + body + "}", object_pairs_hook=pairs)


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


class Dictionary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js, cls.html = read("app.js"), read("index.html")
        cls.cut = cls.js.index("// ── 영어 사전")
        cls.code = cls.js[:cls.cut]                            # 사전 앞의 코드
        cls.en = js_object(cls.js, "function enDict() {\n  return {")
        cls.seed = js_object(cls.js, "function enSeed() {\n  return {")
        cls.errors = js_object(cls.js, "function enError(code) {\n  const text = {")
        cls.toks = scan(cls.code)
        cls.used = [json.loads(cls.code[a:b]) for kind, a, b in cls.toks
                    if kind == "str" and cls.code[a - 3:a] == "tr("]

    def html_strings(self) -> set:
        found = re.findall(r">([^<>]*[가-힣][^<>]*)<", self.html) + re.findall(r'aria-label="([^"]*[가-힣][^"]*)"', self.html)
        return {s.strip() for s in found}

    def server_vocabulary(self) -> set:
        """서버가 코드 없이 글자로만 주는 닫힌 어휘: 잠정 라벨, 카드 머리말, 바퀴살 사유, 무효 선반 사유."""
        words = {label for _, label in judge.PROVISIONAL.values()}
        words |= {judge.PROVISIONAL_UNKNOWN[1], judge.PROVISIONAL_NO_BASELINE[1]}
        words |= {judge.screen_name(v, rel) for v in judge.VERDICTS + (judge.BASELINE,) for rel in (None, "tie")}
        value = {"value": 0.5, "ci": [0.4, 0.6]}
        for base, cand, declared in ((None, value, radar.KEYS), (value, None, radar.KEYS), (None, None, radar.KEYS),
                                     (value, value, ())):
            words.add(radar.spoke("accuracy", declared, base, cand)["reason"])
        words |= {s["reason"] for s in radar.base_card((), {})["spokes"]}
        words |= {s["reason"] for s in radar.base_card(radar.KEYS, {})["spokes"]}
        src = (LAB / "store.py").read_text(encoding="utf-8")
        words |= set(re.findall(r'shelf_reason="([^"]+)"', src))                 # 무효 처리됨 — …
        words |= set(re.findall(r'head = "([^"]+)"', src)) | set(re.findall(r'else "([가-힣 ]+)"\)', src))
        return {w for w in words if w and HANGUL.search(w)}

    def test_every_korean_literal_goes_through_tr(self):
        """app.js 코드의 한글 문자열은 tr("…") 의 첫 인자다. 템플릿 리터럴·맨 문자열에 한글이 없다."""
        loose, n_str = [], 0
        for kind, a, b in self.toks:
            text = self.code[a:b]
            if kind == "comment" or not HANGUL.search(text):
                continue
            line = self.code.count("\n", 0, a) + 1
            if kind == "str":
                n_str += 1
                if self.code[a - 3:a] == "tr(" or text[1:-1] in JOSA | LANG_SWITCH:
                    continue
            elif kind == "regex" and text in DATA_REGEX:
                continue
            loose.append((line, kind, text[:60]))
        self.assertEqual(loose, [])
        self.assertGreater(n_str, 500)
        # 문자열·주석·정규식을 뺀 나머지 코드에도 한글이 없다
        bare = self.code
        for _, a, b in reversed(self.toks):
            bare = bare[:a] + bare[b:]
        self.assertGreater(len(bare), 20000)
        self.assertIsNone(HANGUL.search(bare))
        # tr 은 문자열 리터럴만 받는다 (변수·조건식을 넘기면 이 검사가 키를 못 본다)
        self.assertEqual(re.findall(r"(?<![A-Za-z0-9_$.])(?<!function )tr\((?!\")", self.code), [])
        # 영어 화면이 따로 만드는 문장(판정 근거)은 한글 없이 쓴다
        self.assertGreaterEqual(self.code.count("LANG === \"en\""), 5)

    def test_dictionary_covers_every_key_and_nothing_else(self):
        used, html, server = set(self.used), self.html_strings(), self.server_vocabulary()
        self.assertGreater(len(used), 450)
        self.assertGreaterEqual(len(html), 12)
        self.assertGreaterEqual(len(server), 15)
        want = used | html | server
        self.assertEqual(sorted(want - set(self.en)), [], "사전에 없는 화면 문자열")
        self.assertEqual(sorted(set(self.en) - want), [], "어디에서도 쓰지 않는 사전 키")
        print(f"i18n: tr keys={len(used)} html={len(html)} server vocabulary={len(server)} dictionary={len(self.en)}",
              flush=True)

    def test_english_values_have_no_hangul_and_keep_placeholders(self):
        checked = 0
        for name, table in (("enDict", self.en), ("enSeed", self.seed), ("enError", self.errors)):
            for key, value in table.items():
                self.assertIsInstance(value, str, key)
                self.assertTrue(value.strip(), key)
                self.assertIsNone(HANGUL.search(value), f"{name}: {key}")
                checked += 1
        for key, value in self.en.items():
            slots = set(re.findall(r"\{\d\}", key))
            self.assertLessEqual(set(re.findall(r"\{\d\}", value)), slots, key)     # 없는 자리를 쓰지 않는다
            self.assertTrue(value.startswith(" ") or not key.startswith(" "), key)
            self.assertEqual(key.endswith(" "), value.endswith(" "), key)           # 이어 붙이는 조각의 띄어쓰기
        self.assertGreater(checked, 550)
        # tr 호출의 인자 수가 키의 자리 수와 맞는다 (자리 번호는 0 부터 빈틈없이)
        for key in set(self.used):
            slots = sorted(set(re.findall(r"\{(\d)\}", key)))
            self.assertEqual(slots, [str(i) for i in range(len(slots))], key)

    def test_index_html_is_translated_at_start(self):
        self.assertIn('<html lang="ko" data-theme="dark">', self.html)           # 기본은 한국어 그대로다
        self.assertIn('id="lang"', self.html)
        self.assertIn('document.documentElement.setAttribute("lang", "en")', self.code)
        self.assertIn("document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)", self.code)
        self.assertIn('try { return window.localStorage.getItem("pfl-lang") === "en" ? "en" : "ko"; }', self.code)
        self.assertIn('new URLSearchParams(location.search).get("lang")', self.code)
        self.assertIn('const EN = LANG === "en" ? enDict() : {};', self.code)    # 한국어 화면은 사전을 만들지도 않는다

    def test_css_does_not_select_on_translated_text(self):
        """data-label 은 화면 글자(번역됨)다. CSS 가 그 값으로 열을 고르면 영어 화면에서 풀린다."""
        css = read("app.css")
        self.assertGreater(len(css), 10000)
        self.assertIsNone(re.search(r"\[[a-z-]+[~|^$*]?=\"[^\"]*[가-힣]", css))
        for cls in ("col-title", "col-verdict", "col-ref"):
            self.assertIn("." + cls, css)
            self.assertIn(cls, self.code)


class ServerSide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = read("app.js")
        cls.seed = js_object(js, "function enSeed() {\n  return {")
        cls.errors = js_object(js, "function enError(code) {\n  const text = {")

    def test_every_error_code_has_an_english_sentence(self):
        codes = set()
        for path in sorted(LAB.glob("*.py")):
            src = path.read_text(encoding="utf-8")
            codes |= set(re.findall(r'(?:LabError\(\d+, |bad\(|IntakeError\(|_error\(\d+, )"([a-z_0-9]+)"', src))
            codes |= set(re.findall(r'code(?:, message)? = "([a-z_0-9]+)"', src))
            codes |= set(re.findall(r'"code": "([a-z_0-9]+)"', src))
        self.assertGreater(len(codes), 40)
        self.assertEqual(sorted(codes - set(self.errors)), [])
        self.assertEqual(sorted(set(self.errors) - codes), [])

    def test_display_sentences_have_english_versions(self):
        """코드 없이 문장으로만 가는 세 곳(알림·경고·사슬 사유)은 store.en 에 짝이 있다."""
        src = (LAB / "store.py").read_text(encoding="utf-8")
        found = (re.findall(r'notices\.append\(f?"([^"]+)"', src) + re.findall(r'warnings\.append\(f?"([^"]+)"', src)
                 + re.findall(r'broken\(\w+, f?"([^"]+)"', src))
        self.assertGreaterEqual(len(found), 17)
        for template in found:
            sample = re.sub(r"\{[^}]*\}", "7", template)              # f-string 자리에 아무 값이나 넣는다
            english = store.en(sample)
            self.assertNotEqual(english, sample, template)
            self.assertIsNone(HANGUL.search(english), template)
        self.assertEqual(store.en("짝이 없는 문장"), "짝이 없는 문장")       # 모르는 문장은 그대로 돌려준다
        self.assertEqual(store.en(""), "")

    def test_en_fields_ride_along_and_leave_the_ledger_alone(self):
        with tmpdir() as tmp:
            st, _ = seeded(tmp, only=("demo",))
            before = st.raw("demo")
            view = st.view("demo")
            self.assertEqual(view["notices"], ["기준선 S0를 A·R3가 지배합니다"])
            self.assertEqual(view["notices_en"], ["Baseline S0 is dominated by A·R3"])
            body = {"contract": store.CONTRACT, "config": {"id": "N1", "type": "skill", "kind": "add"},
                    "cohort": view["dataset"]["cohort"], "target": {"scope": "targeted", "reach": 3},
                    "values": {"no_miss": {"value": 0.7, "ci": [0.6, 0.8]}, "no_false": {"value": 0.8, "ci": [0.7, 0.9], "n": 9}}}
            res = st.submit("demo", body, "ui", dry_run=True)
            self.assertEqual(len(res["warnings_en"]), len(res["warnings"]))
            self.assertGreaterEqual(len(res["warnings"]), 2)
            self.assertTrue(all(HANGUL.search(w) for w in res["warnings"]))
            self.assertFalse(any(HANGUL.search(w) for w in res["warnings_en"]))
            head = st.ledger("demo")["head"]
            self.assertEqual((head["detail"], head["detail_en"]), ("", ""))
            self.assertEqual(st.raw("demo"), before)                  # 영어판 필드는 응답에만 있다
            self.assertNotIn(b"_en", before)
            (st.path("demo")).write_bytes(before[:-2] + b"\n")        # 마지막 줄을 깨뜨린다
            head = st.ledger("demo")["head"]
            self.assertFalse(head["chain_ok"])
            self.assertTrue(HANGUL.search(head["detail"]))
            self.assertTrue(head["detail_en"] and not HANGUL.search(head["detail_en"]))

    def test_seed_text_has_english_versions(self):
        """시드(demo·e4)와 예시 파일의 이름·설명은 enSeed 에 짝이 있다. 서버 문장(판정 근거 등)은 따로 다룬다."""
        with tmpdir() as tmp:
            st, _ = seeded(tmp)
            target = json.loads((LAB / "examples" / "measurement.targeted.json").read_text(encoding="utf-8"))
            texts = set(strings(target["config"]))
            for ds in ("demo", "e4"):
                view = st.view(ds)
                texts |= set(strings(view["dataset"]))
                for c in view["configs"]:
                    texts |= {c["title"]} | set(strings(c.get("reference"))) | set(strings(c.get("prediction")))
            korean = {t for t in texts if HANGUL.search(t)}
            self.assertGreaterEqual(len(korean), 30)
            self.assertEqual(sorted(korean - set(self.seed)), [])
            self.assertEqual(sorted(set(self.seed) - korean), [])


if __name__ == "__main__":
    unittest.main()
