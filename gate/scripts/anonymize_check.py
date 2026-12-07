"""익명화 전수검사 — public-repo-release 스킬 게이트.

부분 grep이 아니라 단어장 rglob 전수검사. "0건 ✅"가 나와야 push 가능.
실측 교훈: 코드 주석·docstring이 최다 누출 경로다.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

P = Path(__file__).resolve().parents[2]

# 실제 단어장(사람·회사·계정 식별자)은 공개 레포에 두지 않는다 — 단어장 자체가 누출이다.
# 로컬 파일(줄당 정규식 1개, '#' 주석)을 ANON_BLOCKLIST 환경변수로 지정한다.
# 짧은 한글 고유명사는 일반 용어와 충돌하므로 문맥 한정 정규식으로 적는다.
BAD = [r"NEGATIVE_CONTROL_LEAK"]
_bl = os.environ.get("ANON_BLOCKLIST")
if _bl:
    BAD += [l.strip() for l in Path(_bl).read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.lstrip().startswith("#")]
else:
    print("⚠️ ANON_BLOCKLIST 미지정 — 기본 패턴만 검사(공개 CI용). push 전에는 로컬 단어장으로 실행할 것")
BAD_STRICT: list[str] = []
EXT = {".md", ".py", ".json", ".sh", ".yml", ".yaml", ".txt", ".jsonl", ".toml",
       ".html", ".css", ".svg"}  # 도식 HTML도 픽셀로 렌더돼 나가므로 스캔 대상
# 검사·검수 스크립트는 경로/단어장 자체를 코드에 담으므로 스캔 대상에서 제외한다.
SELF = {"anonymize_check.py", "readme_parity_check.py", "readme_numbers_check.py"}

if "--selftest" in sys.argv:
    # 실제 스캔 경로에 누출 파일을 넣어 exit 1과 위치 검출을 확인한 뒤 반드시 제거한다.
    probe = P / "_anonymize_negative_control.md"
    try:
        probe.write_text("negative control: NEGATIVE_CONTROL_LEAK\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(Path(__file__).resolve())],
                           capture_output=True, text=True, timeout=30)
        text = r.stdout + r.stderr
        if r.returncode != 1 or "_anonymize_negative_control.md" not in text or "NEGATIVE_CONTROL_LEAK" not in text:
            print("🔴 anonymize selftest FAIL — injected leak was not blocked")
            sys.exit(2)
        print("anonymize selftest PASS — injected leak blocked (exit 1)")
    finally:
        probe.unlink(missing_ok=True)

files = [f for f in P.rglob("*")
         if f.is_file() and f.suffix in EXT and ".git" not in f.parts
         and ".venv" not in f.parts
         and f.name not in SELF
         and f.name not in ("LICENSE", "NOTICE")]  # 권리자 표기(라이선스 법적 고지)는 의도적 — 익명화 대상 아님

hits = {}
for f in files:
    try:
        txt = f.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:  # noqa: BLE001 — unreadable file blocks the gate (fail-closed)
        hits.setdefault("<unreadable>", []).append(f"{f.relative_to(P)}: {type(e).__name__}")
        continue
    for w in BAD + BAD_STRICT:
        for m in re.finditer(w, txt, re.I):
            line = txt[: m.start()].count("\n") + 1
            hits.setdefault(w, []).append(f"{f.relative_to(P)}:{line}")

print(f"스캔: {len(files)}개 파일 / 단어장 {len(BAD)+len(BAD_STRICT)}개")
if not hits:
    print("\n익명화 전수검사: 0건 ✅  push 가능")
    sys.exit(0)

total = sum(len(v) for v in hits.values())
print(f"\n🔴 누출 {total}건 — push 차단\n")
for w, locs in sorted(hits.items(), key=lambda x: -len(x[1])):
    print(f"'{w}' {len(locs)}건")
    for loc in locs[:10]:
        print(f"    {loc}")
    if len(locs) > 10:
        print(f"    ... 외 {len(locs)-10}건")
sys.exit(1)
