"""mh_objectives.py / mh_front.py 판정기 테스트.

정본: `gate/PARETO_META_HARNESS_DESIGN.md` §3.3 · §4 · §5.
🔴 INV-5 — 이 테스트와 판정기는 결과 열람 전에 커밋한다.

데이터 출처 표기 (요구사항)
  - `test_real_data_*` 는 **실제 원자료**를 쓴다:
    `gate/scripts/instrument_check_run{1,2,3}.jsonl` + 같은 파일의 `human` 필드(사람 라벨).
    (xlsx 정답지와의 일치는 `test_real_data_xlsx_labels_match_jsonl` 이 확인한다.)
  - 그 외 dominance / front / 상한 솎아내기 테스트는 **합성 fixture** 다.
    실제 후보가 아직 1개(c000)뿐이어서 다후보 front 를 실측으로 만들 수 없기 때문이다.
    합성값은 판정식 검증용이며 어떤 실측 주장도 하지 않는다.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

GATE = Path(__file__).resolve().parents[1]
SCRIPTS = GATE / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import mh_front as mf          # noqa: E402
import mh_guard as mg          # noqa: E402
import mh_objectives as mo     # noqa: E402

RUN_GLOB = "instrument_check_run*.jsonl"
REAL_RUNS = sorted(SCRIPTS.glob(RUN_GLOB))
IC_RESULT = SCRIPTS / "instrument_check_result.json"
LABEL_XLSX = SCRIPTS / "phase1_human_label_sheet.xlsx"
PY = sys.executable


def _ledger_row(uid, run, label="SUPPORTED", candidate="c001"):
    return {"id": uid, "run": run, "label": label, "candidate": candidate}


def test_run_ledger_rejects_duplicate_and_conflicting_keys():
    labels = {"q1": "SUPPORTED"}
    rows = [_ledger_row("q1", run) for run in ("run1", "run2", "run3")]
    per = {"q1": rows + [_ledger_row("q1", "run3", "CONTRADICTED")]}
    with pytest.raises(ValueError, match="conflicting labels"):
        mo.validate_run_ledger(per, labels, "c001")


def test_run_ledger_rejects_missing_run_and_wrong_candidate():
    labels = {"q1": "SUPPORTED"}
    per = {"q1": [_ledger_row("q1", "run1"), _ledger_row("q1", "run2")]}
    with pytest.raises(ValueError, match="run set"):
        mo.validate_run_ledger(per, labels, "c001")
    per["q1"].append(_ledger_row("q1", "run3", candidate="c002"))
    with pytest.raises(ValueError, match="candidate"):
        mo.validate_run_ledger(per, labels, "c001")


def test_run_ledger_requires_candidate_except_legacy_c000():
    labels = {"q1": "SUPPORTED"}
    per = {"q1": [{"id": "q1", "run": run, "label": "SUPPORTED"}
                  for run in ("run1", "run2", "run3")]}
    with pytest.raises(ValueError, match="missing candidate"):
        mo.validate_run_ledger(per, labels, "c001")
    mo.validate_run_ledger(per, labels, "c000")


def test_ledger_lock_is_exclusive_and_cleans_up(tmp_path):
    ledger = tmp_path / "run1.jsonl"
    with mg.ledger_lock(ledger):
        with pytest.raises(RuntimeError, match="already active"):
            with mg.ledger_lock(ledger):
                pass
    with mg.ledger_lock(ledger):
        pass


# ══════════════════════════════════════════════════════════════════════════════
# 합성 후보 생성기 (dominance / front 테스트용)
# ══════════════════════════════════════════════════════════════════════════════
def cand(cid: str, r: float, p: float, ci_r, ci_p, *, generation: int = 0,
         n_flagged: int = 13, origin: str = "front_endpoint",
         status: str = "ON_FRONT", passed: bool = True, calls: int = 165,
         label_sha: str = "a" * 64) -> dict:
    """§5.1 스키마 최소 부분집합. 판정에 쓰는 필드만 채운다."""
    return {
        "candidate_id": cid,
        "generation": generation,
        "origin": origin,
        "harness": {"model": mf.MODEL_FIXED, "prompt_sha256": f"sha-{cid}",
                    "builder_module": "json", "builder_fn": "dumps"},
        "measurement": {"label_sheet_sha256": label_sha,
                        "n_units": 55, "n_runs": 3, "n_problem": 11,
                        "n_flagged": n_flagged, "n_detected": 9, "n_split": 0,
                        "n_unresolved": 0},
        "objectives": {
            "recall": {"value": r, "ci_claim": list(ci_r), "ci_qid": list(ci_r)},
            "precision": {"value": p, "ci_claim": list(ci_p), "ci_qid": list(ci_p)},
        },
        "reference_fields": {"elapsed_median": 4.6, "prompt_chars_median": 3184,
                             "search_cost_calls": calls},
        "sample_gate": {"passed": passed, "violations": []},
        "status": status,
        "status_history": [],
    }


def write_archive(tmp_path: Path, cands) -> Path:
    p = tmp_path / "mh_archive.jsonl"
    with open(p, "w", encoding="utf-8") as fh:
        for c in cands:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    return p


# ══════════════════════════════════════════════════════════════════════════════
# 1. dominance 판정 진리표 (§4.1 · §4.2 · §4.3 N2)
# ══════════════════════════════════════════════════════════════════════════════
QID = "ci_qid"


def test_dominance_clear_dominate():
    """명확 지배 — 두 축 모두 CI 비겹침으로 우세."""
    x = cand("cA", 0.95, 0.95, [0.90, 1.00], [0.90, 1.00])
    y = cand("cB", 0.30, 0.30, [0.10, 0.50], [0.10, 0.50])
    assert mf.dominates(x, y, QID) is True
    assert mf.dominates(y, x, QID) is False
    assert mf.relation(x, y, QID) == "x 지배"


def test_dominance_clear_dominated():
    """명확 피지배 — 위 케이스의 반대 방향에서도 대칭으로 성립."""
    x = cand("cA", 0.30, 0.30, [0.10, 0.50], [0.10, 0.50])
    y = cand("cB", 0.95, 0.95, [0.90, 1.00], [0.90, 1.00])
    assert mf.dominates(x, y, QID) is False
    assert mf.dominates(y, x, QID) is True
    assert mf.relation(x, y, QID) == "y 지배"


def test_dominance_exact_tie_both_survive():
    """§4.2-1 같은 점·같은 CI — 서로 지배하지 않고 둘 다 front 에 남는다(부속서4: 라벨은 미결)."""
    x = cand("cA", 0.80, 0.70, [0.60, 0.95], [0.50, 0.85])
    y = cand("cB", 0.80, 0.70, [0.60, 0.95], [0.50, 0.85], generation=1)
    assert mf.dominates(x, y, QID) is False
    assert mf.dominates(y, x, QID) is False
    assert mf.relation(x, y, QID) == "미결(CI 겹침)"
    assert mf.relation(x, y, None) == "동률(병존)"
    res = mf.compute_front({"cA": x, "cB": y}, QID)
    assert res["front"] == ["cA", "cB"]
    assert res["uncovered"] == []


def test_front_coverage_gap_closed_by_sound_interval_dominance():
    """부속서4 전: 겹침=동률이라 B≻A, A≻C, B~C → front {B}, C 는 front 밖 A 에게만 지배(uncovered).
    부속서4 후: 걸친 겹침 축이 있으면 지배 아님 → 셋 다 비지배, 커버 결손 0 (clpi frontier_complete 대조)."""
    a = cand("cA", 0.1085, 0.7615, [0.098, 0.119], [0.649, 0.874])
    b = cand("cB", 0.6295, 0.477, [0.28, 0.979], [0.1, 0.854])
    c = cand("cC", 0.239, 0.364, [0.081, 0.397], [0.275, 0.453])
    res = mf.compute_front({"cA": a, "cB": b, "cC": c}, QID)
    assert res["front"] == ["cA", "cB", "cC"]
    assert res["dominated"] == {} and res["uncovered"] == []
    # 접촉(하한 = 상한)은 '이상'으로 인정 — 한 방향으로만
    x = cand("cX", 0.70, 0.90, [0.674, 0.797], [0.85, 0.95])
    y = cand("cY", 0.40, 0.30, [0.063, 0.674], [0.20, 0.40])
    assert mf.dominates(x, y, QID) is True and mf.dominates(y, x, QID) is False


def test_dominance_ci_overlap_is_tie():
    """🔴 §4.3 N2 — 점 추정은 x 가 앞서지만 두 축 CI 가 겹치면 동률(비지배)."""
    x = cand("cA", 0.90, 0.80, [0.60, 1.00], [0.55, 0.95])
    y = cand("cB", 0.72, 0.65, [0.45, 0.95], [0.40, 0.88])
    assert mf.cmp_axis(x, y, "recall", QID) == 0
    assert mf.cmp_axis(x, y, "precision", QID) == 0
    assert mf.dominates(x, y, QID) is False
    # 점 추정 모드(ablation A-CI)에서는 같은 쌍이 지배로 판정된다 — CI 규칙의 효과 자체
    assert mf.dominates(x, y, None) is True


def test_front_rejects_mixed_evaluation_cohorts():
    """같은 좌표라도 라벨셋이 다르면 하나의 front로 비교할 수 없다."""
    a = cand("cA", 0.80, 0.70, [0.60, 0.95], [0.50, 0.85], label_sha="a" * 64)
    b = cand("cB", 0.80, 0.70, [0.60, 0.95], [0.50, 0.85], label_sha="b" * 64)
    with pytest.raises(ValueError, match="measurement.label_sheet_sha256"):
        mf.compute_front({"cA": a, "cB": b}, QID)


@pytest.mark.parametrize(("section", "field", "bad"), [
    ("measurement", "label_sheet_sha256", "not-a-sha256"),
    ("measurement", "n_units", True),
    ("measurement", "n_runs", 0),
    ("harness", "model", "   "),
])
def test_front_rejects_malformed_evaluation_metadata(section, field, bad):
    """같은 잘못된 메타데이터끼리도 비교 가능하다고 오인하지 않는다."""
    a = cand("cA", 0.80, 0.70, [0.60, 0.95], [0.50, 0.85])
    b = cand("cB", 0.80, 0.70, [0.60, 0.95], [0.50, 0.85])
    a[section][field] = bad
    b[section][field] = bad
    with pytest.raises(ValueError, match=field):
        mf.compute_front({"cA": a, "cB": b}, QID)


def _write_add_inputs(tmp_path, candidate):
    """add 서브커맨드 입력 2종을 쓰고 (objectives, harness) 경로를 준다."""
    objectives = tmp_path / "objectives.json"
    harness = tmp_path / "harness.json"
    objectives.write_text(json.dumps({
        k: candidate[k] for k in
        ("candidate_id", "measurement", "objectives", "reference_fields", "sample_gate")
    }), encoding="utf-8")
    harness.write_text(json.dumps(candidate["harness"]), encoding="utf-8")
    return objectives, harness


def _run_add(archive, objectives, harness):
    return mf.main([
        "add", "--archive", str(archive), "--objectives", str(objectives),
        "--harness", str(harness), "--origin-reason", "cohort guard test",
        "--no-verify-builder",
    ])


def test_add_rejects_mixed_evaluation_cohort_before_dominance(tmp_path):
    """등록 경로도 G1 지배 판정 전에 비교 불가능 후보를 INVALID로 막는다."""
    archive = tmp_path / "archive.jsonl"
    baseline = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95],
                    label_sha="a" * 64)
    archive.write_text(json.dumps(baseline) + "\n", encoding="utf-8")

    candidate = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60],
                     label_sha="b" * 64)
    assert _run_add(archive, *_write_add_inputs(tmp_path, candidate)) == 3
    _, latest = mf.load_archive(archive)
    assert latest["c001"]["status"] == mf.STATUS_INVALID
    assert "measurement.label_sheet_sha256" in latest["c001"]["status_history"][-1]["by"]


@pytest.mark.parametrize("case", ["missing_measurement", "null_harness", "null_sample_gate"])
def test_add_structural_errors_append_one_invalid_snapshot(tmp_path, case, capsys):
    archive = tmp_path / "archive.jsonl"
    baseline = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95])
    archive.write_text(json.dumps(baseline) + "\n", encoding="utf-8")
    before = archive.read_bytes()

    candidate = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60])
    objectives, harness = _write_add_inputs(tmp_path, candidate)
    doc = json.loads(objectives.read_text(encoding="utf-8"))
    if case == "missing_measurement":
        del doc["measurement"]
    elif case == "null_harness":
        harness.write_text("null", encoding="utf-8")
    else:
        doc["sample_gate"] = None
    objectives.write_text(json.dumps(doc), encoding="utf-8")

    assert _run_add(archive, objectives, harness) == 3
    after = archive.read_bytes()
    assert after.startswith(before)
    assert len(after.splitlines()) == len(before.splitlines()) + 1
    _, latest = mf.load_archive(archive)
    assert latest["c001"]["status"] == mf.STATUS_INVALID
    assert "Traceback" not in capsys.readouterr().err


def test_archived_invalid_structure_cannot_poison_later_commands(tmp_path):
    archive = tmp_path / "archive.jsonl"
    baseline = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95])
    archive.write_text(json.dumps(baseline) + "\n", encoding="utf-8")

    malformed = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60])
    objectives, harness = _write_add_inputs(tmp_path, malformed)
    harness.write_text("[1]", encoding="utf-8")
    assert _run_add(archive, objectives, harness) == 3

    valid = cand("c002", 0.70, 0.70, [0.60, 0.80], [0.60, 0.80])
    objectives, harness = _write_add_inputs(tmp_path, valid)
    assert _run_add(archive, objectives, harness) == 0

    malformed = cand("c003", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60])
    objectives, harness = _write_add_inputs(tmp_path, malformed)
    doc = json.loads(objectives.read_text(encoding="utf-8"))
    doc["reference_fields"] = []
    objectives.write_text(json.dumps(doc), encoding="utf-8")
    assert _run_add(archive, objectives, harness) == 3

    assert mf.main([
        "front", "--archive", str(archive), "--out", str(tmp_path / "front.json")
    ]) == 0


@pytest.mark.parametrize(("field", "bad"), [
    ("generation", []),
    ("generation", "poison"),
    ("search_cost_calls", "poison"),
    ("search_cost_calls", float("nan")),
    ("search_cost_calls", -1),
])
def test_invalid_termination_metadata_is_excluded(tmp_path, field, bad):
    baseline = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95])
    rejected = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60],
                    status=mf.STATUS_INVALID)
    if field == "generation":
        rejected[field] = bad
    else:
        rejected["reference_fields"][field] = bad
    archive = write_archive(tmp_path, [baseline, rejected])
    assert mf.main([
        "front", "--archive", str(archive), "--out", str(tmp_path / "front.json")
    ]) == 0


@pytest.mark.parametrize(("field", "bad"), [
    ("generation", []),
    ("search_cost_calls", "poison"),
    ("search_cost_calls", float("nan")),
    ("search_cost_calls", -1),
])
def test_active_invalid_termination_metadata_fails_closed(tmp_path, field, bad):
    active = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95])
    if field == "generation":
        active[field] = bad
    else:
        active["reference_fields"][field] = bad
    archive = write_archive(tmp_path, [active])
    assert mf.main([
        "front", "--archive", str(archive), "--out", str(tmp_path / "front.json")
    ]) == 3


@pytest.mark.parametrize("bad", ["poison", float("nan"), -1, True])
def test_add_rejects_invalid_search_cost_calls(tmp_path, bad):
    archive = write_archive(
        tmp_path, [cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95])]
    )
    candidate = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60])
    candidate["reference_fields"]["search_cost_calls"] = bad
    assert _run_add(archive, *_write_add_inputs(tmp_path, candidate)) == 3
    _, latest = mf.load_archive(archive)
    assert latest["c001"]["status"] == mf.STATUS_INVALID


def test_add_g1_ignores_unjudgeable_baseline(tmp_path):
    invalid_base = cand("c000", 0.99, 0.99, [0.98, 1.0], [0.98, 1.0],
                        status=mf.STATUS_INVALID, label_sha="a" * 64)
    peer = cand("c002", 0.60, 0.60, [0.50, 0.70], [0.50, 0.70], label_sha="b" * 64)
    archive = write_archive(tmp_path, [invalid_base, peer])
    candidate = cand("c001", 0.20, 0.20, [0.10, 0.30], [0.10, 0.30],
                     label_sha="b" * 64)

    assert _run_add(archive, *_write_add_inputs(tmp_path, candidate)) == 0
    _, latest = mf.load_archive(archive)
    assert latest["c001"]["status"] == mf.STATUS_ON_FRONT


@pytest.mark.parametrize("case", ["missing_candidate", "bad_archive", "bad_file"])
def test_commands_return_3_for_malformed_external_input(tmp_path, case, capsys):
    archive = tmp_path / "archive.jsonl"
    candidate = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60])
    objectives, harness = _write_add_inputs(tmp_path, candidate)
    if case == "missing_candidate":
        doc = json.loads(objectives.read_text(encoding="utf-8"))
        del doc["candidate_id"]
        objectives.write_text(json.dumps(doc), encoding="utf-8")
        rc = _run_add(archive, objectives, harness)
    elif case == "bad_archive":
        archive.write_text("{bad json\n", encoding="utf-8")
        rc = mf.main(["front", "--archive", str(archive), "--out", str(tmp_path / "f.json")])
    else:
        archive = write_archive(tmp_path, [cand("c000", .9, .9, [.8, 1], [.8, 1])])
        bad = tmp_path / "bad.json"
        bad.write_text("{bad json", encoding="utf-8")
        rc = _run_dominance(archive, "c000", str(bad))
    assert rc == 3
    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize("bad_id", [None, "", 7, "c01", "c0000", "x001"])
def test_front_rejects_malformed_archive_candidate_id(tmp_path, bad_id):
    archive = write_archive(tmp_path, [cand(bad_id, .9, .9, [.8, 1], [.8, 1])])
    assert mf.main(["front", "--archive", str(archive), "--out", str(tmp_path / "f.json")]) == 3


def test_dominance_rejects_malformed_file_candidate_id(tmp_path):
    archive = write_archive(tmp_path, [cand("c000", .9, .9, [.8, 1], [.8, 1])])
    bad = tmp_path / "bad-id.json"
    bad.write_text(json.dumps(cand("candidate-1", .5, .5, [.4, .6], [.4, .6])), encoding="utf-8")
    assert _run_dominance(archive, "c000", str(bad)) == 3


def test_missing_input_path_remains_exit_2(tmp_path):
    assert mf.main(["dominance", "--archive", str(tmp_path / "missing-archive"),
                    "--a", "c000", "--b", "c001"]) == 2


def test_dominance_accepts_uppercase_sha256(tmp_path):
    a = cand("c000", .9, .9, [.8, 1], [.8, 1], label_sha="A" * 64)
    b = cand("c001", .5, .5, [.4, .6], [.4, .6], label_sha="a" * 64)
    archive = write_archive(tmp_path, [a, b])
    assert _run_dominance(archive, "c000", "c001") == 0


@pytest.mark.parametrize(("section", "field", "value"), [
    ("measurement", "n_units", 99),
    ("measurement", "n_runs", 5),
    ("harness", "model", "other-model"),
])
def test_add_rejects_each_mismatched_cohort_field(tmp_path, section, field, value):
    """라벨셋 해시 말고 나머지 3개 축도 각각 등록을 막는다."""
    archive = tmp_path / "archive.jsonl"
    baseline = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95])
    archive.write_text(json.dumps(baseline) + "\n", encoding="utf-8")

    candidate = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60])
    candidate[section][field] = value
    assert _run_add(archive, *_write_add_inputs(tmp_path, candidate)) == 3
    _, latest = mf.load_archive(archive)
    assert latest["c001"]["status"] == mf.STATUS_INVALID
    assert field in latest["c001"]["status_history"][-1]["by"]


def _run_dominance(archive, ref_a, ref_b):
    return mf.main(
        ["dominance", "--archive", str(archive), "--a", ref_a, "--b", ref_b])


def test_dominance_rejects_same_id_remeasurement(tmp_path):
    """🔴 같은 candidate_id 로 라벨셋만 바꾼 재측정이 게이트를 우회하지 못한다.

    풀을 candidate_id 로 키잡으면 두 레코드가 한 칸으로 접혀 검사가 무력화된다.
    """
    archive = tmp_path / "archive.jsonl"
    base = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95], label_sha="a" * 64)
    archive.write_text(json.dumps(base) + "\n", encoding="utf-8")

    rerun = cand("c000", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60], label_sha="b" * 64)
    rerun_path = tmp_path / "rerun.json"
    rerun_path.write_text(json.dumps(rerun), encoding="utf-8")

    assert _run_dominance(archive, "c000", str(rerun_path)) == 3


def test_dominance_allows_same_cohort_different_candidates(tmp_path):
    """과잉차단 방지 — 같은 코호트면 후보ID·프롬프트해시가 달라도 비교된다."""
    archive = tmp_path / "archive.jsonl"
    x = cand("c000", 0.90, 0.90, [0.80, 0.95], [0.80, 0.95])
    y = cand("c001", 0.50, 0.50, [0.40, 0.60], [0.40, 0.60])
    y["harness"]["prompt_sha256"] = "sha-completely-different"
    with open(archive, "w", encoding="utf-8") as fh:
        for rec in (x, y):
            fh.write(json.dumps(rec) + "\n")

    assert _run_dominance(archive, "c000", "c001") == 0


def test_front_returns_exit_code_on_incomparable_archive(tmp_path):
    """오염된 원장에서 front 는 트레이스백이 아니라 정의된 종료코드를 준다."""
    archive = tmp_path / "archive.jsonl"
    with open(archive, "w", encoding="utf-8") as fh:
        for rec in (cand("c000", 0.9, 0.9, [.8, .95], [.8, .95], label_sha="a" * 64),
                    cand("c001", 0.5, 0.5, [.4, .6], [.4, .6], label_sha="b" * 64)):
            fh.write(json.dumps(rec) + "\n")

    args = mf.build_parser().parse_args(
        ["front", "--archive", str(archive), "--out", str(tmp_path / "front.json"),
         "--dry-run"])
    assert args.fn(args) == 3


def test_dominance_one_axis_tie_one_axis_better():
    """§4.2-2 한 축 CI 겹침 + 한 축 우세 → 부속서4 이후 지배 아님(미결). 점 추정 모드에선 지배."""
    x = cand("cA", 0.90, 0.95, [0.70, 1.00], [0.90, 1.00])
    y = cand("cB", 0.90, 0.40, [0.70, 1.00], [0.20, 0.60])
    assert mf.cmp_axis(x, y, "recall", QID) == 0
    assert mf.cmp_axis(x, y, "precision", QID) == +1
    assert mf.dominates(x, y, QID) is False
    assert mf.relation(x, y, QID) == "미결(CI 겹침)"
    assert mf.dominates(x, y, None) is True


def test_dominance_tradeoff_non_dominated():
    """§4.2-3 한 축 우세 + 다른 축 열세 → 지배 아님(트레이드오프)."""
    x = cand("cA", 0.98, 0.40, [0.92, 1.00], [0.25, 0.55])
    y = cand("cB", 0.55, 0.95, [0.35, 0.70], [0.88, 1.00])
    assert mf.dominates(x, y, QID) is False
    assert mf.dominates(y, x, QID) is False
    assert mf.relation(x, y, QID) == "트레이드오프(비지배)"


def test_unjudged_neither_dominates_nor_dominated():
    """§5.2 3단계 — 표본 요건 미달 후보는 front 비교에서 완전히 빠진다."""
    good = cand("cA", 0.95, 0.95, [0.90, 1.00], [0.90, 1.00])
    bad = cand("cZ", 0.10, 0.10, [0.00, 0.20], [0.00, 0.20], passed=False)
    res = mf.compute_front({"cA": good, "cZ": bad}, QID)
    assert res["front"] == ["cA"]
    assert "cZ" not in res["dominated"]
    assert mf.judgeable(bad) is False


@pytest.mark.parametrize("bad", ["false", 1])
def test_front_rejects_non_boolean_archive_sample_gate(tmp_path, bad):
    """원장에 직접 들어온 truthy 비-bool passed가 판정에 참여하지 못한다."""
    rec = cand("c000", 0.90, 0.90, [0.80, 1.00], [0.80, 1.00])
    rec["sample_gate"]["passed"] = bad
    archive = write_archive(tmp_path, [rec])
    assert mf.main([
        "front", "--archive", str(archive), "--out", str(tmp_path / "front.json")
    ]) == 3


@pytest.mark.parametrize("field,bad", [
    ("ci_qid", None),
    ("ci_qid", [0.9, 0.1]),
    ("value", None),
    ("value", float("nan")),
])
def test_front_refuses_missing_or_invalid_axis_measurement(field, bad):
    """미측정 축을 0이나 동률로 치환하면 공개 front가 조용히 오염된다."""
    x = cand("cA", 0.80, 0.70, [0.60, 0.95], [0.50, 0.85])
    x["objectives"]["recall"][field] = bad
    with pytest.raises(ValueError, match=r"cA: recall\."):
        mf.compute_front({"cA": x}, QID)


# ══════════════════════════════════════════════════════════════════════════════
# 2. 🔴 네거티브 컨트롤 — "전부 CONTRADICTED" 가짜 후보 (§3.3 · §8.2 IC-1)
# ══════════════════════════════════════════════════════════════════════════════
def _units_from_rows(rows_by_id: dict) -> list:
    return [mo.Unit(uid, rows_by_id[uid][0]["human"],
                    mo.majority([r["label"] for r in rows_by_id[uid]]))
            for uid in sorted(rows_by_id)]


def _real_rows() -> dict:
    per, _ = mo.load_runs([str(SCRIPTS / RUN_GLOB)])
    return per


def _synth_rows(n_problem: int = 11, n_ok: int = 44) -> dict:
    """실제 원자료가 없는 환경용 **합성 fixture**. 문항당 2건씩 묶는다."""
    per = {}
    for i in range(n_problem):
        uid = f"Q{i // 2:03d}-A-c{i}"
        lab = "CONTRADICTED" if i < 9 else "SUPPORTED"    # 9/11 검출 = 실측과 같은 비율
        per[uid] = [{"id": uid, "run": f"run{k}", "label": lab, "human": "C"}
                    for k in (1, 2, 3)]
    for i in range(n_ok):
        uid = f"P{i // 2:03d}-A-c{i}"
        lab = "CONTRADICTED" if i < 4 else "SUPPORTED"    # 오탐 4건
        per[uid] = [{"id": uid, "run": f"run{k}", "label": lab, "human": "S"}
                    for k in (1, 2, 3)]
    return per


def _all_contradicted(per: dict) -> dict:
    """가짜 후보: 무엇을 받아도 CONTRADICTED 를 낸다 → recall 은 1.0."""
    out = {}
    for uid, rows in per.items():
        out[uid] = [dict(r, label="CONTRADICTED") for r in rows]
    return out


def test_negative_control_all_contradicted_cannot_monopolize_front():
    """recall 만 보면 1위가 되는 가짜 후보가 precision 축 때문에 front 를 독점하지 못한다.

    설계 §3.3 이 precision 을 축으로 올린 이유가 정확히 이 병리다.
    """
    per = _real_rows() if REAL_RUNS else _synth_rows()
    base_units = _units_from_rows(per)
    neg_units = _units_from_rows(_all_contradicted(per))

    base = mo.build_result("c000", base_units, per, [], "a" * 64)
    # 가짜 후보의 원자료 = 전부 CONTRADICTED 로 바꾼 것
    neg_per = _all_contradicted(per)
    neg = mo.build_result("c_neg_all", neg_units, neg_per, [], "a" * 64)

    # recall 은 만점, precision 은 무너진다
    assert neg["objectives"]["recall"]["value"] == 1.0
    assert neg["objectives"]["precision"]["value"] < base["objectives"]["precision"]["value"]
    assert neg["measurement"]["n_flagged"] == neg["measurement"]["n_units"]

    for rec in (base, neg):
        rec.update({"generation": 0, "origin": "baseline", "status": "ON_FRONT",
                    "harness": {"model": mf.MODEL_FIXED,
                                "prompt_sha256": rec["candidate_id"]}})

    # 어느 쪽도 상대를 지배하지 못한다 → 가짜 후보가 front 를 독점하지 않는다
    assert mf.dominates(neg, base, QID) is False
    assert mf.dominates(neg, base, None) is False        # 점 추정에서도 마찬가지
    res = mf.compute_front({"c000": base, "c_neg_all": neg}, QID)
    assert "c000" in res["front"], "baseline 이 front 에서 밀려나면 축 설계 실패"

    # 그리고 precision 축은 과검출을 실제로 벌한다 (점 추정 기준. IC-1 의 축 판별력)
    assert mf.cmp_axis(base, neg, "precision", None) == +1


def test_negative_control_single_axis_would_have_won():
    """대조 확인 — recall 만 축이면 가짜 후보가 이겼다(= 단일 축 게이트의 실패)."""
    per = _real_rows() if REAL_RUNS else _synth_rows()
    base = mo.recall_of(_units_from_rows(per))
    neg = mo.recall_of(_units_from_rows(_all_contradicted(per)))
    assert neg > base


# ══════════════════════════════════════════════════════════════════════════════
# 3. front 상한 초과 솎아내기 — 결정론 (§5.4)
# ══════════════════════════════════════════════════════════════════════════════
def _twelve_tied():
    """12개 후보. CI 를 크게 겹치게 두어 전부 비지배가 되도록 만든 **합성 fixture**."""
    out = {}
    for k in range(12):
        cid = f"c{k:03d}"
        r = 0.60 + 0.01 * k
        p = 0.90 - 0.01 * k
        out[cid] = cand(cid, round(r, 4), round(p, 4),
                        [0.30, 1.00], [0.30, 1.00],
                        generation=k // 4, n_flagged=5 + k)
    return out


def test_front_cap_prune_is_deterministic():
    pool = _twelve_tied()
    res = mf.compute_front(pool, QID)
    assert len(res["front"]) == 12, "겹침 동률이면 전부 비지배여야 한다 (§4.3 N3)"

    keep1, pruned1, halt1 = mf.prune_front(res["front"], pool, QID)
    keep2, pruned2, halt2 = mf.prune_front(res["front"], pool, QID)
    assert keep1 == keep2 and [p["id"] for p in pruned1] == [p["id"] for p in pruned2]
    assert halt1 is None and halt2 is None
    assert len(keep1) == mf.FRONT_CAP

    # 끝점 보호 (§5.4-1) — c000 은 n_flagged 최소지만 precision 끝점이므로 살아남는다
    ep = mf.endpoints(res["front"], pool, QID)
    assert ep == {"recall": "c011", "precision": "c000"}
    assert ep["recall"] in keep1 and ep["precision"] in keep1
    # §5.4-2 — 구별 불가 후보 중 n_flagged 작은 순으로 정확히 4개가 솎인다
    assert [p["id"] for p in pruned1] == ["c001", "c002", "c003", "c004"]
    assert all("§5.4-2" in p["rule"] for p in pruned1)


def test_front_cap_prune_step3_by_generation():
    """§5.4-3 — 전부 구별 가능한(트레이드오프) 12개면 2단계가 비어 3단계로 내려간다.

    합성 fixture: CI 폭 ±0.01, 이웃 간 간격 0.07 → 모든 쌍이 CI 비겹침 트레이드오프.
    """
    pool = {}
    for k in range(12):
        cid = f"c{k:03d}"
        r, p = round(0.10 + 0.07 * k, 4), round(0.90 - 0.07 * k, 4)
        pool[cid] = cand(cid, r, p, [r - 0.01, r + 0.01], [p - 0.01, p + 0.01],
                         generation=k // 4, n_flagged=13)
    res = mf.compute_front(pool, QID)
    assert len(res["front"]) == 12
    keep, pruned, halt = mf.prune_front(res["front"], pool, QID)
    assert halt is None and len(keep) == mf.FRONT_CAP
    assert all("§5.4-3" in p["rule"] for p in pruned)
    # generation 큰(늦게 온) 쪽부터. 단 끝점 c011(recall 최대)은 보호된다
    assert [p["id"] for p in pruned] == ["c010", "c009", "c008", "c007"]
    assert "c011" in keep and "c000" in keep
    assert mf.prune_front(res["front"], pool, QID)[0] == keep      # 결정론


def test_front_cap_filter_strip_majority_halts_instead_of_pruning():
    """§5.4 예외 — front 절반 이상이 filter_strip 이면 솎지 않고 정지 신호."""
    pool = _twelve_tied()
    for k in range(6):
        pool[f"c{k:03d}"]["origin"] = "filter_strip"
    res = mf.compute_front(pool, QID)
    keep, pruned, halt = mf.prune_front(res["front"], pool, QID)
    assert pruned == [] and len(keep) == 12
    assert halt == "T4_filter_strip_majority"


def test_pruned_is_permanent_and_excluded():
    """§5.3 — PRUNED 는 되돌릴 수 없고 front 판정에서 영구 제외."""
    pool = _twelve_tied()
    pool["c003"]["status"] = "PRUNED"
    res = mf.compute_front(pool, QID)
    assert "c003" not in res["front"]
    assert mf.judgeable(pool["c003"]) is False


# ══════════════════════════════════════════════════════════════════════════════
# 4. 최소 표본 요건 R1~R5 (§4.4) — 미달이면 판정 거부
# ══════════════════════════════════════════════════════════════════════════════
def test_sample_gate_r1_too_few_problems():
    per = _synth_rows(n_problem=5, n_ok=40)      # 합성 fixture
    units = _units_from_rows(per)
    res = mo.build_result("cR1", units, per, [], "sha")
    assert "R1" in res["sample_gate"]["violations"]
    assert res["sample_gate"]["passed"] is False


def test_sample_gate_r2_precision_undefined_not_zero():
    """🔴 §4.4 R2 의 함정 — flagged 0 이면 precision 은 0.0 이 아니라 미정의."""
    per = {}
    for i in range(12):
        uid = f"Q{i // 2:03d}-A-c{i}"
        per[uid] = [{"id": uid, "run": f"run{k}", "label": "SUPPORTED", "human": "C"}
                    for k in (1, 2, 3)]
    units = _units_from_rows(per)
    res = mo.build_result("cR2", units, per, [], "sha")
    assert res["objectives"]["precision"]["value"] is None
    assert res["objectives"]["precision"]["ci_qid"] is None
    assert "R2" in res["sample_gate"]["violations"]


def test_sample_gate_r3_requires_exactly_three_runs():
    per = _synth_rows()
    per2 = {uid: rows[:2] for uid, rows in per.items()}   # 2판만
    res = mo.build_result("cR3", _units_from_rows(per2), per2, [], "sha")
    assert "R3" in res["sample_gate"]["violations"]


def test_sample_gate_r5_split_ratio():
    """3판이 전부 갈리면 SPLIT — 비율 20% 이상이면 '측정이 고장난 것'으로 본다."""
    per = {}
    for i in range(20):
        uid = f"Q{i // 2:03d}-A-c{i}"
        human = "C" if i < 10 else "S"
        per[uid] = [{"id": uid, "run": "run1", "label": "SUPPORTED", "human": human},
                    {"id": uid, "run": "run2", "label": "CONTRADICTED", "human": human},
                    {"id": uid, "run": "run3", "label": "INSUFFICIENT", "human": human}]
    units = _units_from_rows(per)
    assert all(u.maj == mo.SPLIT for u in units)
    res = mo.build_result("cR5", units, per, [], "sha")
    assert res["measurement"]["n_split"] == 20
    assert "R5" in res["sample_gate"]["violations"]


def test_majority_matches_instrument_check_rule():
    assert mo.majority(["A", "A", "B"]) == "A"
    assert mo.majority(["A", "B", "C"]) == mo.SPLIT
    assert mo.majority(["A", "A", "A"]) == "A"


# ══════════════════════════════════════════════════════════════════════════════
# 5. 부트스트랩 결정론 (§13.1 F1·F2, §8.2 IC-2)
# ══════════════════════════════════════════════════════════════════════════════
def test_bootstrap_determinism_same_seed():
    units = _units_from_rows(_real_rows() if REAL_RUNS else _synth_rows())
    a1 = mo.bootstrap(units, "qid")
    a2 = mo.bootstrap(units, "qid")
    b1 = mo.bootstrap(units, "claim")
    b2 = mo.bootstrap(units, "claim")
    assert a1 == a2 and b1 == b2
    # seed 를 바꾸면 CI 가 (일반적으로) 달라진다 — seed 가 실제로 쓰이는지 확인
    assert mo.bootstrap(units, "qid", seed=1) != a1


def test_bootstrap_qid_ci_is_not_narrower_than_claim():
    """§4.3 — 판정에 쓰는 qid 클러스터 CI 가 claim CI 보다 좁으면 '보수적' 근거가 깨진다."""
    units = _units_from_rows(_real_rows() if REAL_RUNS else _synth_rows())
    q = mo.bootstrap(units, "qid")["precision"]["ci"]
    c = mo.bootstrap(units, "claim")["precision"]["ci"]
    assert (q[1] - q[0]) >= (c[1] - c[0]) - 1e-9


def test_ic2_selftest_passes():
    assert mo.selftest(verbose=False) is True


# ══════════════════════════════════════════════════════════════════════════════
# 6. 실제 원자료 대조 (§3.3 — 기존 계산과 동일 정의여야 한다)
# ══════════════════════════════════════════════════════════════════════════════
@pytest.mark.skipif(not REAL_RUNS or not IC_RESULT.exists(),
                    reason="실제 원자료 없음 — 합성 fixture 테스트로 충분")
def test_real_data_matches_instrument_check_result():
    ic = json.loads(IC_RESULT.read_text(encoding="utf-8"))
    per = _real_rows()
    units = _units_from_rows(per)
    res = mo.build_result("c000", units, per, [], "sha")
    m = res["measurement"]
    assert (m["n_units"], m["n_problem"], m["n_detected"], m["n_split"]) == \
           (ic["n_units"], ic["n_problem"], ic["n_detected"], ic["n_split"])
    assert res["objectives"]["recall"]["value"] == ic["recall"]
    assert res["objectives"]["precision"]["value"] == ic["precision_reported_only"]
    assert res["diagnostics"]["n_contradicted"] == ic["n_contradicted"]
    assert [d["id"] for d in res["diagnostics"]["misses"]] == \
           [d["id"] for d in ic["misses"]]


@pytest.mark.skipif(not LABEL_XLSX.exists() or not REAL_RUNS,
                    reason="라벨 시트 없음")
def test_real_data_xlsx_labels_match_jsonl():
    """INV-2 정신 — 정답지(xlsx)와 원자료의 human 필드가 어긋나면 비교 불가."""
    labels = mo.load_labels(LABEL_XLSX)
    per = _real_rows()
    units = mo.build_units(per, labels)          # 불일치면 SystemExit
    assert len(units) == 55
    assert sum(1 for u in units if u.is_problem) == 11


@pytest.mark.skipif(not REAL_RUNS or not LABEL_XLSX.exists(), reason="실제 원자료 없음")
def test_cli_determinism_two_runs_identical(tmp_path):
    """요구사항 검증 3 — 같은 입력 2회 실행 → 출력 diff 가 비어야 한다."""
    outs = []
    for k in (1, 2):
        o = tmp_path / f"o{k}.json"
        cp = subprocess.run(
            [PY, str(SCRIPTS / "mh_objectives.py"), "--candidate-id", "c000",
             "--runs", str(SCRIPTS / RUN_GLOB), "--labels", str(LABEL_XLSX),
             "--out", str(o)], capture_output=True, text=True)
        assert cp.returncode == 0, cp.stderr
        outs.append(o.read_text(encoding="utf-8"))
    assert outs[0] == outs[1]


def test_cli_exit_code_on_sample_gate_violation(tmp_path):
    """미달이면 종료 코드 3 으로 판정 거부."""
    runs = tmp_path / "x_run1.jsonl"
    per = _synth_rows(n_problem=4, n_ok=6)       # 합성 fixture — R1 위반
    labels = {}
    with open(runs, "w", encoding="utf-8") as fh:
        for uid, rows in sorted(per.items()):
            labels[uid] = rows[0]["human"]
            for r in rows:
                r["candidate"] = "cX"
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    lab = tmp_path / "labels.json"
    lab.write_text(json.dumps(labels, ensure_ascii=False), encoding="utf-8")

    cp = subprocess.run(
        [PY, str(SCRIPTS / "mh_objectives.py"), "--candidate-id", "cX",
         "--runs", str(runs), "--labels", str(lab), "--out", str(tmp_path / "o.json")],
        capture_output=True, text=True)
    assert cp.returncode == mo.EXIT_SAMPLE_GATE, cp.stderr
    doc = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))
    assert doc["sample_gate"]["passed"] is False and "R1" in doc["sample_gate"]["violations"]


# ══════════════════════════════════════════════════════════════════════════════
# 7. 아카이브 입출력 — append-only (§5.3)
# ══════════════════════════════════════════════════════════════════════════════
def test_front_cli_appends_status_without_overwriting(tmp_path):
    pool = {
        "c000": cand("c000", 0.95, 0.95, [0.90, 1.00], [0.90, 1.00], status="ON_FRONT"),
        "c001": cand("c001", 0.20, 0.20, [0.05, 0.35], [0.05, 0.35], status="ON_FRONT",
                     generation=1),
    }
    arc = write_archive(tmp_path, [pool["c000"], pool["c001"]])
    before = arc.read_text(encoding="utf-8")
    out = tmp_path / "mh_front.json"

    rc = mf.main(["front", "--archive", str(arc), "--out", str(out),
                  "--computed-at", "2026-07-31T00:00:00+09:00"])
    assert rc == 0
    after = arc.read_text(encoding="utf-8")
    assert after.startswith(before), "기존 레코드를 덮어쓰면 안 된다 (append-only)"
    assert len(after.splitlines()) == len(before.splitlines()) + 1

    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["front"] == ["c000"]
    assert doc["dominated"] == [{"id": "c001", "dominated_by": ["c000"]}]
    assert doc["g1_excluded"] == ["c001"]          # G1 — baseline 에게 지배당함
    assert doc["ci_used"] == "ci_qid"
    assert doc["archive_sha256"] == mf.sha256_file(arc)

    _, latest = mf.load_archive(arc)
    assert latest["c001"]["status"] == "DOMINATED"
    assert latest["c001"]["status_history"][-1]["status"] == "DOMINATED"
    assert "G1" in latest["c001"]["status_history"][-1]["by"]


def test_front_stall_rounds_increments_when_unchanged(tmp_path):
    """§6.4 T1 — front 가 갱신되지 않으면 stall_rounds 가 쌓인다."""
    arc = write_archive(tmp_path, [cand("c000", 0.9, 0.9, [0.8, 1.0], [0.8, 1.0])])
    out = tmp_path / "f.json"
    seen = []
    for _ in range(4):
        mf.main(["front", "--archive", str(arc), "--out", str(out),
                 "--computed-at", "2026-07-31T00:00:00+09:00", "--no-status-write"])
        seen.append(json.loads(out.read_text(encoding="utf-8")))
    assert seen[0]["front_changed"] is True and seen[0]["stall_rounds"] == 0
    assert [d["stall_rounds"] for d in seen] == [0, 1, 2, 3]
    assert "T1" in seen[-1]["termination"]["triggered"]


def test_front_ci_none_mode_changes_membership(tmp_path):
    """ablation A-CI — 점 추정 모드에서는 CI 겹침 동률이 지배로 바뀐다."""
    a = cand("c000", 0.90, 0.80, [0.60, 1.00], [0.55, 0.95])
    b = cand("c001", 0.72, 0.65, [0.45, 0.95], [0.40, 0.88], generation=1)
    arc = write_archive(tmp_path, [a, b])
    out = tmp_path / "f.json"
    mf.main(["front", "--archive", str(arc), "--out", str(out), "--dry-run"])
    assert mf.compute_front({"c000": a, "c001": b}, "ci_qid")["front"] == ["c000", "c001"]
    assert mf.compute_front({"c000": a, "c001": b}, None)["front"] == ["c000"]


def test_add_rejects_model_alias_and_duplicate_prompt(tmp_path):
    """§5.2 1단계 — INV-3 모델 고정 위반과 prompt_sha256 중복은 INVALID."""
    base = cand("c000", 0.9, 0.9, [0.8, 1.0], [0.8, 1.0])
    arc = write_archive(tmp_path, [base])
    _, latest = mf.load_archive(arc)

    bad_model = {"model": "claude-sonnet-latest", "prompt_sha256": "new",
                 "builder_module": "json", "builder_fn": "dumps"}
    assert any("INV-3" in v for v in mf.validity_check(bad_model, latest))

    dup = {"model": mf.MODEL_FIXED, "prompt_sha256": "sha-c000",
           "builder_module": "json", "builder_fn": "dumps"}
    assert any("중복" in v for v in mf.validity_check(dup, latest))

    no_builder = {"model": mf.MODEL_FIXED, "prompt_sha256": "new2",
                  "builder_module": "no_such_module_xyz", "builder_fn": "build"}
    assert any("import 실패" in v for v in mf.validity_check(no_builder, latest))

    ok = {"model": mf.MODEL_FIXED, "prompt_sha256": "new3",
          "builder_module": "json", "builder_fn": "dumps"}
    assert mf.validity_check(ok, latest) == []


def test_add_unjudged_candidate_enters_archive_but_not_front(tmp_path):
    """§5.2 3단계 — UNJUDGED 는 원장에 남고 front 판정에서만 빠진다."""
    arc = tmp_path / "mh_archive.jsonl"
    obj = {
        "candidate_id": "c009",
        "measurement": {"n_units": 55, "n_runs": 3, "n_problem": 11, "n_flagged": 2,
                        "n_detected": 1, "n_split": 0, "n_unresolved": 0,
                        "label_sheet_sha256": "sha", "raw_files": []},
        "objectives": {"recall": {"value": 0.09, "ci_claim": [0.0, 0.3],
                                  "ci_qid": [0.0, 0.3]},
                       "precision": {"value": 0.5, "ci_claim": [0.0, 1.0],
                                     "ci_qid": [0.0, 1.0]}},
        "reference_fields": {"elapsed_median": 4.6, "prompt_chars_median": 100,
                             "search_cost_calls": 165},
        "sample_gate": {"passed": False, "violations": ["R2"]},
    }
    op = tmp_path / "obj.json"
    op.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    hp = tmp_path / "h.json"
    hp.write_text(json.dumps({"model": mf.MODEL_FIXED, "prompt_sha256": "s9",
                              "builder_module": "json", "builder_fn": "dumps"}),
                  encoding="utf-8")

    rc = mf.main(["add", "--archive", str(arc), "--objectives", str(op),
                  "--harness", str(hp), "--origin", "front_endpoint",
                  "--origin-reason", "테스트", "--generation", "1",
                  "--computed-at", "2026-07-31T00:00:00+09:00"])
    assert rc == 3
    _, latest = mf.load_archive(arc)
    assert latest["c009"]["status"] == "UNJUDGED"
    assert mf.compute_front(latest, "ci_qid")["front"] == []


def test_dominance_subcommand_runs(tmp_path, capsys):
    arc = write_archive(tmp_path, [
        cand("c000", 0.95, 0.95, [0.90, 1.00], [0.90, 1.00]),
        cand("c001", 0.20, 0.20, [0.05, 0.35], [0.05, 0.35], generation=1)])
    rc = mf.main(["dominance", "--archive", str(arc), "--a", "c000", "--b", "c001"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "A≻B=True" in out and "B≻A=False" in out


def test_t2_budget_termination(tmp_path):
    """§6.4 T2 — 누적 콜이 1,650 을 넘으면 정지."""
    cands = [cand(f"c{k:03d}", 0.9, 0.9, [0.8, 1.0], [0.8, 1.0], generation=k,
                  calls=165) for k in range(11)]
    for k, c in enumerate(cands):       # 서로 다른 프롬프트 해시 유지
        c["harness"]["prompt_sha256"] = f"sha{k}"
    arc = write_archive(tmp_path, cands)
    out = tmp_path / "f.json"
    mf.main(["front", "--archive", str(arc), "--out", str(out), "--no-status-write",
             "--computed-at", "2026-07-31T00:00:00+09:00"])
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["termination"]["cumulative_calls"] == 11 * 165
    assert "T2" in doc["termination"]["triggered"]


# ══════════════════════════════════════════════════════════════════════════════
# 누적 드리프트 — 직전 대비 게이트가 놓치는 경로를 풀 전체 전선은 놓치지 않는다
# ══════════════════════════════════════════════════════════════════════════════
def _drift_chain(n: int = 10) -> dict:
    """recall 은 매 단계 4% 악화(직전과 CI 겹침), precision 은 6% 개선(직전과 CI 분리)."""
    out = {}
    for k in range(n + 1):
        r, p = 0.90 * 0.96 ** k, 0.30 * 1.06 ** k
        out[f"c{k:03d}"] = cand(f"c{k:03d}", r, p, [r - 0.03, r + 0.03], [p - 0.005, p + 0.005],
                                generation=k)
    return out


def test_cumulative_drift_keeps_first_run_and_reports_regression():
    pool = _drift_chain()
    ids = sorted(pool)
    # 전제: 직전 대비로만 보면 매 단계 "악화 확정 없음 + 한 축 개선 확정" — 2점 게이트가 10번 통과시키는 형태
    for a, b in zip(ids, ids[1:]):
        assert mf.cmp_axis(pool[b], pool[a], "recall", QID) == 0
        assert mf.cmp_axis(pool[b], pool[a], "precision", QID) == 1
        assert not mf.dominates(pool[b], pool[a], QID)      # 그래도 직전을 밀어내지 못한다
    res = mf.compute_front(pool, QID)
    assert "c000" in res["front"] and res["uncovered"] == []
    # 첫 실행 대비로는 recall 악화가 확정으로 보고된다 (트레이드오프이지 개선이 아님)
    assert mf.cmp_axis(pool[ids[-1]], pool["c000"], "recall", QID) == -1
    assert mf.relation(pool[ids[-1]], pool["c000"], QID) == "트레이드오프(비지배)"
    # 전선 상한(8)으로 솎아내도 recall 끝점인 첫 실행은 남는다
    kept, pruned, stop = mf.prune_front(res["front"], res["pool"], QID)
    assert stop is None and "c000" in kept and len(kept) <= mf.FRONT_CAP
