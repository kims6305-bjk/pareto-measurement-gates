"""언어 전환 버튼을 브라우저에서 실제로 눌러 본다 (headless Chrome, DevTools 프로토콜).

    python3 -m unittest discover -s lab/tests -t lab -p "test_browser*" -v

한국어 기본 화면 → EN 버튼 클릭 → 영어 화면 → 새로고침 뒤에도 영어 → '한' 클릭 → 한국어 복귀를 본다.
브라우저 조종은 lab/docs/capture_screens.py 의 것을 그대로 쓴다(표준 라이브러리). Chrome/Chromium 이 없거나
뜨지 않으면 건너뛴다 — 브라우저가 없다는 이유로 기본 테스트 실행이 실패하지 않는다.
"""
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest

import server
from tests import LAB, seeded, tmpdir

sys.path.insert(0, str(LAB / "docs"))
import capture_screens as shots  # noqa: E402  (lab/docs/capture_screens.py)

HANGUL = re.compile(r"[가-힣ㄱ-ㅎㅏ-ㅣ]")
PORTS = range(5293, 5300)
STATE = """(() => ({ lang: document.documentElement.getAttribute('lang'), button: document.getElementById('lang').textContent,
  stored: window.localStorage.getItem('pfl-lang'), ready: !!document.querySelector('.mapwrap svg'),
  text: document.body.innerText, query: location.search }))()"""


def browser():
    try:
        return shots.find_browser(None)
    except SystemExit:
        return None


@unittest.skipUnless(browser(), "Chrome/Chromium 이 없다")
class LanguageSwitch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tmpdir()
        seeded(cls._tmp.name)
        cls.httpd = None
        for port in PORTS:
            try:
                cls.httpd = server.make_server(cls._tmp.name, port, quiet=True)
                break
            except OSError:
                continue
        if cls.httpd is None:
            cls._tmp.cleanup()
            raise unittest.SkipTest("포트 5293~5299 가 모두 쓰이고 있다")
        cls.base = f"http://localhost:{cls.httpd.server_address[1]}/"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.profile = tempfile.mkdtemp(prefix="pfl-lang-")
        cls.proc = None
        try:
            cls.proc, cls.cdp = shots.launch(browser(), cls.profile)
            cls.cdp.call("Page.enable")
            cls.cdp.call("Emulation.setDeviceMetricsOverride", width=1280, height=860, deviceScaleFactor=1, mobile=False)
        except (SystemExit, OSError, RuntimeError) as e:
            cls.tearDownClass()
            raise unittest.SkipTest(f"브라우저를 띄우지 못했다: {e}")

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            cls.cdp.sock.close()
            cls.proc.terminate()
            cls.proc.wait(timeout=10)
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.profile, ignore_errors=True)
        cls._tmp.cleanup()

    def state(self, button: str) -> dict:
        """버튼 글자가 button 이 되고 지도가 그려질 때까지 기다린 뒤의 화면 상태."""
        last = None
        for _ in range(100):
            try:
                last = self.cdp.js(STATE)
                if last["button"] == button and last["ready"]:
                    time.sleep(0.3)
                    return self.cdp.js(STATE)
            except RuntimeError:                 # 화면이 다시 열리는 중이다
                pass
            time.sleep(0.1)
        self.fail(f"화면이 '{button}' 상태가 되지 않았다: {last and (last['lang'], last['button'])}")

    def click_lang(self) -> None:
        """#lang 버튼 한가운데를 마우스로 누른다 (el.click() 이 아니라 입력 이벤트)."""
        x, y = self.cdp.js("(() => { const r = document.getElementById('lang').getBoundingClientRect();"
                           " return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        for kind in ("mousePressed", "mouseReleased"):
            self.cdp.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)

    def test_click_switches_language_and_the_choice_survives_reload(self):
        hangul = lambda s: len(HANGUL.findall(s["text"]))                         # noqa: E731
        self.cdp.call("Page.navigate", url=self.base + "#/d/demo")
        ko = self.state("EN")
        self.assertEqual((ko["lang"], ko["stored"], ko["query"]), ("ko", None, ""))
        self.assertGreater(hangul(ko), 300)

        self.click_lang()
        en = self.state("한")
        self.assertEqual((en["lang"], en["stored"], en["query"]), ("en", "en", ""))
        self.assertEqual(HANGUL.findall(en["text"]), ["한"])                      # 남는 한글은 돌아가는 버튼의 글자뿐이다
        self.assertIn("Quadrant map", en["text"])

        self.cdp.call("Page.reload")
        again = self.state("한")
        self.assertEqual((again["lang"], again["stored"]), ("en", "en"))
        self.assertEqual(again["text"], en["text"])

        self.click_lang()
        back = self.state("EN")
        self.assertEqual((back["lang"], back["stored"]), ("ko", "ko"))
        self.assertEqual(back["text"], ko["text"])                                # 한국어 화면이 처음과 글자까지 같다
        print(f"language switch: hangul ko={hangul(ko)} -> en={hangul(en)} -> reload={hangul(again)} -> ko={hangul(back)}, "
              f"stored {ko['stored']} -> {en['stored']} -> {again['stored']} -> {back['stored']}", flush=True)

    def test_broken_chain_still_opens_the_ledger_screen(self):
        """사슬이 끊긴 Dataset: 지도는 오류 안내로 가고, 원장 화면은 끊긴 곳과 사유를 보인다 (두 언어 모두)."""
        ledger = self.httpd.store.path("e4")
        ledger.write_bytes(ledger.read_bytes()[:-2] + b"\n")                      # 마지막 줄을 깨뜨린다 (임시 원장)
        line = "(document.querySelector('.chain-bad') || document.querySelector('section[role=alert] h1') || {}).innerText || ''"
        seen = {}
        for lang, page in (("ko", ""), ("ko", "/ledger"), ("en", ""), ("en", "/ledger")):
            self.cdp.call("Page.navigate", url="about:blank")
            self.cdp.call("Page.navigate", url=f"{self.base}?lang={lang}#/d/e4{page}")
            for _ in range(100):
                try:
                    seen[lang, page] = self.cdp.js(line)
                except RuntimeError:
                    seen[lang, page] = ""
                if seen[lang, page]:
                    break
                time.sleep(0.1)
        self.assertEqual(seen["ko", ""], "원장이 손상됐습니다")
        self.assertEqual(seen["en", ""], "The ledger is corrupt")
        self.assertRegex(seen["ko", "/ledger"], r"^사슬 끊김 seq 4 — JSON으로 읽을 수 없는 줄\. ")
        self.assertRegex(seen["en", "/ledger"], r"^Chain broken at seq 4 — a line cannot be parsed as JSON\. ")
        self.assertIsNone(HANGUL.search(seen["en", "/ledger"]))


if __name__ == "__main__":
    unittest.main()
