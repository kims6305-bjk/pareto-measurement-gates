"""테스트가 실제로 만든 오류 문장마다 영어판(error.message_en)이 있는지 본다.

tests/__init__.py 가 LabError·IntakeError·BadReply 가 만들어질 때마다 문장을 모아 둔다. 파일 이름이 zz 라서
discover 로 돌리면 다른 테스트가 모두 끝난 뒤에 돈다. 이 파일만 따로 돌리면 모인 문장이 없으므로, 오류 경로를
타는 테스트 모듈을 여기서 직접 한 번 돌려 문장을 모은다. 정적 검사(test_i18n 의 AST 검사)는 자리에 아무 값이나
넣어 보지만, 여기서는 실제 필드 이름·id·수가 들어간 문장을 본다.
"""
import io
import re
import unittest

import store
import tests

HANGUL = re.compile(r"[가-힣ㄱ-ㅎㅏ-ㅣ]")
MODULES = ("tests.test_api", "tests.test_store", "tests.test_targetset", "tests.test_intake")
ENOUGH = 120                                  # 네 모듈이 만드는 서로 다른 오류 문장 수의 하한 (실측 150 안팎)


class RecordedErrors(unittest.TestCase):
    def test_every_recorded_error_sentence_has_an_english_version(self):
        if len(tests.ERROR_MESSAGES) < ENOUGH:
            suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
            result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
            self.assertTrue(result.wasSuccessful())
        seen = sorted(m for m in tests.ERROR_MESSAGES if m)
        self.assertGreaterEqual(len(seen), ENOUGH)
        korean = [m for m in seen if HANGUL.search(m)]
        self.assertGreaterEqual(len(korean), ENOUGH - 10)
        missing = [(m, store.en(m)) for m in seen if HANGUL.search(store.en(m)) or not store.en(m).strip()]
        self.assertEqual(missing, [])
        print(f"error sentences recorded={len(seen)} korean={len(korean)} without english={len(missing)}", flush=True)


if __name__ == "__main__":
    unittest.main()
