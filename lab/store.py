"""원장 저장·재생, 정규 JSON 해시, 계약 검증, mh_archive 매핑.

정본: lab/PRD/02_DATA_MODEL.md. 원장(`data/{dataset}/ledger.jsonl`)이 유일한 정본이고
화면 상태는 매번 원장을 처음부터 재생해 만든다. 이 모듈만 원장 파일을 열며,
여는 방식은 읽기와 덧붙이기 둘뿐이다 (04 §6 S11).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import judge
import radar

KST = timezone(timedelta(hours=9))
CONTRACT = "pfl.measurement/2"
REF_CONTRACT = "pfl.reference/1"
ZERO_SHA = "0" * 64
MAX_BODY = 256 * 1024
MAX_LINE = 512 * 1024
MAX_CONFIGS = 500
MAX_DEPTH = 32

DS_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
AXIS_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
CONFIG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f‪-‮⁦-⁩]")
WHEN_RE = re.compile(r"^\d{4}-\d\d-\d\d(T\d\d:\d\d(:\d\d)?(Z|[+-]\d\d:\d\d)?)?$")
TYPES = ("baseline", "repo", "skill", "pipeline", "harness")
KINDS = ("add", "remove")
ACTIONS = ("deactivate", "reactivate", "set_baseline", "void", "note")
ACTORS = ("ui", "cli", "seed", "llm", "agent")
TS_CERTIFIERS = ("oracle", "candidate")
TS_K = 2                                     # NC-06: 인증 반복 횟수
TS_CLASSES = ("certified", "regression", "no_effect", "noisy")
MAX_ITEMS = 2000


class LabError(Exception):
    """API 오류. status 는 HTTP 코드, code 는 snake_case, message 는 한국어."""

    def __init__(self, status: int, code: str, message: str, field: str = ""):
        super().__init__(message)
        self.status, self.code, self.message, self.field = status, code, message, field

    def body(self) -> dict:
        err = {"code": self.code, "message": self.message}
        if self.field:
            err["field"] = self.field
        return {"error": err}


def bad(code: str, message: str, field: str = "") -> LabError:
    return LabError(400, code, message, field)


# ── 표시 문장의 영어판 ───────────────────────────────────────────────────────
# 화면 언어 전환용이다. 한국어 문장이 정본이고 영어판은 응답의 `*_en` 필드에만 실린다. 원장·해시·판정에는
# 들어가지 않는다. 코드(판정 enum·오류 code)가 함께 가는 문장은 화면이 코드에서 옮기므로 여기에 없다.
EN_SENTENCES = [(re.compile(p), r) for p, r in (
    # 알림 (view 의 notices)
    (r"기준선 (\S+)를 (\S+)가 지배합니다", r"Baseline \1 is dominated by \2"),
    (r"기준선이 지정되지 않았습니다 — 기준선을 지정하세요", "No baseline is designated — set a baseline"),
    (r"기준선 (\S+)의 판정 축 값이 없습니다 — 현재 시스템을 먼저 재야 합니다",
     r"Baseline \1 has no verdict-axis values — measure the current system first"),
    # 경고 (측정 제출 응답의 warnings)
    (r"(\w+): 분모 건수\(n\) 미기재", r"\1: denominator count (n) not given"),
    (r"(\w+): 값의 크기가 1e-6 미만 — 단위를 바꾸세요", r"\1: the value is smaller than 1e-6 — change the unit"),
    (r"reach 자기 신고 — 등록된 겨냥셋과 대조하지 않았다",
     "self-reported reach — not checked against a registered target set"),
    (r"겨냥셋을 후보 자신이 인증했다 \(self_certified\)",
     "the target set was certified by the candidate itself (self_certified)"),
    (r"겨냥셋 문항이 제출되지 않아 인증 수를 서버가 세지 못했다",
     "the target-set items were not submitted, so the server could not count the certified ones"),
    # 사슬이 끊긴 사유 (원장 응답의 head.detail)
    (r"원장이 비어 있다", "the ledger is empty"),
    (r"줄이 512KB를 넘는다", "a line exceeds 512KB"),
    (r"JSON으로 읽을 수 없는 줄", "a line cannot be parsed as JSON"),
    (r"이벤트 형식 오류", "malformed event"),
    (r"seq가 (\d+)이어야 하는데 (.+)", r"seq should be \1 but is \2"),
    (r"prev_sha256이 직전 이벤트와 맞지 않는다", "prev_sha256 does not match the previous event"),
    (r"event_sha256 불일치 \(내용이 바뀌었다\)", "event_sha256 mismatch (the content was changed)"),
    (r"input_sha256 불일치", "input_sha256 mismatch"),
    (r"dataset_created는 첫 이벤트여야 한다", "dataset_created must be the first event"),
)]


def en(text: str) -> str:
    """표시 문장의 영어판. 짝이 없으면 받은 문장을 그대로 돌려준다."""
    for rx, rep in EN_SENTENCES:
        if rx.fullmatch(text):
            return rx.sub(rep, text)
    return text


# ── 정규 JSON, 해시, 엄격 파싱 ───────────────────────────────────────────────
def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256_hex(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def input_sha(obj) -> str:
    return sha256_hex(canonical(obj))


def _no_dup(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"중복 키: {k}")
        out[k] = v
    return out


def _no_const(name):
    raise ValueError(f"허용하지 않는 숫자: {name}")


def _depth(obj, d=1) -> int:
    if d > MAX_DEPTH:
        raise ValueError("중첩이 너무 깊다")
    kids = obj.values() if isinstance(obj, dict) else obj if isinstance(obj, list) else ()
    for k in kids:
        _depth(k, d + 1)
    return d


def loads_strict(text):
    """중복 키·NaN·Infinity·깊이 32 초과를 거부하는 JSON 파싱 (04 §6 S13). 실패는 ValueError."""
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    try:
        obj = json.loads(text, object_pairs_hook=_no_dup, parse_constant=_no_const)
    except RecursionError:
        raise ValueError("중첩이 너무 깊다")
    _depth(obj)
    return obj


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


# ── 검증 도우미 ──────────────────────────────────────────────────────────────
def _num(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def _text(v, field: str, code: str, lo: int, hi: int) -> str:
    if not isinstance(v, str) or not lo <= len(v) <= hi:
        raise bad(code, f"{field}: {lo}~{hi}자 문자열이어야 한다", field)
    if CTRL_RE.search(v):
        raise bad(code, f"{field}: 제어문자·방향 제어문자를 넣을 수 없다", field)
    return v


def _only(obj, allowed, field: str, code: str) -> None:
    if not isinstance(obj, dict):
        raise bad(code, f"{field}: 객체여야 한다", field)
    extra = sorted(set(obj) - set(allowed))
    if extra:
        raise bad(code, f"{field}: 모르는 필드 {', '.join(extra)}", f"{field}.{extra[0]}".lstrip("."))


def validate_axes(axes) -> list:
    """판정 축 (02 §2.2). 2개, 예외로 3개. higher·interval·[0,1] 비율이고 분자·분모 정의가 필수다."""
    code = "invalid_axes"
    if not isinstance(axes, list) or not 2 <= len(axes) <= 3:
        raise bad(code, "axes: 판정 축은 2개(예외로 3개)여야 한다. 4개 이상은 받지 않는다", "axes")
    out, seen = [], set()
    for n, a in enumerate(axes):
        f = f"axes[{n}]"
        _only(a, ("key", "name", "numerator", "denominator", "direction", "unit", "noise",
                  "rubric"), f, code)
        key = a.get("key")
        if not isinstance(key, str) or not AXIS_RE.match(key):
            raise bad(code, f"{f}.key: 영소문자로 시작하는 영소문자·숫자·밑줄 1~32자", f"{f}.key")
        if key in seen:
            raise bad(code, f"{f}.key: 축 key 중복 ({key})", f"{f}.key")
        if key in radar.KEYS:
            raise bad(code, f"{f}.key: 참고 필드 키({key})와 겹친다", f"{f}.key")
        seen.add(key)
        if a.get("direction") != "higher":
            raise bad(code, f"{f}.direction: 판정 축은 higher만 받는다", f"{f}.direction")
        if a.get("noise") != "interval":
            raise bad(code, f"{f}.noise: 판정 축은 interval(CI 필수)만 받는다", f"{f}.noise")
        item = {"key": key, "name": _text(a.get("name"), f"{f}.name", code, 1, 40),
                "numerator": _text(a.get("numerator"), f"{f}.numerator", code, 5, 200),
                "denominator": _text(a.get("denominator"), f"{f}.denominator", code, 5, 200),
                "direction": "higher",
                "unit": _text(a.get("unit", ""), f"{f}.unit", code, 0, 16), "noise": "interval"}
        if a.get("rubric") is not None:
            item["rubric"] = _text(a["rubric"], f"{f}.rubric", code, 0, 800)
        out.append(item)
    return out


def validate_reference_fields(decls) -> list:
    """참고 필드 선언 (02 §2.3). 카탈로그 8개 중 0~8개. 생성 후 잠긴다."""
    code = "invalid_reference_fields"
    if not isinstance(decls, list) or len(decls) > len(radar.KEYS):
        raise bad(code, "reference_fields: 0~8개의 배열이어야 한다", "reference_fields")
    out, seen = [], set()
    for n, d in enumerate(decls):
        f = f"reference_fields[{n}]"
        _only(d, ("key", "unit", "how"), f, code)
        key = d.get("key")
        if key not in radar.KEYS:
            raise bad(code, f"{f}.key: 카탈로그에 없는 참고 필드다 ({' | '.join(radar.KEYS)})",
                      f"{f}.key")
        if key in seen:
            raise bad(code, f"{f}.key: 참고 필드 중복 ({key})", f"{f}.key")
        seen.add(key)
        item = {"key": key}
        if d.get("unit") is not None:
            item["unit"] = _text(d["unit"], f"{f}.unit", code, 0, 16)
        if d.get("how") is not None:
            item["how"] = _text(d["how"], f"{f}.how", code, 0, 400)
        out.append(item)
    return out


def validate_cohort(c) -> dict:
    code = "invalid_cohort"
    _only(c, judge.COHORT_FIELDS, "cohort", code)
    sha = c.get("eval_set_sha256")
    if not isinstance(sha, str) or not HEX64_RE.match(sha):
        raise bad(code, "cohort.eval_set_sha256: 64자리 16진수여야 한다. "
                        "`python3 lab/server.py hash FILE`로 계산한다", "cohort.eval_set_sha256")
    for k in ("n_units", "n_runs"):
        if type(c.get(k)) is not int or c[k] < 1:
            raise bad(code, f"cohort.{k}: 1 이상의 정수여야 한다", f"cohort.{k}")
    fixed = c.get("fixed", {})
    if not isinstance(fixed, dict) or len(fixed) > 16:
        raise bad(code, "cohort.fixed: 키 16개 이하의 객체여야 한다", "cohort.fixed")
    for k, v in fixed.items():
        if not AXIS_RE.match(k):
            raise bad(code, f"cohort.fixed.{k}: 키 형식 오류", "cohort.fixed")
        if not (isinstance(v, str) and v.strip() and len(v) <= 120 and not CTRL_RE.search(v)) \
                and not _num(v):
            raise bad(code, f"cohort.fixed.{k}: 비어 있지 않은 문자열 또는 수여야 한다",
                      f"cohort.fixed.{k}")
    return {"eval_set_sha256": sha.lower(), "n_units": c["n_units"], "n_runs": c["n_runs"],
            "fixed": dict(fixed)}


def validate_dataset(d, source=None) -> dict:
    """Dataset 정의 검증. source 는 승계 원본 Dataset (FR-03: 축·참고 필드 선언은 복사된다)."""
    code = "invalid_dataset"
    _only(d, ("id", "title", "description", "axes", "third_axis_reason", "reference_fields",
              "baseline_id", "cohort", "synthetic", "derived_from", "source"), "", code)
    if not isinstance(d.get("id"), str) or not DS_RE.match(d["id"]):
        raise bad(code, "id: 영소문자·숫자로 시작하는 영소문자·숫자·밑줄·하이픈 1~40자", "id")
    out = {"id": d["id"], "title": _text(d.get("title"), "title", code, 1, 80)}
    if d.get("description"):
        out["description"] = _text(d["description"], "description", code, 0, 600)
    if source is not None:
        if d.get("axes") is not None and validate_axes(d["axes"]) != source["axes"]:
            raise bad("invalid_axes", "axes: 승계 Dataset의 축은 원본과 같아야 한다", "axes")
        if d.get("reference_fields") is not None and \
                validate_reference_fields(d["reference_fields"]) != source["reference_fields"]:
            raise bad("invalid_reference_fields",
                      "reference_fields: 승계 Dataset의 참고 필드 선언은 원본과 같아야 한다",
                      "reference_fields")
        d = dict({k: source[k] for k in ("third_axis_reason", "baseline_id") if k in source}, **d)
        out["axes"], out["reference_fields"] = source["axes"], source["reference_fields"]
    else:
        out["axes"] = validate_axes(d.get("axes"))
        out["reference_fields"] = validate_reference_fields(d.get("reference_fields", []))
    reason = d.get("third_axis_reason")
    if len(out["axes"]) == 3:
        if not isinstance(reason, str) or not 20 <= len(reason.strip()) or len(reason) > 600 \
                or CTRL_RE.search(reason):
            raise bad("invalid_axes", "third_axis_reason: 세 번째 판정 축은 예외다. "
                                      "사유를 20~600자로 적어야 한다", "third_axis_reason")
        out["third_axis_reason"] = reason.strip()
    elif reason is not None:
        raise bad("invalid_axes", "third_axis_reason: 판정 축이 2개면 넣지 않는다",
                  "third_axis_reason")
    if not isinstance(d.get("baseline_id"), str) or not CONFIG_RE.match(d["baseline_id"]):
        raise bad(code, "baseline_id: 기준선(현재 시스템)이 될 구성 id가 필요하다", "baseline_id")
    out["baseline_id"] = d["baseline_id"]
    out["cohort"] = validate_cohort(d.get("cohort"))
    if type(d.get("synthetic", False)) is not bool:
        raise bad(code, "synthetic: true 또는 false", "synthetic")
    out["synthetic"] = d.get("synthetic", False)
    if d.get("derived_from") is not None:
        out["derived_from"] = d["derived_from"]
    if d.get("source") is not None:
        if not isinstance(d["source"], dict):
            raise bad(code, "source: 객체여야 한다", "source")
        out["source"] = d["source"]
    return out


def _validate_config_block(c, code: str) -> None:
    _only(c, ("id", "title", "type", "kind", "note", "source"), "config", code)
    if not isinstance(c.get("id"), str) or not CONFIG_RE.match(c["id"]):
        raise bad(code, "config.id: 영문·숫자로 시작하는 영문·숫자·점·밑줄·하이픈 1~64자", "config.id")
    if c.get("type") not in TYPES:
        raise bad(code, "config.type: " + " | ".join(TYPES), "config.type")
    if c["type"] == "baseline":
        if "kind" in c:
            raise bad(code, "config.kind: 기준선에는 kind를 넣지 않는다", "config.kind")
    elif c.get("kind") not in KINDS:
        raise bad(code, "config.kind: 기준선이 아니면 add(더하기) 또는 remove(빼기)가 필수다",
                  "config.kind")
    if "title" in c:
        _text(c["title"], "config.title", code, 0, 120)
    if "note" in c:
        _text(c["note"], "config.note", code, 0, 600)
    if "source" in c and not isinstance(c["source"], dict):
        raise bad(code, "config.source: 객체여야 한다", "config.source")


def validate_measurement(p, dataset: dict) -> list:
    """계약 `pfl.measurement/2` 검증 (02 §4.1, §3.3). 위반은 400. 경고 목록을 돌려준다.

    cohort 는 여기서 보지 않는다. 없거나 틀린 코호트는 400이 아니라 INCOMPARABLE 판정이다.
    """
    code = "contract_violation"
    _only(p, ("contract", "config", "cohort", "values", "target", "reference", "evidence"),
          "", code)
    if p.get("contract") == "pfl.measurement/1":
        raise bad(code, f"contract: 계약 v2로 다시 만드세요 (\"{CONTRACT}\")", "contract")
    if p.get("contract") != CONTRACT:
        raise bad(code, f"contract: \"{CONTRACT}\" 이어야 한다", "contract")
    _validate_config_block(p.get("config"), code)
    warnings = []

    values = p.get("values")
    if not isinstance(values, dict):
        raise bad(code, "values: 객체여야 한다", "values")
    axes = {a["key"]: a for a in dataset["axes"]}
    for key, v in values.items():
        f = f"values.{key}"
        if key not in axes:
            raise bad(code, f"{f}: Dataset에 없는 축이다 (오타가 아닌지 확인)", f)
        if v is None:
            continue
        _only(v, ("value", "ci", "n", "ci_method"), f, code)
        if not _num(v.get("value")):
            raise bad(code, f"{f}.value: 유한한 수여야 한다", f"{f}.value")
        if not 0 <= v["value"] <= 1:
            raise bad(code, f"{f}.value: 판정 축은 [0,1] 비율이어야 한다", f"{f}.value")
        if "ci" in v:
            ci = v["ci"]
            if not isinstance(ci, list) or len(ci) != 2 or not all(_num(x) for x in ci):
                raise bad(code, f"{f}.ci: 유한한 수 2개 [lo, hi]", f"{f}.ci")
            if ci[0] > ci[1]:
                raise bad(code, f"{f}.ci: lo가 hi보다 크다", f"{f}.ci")
            if not ci[0] <= v["value"] <= ci[1]:
                raise bad(code, f"{key}: value가 CI 밖", f"{f}.value")
            if ci[0] < 0 or ci[1] > 1:
                raise bad(code, f"{f}.ci: 판정 축의 CI는 [0,1] 안이어야 한다", f"{f}.ci")
        if "n" not in v:
            warnings.append(f"{key}: 분모 건수(n) 미기재")
        elif type(v["n"]) is not int or v["n"] < 1:
            raise bad(code, f"{f}.n: 분모 건수는 1 이상의 정수여야 한다", f"{f}.n")
        if "ci_method" in v:
            _text(v["ci_method"], f"{f}.ci_method", code, 0, 120)
        if 0 < abs(v["value"]) < 1e-6:
            warnings.append(f"{key}: 값의 크기가 1e-6 미만 — 단위를 바꾸세요")
    if "reference" in p:
        validate_ref_block(p["reference"], dataset, values, code, allow_null=True)

    target = p.get("target")
    if target is None:
        if p["config"]["type"] != "baseline":
            raise bad(code, "target: baseline이 아닌 구성은 target 블록이 필수다", "target")
    else:
        _only(target, ("scope", "reach", "target_set_id", "effect"), "target", code)
        if target.get("scope") not in ("all", "targeted"):
            raise bad(code, "target.scope: all 또는 targeted", "target.scope")
        if "reach" in target and (type(target["reach"]) is not int or target["reach"] < 0):
            raise bad(code, "target.reach: 0 이상의 정수여야 한다", "target.reach")
        if target["scope"] == "targeted":
            if "reach" not in target:
                raise bad(code, "target.reach: targeted면 필수다", "target.reach")
            warnings.append("reach 자기 신고 — 등록된 겨냥셋과 대조하지 않았다")
        elif "reach" in target or "effect" in target:
            raise bad(code, "target: scope all이면 reach·effect를 생략한다", "target.reach")
        if "target_set_id" in target and not (isinstance(target["target_set_id"], str)
                                              and CONFIG_RE.match(target["target_set_id"])):
            raise bad(code, "target.target_set_id: id 형식 오류", "target.target_set_id")
        if "effect" in target:
            e = target["effect"]
            _only(e, ("n", "on_pass", "off_pass"), "target.effect", code)
            for k in ("n", "on_pass", "off_pass"):
                if type(e.get(k)) is not int or e[k] < 0:
                    raise bad(code, f"target.effect.{k}: 0 이상의 정수", f"target.effect.{k}")
            if e["n"] != target["reach"]:
                raise bad(code, "target.effect.n: reach와 같아야 한다", "target.effect.n")
            if e["on_pass"] > e["n"] or e["off_pass"] > e["n"]:
                raise bad(code, "target.effect: 통과 수가 n보다 크다", "target.effect")

    ev = p.get("evidence")
    if ev is not None:
        if not isinstance(ev, dict):
            raise bad(code, "evidence: 객체여야 한다", "evidence")
        raw = ev.get("raw_files", [])
        if not isinstance(raw, list) or len(raw) > 100:
            raise bad(code, "evidence.raw_files: 100개 이하의 배열", "evidence.raw_files")
    if len(canonical(p).encode("utf-8")) > MAX_BODY:
        raise LabError(413, "too_large", "본문이 256KB를 넘는다")
    return warnings


def _when(s) -> bool:
    """수집 시점: ISO-8601 날짜·시각 하나, 또는 `시작/끝` 범위."""
    if not isinstance(s, str) or not 0 < len(s) <= 80:
        return False
    parts = s.split("/")
    return len(parts) <= 2 and all(WHEN_RE.match(p) for p in parts)


def validate_ref_block(ref, dataset: dict, values, code: str, allow_null: bool) -> None:
    """참고 필드 값 (02 §2.7). 판정에 쓰지 않는다. values 는 같은 구성의 판정 축 값(없으면 None).

    건수(n)·수집 시점·출처가 없는 값은 받지 않는다 (자기보고 점수 차단).
    """
    if not isinstance(ref, dict):
        raise bad(code, "reference: 객체여야 한다", "reference")
    declared = [d["key"] for d in dataset["reference_fields"]]
    for key, v in ref.items():
        f = f"reference.{key}"
        if key not in declared:
            raise bad(code, f"{f}: Dataset이 선언하지 않은 참고 필드다", f)
        if v is None:
            if allow_null:
                continue
            raise bad(code, f"{f}: 값이 있어야 한다", f)
        _only(v, ("value", "ci", "n", "collected_at", "source"), f, code)
        ratio = radar.SCALE[key] == "ratio"
        x = v.get("value")
        if not _num(x) or x < 0 or (ratio and x > 1):
            raise bad(code, f"{f}.value: " + ("[0,1] 비율이어야 한다" if ratio
                                               else "0 이상의 유한한 수여야 한다"), f"{f}.value")
        if "ci" not in v:
            raise bad(code, f"{f}.ci: [lo, hi] 또는 null을 적어야 한다", f"{f}.ci")
        ci = v["ci"]
        if ci is not None:
            if key in radar.EXACT:
                raise bad(code, f"{f}.ci: {key}는 결정적 값이라 CI를 받지 않는다 (null)", f"{f}.ci")
            if not isinstance(ci, list) or len(ci) != 2 or not all(_num(c) for c in ci) \
                    or not ci[0] <= x <= ci[1] or ci[0] < 0 or (ratio and ci[1] > 1):
                raise bad(code, f"{f}.ci: lo ≤ value ≤ hi 인 유한한 수 2개여야 한다", f"{f}.ci")
        if type(v.get("n")) is not int or v["n"] < 1:
            raise bad(code, f"{f}.n: 값을 만든 건수(1 이상의 정수)가 필요하다", f"{f}.n")
        if not _when(v.get("collected_at")):
            raise bad(code, f"{f}.collected_at: 수집 시점(ISO-8601 시각 또는 시작/끝)이 필요하다",
                      f"{f}.collected_at")
        if "source" not in v:
            raise bad(code, f"{f}.source: 출처가 필요하다", f"{f}.source")
        _text(v["source"], f"{f}.source", code, 1, 200)
    if ref.get("accuracy") is not None:
        xy = [(values or {}).get(a["key"]) for a in dataset["axes"][:2]]
        if any(not isinstance(q, dict) or not _num(q.get("value")) for q in xy):
            raise bad(code, "reference.accuracy: 판정 축 값이 없는 구성에는 낼 수 없다",
                      "reference.accuracy")
        want = (xy[0]["value"] + xy[1]["value"]) / 2
        if abs(ref["accuracy"]["value"] - want) > 5e-4 + 1e-12:
            raise bad(code, f"reference.accuracy.value: (X + Y) ÷ 2 = {want:.4f} 와 같아야 한다",
                      "reference.accuracy.value")


def validate_reference(p, dataset: dict, values) -> None:
    """계약 `pfl.reference/1` 검증 (02 §4.2). 판정을 돌리지 않는 제출이다."""
    code = "contract_violation"
    _only(p, ("contract", "config_id", "reference"), "", code)
    if p.get("contract") != REF_CONTRACT:
        raise bad(code, f"contract: \"{REF_CONTRACT}\" 이어야 한다", "contract")
    if not isinstance(p.get("config_id"), str) or not CONFIG_RE.match(p["config_id"]):
        raise bad(code, "config_id: 형식 오류", "config_id")
    if not isinstance(p.get("reference"), dict) or not p["reference"]:
        raise bad(code, "reference: 참고 필드 값이 1개 이상 있어야 한다", "reference")
    validate_ref_block(p["reference"], dataset, values, code, allow_null=False)


def validate_decision(d) -> dict:
    _only(d, ("config_id", "action", "reason"), "", "invalid_decision")
    if not isinstance(d.get("config_id"), str) or not CONFIG_RE.match(d["config_id"]):
        raise bad("invalid_decision", "config_id: 형식 오류", "config_id")
    if d.get("action") not in ACTIONS:
        raise bad("invalid_decision", "action: " + " | ".join(ACTIONS), "action")
    reason = d.get("reason")
    if not isinstance(reason, str) or not 5 <= len(reason.strip()) or len(reason) > 600 \
            or CTRL_RE.search(reason):
        raise bad("reason_required", "reason: 사유를 5~600자로 적어야 한다", "reason")
    return {"config_id": d["config_id"], "action": d["action"], "reason": reason.strip()}


def item_class(item: dict, k: int) -> str:
    """겨냥 문항 한 개의 분류. ON k회 모두 통과이고 OFF k회 모두 실패일 때만 인증이다 (NC-06)."""
    on, off = item["on"], item["off"]
    if on == [1] * k and off == [0] * k:
        return "certified"
    if on == [0] * k and off == [1] * k:
        return "regression"
    return "no_effect" if on == off and len(set(on)) == 1 else "noisy"


def validate_targetset(p) -> dict:
    """TargetSet 검증 (02 §2.9). 문항이 있으면 서버가 인증 문항 수를 다시 센다.

    겨냥셋은 reach 게이트와 '겨냥 효과' 패널에만 쓴다. 판정 축 값의 분모가 아니다 (NC-05).
    """
    code = "invalid_targetset"
    _only(p, ("id", "config_id", "certifier", "rule", "n_tried", "items", "n_certified",
              "items_sha256"), "", code)
    for key in ("id", "config_id"):
        if not isinstance(p.get(key), str) or not CONFIG_RE.match(p[key]):
            raise bad(code, f"{key}: 영문·숫자로 시작하는 영문·숫자·점·밑줄·하이픈 1~64자", key)
    if p.get("certifier") not in TS_CERTIFIERS:
        raise bad(code, "certifier: " + " | ".join(TS_CERTIFIERS), "certifier")
    if p.get("rule") != {"k": TS_K} or type(p["rule"]["k"]) is not int:
        raise bad(code, f"rule: {{\"k\": {TS_K}}} 이어야 한다 (ON·OFF 각 {TS_K}회)", "rule")
    for key in ("n_tried", "n_certified"):
        if type(p.get(key)) is not int or p[key] < 0:
            raise bad(code, f"{key}: 0 이상의 정수여야 한다", key)
    out = {"id": p["id"], "config_id": p["config_id"], "certifier": p["certifier"],
           "rule": {"k": TS_K}, "n_tried": p["n_tried"], "n_certified": p["n_certified"]}
    sha = p.get("items_sha256")
    if sha is not None and not (isinstance(sha, str) and HEX64_RE.match(sha)):
        raise bad(code, "items_sha256: 64자리 16진수여야 한다", "items_sha256")
    items = p.get("items")
    if items is None:                            # 문항을 내지 않았다. 서버는 세지 못하고 신고값만 남긴다
        if sha is None:
            raise bad(code, "items_sha256: 문항(items)을 내지 않으면 문항 파일의 해시가 필요하다",
                      "items_sha256")
        if p["n_certified"] > p["n_tried"]:
            raise bad("count_mismatch", "n_certified: n_tried보다 클 수 없다", "n_certified")
        out["items_sha256"] = sha.lower()
        return out
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise bad(code, f"items: {MAX_ITEMS}개 이하의 배열이어야 한다", "items")
    seen, clean = set(), []
    for n, it in enumerate(items):
        f = f"items[{n}]"
        _only(it, ("id", "on", "off"), f, code)
        iid = _text(it.get("id"), f"{f}.id", code, 1, 120)
        if iid in seen:
            raise bad(code, f"{f}.id: 문항 id 중복 ({iid})", f"{f}.id")
        seen.add(iid)
        for side in ("on", "off"):
            runs = it.get(side)
            if not isinstance(runs, list) or len(runs) != TS_K \
                    or any(type(r) is not int or r not in (0, 1) for r in runs):
                raise bad(code, f"{f}.{side}: 통과 1·실패 0을 {TS_K}개 적는다", f"{f}.{side}")
        clean.append({"id": iid, "on": list(it["on"]), "off": list(it["off"])})
    counted = sum(item_class(it, TS_K) == "certified" for it in clean)
    if p["n_tried"] != len(clean):
        raise bad("count_mismatch", f"n_tried: 문항은 {len(clean)}개인데 {p['n_tried']}로 적었다",
                  "n_tried")
    if p["n_certified"] != counted:
        raise bad("count_mismatch", f"n_certified: 서버가 센 인증 문항은 {counted}개인데 "
                                    f"{p['n_certified']}로 적었다", "n_certified")
    if sha is not None and sha.lower() != input_sha(clean):
        raise bad(code, "items_sha256: 문항의 정규 JSON 해시와 다르다 (생략하면 서버가 계산한다)",
                  "items_sha256")
    out.update(items=clean, items_sha256=input_sha(clean))
    return out


def targetset_summary(ts: dict) -> dict:
    """화면용 요약. 문항 원문은 싣지 않는다. 판정에 쓰이는 값이 아니다."""
    items = ts.get("items")
    out = {k: ts[k] for k in ("id", "config_id", "certifier", "n_tried", "n_certified",
                              "items_sha256")}
    out.update(k=ts["rule"]["k"], self_certified=ts["certifier"] == "candidate",
               items_verified=items is not None, breakdown=None)
    if items is not None:
        classes = [item_class(it, ts["rule"]["k"]) for it in items]
        out["breakdown"] = {c: classes.count(c) for c in TS_CLASSES}
    return out


def validate_predicted(p, dataset: dict) -> None:
    """예측 이벤트 페이로드. Phase 1에서는 seed 만 쓴다."""
    code = "contract_violation"
    _only(p, ("config", "prediction", "intake"), "", code)
    _validate_config_block(p.get("config"), code)
    pred = p.get("prediction")
    _only(pred, ("ranges", "analysis", "model", "intake_sha256", "widened"), "prediction", code)
    ranges = pred.get("ranges")
    keys = [a["key"] for a in dataset["axes"]]
    if not isinstance(ranges, dict) or sorted(ranges) != sorted(keys):
        raise bad(code, "prediction.ranges: 축 key가 각각 정확히 한 번씩 있어야 한다",
                  "prediction.ranges")
    for k, r in ranges.items():
        if r is None:
            continue
        if not isinstance(r, dict) or set(r) != {"lo", "hi"} or not _num(r["lo"]) \
                or not _num(r["hi"]) or r["lo"] > r["hi"]:
            raise bad(code, f"prediction.ranges.{k}: {{lo, hi}} 이고 lo ≤ hi", f"prediction.ranges.{k}")


# ── 해시 사슬 ────────────────────────────────────────────────────────────────
def verify_chain(raw: bytes) -> tuple:
    """원장 원문 → (events, chain). chain = {ok, events, broken_seq, detail}.

    끊긴 곳을 만나면 거기서 멈추고 그 앞까지의 이벤트만 돌려준다.
    """
    events, prev = [], ZERO_SHA
    lines = raw.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()

    def broken(seq, detail):
        return events, {"ok": False, "events": len(events), "broken_seq": seq, "detail": detail}

    if not lines:
        return broken(1, "원장이 비어 있다")
    for n, line in enumerate(lines, 1):
        if len(line) > MAX_LINE:
            return broken(n, "줄이 512KB를 넘는다")
        try:
            ev = loads_strict(line)
        except (ValueError, UnicodeDecodeError):
            return broken(n, "JSON으로 읽을 수 없는 줄")
        if not isinstance(ev, dict) or not isinstance(ev.get("payload"), dict):
            return broken(n, "이벤트 형식 오류")
        if ev.get("seq") != n:
            return broken(n, f"seq가 {n}이어야 하는데 {ev.get('seq')!r}")
        if ev.get("prev_sha256") != prev:
            return broken(n, "prev_sha256이 직전 이벤트와 맞지 않는다")
        body = {k: v for k, v in ev.items() if k != "event_sha256"}
        if ev.get("event_sha256") != input_sha(body):
            return broken(n, "event_sha256 불일치 (내용이 바뀌었다)")
        if ev.get("input_sha256") != input_sha(ev["payload"]):
            return broken(n, "input_sha256 불일치")
        if (n == 1) != (ev.get("type") == "dataset_created"):
            return broken(n, "dataset_created는 첫 이벤트여야 한다")
        events.append(ev)
        prev = ev["event_sha256"]
    return events, {"ok": True, "events": len(events), "broken_seq": None, "detail": ""}


# ── 재생 ─────────────────────────────────────────────────────────────────────
def replay(events: list) -> dict:
    """이벤트 목록 → 상태. 저장된 판정 스냅샷을 그대로 쓴다 (다시 판정하지 않는다)."""
    first = events[0]
    if "baseline_id" not in first["payload"]:    # 02 §1: v1 원장은 읽지 않는다
        raise LabError(500, "ledger_version",
                       "v1 원장이다 (계약·판정 버전이 다르다). 사람이 이 Dataset 디렉터리를 옮긴 뒤 "
                       "seed를 다시 돌린다. 앱은 옛 원장을 변환하거나 지우지 않는다")
    st = {"dataset": dict(first["payload"], created_at=first["at"]), "configs": {},
          "baseline_id": first["payload"]["baseline_id"], "decisions": [], "target_sets": {},
          "head": {"seq": events[-1]["seq"], "event_sha256": events[-1]["event_sha256"]}}
    for ev in events[1:]:
        t, p = ev["type"], ev["payload"]
        brief = {"seq": ev["seq"], "at": ev["at"], "type": t, "actor": ev.get("actor"),
                 "input_sha256": ev["input_sha256"]}
        if t in ("config_measured", "candidate_predicted"):
            cid = p["config"]["id"]
            cfg = st["configs"].setdefault(cid, {"id": cid, "active": True, "void": False,
                                                 "events": [], "reference": {}})
            cfg.update(title=p["config"].get("title") or cid, type=p["config"]["type"],
                       kind=p["config"].get("kind"))
            for k in ("note", "source"):
                if k in p["config"]:
                    cfg[k] = p["config"][k]
            cfg["events"].append(brief)
            if t == "candidate_predicted":
                cfg["status"] = "predicted"
                cfg["prediction"] = p["prediction"]
                continue
            cfg["status"] = "measured"
            cfg["measurement"] = {k: p[k] for k in ("cohort", "values", "target", "evidence")
                                  if k in p}
            cfg["verdict"] = ev["verdict"]
            cfg["reference"].update({k: v for k, v in (p.get("reference") or {}).items()
                                     if v is not None})
        elif t == "reference_recorded":              # 판정 없음. 축마다 최신 제출분이 보인다
            cfg = st["configs"].get(p["config_id"])
            if cfg is None:
                continue
            brief["keys"] = sorted(p["reference"])
            cfg["events"].append(brief)
            cfg["reference"].update(p["reference"])
        elif t == "target_set_certified":            # 판정 없음. reach 대조와 효과 패널에만 쓴다
            st["target_sets"][p["id"]] = dict(targetset_summary(p), seq=ev["seq"], at=ev["at"])
        elif t == "decision":
            cfg = st["configs"].get(p["config_id"])
            if cfg is None:
                continue
            brief["action"] = p["action"]
            cfg["events"].append(brief)
            st["decisions"].append(dict(p, seq=ev["seq"], at=ev["at"]))
            a = p["action"]
            if a == "deactivate":
                cfg["active"] = False
            elif a == "reactivate":
                cfg["active"] = True
            elif a == "void":
                cfg["void"] = True
            elif a == "set_baseline":
                st["baseline_id"] = cfg["id"]
            if a in ("deactivate", "void") and st["baseline_id"] == cfg["id"]:
                st["baseline_id"] = None
    return st


def in_pool(cfg: dict) -> bool:
    """02 §3.1. 예측 구성은 어떤 경우에도 들어가지 않는다."""
    return (cfg.get("status") == "measured" and cfg["active"] and not cfg["void"]
            and cfg["verdict"]["verdict"] in judge.POOL_VERDICTS)


def pool_of(st: dict, without: str = "") -> dict:
    return {i: c["measurement"]["values"] for i, c in st["configs"].items()
            if i != without and in_pool(c)}


def baseline_values(st: dict):
    """현재 기준선의 판정 축 값. 기준선이 없거나 pool 에 없으면 None."""
    cfg = st["configs"].get(st["baseline_id"])
    return cfg["measurement"]["values"] if cfg is not None and in_pool(cfg) else None


def _bubble(ref: dict, base_ref: dict) -> dict:
    """지도 위 부가 정보 (FR-27). 판정에 쓰지 않는다."""
    eco, simp = ref.get("economy"), ref.get("simplicity")
    beco, bsimp = base_ref.get("economy"), base_ref.get("simplicity")
    return {
        "economy": None if eco is None else {
            "value": eco["value"],
            "vs_base": round(eco["value"] / beco["value"], 6) if beco and beco["value"] > 0 else None},
        "simplicity": None if simp is None else {
            "value": simp["value"],
            "diff": simp["value"] - bsimp["value"] if bsimp else None}}


def _target_of(st: dict, cfg: dict):
    """측정이 가리키는 겨냥셋 요약 (표시층). 등록된 겨냥셋이 없으면 None — reach 는 자기 신고다."""
    target = (cfg.get("measurement") or {}).get("target") or {}
    ts = st["target_sets"].get(target.get("target_set_id"))
    if ts is None or ts["config_id"] != cfg["id"]:
        return None
    return dict(ts, reach_matches=target.get("reach") == ts["n_certified"])


def view_of(st: dict, chain_ok: bool = True) -> dict:
    """02 §5 파생 뷰. 판정·전선은 전부 여기(서버)에서 계산한다."""
    ds, axes = st["dataset"], st["dataset"]["axes"]
    pool = pool_of(st)
    fr = judge.front(pool, axes)                 # 전선은 보조 표시다. 판정에 쓰지 않는다
    bid = st["baseline_id"]
    base = baseline_values(st)                   # None 이면 원점이 없다
    declared = [d["key"] for d in ds["reference_fields"]]
    base_ref = st["configs"][bid]["reference"] if bid in st["configs"] else {}
    configs, predicted = [], []
    groups = {"not_measured": [], "incomparable": [], "unknown": [], "void": []}
    for cid, c in st["configs"].items():
        out = {k: c[k] for k in ("id", "title", "type", "kind", "status", "note", "source",
                                 "prediction", "measurement", "verdict", "reference", "active",
                                 "void", "events") if k in c}
        pooled, kind = in_pool(c), c.get("kind")
        out.update(in_pool=pooled, is_baseline=(cid == bid), live=None, suggest_deactivate_by=[],
                   on_map=False, shelf_reason=None, shelf_group=None, radar=None,
                   target_set=_target_of(st, c))
        head = ""
        if pooled:
            by = fr["dominated"].get(cid, [])
            live = {"verdict": None, "cell": None, "diet": None, "vs_baseline": None,
                    "on_front": cid in fr["front"], "dominated_by": by}
            if cid == bid:
                live.update(verdict=judge.BASELINE, cell=judge.cell(judge.BASELINE, None, axes))
            elif base is not None:               # 현재 기준선 대비로 다시 계산한다 (NC-21)
                rel = judge.pair(pool[cid], base, axes)
                v = judge.VERDICT_OF[rel["relation"]]
                live.update(verdict=v, cell=judge.cell(v, rel, axes), vs_baseline=rel,
                            diet=judge.diet_word(v, rel["relation"]) if kind == "remove" else None)
            out.update(live=live, suggest_deactivate_by=by, on_map=base is not None)
            head = (judge.screen_name(live["verdict"], (live["vs_baseline"] or {}).get("relation"),
                                      kind) if live["verdict"] else "기준선 없음")
        elif c["status"] == "predicted":
            predicted.append(cid)
            out["provisional"] = judge.provisional(c["prediction"]["ranges"], axes, base)
            if out["provisional"]["kind"] == "unknown":
                out.update(shelf_reason=out["provisional"]["label"], shelf_group="unknown")
            else:
                out["on_map"] = True
        elif c["void"]:
            out.update(shelf_reason="무효 처리됨 — 측정이 무효로 기록됐다", shelf_group="void")
            head = "무효"
        elif c["verdict"]["verdict"] in judge.POOL_VERDICTS:
            out["on_map"] = base is not None           # 비활성: 흐리게 남는다
            head = "비활성"
        else:
            v = c["verdict"]["verdict"]
            out.update(shelf_reason=c["verdict"]["reason"],
                       shelf_group="incomparable" if v == "INCOMPARABLE" else "not_measured")
            head = judge.screen_name(v, None, kind)
        if out["shelf_group"]:
            groups[out["shelf_group"]].append(cid)
        if c["status"] == "measured":            # 예측 구성에는 카드가 없다. 판정과 무관한 표시층
            out["radar"] = (radar.base_card(declared, c["reference"]) if cid == bid
                            else radar.card(declared, base_ref, c["reference"], head))
            out["bubble"] = _bubble(c["reference"], base_ref)
        configs.append(out)

    stairs = {}
    for i, ax in enumerate(axes):
        for ay in axes[i + 1:]:
            stairs[ax["key"] + "|" + ay["key"]] = judge.projection_stair(pool, fr["front"], ax, ay)
    notices = []
    if base is not None and bid in fr["dominated"]:
        notices.append(f"기준선 {bid}를 {'·'.join(fr['dominated'][bid])}가 지배합니다")
    elif bid is None:
        notices.append("기준선이 지정되지 않았습니다 — 기준선을 지정하세요")
    elif base is None and st["configs"]:
        notices.append(f"기준선 {bid}의 판정 축 값이 없습니다 — 현재 시스템을 먼저 재야 합니다")
    lives = [c["live"]["verdict"] for c in configs if c["live"]]
    return {
        "dataset": dict(ds, baseline_id_now=bid),
        "baseline": {"id": bid, "values": base} if base is not None else None,
        "front": fr["front"], "dominated": fr["dominated"],
        "shelf": sorted(i for g in groups.values() for i in g),
        "shelf_groups": {g: sorted(ids) for g, ids in groups.items()},
        "predicted": sorted(predicted), "stairs": stairs,
        "notices": notices, "notices_en": [en(n) for n in notices],
        "summary": {"n_configs": len(configs), "n_front": len(fr["front"]),
                    "n_suggest": len(fr["dominated"]),
                    "n_unresolved": lives.count("UNRESOLVED"),
                    "n_predicted": len(predicted),
                    "by_verdict": {v: lives.count(v) for v in judge.DOMINANCE_VERDICTS}},
        "configs": configs,
        "target_sets": sorted(st["target_sets"].values(), key=lambda t: t["seq"]),
        "ledger_head": dict(st["head"], chain_ok=chain_ok),
    }


# ── 저장소 ───────────────────────────────────────────────────────────────────
class Store:
    def __init__(self, data_dir):
        self.dir = Path(data_dir)
        self._locks = {}
        self._guard = threading.Lock()

    def lock(self, ds: str):
        with self._guard:
            return self._locks.setdefault(ds, threading.Lock())

    def path(self, ds: str) -> Path:
        if not isinstance(ds, str) or not DS_RE.match(ds):
            raise LabError(404, "dataset_not_found", "그런 Dataset이 없다")
        return self.dir / ds / "ledger.jsonl"

    def ids(self) -> list:
        if not self.dir.is_dir():
            return []
        return sorted(p.name for p in self.dir.iterdir()
                      if DS_RE.match(p.name) and (p / "ledger.jsonl").is_file())

    def raw(self, ds: str) -> bytes:
        path = self.path(ds)
        if not path.is_file():
            raise LabError(404, "dataset_not_found", "그런 Dataset이 없다")
        with open(path, "rb") as fh:
            return fh.read()

    def load(self, ds: str) -> tuple:
        return verify_chain(self.raw(ds))

    def state(self, ds: str) -> dict:
        events, chain = self.load(ds)
        if not chain["ok"]:
            raise LabError(500, "ledger_corrupt",
                           f"원장이 seq {chain['broken_seq']}에서 끊겼다: {chain['detail']}. "
                           "원장은 자동으로 고치지 않는다")
        return replay(events)

    def view(self, ds: str) -> dict:
        return view_of(self.state(ds))

    def listing(self) -> list:
        out = []
        for ds in self.ids():
            events, chain = self.load(ds)
            row = {"id": ds, "title": ds, "synthetic": False, "n_configs": 0, "baseline_id": None,
                   "n_axes": 0, "chain_ok": chain["ok"]}
            if chain["ok"]:
                try:
                    st = replay(events)
                except LabError as e:            # v1 원장: 이 Dataset 만 못 읽고 나머지는 정상이다
                    out.append(dict(row, error=e.code))
                    continue
                d = st["dataset"]
                row.update(title=d["title"], synthetic=d["synthetic"],
                           n_configs=len(st["configs"]), baseline_id=st["baseline_id"],
                           n_axes=len(d["axes"]))
            out.append(row)
        return out

    def _append(self, ds: str, prev: dict, etype: str, actor: str, payload: dict,
                config_id: str = "", verdict=None) -> dict:
        if actor not in ACTORS:
            raise ValueError("actor")
        ev = {"seq": prev["seq"] + 1, "at": now_kst(), "type": etype, "actor": actor,
              "payload": payload, "input_sha256": input_sha(payload),
              "prev_sha256": prev["event_sha256"]}
        if config_id:
            ev["config_id"] = config_id
        if verdict is not None:
            ev["verdict"] = verdict
        ev["event_sha256"] = input_sha(ev)
        line = canonical(ev).encode("utf-8") + b"\n"
        if len(line) > MAX_LINE:
            raise LabError(413, "too_large", "이벤트 한 줄이 512KB를 넘는다")
        path = self.path(ds)
        with open(path, "ab") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
        return ev

    def create_dataset(self, defn, actor: str) -> dict:
        source = None
        if isinstance(defn, dict) and defn.get("derived_from") is not None:
            src = defn["derived_from"]
            if not isinstance(src, str) or not DS_RE.match(src) or src not in self.ids():
                raise LabError(404, "derived_from_not_found", "승계 원본 Dataset이 없다",
                               "derived_from")
            source = self.state(src)["dataset"]
        d = validate_dataset(defn, source)
        with self.lock(d["id"]):
            self.dir.mkdir(parents=True, exist_ok=True)
            try:
                os.mkdir(self.dir / d["id"])
            except FileExistsError:
                raise LabError(409, "dataset_exists", f"Dataset {d['id']}이(가) 이미 있다", "id")
            self._append(d["id"], {"seq": 0, "event_sha256": ZERO_SHA}, "dataset_created",
                         actor, d)
        return {"id": d["id"]}

    def submit(self, ds: str, payload, actor: str, dry_run: bool = False) -> dict:
        """측정 제출. 웹·CLI·API가 모두 이 함수를 탄다 (FR-15)."""
        with self.lock(ds):
            st = self.state(ds)
            dataset = st["dataset"]
            warnings = validate_measurement(payload, dataset)
            cid = payload["config"]["id"]
            target = payload.get("target") or {}
            ts = st["target_sets"].get(target.get("target_set_id"))
            if ts is not None and target["scope"] == "targeted":     # 등록된 겨냥셋: reach 를 대조한다
                if ts["config_id"] != cid:
                    raise bad("contract_violation", f"target.target_set_id: {ts['id']}는 "
                              f"{ts['config_id']}의 겨냥셋이다", "target.target_set_id")
                if target["reach"] != ts["n_certified"]:
                    raise bad("count_mismatch", f"target.reach: 겨냥셋 {ts['id']}의 인증 문항은 "
                              f"{ts['n_certified']}개인데 {target['reach']}로 적었다", "target.reach")
                warnings = [w for w in warnings if not w.startswith("reach 자기 신고")]
                if ts["self_certified"]:
                    warnings.append("겨냥셋을 후보 자신이 인증했다 (self_certified)")
                if not ts["items_verified"]:
                    warnings.append("겨냥셋 문항이 제출되지 않아 인증 수를 서버가 세지 못했다")
            cfg = st["configs"].get(cid)
            if cfg is not None:
                if cfg["void"]:
                    raise LabError(409, "config_void", f"config void: {cid}", "config.id")
                if cfg["status"] == "measured" and \
                        cfg["verdict"]["verdict"] in judge.POOL_VERDICTS:
                    raise LabError(409, "already_measured", f"already measured: {cid}", "config.id")
            elif len(st["configs"]) >= MAX_CONFIGS:
                raise LabError(409, "dataset_full", f"Dataset당 구성은 {MAX_CONFIGS}개까지다")
            bid = st["baseline_id"]
            is_base, base = cid == bid, baseline_values(st)
            if is_base != (payload["config"]["type"] == "baseline"):
                raise bad("contract_violation",
                          f"config.type: 기준선({bid})만 baseline이고, 기준선은 baseline이어야 한다",
                          "config.type")
            if not is_base and base is None:             # 02 §3.2 1단계: 기준선이 먼저다
                raise LabError(409, "baseline_required",
                               f"baseline required: {bid or '(지정 안 됨)'} — 현재 시스템을 먼저 "
                               "등록해야 한다", "config.id")
            verdict = judge.admit(payload, dataset, base, bid or "", is_base)
            staged = verdict["stage"] == "dominance"
            verdict["basis_sha256"] = input_sha(base) if staged else ""
            pool = pool_of(st, without=cid)
            if verdict["verdict"] in judge.POOL_VERDICTS:
                pool[cid] = payload["values"]
            rel = (verdict["relation"] or {}).get("relation")
            out = {"config_id": cid, "verdict": verdict, "warnings": warnings,
                   "warnings_en": [en(w) for w in warnings],
                   "diet": (judge.diet_word(verdict["verdict"], rel)
                            if payload["config"].get("kind") == "remove" else None),
                   "front": judge.front(pool, dataset["axes"])["front"],
                   "input_sha256": input_sha(payload), "dry_run": dry_run}
            if not dry_run:
                out["seq"] = self._append(ds, st["head"], "config_measured", actor, payload,
                                          cid, verdict)["seq"]
            return out

    def record_reference(self, ds: str, payload, actor: str, dry_run: bool = False) -> dict:
        """참고 필드만 따로 제출 (02 §4.2). 판정 함수를 부르지 않는다. 응답에 verdict 가 없다."""
        with self.lock(ds):
            st = self.state(ds)
            cid = payload.get("config_id") if isinstance(payload, dict) else None
            cfg = st["configs"].get(cid) if isinstance(cid, str) else None
            if cfg is None and isinstance(cid, str) and CONFIG_RE.match(cid):
                raise LabError(404, "config_not_found", "그런 구성이 없다", "config_id")
            values = (cfg or {}).get("measurement", {}).get("values")
            validate_reference(payload, st["dataset"], values)
            if cfg["void"]:
                raise LabError(409, "config_void", f"config void: {cid}", "config_id")
            if cfg["status"] != "measured":
                raise LabError(409, "not_applicable", "예측 구성에는 참고 필드를 낼 수 없다",
                               "config_id")
            out = {"config_id": cid, "keys": sorted(payload["reference"]),
                   "input_sha256": input_sha(payload), "dry_run": dry_run}
            if not dry_run:
                out["seq"] = self._append(ds, st["head"], "reference_recorded", actor, payload,
                                          cid)["seq"]
            return out

    def certify(self, ds: str, payload, actor: str) -> dict:
        """겨냥셋 등록 (02 §2.9). 판정 함수를 부르지 않는다. 인증 문항 수는 서버가 다시 센다."""
        with self.lock(ds):
            st = self.state(ds)
            ts = validate_targetset(payload)
            if ts["id"] in st["target_sets"]:
                raise LabError(409, "targetset_exists", f"겨냥셋 {ts['id']}이(가) 이미 있다. "
                               "다시 인증했으면 새 id로 등록한다", "id")
            if len(st["target_sets"]) >= MAX_CONFIGS:
                raise LabError(409, "dataset_full", f"Dataset당 겨냥셋은 {MAX_CONFIGS}개까지다")
            ev = self._append(ds, st["head"], "target_set_certified", actor, ts, ts["config_id"])
            return dict(targetset_summary(ts), seq=ev["seq"], input_sha256=ev["input_sha256"])

    def append_predicted(self, ds: str, payload, actor: str) -> dict:
        with self.lock(ds):
            st = self.state(ds)
            validate_predicted(payload, st["dataset"])
            cid = payload["config"]["id"]
            if cid in st["configs"]:
                raise LabError(409, "not_applicable",
                               f"{cid}: 이미 있는 구성은 예측으로 되돌리지 않는다", "config.id")
            if len(st["configs"]) >= MAX_CONFIGS:
                raise LabError(409, "dataset_full", f"Dataset당 구성은 {MAX_CONFIGS}개까지다")
            ev = self._append(ds, st["head"], "candidate_predicted", actor, payload, cid)
            return {"config_id": cid, "seq": ev["seq"]}

    def append_intake_failed(self, ds: str, payload, actor: str) -> dict:
        """투입 실패 기록 (02 §2.12). 구성을 만들지 않고, 재생에서도 아무 상태를 바꾸지 않는다."""
        with self.lock(ds):
            st = self.state(ds)
            _only(payload, ("intake", "reason", "detail", "calls"), "", "contract_violation")
            ev = self._append(ds, st["head"], "intake_failed", actor, payload)
            return {"seq": ev["seq"]}

    def decide(self, ds: str, decision, actor: str) -> dict:
        with self.lock(ds):
            st = self.state(ds)
            d = validate_decision(decision)
            cfg = st["configs"].get(d["config_id"])
            if cfg is None:
                raise LabError(404, "config_not_found", "그런 구성이 없다", "config_id")
            a, measured = d["action"], cfg["status"] == "measured"
            why = ""
            if cfg["void"] and a != "note":
                why = "무효 처리된 구성에는 메모만 남길 수 있다"
            elif a != "note" and not measured:
                why = "측정된 구성에만 할 수 있다"
            elif a == "deactivate" and not cfg["active"]:
                why = "이미 비활성이다"
            elif a == "reactivate" and cfg["active"]:
                why = "이미 활성이다"
            elif a == "set_baseline" and not in_pool(cfg):
                why = "측정되고 활성이며 판정 축 값이 있는 구성만 기준선이 될 수 있다"
            elif a == "set_baseline" and st["baseline_id"] == cfg["id"]:
                why = "이미 기준선이다"
            if why:
                raise LabError(409, "not_applicable", why, "action")
            ev = self._append(ds, st["head"], "decision", actor, d, d["config_id"])
            return {"seq": ev["seq"]}

    def ledger(self, ds: str, after: int = 0, limit: int = 200) -> dict:
        events, chain = self.load(ds)
        head = {"seq": events[-1]["seq"] if events else 0,
                "event_sha256": events[-1]["event_sha256"] if events else ZERO_SHA,
                "chain_ok": chain["ok"], "broken_seq": chain["broken_seq"],
                "detail": chain["detail"], "detail_en": en(chain["detail"])}
        page = [e for e in events if e["seq"] > after][:max(1, min(limit, 500))]
        return {"events": page, "head": head}


# ── mh_archive 매핑 (02 §6) ──────────────────────────────────────────────────
MH_AXES = [
    {"key": "recall", "name": "재현율", "numerator": "맞게 지지 판정한 양성 단위 수",
     "denominator": "양성 단위 수", "direction": "higher", "unit": "", "noise": "interval"},
    {"key": "specificity", "name": "특이도", "numerator": "맞게 기각한 음성 단위 수",
     "denominator": "음성 단위 수", "direction": "higher", "unit": "", "noise": "interval"},
]
_MH_SKIP = ("INVALID", "PRUNED", "UNJUDGED", "REJECTED_C0")


def load_mh_archive(text: str) -> dict:
    """후보별 최신 스냅샷. 같은 candidate_id 의 마지막 줄이 이긴다 (mh_front.load_archive)."""
    latest = {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        rec = loads_strict(line)
        if not isinstance(rec, dict) or not isinstance(rec.get("candidate_id"), str):
            raise ValueError(f"{n}번째 줄: candidate_id 없음")
        latest[rec["candidate_id"]] = rec
    return latest


def mh_skip_reason(rec: dict) -> str:
    """'' 이면 가져온다. mh_front.judgeable 과 같은 조건 (02 §6)."""
    if rec.get("status") in _MH_SKIP:
        return f"status {rec['status']}"
    gate = rec.get("sample_gate")
    if not isinstance(gate, dict) or gate.get("passed") is not True:
        return "sample_gate 미통과"
    if rec.get("objectives") is None:
        return "objectives 없음"
    return ""


def mh_cohort(rec: dict) -> dict:
    m, h = rec.get("measurement") or {}, rec.get("harness") or {}
    sha = m.get("label_sheet_sha256")
    return {"eval_set_sha256": sha.lower() if isinstance(sha, str) else sha,
            "n_units": m.get("n_units"), "n_runs": m.get("n_runs"),
            "fixed": {"model": h.get("model")}}


def from_mh_archive(rec: dict) -> dict:
    """mh_archive 레코드 → 계약 `pfl.measurement/2` (02 §6). status 는 가져오지 않는다.

    원장의 옛 reference_fields 는 evidence 에 그대로 둔다. 수집 시점·출처·건수가 없어
    레이더 축으로 옮기지 않는다 (사후 승격 금지).
    """
    cid = rec["candidate_id"]
    h, m, b = rec.get("harness") or {}, rec.get("measurement") or {}, rec.get("bootstrap") or {}
    surface = h.get("edited_surface") or []
    config = {"id": cid, "type": "baseline" if rec.get("origin") == "baseline" else "harness",
              "title": f"{cid} · {', '.join(surface) if surface else '기준선'}"[:120]}
    if config["type"] != "baseline":
        config["kind"] = "add"
    if h.get("diff_from_parent"):
        config["note"] = CTRL_RE.sub(" ", str(h["diff_from_parent"]))[:600]
    config["source"] = {"artifact_sha256": h.get("prompt_sha256"),
                        "lineage": {"parent_ids": rec.get("parent_ids") or [],
                                    "generation": rec.get("generation", 0),
                                    "origin": rec.get("origin")}}
    method = ""
    if b:
        method = (f"{b.get('ci_method', '')} bootstrap B={b.get('B')}, "
                  f"cluster={b.get('cluster_unit', '')}")[:120]
    values, claim = {}, {}
    for a in MH_AXES:
        o = (rec.get("objectives") or {}).get(a["key"]) or {}
        v = {"value": o.get("value")}
        if o.get("ci_qid") is not None:
            v["ci"] = list(o["ci_qid"])
        if method:
            v["ci_method"] = method
        values[a["key"]] = v
        claim[a["key"]] = o.get("ci_claim")
    return {"contract": CONTRACT, "config": config, "cohort": mh_cohort(rec), "values": values,
            "target": {"scope": "all"},
            "evidence": {"raw_files": [{"name": n} for n in m.get("raw_files") or []],
                         "ci_claim": claim, "reference_fields": rec.get("reference_fields"),
                         "measured_at": rec.get("created_at")}}


def mh_dataset(ds_id: str, title: str, recs: list, archive_name: str, archive_sha: str) -> dict:
    """Dataset 정의. 가져올 모든 레코드의 코호트 4개 필드가 같아야 한다 (02 §6)."""
    cohorts = [mh_cohort(r) for r in recs]
    for c in cohorts:
        prob = judge.cohort_problem(c, cohorts[0])
        if prob:
            raise LabError(409, "cohort_mixed", f"원장 안의 코호트가 섞여 있다: {prob}")
    bases = [r["candidate_id"] for r in recs if r.get("origin") == "baseline"]
    if len(bases) != 1:
        raise ValueError(f"기준선(origin == baseline) 레코드가 정확히 하나여야 한다: {bases}")
    return {"id": ds_id, "title": title, "synthetic": False, "axes": MH_AXES,
            "reference_fields": [], "baseline_id": bases[0], "cohort": cohorts[0],
            "source": {"archive": archive_name, "archive_sha256": archive_sha}}
