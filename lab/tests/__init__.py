"""lab 테스트 공통 도우미. 실행: python3 -m unittest discover -s lab/tests -t lab -v"""
import tempfile
from pathlib import Path

import server
import store

LAB = Path(__file__).resolve().parents[1]
TMP = LAB / ".tmp"                           # 임시 원장도 lab/ 아래에만 쓴다 (.gitignore)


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
