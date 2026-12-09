"""lab 테스트 공통 도우미. 실행: python3 -m unittest discover -s lab/tests -t lab -v"""
import tempfile
from pathlib import Path

import intake
import server
import store

LAB = Path(__file__).resolve().parents[1]
TMP = LAB / ".tmp"                           # 임시 원장도 lab/ 아래에만 쓴다 (.gitignore)

# 테스트가 도는 동안 만들어진 오류 문장을 전부 모은다. test_zz_error_english.py 가 맨 끝에서 영어판을 확인한다.
ERROR_MESSAGES = set()


def _record(cls) -> None:
    init = cls.__init__

    def recording(self, *args, **kw):
        init(self, *args, **kw)
        ERROR_MESSAGES.add(getattr(self, "message", None) or getattr(self, "why", ""))
    cls.__init__ = recording


for _cls in (store.LabError, intake.IntakeError, intake.BadReply):
    _record(_cls)


def tmpdir() -> tempfile.TemporaryDirectory:
    TMP.mkdir(exist_ok=True)
    return tempfile.TemporaryDirectory(dir=str(TMP))


def seeded(tmp: str, only=("e4", "demo")):
    """임시 디렉터리에 시드한 Store 와 seed 출력 줄 목록."""
    st, lines = store.Store(tmp), []
    if "e4" in only:
        server.seed_e4(st, lines.append)
    if "demo" in only:
        server.seed_demo(st, lines.append)
    return st, lines
