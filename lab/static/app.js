/* Pareto Frontier Lab — 화면 로직과 SVG (사분면 지도, 8각 레이더 카드).
 *
 * 이 파일은 그리기만 한다. 지배·전선·판정·레이더 눈금은 서버(judge.py, radar.py)가 계산해
 * `verdict`·`live`·`stairs`·`radar`·`bubble`로 내려주고, 여기서는 그 값을 읽어 놓을 뿐이다.
 * 서버·사용자에게서 온 문자열은 textContent 와 setAttribute 로만 DOM 에 들어간다.
 */
"use strict";

// ── 화면 언어 (한/영) ──────────────────────────────────────────────────────
// 한국어 문자열이 키다. 영어 화면에서만 파일 끝의 사전(enDict)을 거친다. 언어는 화면을 열 때 한 번 정하고
// (주소의 ?lang=en|ko 가 저장값보다 우선), 바꾸면 화면을 다시 연다. 서버·원장으로 가는 값은 언어와 무관하다.
function pickLang() {
  const q = new URLSearchParams(location.search).get("lang");
  if (q === "en" || q === "ko") return q;
  try { return window.localStorage.getItem("pfl-lang") === "en" ? "en" : "ko"; } catch (e) { return "ko"; }
}
const LANG = pickLang();
const EN = LANG === "en" ? enDict() : {};
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const PLURAL = /\{(\d)\|((?:[^|{}]|\{\d\})*)\|((?:[^|{}]|\{\d\})*)\}/g;
function tr(ko, ...args) {
  // {0}·{1}… 자리에 args 를 넣는다. 영어 문장은 자리 순서를 바꾸거나(어순) 안 쓸 수 있다(조사)
  // 영어 값의 {0|단수|복수} 는 args[0] 이 1 이면 앞, 아니면 뒤를 고른다 (한국어 키에는 없는 꼴이다)
  const s = has(EN, ko) ? EN[ko] : ko;
  if (!args.length) return s;
  return s.replace(PLURAL, (m, i, one, many) => (Number(args[i]) === 1 ? one : many)).replace(/\{(\d)\}/g, (m, i) => String(args[i]));
}
// 서버가 글자로만 주는 닫힌 어휘(잠정 라벨·바퀴살 사유·카드 머리말): 사전에 있으면 영어로 바꾼다
const trs = (s) => (typeof s === "string" && has(EN, s) ? EN[s] : s);
// 서버가 영어판 필드(*_en)를 함께 주는 문장: 영어 화면이면 그쪽을 쓴다
const en = (ko, enText) => (LANG === "en" && enText !== undefined ? enText : ko);
// 오류 문장: 한국어는 서버 문장 그대로다. 영어는 서버가 함께 준 영어판(message_en, 세부 사유까지 같다)을 쓰고,
// 그 필드가 없는 응답(옛 서버·프록시)만 오류 코드에서 옮긴다
const errMsg = (e) => (LANG !== "en" ? e.message : e.message_en || (e.code ? enError(e.code) : e.message));

const SVG = "http://www.w3.org/2000/svg";
const VERDICT = {
  "ADOPT": { name: tr("채택"), cls: "adopt", shape: "diamond" },
  "KEEP_ON_FRONT": { name: tr("전선 위 보존"), cls: "keep", shape: "circle" },
  "REJECT": { name: tr("탈락"), cls: "reject", shape: "square" },
  "UNRESOLVED": { name: tr("미결"), cls: "unres", shape: "triangle" },
  "INCOMPARABLE": { name: tr("비교불가"), cls: "incomp", shape: "hatch" },
  "NOT_MEASURED": { name: tr("미측정"), cls: "notm", shape: "dotted" },
  "BASELINE": { name: tr("기준선"), cls: "base", shape: "origin" },      // 판정이 아니라 표식
};
const RELATION = {
  "dominates": tr("기준선을 지배"), "dominated": tr("기준선에게 지배당함"), "tradeoff": tr("상충 확정"),
  "unresolved": tr("미결 (구간 겹침)"), "tie": tr("동률 (맞닿음)"),
};
const SYMBOL = { ">": tr("이 구성이 나음"), "<": tr("기준선이 나음"), "=": tr("맞닿음"), "~": tr("겹침 · 미결") };
const TYPE = { baseline: tr("기준선"), repo: tr("레포"), skill: tr("스킬"), pipeline: tr("파이프라인"), harness: tr("하네스") };
const KIND = { add: tr("더하기"), remove: tr("빼기") };
const EVENT = {
  dataset_created: tr("Dataset 생성"), config_measured: tr("측정 제출"), candidate_predicted: tr("예측"),
  reference_recorded: tr("참고 필드 기록 · 판정 없음"), decision: tr("결정"), intake_failed: tr("투입 실패"),
  target_set_certified: tr("겨냥셋 인증"),
};
const ACTION = { deactivate: tr("비활성"), reactivate: tr("되살림"), set_baseline: tr("기준선 지정"), void: tr("무효 처리"), note: tr("메모") };
// 레이더 바퀴살: 위 반원 성능 4, 아래 반원 운영 4. 순서와 각도는 고정이다 (04 §4.3).
const WHEEL = ["accuracy", "stability", "safety", "decisiveness", "autonomy", "speed", "economy", "simplicity"];
const REF = {
  accuracy: { name: tr("정확성"), deg: 157.5 }, stability: { name: tr("안정성"), deg: 112.5 },
  safety: { name: tr("안전성"), deg: 67.5 }, decisiveness: { name: tr("결정률"), deg: 22.5 },
  autonomy: { name: tr("자동성"), deg: -22.5 }, speed: { name: tr("속도"), deg: -67.5 },
  economy: { name: tr("경제성"), deg: -112.5 }, simplicity: { name: tr("간결성"), deg: -157.5 },
};
const SPOKE_SYM = {
  "▲": ["win", tr("이김")], "▼": ["lose", tr("짐")], "~": ["unres", tr("겹침")], "=": ["touch", tr("맞닿음")], "·": ["touch", tr("비교 보류 (CI 없음)")],
};
// 범례 첫 줄에 나올 수 있는 판정 모양 (기준선·채택·상충·탈락·미결·추정)
const SHAPES = [["BASELINE", tr("기준선")], ["ADOPT", tr("채택")], ["KEEP_ON_FRONT", tr("상충(보존)")], ["REJECT", tr("탈락")], ["UNRESOLVED", tr("미결")], ["PREDICTED", tr("추정")]];
const SHELF = [["not_measured", tr("미측정")], ["incomparable", tr("비교불가")], ["unknown", tr("추정 불가")], ["void", tr("무효")]];
const SYNTH = tr("가상 값");
// 빼기 후보의 판정어(harness_diet 어휘)는 한국어 뜻을 주 라벨로, 영문은 작은 태그로 병기한다
const DIET_KO = {
  "REMOVE": tr("제거 권고"), "KEEP": tr("유지"), "TEST_THIN": tr("조건부 검토"), "EQUAL": tr("동률"),
  "UNRESOLVED": tr("미결"), "NOT_MEASURED": tr("미측정"), "INCOMPARABLE": tr("비교불가"),
};
// 아이콘은 글리프가 아니라 선 SVG 로 그린다 (stroke = currentColor)
const ICONS = {
  close: "M6 6l12 12M18 6L6 18",
  info: "M12 8h.01M11 12h1v5h1M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18z",
  check: "M5 12.5l4.5 4.5L19 7.5",
  copy: "M9 9h10v10H9zM5 15V5h10",
  alert: "M12 8v5M12 16.5h.01M10.3 3.9L2.6 17.5a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
};

const S = { list: [], ds: null, view: null, stairs: false, land: null, sheet: "peek", route: null, opener: null };
const $ = (id) => document.getElementById(id);
const app = $("app");

// ── DOM 생성기 ─────────────────────────────────────────────────────────────
function fill(node, props, kids) {
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "text") node.textContent = String(v);
    else if (k.startsWith("on")) { if (typeof v === "function") node.addEventListener(k.slice(2), v); }
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  for (const kid of kids.flat(3)) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return node;
}
const h = (tag, props, ...kids) => fill(document.createElement(tag), props, kids);
const sv = (tag, props, ...kids) => fill(document.createElementNS(SVG, tag), props, kids);
// append·replaceChildren 은 null 과 배열을 글자로 바꿔 넣으므로 항상 이 둘을 거친다
const add = (node, ...kids) => fill(node, null, kids);
const put = (node, ...kids) => { node.replaceChildren(); return fill(node, null, kids); };

function fmt(v) {
  // 유효숫자 4자리. 부동소수 잡음(6.9e-18 같은 값)은 0 이고, 지수 표기는 절대 내지 않는다.
  if (typeof v !== "number" || !isFinite(v)) return "—";
  if (Math.abs(v) < 1e-12) return "0";
  const n = Number(v.toPrecision(4)), s = String(n);
  if (!s.includes("e")) return s;
  return Math.abs(n) >= 1 ? n.toFixed(0) : n.toFixed(12).replace(/0+$/, "").replace(/\.$/, "");
}
function signed(v) {
  const s = fmt(v);
  return v > 0 && s !== "0" ? "+" + s : s;
}
function delta3(v) {
  // 레이더 Δ(-1~1)는 소수 셋째 자리로 맞춰 적는다. 표시만 그렇고 값은 서버가 준 그대로다
  if (typeof v !== "number" || !isFinite(v)) return "—";
  const s = Math.abs(v).toFixed(3);
  return (Number(s) === 0 ? "" : v > 0 ? "+" : "-") + s;
}
// 구간 [lo, hi] 는 좁은 칸에서도 쉼표 뒤에서 갈라지지 않는 한 조각이다
const ciBox = (lo, hi) => h("span", { class: "nb", text: `[${fmt(lo)}, ${fmt(hi)}]` });
const enc = encodeURIComponent;
const axisLabel = (a) => a.name + (a.unit ? "(" + a.unit + ")" : "");
const say = (text) => { $("live").textContent = ""; window.setTimeout(() => { $("live").textContent = text; }, 30); };
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const isPhone = () => window.matchMedia("(max-width: 699px)").matches;
const synthBadge = (view) => (view.dataset.synthetic ? h("span", { class: "synth-badge", text: SYNTH }) : null);
const ico = (name) => sv("svg", { class: "ico", viewBox: "0 0 24 24", "aria-hidden": "true" }, sv("path", { d: ICONS[name] }));
function josa(word, withBatchim, without) {
  // 조사 선택(을/를, 이/가, 과/와). 한글은 받침, 숫자·영문은 읽는 소리로 가린다. judge.josa 와 같은 규칙이다.
  const last = String(word).slice(-1), code = last.charCodeAt(0);
  if (code >= 0xac00 && code <= 0xd7a3) return (code - 0xac00) % 28 ? withBatchim : without;
  if (last >= "0" && last <= "9") return "013678".includes(last) ? withBatchim : without;
  return "lmnr".includes(last.toLowerCase()) ? withBatchim : without;
}
// "가상" 표시는 상단 띠와 레이더 카드 배지 두 곳에서만 한다. 이름 끝의 "(가상)"·"(가상 값)"은 화면에서만 뗀다(데이터는 그대로)
const SYNTH_SUFFIX = /\s*\((가상|가상 값)\)\s*$/;
const plain = (text) => String(text).replace(SYNTH_SUFFIX, "");
// 제목이 이미 id 로 시작하면 id 를 한 번만 적는다 ("c000 · c000 · 기준선" 방지)
const nameOf = (c) => { const t = plain(c.title || ""); return t && t !== c.id ? (t.startsWith(c.id) ? t : c.id + " · " + t) : c.id; };
// 판정 라벨: 한국어 뜻 + (빼기 후보면) 영문 판정어 태그
const verdictLabel = (v) => [v.name, v.tag ? h("code", { class: "enum", text: v.tag }) : null];

// ── 서버 ───────────────────────────────────────────────────────────────────
async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  let res;
  try {
    res = await fetch(path, opt);
  } catch (e) {
    $("offline").hidden = false;
    app.classList.add("stale");
    throw { code: "offline", message: tr("서버에 연결할 수 없습니다") };
  }
  $("offline").hidden = true;
  app.classList.remove("stale");
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok) {
    if (data && data.error) throw Object.assign(data.error, { message: errMsg(data.error) });
    throw { code: "http_" + res.status, message: tr("오류 ") + res.status };
  }
  // 시드(demo·e4)의 이름·설명은 앱이 싣는 글이다. 영어 화면에서만 표시용으로 옮긴다(원장 화면의 원문은 그대로)
  if (LANG === "en" && body === undefined && /^api\/datasets(\/(demo|e4))?$/.test(path)) seedEn(data, enSeed());
  return data;
}

function seedEn(node, dict) {
  for (const k of Object.keys(node || {})) {
    if (typeof node[k] === "string") { if (has(dict, node[k])) node[k] = dict[node[k]]; }
    else if (node[k] && typeof node[k] === "object") seedEn(node[k], dict);
  }
}

// ── 값 읽기 (그리기용) ─────────────────────────────────────────────────────
function span(cfg, key) {
  // [lo, 점, hi] — 실측은 CI, 예측은 범위
  if (cfg.status === "measured") {
    const v = cfg.measurement && cfg.measurement.values ? cfg.measurement.values[key] : null;
    if (!v || typeof v.value !== "number") return null;
    return v.ci ? [v.ci[0], v.value, v.ci[1]] : [v.value, v.value, v.value];
  }
  const r = cfg.prediction && cfg.prediction.ranges ? cfg.prediction.ranges[key] : null;
  return r ? [r.lo, (r.lo + r.hi) / 2, r.hi] : null;
}
function ghost(cfg, key) {
  const r = cfg.status === "measured" && cfg.prediction ? cfg.prediction.ranges[key] : null;
  return r ? [r.lo, (r.lo + r.hi) / 2, r.hi] : null;
}
function verdictOf(cfg) {
  // 표식은 '현재 기준선 대비 판정'(live)을 그린다. live 가 없으면 제출 당시 판정이다.
  if (cfg.status !== "measured") return { code: null, name: trs(cfg.provisional.label), tag: null, cls: cfg.provisional.kind, shape: "hollow" };
  const live = cfg.live || {};
  const code = live.verdict || cfg.verdict.verdict;
  const v = VERDICT[code] || VERDICT.NOT_MEASURED;
  const rel = live.vs_baseline ? live.vs_baseline.relation : null;
  let name = v.name + (code === "KEEP_ON_FRONT" && rel === "tie" ? tr(" (동률)") : ""), tag = null;
  if (live.diet) tag = live.diet;                          // 빼기 후보는 harness_diet 어휘를 태그로 병기
  else if (cfg.kind === "remove" && (code === "NOT_MEASURED" || code === "INCOMPARABLE")) tag = code;
  if (tag) name = DIET_KO[tag] || name;
  return { code, name, tag, cls: v.cls, shape: v.shape };
}
function reasonText(vd, m) {
  // 판정 근거 문장. 한국어는 서버가 판정할 때 쓴 문장(원장에 저장된 그대로)이다. 영어는 같은 판정의 코드
  // (verdict·relation·baseline_id)와 측정의 겨냥 범위를 글로 옮길 뿐이고, 판정을 다시 하지 않는다. m = 그 측정
  if (LANG !== "en") return vd.reason;
  const who = vd.baseline_id ? "baseline " + vd.baseline_id : "the baseline", rel = vd.relation, code = vd.verdict;
  if (code === "INCOMPARABLE") return "Incomparable — the cohort is missing or differs from this Dataset's. Re-measure on the same eval set under the same conditions.";
  if (code === "NOT_MEASURED") {
    const target = m ? m.target : null;
    return target && target.scope === "targeted" && target.reach === 0
      ? "Not measured — target reach is 0. A missed target cannot be told apart from a net effect of zero."
      : "Not measured — a verdict axis has no value or no CI. It is not filled in with 0 or a tie.";
  }
  if (code === "BASELINE") return "Baseline — the current system. The origin of the comparison.";
  const over = rel && S.view ? S.view.dataset.axes.filter((a) => rel.axes[a.key] === "~").map((a) => a.name).join(", ") : "";
  const text = code === "ADOPT" ? "Adopt — dominates " + who + "."
    : code === "REJECT" ? "Reject — dominated by " + who + "."
      : code === "UNRESOLVED" ? "Unresolved — its CIs overlap " + who + "'s (" + over + "). Re-measure with a larger cohort."
        : rel && rel.relation === "tie" ? "Kept on front — tied with " + who + " (touching on every axis)."
          : "Kept on front — a confirmed trade-off against " + who + ". A person decides.";
  return text + " (assuming the intervals contain the true values)";
}
// 선반의 사유: 측정된 구성은 판정 근거, 그 밖(무효·추정 불가)은 서버의 짧은 문구
const shelfText = (c) => (c.status === "measured" && !c.void ? reasonText(c.verdict, c.measurement) : trs(c.shelf_reason));
function stateText(cfg) {
  if (cfg.void) return tr("무효");
  if (cfg.status === "predicted") return tr("추정 (실측 전)");
  if (!cfg.active) return tr("비활성");
  if (!cfg.in_pool) return tr("지도 밖");
  return cfg.live.on_front ? tr("전선 위") : tr("{0}에게 지배당함", cfg.live.dominated_by.join("·"));
}
const byId = (id) => S.view.configs.find((c) => c.id === id);
function whyText(c, view) {
  // 판정의 이유 한 줄: 어느 축에서 기준선보다 못한가 / 구간이 겹치는가. 서버가 준 축별 기호를 글로 옮길 뿐이다
  const rel = c.live && c.live.vs_baseline ? c.live.vs_baseline.axes : null;
  if (!rel || !view.baseline) return null;
  const pick = (sym) => view.dataset.axes.filter((a) => rel[a.key] === sym && span(c, a.key))
    .map((a) => a.name + " " + signed(span(c, a.key)[1] - view.baseline.values[a.key].value));
  if (c.live.verdict === "KEEP_ON_FRONT" && pick("<").length) return tr("{0}에서 기준선보다 못해 상충입니다.", pick("<").join(", "));
  if (c.live.verdict === "UNRESOLVED" && pick("~").length) return tr("{0}의 구간이 기준선과 겹쳐 미결입니다.", pick("~").join(", "));
  return null;
}
// 축별 기호(서버 값) → 표에 쓰는 글리프와 색 클래스
const AXIS_MARK = { ">": ["win", "▲"], "<": ["lose", "▼"], "~": ["unres", "~"], "=": ["touch", "="] };
const baselineCfg = (view) => (view.dataset.baseline_id_now ? byId(view.dataset.baseline_id_now) : null);
function fadedByOthers(cfg, view) {
  // 기준선이 아닌 다른 구성에게 지배당했는가 (서버가 준 목록을 읽을 뿐이다)
  if (!cfg.live || cfg.is_baseline) return false;
  return cfg.live.dominated_by.some((id) => id !== view.dataset.baseline_id_now);
}

// ── 표식 ───────────────────────────────────────────────────────────────────
function shape(kind, r) {
  if (kind === "diamond") return sv("polygon", { class: "shape", points: `0,${-r * 1.25} ${r * 1.25},0 0,${r * 1.25} ${-r * 1.25},0` });
  if (kind === "square") return sv("rect", { class: "shape", x: -r, y: -r, width: 2 * r, height: 2 * r });
  if (kind === "triangle") return sv("polygon", { class: "shape", points: `0,${-r * 1.2} ${r * 1.15},${r * 0.85} ${-r * 1.15},${r * 0.85}` });
  if (kind === "hatch") {
    return sv("g", { class: "shape open" }, sv("circle", { r }),
      sv("path", { d: `M${-r * 0.7},${r * 0.7} L${r * 0.7},${-r * 0.7} M${-r},0 L0,${-r} M0,${r} L${r},0` }));
  }
  if (kind === "origin") {                                 // 기준선: 원 안에 십자
    return sv("g", { class: "shape open" }, sv("circle", { r }), sv("path", { d: `M${-r},0 L${r},0 M0,${-r} L0,${r}` }));
  }
  if (kind === "dotted") return sv("circle", { class: "shape open dotted", r });
  if (kind === "hollow") return sv("circle", { class: "shape open", r });
  return sv("circle", { class: "shape", r });
}
function icon(cfg) {
  const v = verdictOf(cfg);
  return sv("svg", { class: "icon v-" + v.cls, viewBox: "-10 -10 20 20", "aria-hidden": "true" }, shape(v.shape, 6));
}
function markerSize(cfg, cap) {
  // 버블 크기 = 건당 토큰(기준선 대비). 판정과 무관한 부가 정보다. 값이 없으면 기본 크기.
  if (cfg.is_baseline) return 10;
  if (cfg.status !== "measured") return 9;
  const eco = cfg.bubble ? cfg.bubble.economy : null;
  if (!eco || typeof eco.vs_base !== "number") return 12;
  return Math.max(7, Math.min(cap, 12 * Math.sqrt(eco.vs_base)));
}
function partsText(cfg) {
  const p = cfg.bubble ? cfg.bubble.simplicity : null;
  if (!p) return tr("부품 —");
  return tr("부품 ") + fmt(p.value) + (typeof p.diff === "number" && !cfg.is_baseline ? ` (${p.diff > 0 ? "+" : p.diff < 0 ? "−" : ""}${fmt(Math.abs(p.diff))})` : "");
}
function tokenText(cfg) {
  const e = cfg.bubble ? cfg.bubble.economy : null;
  return e ? tr("건당 토큰 ") + fmt(e.value) : tr("건당 토큰 —");
}
const hasRef = (cfg) => Boolean(cfg.bubble && (cfg.bubble.economy || cfg.bubble.simplicity));
const refText = (cfg) => (hasRef(cfg) ? tokenText(cfg) + " · " + partsText(cfg) : tr("미입력"));

// ── 지도 ───────────────────────────────────────────────────────────────────
function niceTicks(lo, hi, count) {
  const raw = (hi - lo) / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const m = raw / mag;
  const step = (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * mag;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) {
    out.push(Math.abs(v) < 1e-12 ? 0 : Number(v.toPrecision(12)));   // 누적 오차로 생긴 ±1e-17 을 0 으로 맞춘다
  }
  return out;
}
const MAP_PAD_PX = 30;   // 가장 바깥 CI·예측 범위와 플롯 테두리 사이의 최소 여백(px). 고리·이름표 자리
function makeScale(view, axis, from, to, tickGapPx) {
  // 원점(기준선의 점추정)이 플롯 가운데다. 축은 기준선 대비 차이(Δ)이고 좋은 쪽이 항상 `to`.
  const base = view.baseline.values[axis.key], zero = base.value;
  let ext = Math.max(Math.abs(base.ci[0] - zero), Math.abs(base.ci[1] - zero), 0.05);
  for (const c of view.configs) {
    if (!c.on_map) continue;
    for (const sp of [span(c, axis.key), ghost(c, axis.key)]) {
      if (sp) ext = Math.max(ext, Math.abs(sp[0] - zero), Math.abs(sp[2] - zero));
    }
  }
  // 여백을 데이터 비율(8%)로만 잡으면 좁은 화면에서 몇 px 밖에 안 돼 고리·이름표가 테두리에 잘린다.
  // 화면 px 기준 최소 여백을 데이터 단위로 바꿔 둘 중 큰 쪽을 쓴다.
  const plotPx = Math.abs(to - from);
  const frac = Math.max(0.08, plotPx > 2 * MAP_PAD_PX + 40 ? MAP_PAD_PX / (plotPx - 2 * MAP_PAD_PX) : 0.08);
  ext *= 1 + 2 * frac;
  const mid = (from + to) / 2, half = (to - from) / 2;
  const px = (v) => mid + ((v - zero) / ext) * half;
  const count = Math.max(2, Math.min(6, Math.floor(plotPx / tickGapPx)));   // 좁은 화면에서 눈금 글자가 붙지 않게
  return { px, zero, ticks: niceTicks(-ext, ext, count) };   // ticks 는 Δ 값
}

// ── 이름표 배치 (그리기 전용) ──────────────────────────────────────────────
function textWidth(text) {
  let w = 4;
  for (const ch of text) w += ch.charCodeAt(0) > 0x2e7f ? 13.5 : 7.8;   // 한글은 넓다
  return w;
}
const boxesHit = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
function segGap(px, py, ax, ay, bx, by) {
  // 점 (px, py) 에서 선분 a–b 까지의 거리 (리더선이 남의 표식을 지나는지 볼 때 쓴다)
  const dx = bx - ax, dy = by - ay, len = dx * dx + dy * dy;
  const t = len ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len)) : 0;
  return Math.hypot(px - ax - t * dx, py - ay - t * dy);
}
function barsHit(box, bars) {
  // 이름표 상자가 오차막대(가로·세로 선분)를 덮는 개수
  return (bars || []).filter(([ax, ay, bx, by]) => Math.min(ax, bx) < box[2] && Math.max(ax, bx) > box[0] && Math.min(ay, by) < box[3] && Math.max(ay, by) > box[1]).length;
}
function placeLabels(items, bounds, blocked) {
  // items = [{id, text, x, y, r}] 우선순위 순(모든 표식이 들어 있다). 표식 둘레 8방향 × 3고리의 자리를 전부
  // 점수화해 가장 싼 자리를 고른다. 비용: 표식·먼저 놓인 이름표와 겹침 > 리더선이 남의 표식을 지남 >
  // 이름표가 자기보다 남의 표식에 더 가까움 > 멀리 떨어짐. 자리는 항상 플롯 안으로 당긴다.
  const [left, top, right, bottom] = bounds, taken = blocked.slice(), out = [], tall = 16;
  for (const it of items) {
    const w = textWidth(it.text), others = items.filter((o) => o.id !== it.id);
    let best = null;
    [2, 14, 28].forEach((gap, ring) => {
      const d = it.r + 4 + gap, e = it.r + 8 + gap;
      const spots = [[it.x + d, it.y - d - tall], [it.x + e, it.y - tall / 2], [it.x + d, it.y + d],
        [it.x - d - w, it.y - d - tall], [it.x - e - w, it.y - tall / 2], [it.x - d - w, it.y + d],
        [it.x - w / 2, it.y - e - tall], [it.x - w / 2, it.y + e]];
      for (const [sx, sy] of spots) {
        const x0 = Math.max(left + 2, Math.min(sx, right - 2 - w)), y0 = Math.max(top + 2, Math.min(sy, bottom - 2 - tall));
        const box = [x0, y0, x0 + w, y0 + tall];
        const n = taken.filter((b) => boxesHit(box, b)).length;
        // 리더선은 자기 표식 중심에서 이름표의 가장 가까운 점으로 간다. 그 선이 남의 표식을 지나면 안 된다
        const nx = Math.max(box[0], Math.min(it.x, box[2])), ny = Math.max(box[1], Math.min(it.y, box[3]));
        const mx = (box[0] + box[2]) / 2, my = (box[1] + box[3]) / 2, own = Math.hypot(mx - it.x, my - it.y);
        const crossed = others.filter((o) => segGap(o.x, o.y, it.x, it.y, nx, ny) < o.r).length;
        const stolen = others.some((o) => Math.hypot(mx - o.x, my - o.y) < own) ? 1 : 0;
        const onBars = others.reduce((sum, o) => sum + barsHit(box, o.bars), 0);   // 남의 오차막대 위에 앉지 않는다
        const cost = n * 100 + crossed * 60 + onBars * 30 + stolen * 25 + ring * 4 + (x0 !== sx || y0 !== sy ? 3 : 0);
        if (!best || cost < best.cost) best = { box, n, cost };
      }
    });
    taken.push(best.box);
    out.push({ id: it.id, text: it.text, x: it.x, y: it.y, r: it.r, box: best.box, clash: best.n > 0 });
  }
  return out;
}

function drawMap(view, width, ax, ay, projection) {
  // 사분면 지도. 원점 = 기준선, 십자 띠 = 기준선의 CI. projection 이면 3축 Dataset 의 두 축 투영이다.
  const W = Math.max(300, Math.round(width));
  const narrow = W < 520;                    // 좁으면 y축 제목을 돌리지 않고 플롯 위에 가로로 둔다
  const H = narrow ? Math.round(W * 0.9) : Math.round(Math.min(W * 0.62, 520));   // 폰: 하단 시트 위에 다 보이게 낮춘다
  const R = W - 14, T = narrow ? 36 : 16, B = H - 48;
  let L = narrow ? 46 : 58;
  const sum = view.summary, bv = sum.by_verdict, base = view.baseline;
  const svg = sv("svg", {
    class: "map", viewBox: `0 0 ${W} ${H}`, role: "group", id: projection ? null : "map",
    "aria-label": base
      ? tr("사분면 지도. 기준선 {0}. 채택 {1}, 탈락 {2}, 상충 {3}, 미결 {4}, 선반 {5}, 추정 {6}", base.id, bv.ADOPT, bv.REJECT, bv.KEEP_ON_FRONT, bv.UNRESOLVED, view.shelf.length, sum.n_predicted)
      : tr("사분면 지도. 기준선이 아직 없습니다"),
  });
  svg.append(sv("defs", null,
    sv("pattern", { id: "hatch", width: 12, height: 12, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" },
      sv("line", { class: "hatch-line", x1: 0, y1: 0, x2: 0, y2: 12 }))));
  if (!base) {                               // 원점이 없으면 아무것도 놓지 않는다
    svg.append(sv("rect", { class: "frame", x: L, y: T, width: R - L, height: B - T }),
      sv("text", { class: "empty", x: (L + R) / 2, y: (T + B) / 2 - 10, "text-anchor": "middle", text: tr("기준선이 아직 없습니다") }),
      sv("text", { class: "empty", x: (L + R) / 2, y: (T + B) / 2 + 12, "text-anchor": "middle", text: tr("현재 시스템을 먼저 등록하세요") }));
    return svg;
  }
  const Y = makeScale(view, ay, B, T, 48);
  // 돌려 세운 Y축 제목(x 5~19)과 눈금 글자가 겹치지 않게, 왼쪽 여백을 가장 긴 눈금 글자 폭에 맞춘다
  const tickW = Math.max(...Y.ticks.map((t) => textWidth(signed(t))));
  if (!narrow) L = Math.max(58, tickW + 34);
  const X = makeScale(view, ax, L, R, 70);
  const ox = X.px(X.zero), oy = Y.px(Y.zero);
  const onMap = view.configs.filter((c) => c.on_map && span(c, ax.key) && span(c, ay.key));
  const pos = new Map(onMap.map((c) => [c.id, [X.px(span(c, ax.key)[1]), Y.px(span(c, ay.key)[1])]]));
  if (projection) {
    // 투영에서는 다른 축만 다른 구성이 같은 자리에 포개진다. 뒤에 오는 표식을 살짝 비켜 놓는다(값은 표와 툴팁에 있다)
    const seen = [];
    for (const c of onMap.slice().sort((a, b) => Number(b.is_baseline) - Number(a.is_baseline))) {
      const p = pos.get(c.id), k = seen.filter((q) => Math.hypot(q[0] - p[0], q[1] - p[1]) < 5).length;
      seen.push([p[0], p[1]]);
      if (k) pos.set(c.id, [p[0] + 12 * k, p[1] - 12 * k]);
    }
  }
  // 투영에 안 보이는 축 때문에 판정이 달라진 표식인가: 이 두 축만 보면 채택(또는 탈락) 자리인데 판정은 아니다.
  // 서버가 준 축별 기호와 판정을 견줄 뿐이고, 여기서 판정을 다시 하지 않는다.
  const offAxis = (c) => {
    const rel = projection && c.live && c.live.vs_baseline ? c.live.vs_baseline.axes : null;
    if (!rel || rel[ax.key] !== rel[ay.key]) return false;
    return (rel[ax.key] === ">" && c.live.verdict !== "ADOPT") || (rel[ax.key] === "<" && c.live.verdict !== "REJECT");
  };
  // 오차막대의 화면 좌표 [x0, x1, y0, y1]. 기준선의 구간은 띠로 그리므로 막대가 없다(길이 0)
  const spanPx = new Map(onMap.map((c) => {
    const sx = span(c, ax.key), sy = span(c, ay.key), p = pos.get(c.id);
    return [c.id, c.is_baseline ? [p[0], p[0], p[1], p[1]] : [X.px(sx[0]), X.px(sx[2]), Y.px(sy[2]), Y.px(sy[0])]];
  }));
  const sel = S.route.config ? byId(S.route.config) : null;
  const cap = narrow ? 18 : 22;

  // 1 격자와 축 (눈금은 기준선 대비 차이)
  const grid = sv("g", { class: "grid", "aria-hidden": "true" });
  for (const t of X.ticks) {
    grid.append(sv("line", { x1: X.px(X.zero + t), x2: X.px(X.zero + t), y1: T, y2: B }),
      sv("text", { class: "tick", x: X.px(X.zero + t), y: B + 16, "text-anchor": "middle", text: signed(t) }));
  }
  for (const t of Y.ticks) {
    grid.append(sv("line", { x1: L, x2: R, y1: Y.px(Y.zero + t), y2: Y.px(Y.zero + t) }),
      sv("text", { class: "tick", x: L - 6, y: Y.px(Y.zero + t) + 4, "text-anchor": "end", text: signed(t) }));
  }
  const title = (a) => a.name + (narrow ? " (Δ)" : tr(" (Δ vs 기준선)"));
  grid.append(sv("rect", { class: "frame", x: L, y: T, width: R - L, height: B - T }),
    sv("text", { class: "axis-title", x: (L + R) / 2, y: H - 10, "text-anchor": "middle", text: title(ax) + " →" }),
    narrow
      ? sv("text", { class: "axis-title", x: 4, y: 20, "text-anchor": "start", text: "↑ " + title(ay) })
      : sv("text", { class: "axis-title", x: 16, y: (T + B) / 2, "text-anchor": "middle", transform: `rotate(-90 16 ${(T + B) / 2})`, text: title(ay) + " →" }));
  svg.append(grid);

  // 2 사분면 바탕과 구석 이름. 바탕은 장식이고 뜻은 글자가 전한다. 투영에는 두지 않는다(판정은 전체 축 기준)
  const blocked = [];
  if (!projection) {
    // 빼기 후보를 골랐을 때만, 구석 이름 옆 줄에 작게 "빼기라면 → …"으로 뜻을 푼다(이름에 붙이면 모순처럼 읽힌다)
    const diet = sel && sel.kind === "remove" && !narrow;   // 좁은 화면에서는 구석 이름이 서로 닿는다
    const sub = (word) => (diet ? tr("빼기라면 → {0} {1}", DIET_KO[word], word) : null);
    const corners = [
      ["adopt", tr("채택"), sub("REMOVE"), R - 10, T + 20, "end", 16],
      ["reject", tr("탈락"), sub("KEEP"), L + 10, B - 10, "start", -18],
      ["keep", tr("상충(보존)"), sub("TEST_THIN"), L + 10, T + 20, "start", 16],
      ["keep", tr("상충(보존)"), null, R - 10, B - 10, "end", -18],
    ];
    const quads = sv("g", { class: "quads", "aria-hidden": "true" },
      sv("rect", { class: "quad q-adopt", x: ox, y: T, width: R - ox, height: oy - T }),
      sv("rect", { class: "quad q-reject", x: L, y: oy, width: ox - L, height: B - oy }));
    for (const [cls, text, note, x, y, anchor, dy] of corners) {
      const w = Math.max(textWidth(text), note ? textWidth(note) * 0.9 : 0);
      quads.append(sv("text", { class: "quad-name v-" + cls, x, y, "text-anchor": anchor, text }));
      if (note) quads.append(sv("text", { class: "quad-sub", x, y: y + dy, "text-anchor": anchor, text: note }));
      const y0 = Math.min(y, note ? y + dy : y) - 15, y1 = Math.max(y, note ? y + dy : y) + 5;
      blocked.push(anchor === "end" ? [x - w, y0, x, y1] : [x, y0, x + w, y1]);
    }
    svg.append(quads);
  }

  // 3 십자 띠 = 기준선의 95% CI. 후보 박스가 띠에 걸치면 그 축은 미결이다(판정은 서버가 한다)
  const cx = base.values[ax.key].ci, cy = base.values[ay.key].ci;
  const bx0 = X.px(cx[0]), bx1 = X.px(cx[1]), by0 = Y.px(cy[1]), by1 = Y.px(cy[0]);
  const band = sv("g", { class: "band", "aria-hidden": "true" });
  for (const box of [{ x: bx0, y: T, width: Math.max(0, bx1 - bx0), height: B - T }, { x: L, y: by0, width: R - L, height: Math.max(0, by1 - by0) }]) {
    band.append(sv("rect", Object.assign({ class: "band-fill" }, box)), sv("rect", Object.assign({ fill: "url(#hatch)" }, box)));
  }
  // 띠 안은 아주 옅게 두고 경계선만 또렷하게 긋는다(띠가 넓은 Dataset 에서도 사분면 바탕이 보이게)
  band.append(sv("line", { class: "band-edge", x1: bx0, x2: bx0, y1: T, y2: B }), sv("line", { class: "band-edge", x1: bx1, x2: bx1, y1: T, y2: B }),
    sv("line", { class: "band-edge", x1: L, x2: R, y1: by0, y2: by0 }), sv("line", { class: "band-edge", x1: L, x2: R, y1: by1, y2: by1 }));
  band.append(sv("line", { class: "crosshair", x1: ox, x2: ox, y1: T, y2: B }), sv("line", { class: "crosshair", x1: L, x2: R, y1: oy, y2: oy }));
  svg.append(band);

  // 4 전선 계단 (토글, 기본 꺼짐): 서버가 고른 구성을 잇는다. 판정이 아니다
  const stairIds = view.stairs[ax.key + "|" + ay.key] || view.stairs[ay.key + "|" + ax.key] || [];
  const stair = stairIds.filter((id) => pos.has(id)).map((id) => pos.get(id)).sort((p, q) => p[0] - q[0]);
  if (S.stairs && stair.length) {
    let d = `M${L},${stair[0][1]}`;
    stair.forEach((p, i) => { d += ` H${p[0]} V${i + 1 < stair.length ? stair[i + 1][1] : B}`; });
    svg.append(sv("path", { class: "stair", d, "aria-hidden": "true" }));
  }

  // 5 유령: 실측된 구성의 옛 예측 박스와 박스 중심 → 실측 점
  for (const c of onMap) {
    const gx = ghost(c, ax.key), gy = ghost(c, ay.key);
    if (!gx || !gy) continue;
    const p = pos.get(c.id), mx = X.px(gx[1]), my = Y.px(gy[1]);
    svg.append(sv("g", { class: "ghost", "aria-hidden": "true" },
      sv("rect", { x: Math.min(X.px(gx[0]), X.px(gx[2])), y: Math.min(Y.px(gy[0]), Y.px(gy[2])), width: Math.abs(X.px(gx[2]) - X.px(gx[0])), height: Math.abs(Y.px(gy[2]) - Y.px(gy[0])) }),
      sv("line", { x1: mx, y1: my, x2: p[0], y2: p[1] })));
  }

  // 6 오차막대와 CI 상자 (기준선의 CI 는 띠로 이미 그렸다)
  // 평소에는 가는 십자 오차막대만 보인다. CI 상자는 선택·호버·초점이 간 후보(.on)의 것만 그려진다(CSS 가 가린다)
  const boxes = new Map();
  const lit = (id, on) => { const g = boxes.get(id); if (g) g.classList.toggle("on", on || Boolean(sel && sel.id === id)); };
  for (const c of onMap) {
    if (c.is_baseline) continue;
    const sx = span(c, ax.key), sy = span(c, ay.key), p = pos.get(c.id), v = verdictOf(c);
    const x0 = Math.min(X.px(sx[0]), X.px(sx[2])), x1 = Math.max(X.px(sx[0]), X.px(sx[2]));
    const y0 = Math.min(Y.px(sy[0]), Y.px(sy[2])), y1 = Math.max(Y.px(sy[0]), Y.px(sy[2]));
    const g = sv("g", { class: `ci v-${v.cls}` + (c.status === "predicted" ? " predicted" : "") + (fadedByOthers(c, view) || !c.active ? " faded" : "") + (sel && sel.id === c.id ? " on" : ""), "aria-hidden": "true" });
    boxes.set(c.id, g);
    if (x1 > x0 && y1 > y0) g.append(sv("rect", { class: "box", x: x0, y: y0, width: x1 - x0, height: y1 - y0 }));
    if (x1 > x0) g.append(sv("line", { x1: x0, x2: x1, y1: p[1], y2: p[1] }));
    if (y1 > y0) g.append(sv("line", { x1: p[0], x2: p[0], y1: y0, y2: y1 }));
    svg.append(g);
  }

  // 7 표식 (선택된 것이 맨 위) 8 이름표
  const sizes = new Map(onMap.map((c) => [c.id, markerSize(c, cap)]));
  // 서로 겹치는 표식은 살짝 줄이고(×0.8) 바탕색 외곽선으로 떼어 놓는다
  const crowded = new Set();
  onMap.forEach((a, i) => onMap.slice(i + 1).forEach((b) => {
    const p = pos.get(a.id), q = pos.get(b.id);
    if (Math.hypot(p[0] - q[0], p[1] - q[1]) < (sizes.get(a.id) + sizes.get(b.id)) * 1.15) { crowded.add(a.id); crowded.add(b.id); }
  }));
  for (const id of crowded) sizes.set(id, Math.max(7, sizes.get(id) * 0.8));
  // 그리는 순서: 기준선 십자가 맨 아래, 후보가 그 위, 선택된 것이 맨 위
  const layer = (c) => (sel && c.id === sel.id ? 2 : c.is_baseline ? 0 : 1);
  const order = onMap.slice().sort((a, b) => layer(a) - layer(b));
  const labels = sv("g", { class: "labels", "aria-hidden": "true" });
  // 자리를 먼저 고르는 순서 = 겹칠 때 살아남는 순서: 선택 > 기준선 > 채택 > 미결 > 나머지
  const rank = (c) => (sel && c.id === sel.id ? 0 : c.is_baseline ? 1 : c.live && c.live.verdict === "ADOPT" ? 2 : c.live && c.live.verdict === "UNRESOLVED" ? 3 : 4);
  // 피할 것: 모든 표식(고리 포함)과 구석 이름
  for (const c of onMap) { const p = pos.get(c.id), e = sizes.get(c.id) * 1.25 + 6; blocked.push([p[0] - e, p[1] - e, p[0] + e, p[1] + e]); }
  // 이름표는 id 만 적는다(판정은 모양·색·사분면·범례가 말한다). 넓은 화면에서 기준선과 추정만 낱말을 덧붙인다
  const wanted = onMap.slice().sort((a, b) => rank(a) - rank(b)).map((c) => ({
    id: c.id, x: pos.get(c.id)[0], y: pos.get(c.id)[1], r: sizes.get(c.id) * 1.25 + 3,
    bars: [[spanPx.get(c.id)[0], pos.get(c.id)[1], spanPx.get(c.id)[1], pos.get(c.id)[1]], [pos.get(c.id)[0], spanPx.get(c.id)[2], pos.get(c.id)[0], spanPx.get(c.id)[3]]],
    // 빼기 여부는 표식 안의 가로줄과 범례가 말한다. 이름표에 '−'를 붙이면 음수처럼 읽힌다
    text: c.status === "predicted" ? (narrow ? c.id : c.id + tr(" · 추정")) : c.id + (c.is_baseline && !narrow ? tr(" 기준선") : "") }));
  for (const lb of placeLabels(wanted, [L, T, R, B], blocked)) {
    // 좁은 화면에서도 id 이름표를 보인다. 끝내 겹치는 것만 숨긴다(선택된 것과 기준선은 남긴다). 숨은 것은 표식을 누르면 확인한다
    if (narrow && lb.clash && lb.id !== base.id && !(sel && sel.id === lb.id)) continue;
    const nx = Math.max(lb.box[0], Math.min(lb.x, lb.box[2])), ny = Math.max(lb.box[1], Math.min(lb.y, lb.box[3]));
    const dist = Math.hypot(nx - lb.x, ny - lb.y);
    if (dist > lb.r + 3) {                   // 이름표가 표식에서 떨어지면 자기 표식 가장자리까지 리더선을 잇는다
      labels.append(sv("line", { class: "leader", x1: lb.x + (nx - lb.x) * (lb.r - 3) / dist, y1: lb.y + (ny - lb.y) * (lb.r - 3) / dist, x2: nx, y2: ny }));
    }
    labels.append(sv("text", { x: lb.box[0] + 2, y: lb.box[3] - 4, text: lb.text }));
  }
  for (const c of order) {
    const p = pos.get(c.id), v = verdictOf(c), sx = span(c, ax.key), sy = span(c, ay.key), r = sizes.get(c.id);
    const cls = ["mk", "v-" + v.cls];
    const parts = c.bubble ? c.bubble.simplicity : null;
    if (parts && typeof parts.diff === "number" && parts.diff !== 0) cls.push(parts.diff < 0 ? "parts-less" : "parts-more");
    if (fadedByOthers(c, view)) cls.push("dominated");
    if (crowded.has(c.id)) cls.push("crowded");
    if (!c.active) cls.push("inactive");
    if (sel && sel.id === c.id) cls.push("selected");
    const rel = c.live && c.live.vs_baseline ? c.live.vs_baseline.axes : null;
    const name = [c.id, c.kind ? KIND[c.kind] : null, v.name + (v.tag ? " " + v.tag : ""), stateText(c),
      tr("{0} {1} 구간 {2}에서 {3}", ax.name, fmt(sx[1]), fmt(sx[0]), fmt(sx[2])) + (rel ? tr(", 기준선 대비 {0}", SYMBOL[rel[ax.key]]) : ""),
      tr("{0} {1} 구간 {2}에서 {3}", ay.name, fmt(sy[1]), fmt(sy[0]), fmt(sy[2])) + (rel ? tr(", 기준선 대비 {0}", SYMBOL[rel[ay.key]]) : ""),
      whyText(c, view), c.status === "measured" ? tokenText(c) + ", " + partsText(c) : null].filter(Boolean).join(", ");
    const inner = sv("g", { class: "anim" });
    if (c.live && c.live.on_front && !c.is_baseline) inner.append(sv("circle", { class: "ring", r: r * 1.25 + 4 }));
    inner.append(shape(v.shape, r));
    if (c.kind === "remove") inner.append(sv("line", { class: "minus", x1: -r * 0.55, x2: r * 0.55, y1: 0, y2: 0 }));
    else if (c.status === "measured" && !c.is_baseline && !(c.bubble && c.bubble.economy)) {
      inner.append(sv("text", { class: "unknown", "text-anchor": "middle", y: 4, text: "?" }));
    }
    if (offAxis(c)) {                          // 작은 느낌표 딱지: 이유는 툴팁과 구성 표에 있다
      inner.append(sv("g", { class: "off-axis", transform: `translate(${r * 0.95},${-r * 0.95})` },
        sv("circle", { r: 6.5 }), sv("text", { "text-anchor": "middle", y: 3.5, text: "!" })));
    }
    const g = sv("g", {
      class: cls.join(" "), transform: `translate(${p[0]},${p[1]})`, tabindex: 0, role: "button",
      "aria-label": name, "aria-pressed": sel && sel.id === c.id ? "true" : "false", "data-id": c.id,
      onclick: (e) => { S.opener = e.currentTarget.getAttribute("data-id"); select(c.id); },
      onkeydown: (e) => markerKey(e, c.id, pos),
      onmouseenter: (e) => { lit(c.id, true); showTip(e.currentTarget, c, ax, ay); },
      onfocus: (e) => { lit(c.id, true); showTip(e.currentTarget, c, ax, ay); },
      onmouseleave: () => { lit(c.id, false); hideTip(); }, onblur: () => { lit(c.id, false); hideTip(); },
    }, sv("circle", { class: "hit", r: Math.max(24, r * 1.25 + 6) }), sv("circle", { class: "halo", r: r * 1.25 + 6 }), inner);
    if (S.land === c.id && !reducedMotion()) {
      const gx = ghost(c, ax.key), gy = ghost(c, ay.key);
      inner.style.setProperty("--dx", (gx && gy ? X.px(gx[1]) - p[0] : 0) + "px");
      inner.style.setProperty("--dy", (gx && gy ? Y.px(gy[1]) - p[1] : -24) + "px");
      g.classList.add("landing");
      g.append(sv("circle", { class: "ripple", r: 12 }));
    }
    svg.append(g);
  }
  svg.append(labels);
  if (onMap.length === 1) svg.append(sv("text", { class: "empty", x: (L + R) / 2, y: B - 30, "text-anchor": "middle", text: tr("후보를 제출하면 여기에 놓입니다") }));
  return svg;
}

function markerKey(e, id, pos) {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); S.opener = id; select(id); return; }
  const dir = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (!dir) return;
  e.preventDefault();
  const here = pos.get(id);
  let best = null, bestScore = Infinity;
  for (const [other, p] of pos) {
    const dx = p[0] - here[0], dy = p[1] - here[1], along = dx * dir[0] + dy * dir[1];
    if (other === id || along <= 0) continue;
    const score = along + 2 * Math.abs(dx * dir[1] + dy * dir[0]);
    if (score < bestScore) { bestScore = score; best = other; }
  }
  if (best) focusMarker(best);
}
function focusMarker(id) {
  const node = Array.from(document.querySelectorAll(".mk")).find((n) => n.getAttribute("data-id") === id);
  if (node) node.focus();
}
function showTip(node, c, ax, ay) {
  if (!window.matchMedia("(hover: hover)").matches && document.activeElement !== node) return;
  const tip = $("tip"), v = verdictOf(c), base = S.view.baseline;
  const line = (a) => {
    const sp = span(c, a.key);
    return `${axisLabel(a)} ${fmt(sp[1])} [${fmt(sp[0])}, ${fmt(sp[2])}] · Δ ${signed(sp[1] - base.values[a.key].value)}`;
  };
  put(tip, h("strong", { text: nameOf(c) }),
    h("div", null, (c.kind ? KIND[c.kind] + " · " : ""), verdictLabel(v), " · " + stateText(c)),
    h("div", { text: line(ax) }), h("div", { text: line(ay) }),
    whyText(c, S.view) ? h("div", { class: "why", text: whyText(c, S.view) }) : null,
    c.status === "measured" ? h("div", { class: "dim", text: tr("참고(판정에 안 씀): ") + refText(c) }) : null);
  tip.hidden = false;
  const r = node.getBoundingClientRect(), w = tip.offsetWidth;
  tip.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + window.scrollX + "px";
  tip.style.top = r.top + window.scrollY - tip.offsetHeight - 6 + "px";
}
function hideTip() { $("tip").hidden = true; }

// ── 3축 8칸 뷰 (판정 축이 3개인 예외 Dataset 에서만 불린다) ─────────────────
function configChip(c) {
  const v = verdictOf(c);
  return h("button", { type: "button", class: "chip v-" + v.cls, onclick: () => { S.opener = null; select(c.id); } },
    icon(c), h("strong", { text: c.id }), " ", verdictLabel(v));
}
function octantView(view, width) {
  // 칸은 서버가 준 live.cell(부호 3글자)이다. 여기서 부호를 계산하지 않는다.
  const axes = view.dataset.axes, placed = {}, rest = { cross: [], origin: [], mixed: [] };
  for (const c of view.configs) {
    const cell = c.live ? c.live.cell : null;
    if (!cell) continue;
    if (cell === "cross") rest.cross.push(c);
    else if (cell === "origin") rest.origin.push(c);
    else if (cell.includes("~")) rest.mixed.push(c);
    else (placed[cell] = placed[cell] || []).push(c);
  }
  const chips = (list) => (list && list.length ? list.map(configChip) : h("span", { class: "oct-empty", text: "—" }));
  const meaning = (cell) => (cell === "+++" ? tr("채택") : cell === "---" ? tr("탈락") : tr("상충(보존)"));
  // 두 층은 같은 격자 틀(.oct-grid)을 써서 열 경계가 맞는다. 빈 칸은 옅은 '—' 하나만 둔다
  const cellBox = (key) => {
    const list = placed[key] || [];
    return h("div", { class: "oct-cell" + (key === "+++" ? " is-adopt" : key === "---" ? " is-reject" : ""), role: "cell", "aria-label": meaning(key) + (list.length ? "" : tr(" — 없음")) },
      list.length ? [h("small", { class: "oct-kind", text: meaning(key) }), list.map(configChip)] : h("span", { class: "oct-empty", "aria-hidden": "true", text: "—" }));
  };
  const layer = (z) => h("div", { class: "oct-layer", role: "table", "aria-label": tr("{0} {1} 층", axes[2].name, z === "+" ? tr("우세") : tr("열세")) },
    h("div", { class: "oct-title", text: axes[2].name + (z === "+" ? tr(" 우세") : tr(" 열세")) }),
    h("div", { class: "oct-grid" },
      h("span", { "aria-hidden": "true" }), h("span", { class: "oct-head", text: axes[0].name + tr(" 열세") }), h("span", { class: "oct-head", text: axes[0].name + tr(" 우세") }),
      ["+", "-"].map((y) => [h("span", { class: "oct-head side", text: axes[1].name + (y === "+" ? tr(" 우세") : tr(" 열세")) }), cellBox("-" + y + z), cellBox("+" + y + z)])));
  const pairs = [[axes[0], axes[1]], [axes[0], axes[2]], [axes[1], axes[2]]];
  // 넓은 화면은 세 장을 나란히(한 장의 실제 폭으로 그려 눈금 글자가 작아지지 않게), 좁은 화면은 한 장씩
  const per = width >= 700 ? Math.max(300, Math.floor((width - 24) / 3)) : width;
  return [
    h("section", { class: "octants", "aria-label": tr("8칸 표") }, layer("+"), layer("-"),
      h("p", null, h("strong", { text: tr("기준선 띠에 걸침 — 미결: ") }), chips(rest.cross)),
      h("p", null, h("strong", { text: tr("상충 확정 (한 축은 겹침): ") }), chips(rest.mixed)),
      h("p", null, h("strong", { text: tr("기준선·동률: ") }), chips(rest.origin))),
    h("p", { class: "dim proj-note", text: tr("아래 세 그림은 두 축만 본 투영입니다. 판정은 세 축 전체 기준입니다. 그림에 안 보이는 축 때문에 판정이 달라진 표식에는 느낌표가 붙습니다(표식에 올리면 이유가 나옵니다). 지배는 모든 축에서 구간이 떨어져 있을 때만 인정합니다 — 값이 같아 구간이 겹치는 축이 있으면 지배가 아닙니다.") }),
    h("div", { class: "proj-grid" }, pairs.map(([a, b]) => h("figure", null, drawMap(view, per, a, b, true),
      h("figcaption", { text: `${a.name} × ${b.name}` })))),
  ];
}

// ── 지도 화면 ──────────────────────────────────────────────────────────────
function select(id) {
  const next = id ? `#/d/${enc(S.ds)}/c/${enc(id)}` : `#/d/${enc(S.ds)}`;
  if (id && isPhone() && S.sheet === "peek") S.sheet = "half";
  if (location.hash === next) render(); else location.hash = next;
}

function cohortLine(view) {
  const c = view.dataset.cohort, head = view.ledger_head, base = baselineCfg(view);
  const fixed = Object.entries(c.fixed).map(([k, v]) => `${k}=${v}`).join(" · ");
  return h("section", { class: "cohort", "aria-label": tr("기준선과 코호트") },
    h("strong", { text: base ? tr("기준선 ") + nameOf(base).replace(/ · (기준선|baseline)$/, "") : tr("기준선 없음") }),
    h("span", { class: "mono", title: c.eval_set_sha256, text: tr("평가셋 ") + c.eval_set_sha256.slice(0, 4) + "…" + c.eval_set_sha256.slice(-4) }),
    h("span", { text: tr("{0}문항 · {1}회", c.n_units, c.n_runs) }), fixed ? h("span", { text: fixed }) : null,
    view.dataset.derived_from ? h("a", { href: `#/d/${enc(view.dataset.derived_from)}`, text: tr("이전 코호트: ") + view.dataset.derived_from }) : null,
    // 정상은 초록 체크 + 보통 글자(링크 밑줄은 호버 때만). 끊겼을 때만 빨강이다. 앰버는 쓰지 않는다
    h("a", { class: "chain " + (head.chain_ok ? "positive" : "negative"), href: `#/d/${enc(S.ds)}/ledger` },
      ico(head.chain_ok ? "check" : "alert"), head.chain_ok ? tr("원장 사슬 정상 · {0}건", head.seq) : tr("원장 사슬 끊김 · {0}건", head.seq)));
}

function headline(view) {
  // 결과 콜아웃. 틀의 색은 내용의 판정을 따른다: 채택 있음 = 초록, 미결만 = 황색, 그 밖 = 중립. 앰버 경고 틀은 쓰지 않는다.
  // 문장은 서버가 준 현재 판정(live.verdict)을 세어 만든다. 조사는 여기서 맞춘다(서버 알림은 조사가 고정이다).
  const bid = view.dataset.baseline_id_now, out = [];
  const line = (tone, mark, text) => out.push(h("p", { class: "notice tone-" + tone, role: "status" }, ico(mark), h("span", { text })));
  const ids = (code) => view.configs.filter((c) => c.live && c.live.verdict === code).map((c) => c.id);
  const adopt = ids("ADOPT"), unres = ids("UNRESOLVED"), keep = ids("KEEP_ON_FRONT"), reject = ids("REJECT");
  if (view.baseline && adopt.length) {
    line("adopt", "check", tr("채택 후보 {0}건 — {1}{2} 기준선 {3}{4} 지배합니다.", adopt.length, adopt.join("·"), josa(adopt[adopt.length - 1], "이", "가"), bid, josa(bid, "을", "를")));
  } else if (view.baseline && unres.length) {
    line("unres", "info", tr("미결 {0}건 — {1}{2} 기준선 {3}{4} 구간이 겹칩니다. 더 큰 코호트로 다시 재야 가릴 수 있습니다.", unres.length, unres.join("·"), josa(unres[unres.length - 1], "은", "는"), bid, josa(bid, "과", "와")));
  } else if (view.baseline && keep.length) {
    line("plain", "info", tr("상충 {0}건 — {1}{2} 한 축은 낫고 한 축은 못합니다. 사람이 결정합니다.", keep.length, keep.join("·"), josa(keep[keep.length - 1], "은", "는")));
  } else if (view.baseline && reject.length) {
    line("plain", "info", tr("후보 {0}건 모두 탈락 — 기준선 {1}{2} 지배합니다.", reject.length, bid, josa(bid, "이", "가")));
  }
  // 서버 알림. 기준선이 지배당했다는 알림은 위 문장과 겹치므로 뺀다
  if (!(view.baseline && view.dominated[bid])) for (const text of en(view.notices, view.notices_en)) line("unres", "alert", text);
  return out;
}

function miniIcon(kind) {
  // 범례용 작은 그림 (표식에 덧붙는 기호들)
  const g = sv("svg", { class: "mini", viewBox: "-10 -10 20 20", "aria-hidden": "true" });
  if (kind === "ring") g.append(sv("circle", { r: 8, fill: "none", stroke: "currentColor", "stroke-width": 1.5, "stroke-dasharray": "2 3" }), sv("circle", { r: 3.5, fill: "currentColor" }));
  else if (kind === "faded") g.append(sv("circle", { r: 6, fill: "currentColor", opacity: 0.45 }));
  else if (kind === "minus") g.append(sv("circle", { r: 7, fill: "currentColor" }), sv("line", { x1: -4, x2: 4, y1: 0, y2: 0, stroke: "var(--surface)", "stroke-width": 2.5, "stroke-linecap": "round" }));
  else if (kind === "unknown") g.append(sv("circle", { r: 7, fill: "currentColor" }), sv("text", { y: 4, "text-anchor": "middle", "font-size": 11, "font-weight": 700, fill: "var(--surface)", text: "?" }));
  else if (kind === "errbar") g.append(sv("line", { x1: -8, x2: 8, y1: 0, y2: 0, stroke: "currentColor", "stroke-width": 1.25 }), sv("line", { x1: 0, x2: 0, y1: -8, y2: 8, stroke: "currentColor", "stroke-width": 1.25 }), sv("circle", { r: 2.5, fill: "currentColor" }));
  else if (kind === "band") g.append(sv("rect", { x: -8, y: -5, width: 16, height: 10, fill: "currentColor", opacity: 0.25 }), sv("line", { x1: -8, x2: 8, y1: 0, y2: 0, stroke: "currentColor", "stroke-width": 1 }));
  return g;
}

function legend(view) {
  // 이 Dataset 에 실제로 나온 기호만 칩으로 보인다. 긴 설명은 '지도 읽는 법'에 접어 둔다.
  const shown = view.configs.filter((c) => c.on_map);
  const fake = (verdict) => ({ status: "measured", verdict: { verdict } });
  const codes = new Set(shown.filter((c) => c.status === "measured").map((c) => verdictOf(c).code));
  // 첫 줄 = 판정 모양 칩만 (이 Dataset 에 나온 것만, 많아야 SHAPES 6종)
  const chips = SHAPES.filter(([code]) => (code === "PREDICTED" ? shown.some((c) => c.status === "predicted") : codes.has(code)))
    .map(([code, text]) => h("li", null, icon(code === "PREDICTED" ? { status: "predicted", provisional: { kind: "keep", label: "" } } : fake(code)), text));
  // 둘째 줄 = 표식에 덧붙는 부호의 작은 회색 칩. 이 Dataset 의 지도에 실제로 나온 것만 넣는다
  const marks = [];
  const mark = (kind, text) => marks.push(h("li", null, miniIcon(kind), text));
  if (shown.some((c) => c.status === "measured" && !c.is_baseline && c.kind !== "remove" && !(c.bubble && c.bubble.economy))) mark("unknown", tr("토큰 값 없음"));
  if (shown.some((c) => c.kind === "remove")) mark("minus", tr("빼기 후보"));
  if (shown.some((c) => c.live && c.live.on_front && !c.is_baseline)) mark("ring", tr("서로 지배 안 함"));
  if (shown.some((c) => fadedByOthers(c, view))) mark("faded", tr("다른 후보에 지배됨"));
  if (view.baseline) mark("band", tr("기준선 95% CI"));
  if (shown.some((c) => !c.is_baseline)) mark("errbar", tr("후보 95% CI"));
  const three = view.dataset.axes.length === 3;
  return h("div", { class: "legend" },
    chips.length ? h("ul", { class: "legend-chips", "aria-label": tr("범례: 판정 모양") }, chips) : null,
    marks.length ? h("ul", { class: "legend-marks", "aria-label": tr("범례: 표식에 덧붙는 부호") }, marks) : null,
    h("details", { class: "howto" }, h("summary", null, ico("info"), h("span", { text: tr("지도 읽는 법") })),
      h("ul", null,
        h("li", { text: tr("빗금 띠는 기준선의 95% CI입니다. 후보의 구간이 띠에 걸치면 미결입니다.") }),
        h("li", { text: tr("원점은 기준선(현재 시스템)이고 축은 기준선 대비 차이입니다. 오른쪽·위쪽이 좋은 쪽입니다.") }),
        h("li", { text: tr("후보마다 가는 십자 오차막대(95% CI)가 있습니다. 표식에 올리거나 선택하면 그 후보의 CI 상자가 그려집니다.") }),
        h("li", { text: tr("띠 밖의 우상은 채택, 좌하는 탈락, 좌상·우하는 상충(전선 위 보존)입니다.") }),
        h("li", { text: tr("표식의 크기는 건당 토큰(클수록 많이 씀), 테두리 굵기는 부품 수(가늘면 줄고 굵으면 늚)입니다. 둘 다 판정에 쓰지 않습니다.") }),
        three ? h("li", { text: tr("투영은 두 축만 본 그림이고 판정은 세 축 전체 기준입니다.") }) : null)));
}

function configTable(view) {
  const axes = view.dataset.axes;
  const rows = view.configs.map((c) => {
    const v = verdictOf(c);
    return h("tr", { class: S.route.config === c.id ? "selected" : null },
      h("th", { scope: "row" }, h("button", { type: "button", class: "rowbtn v-" + v.cls, "aria-label": tr("{0} 상세 열기", c.id), onclick: () => { S.opener = null; select(c.id); } }, icon(c), c.id)),
      h("td", { "data-label": tr("제목"), class: "col-title", text: plain(c.title) }),
      h("td", { "data-label": tr("종류"), text: (TYPE[c.type] || c.type) + (c.kind ? " · " + KIND[c.kind] : "") }),
      h("td", { "data-label": tr("판정"), class: "col-verdict v-" + v.cls }, h("span", null, verdictLabel(v))),
      h("td", { "data-label": tr("전선"), text: stateText(c) }),
      axes.map((a) => {
        // 값 [CI] 아래에 기준선 대비 Δ 와 축별 기호(서버 값)를 색·글리프로 함께 적는다
        const sp = span(c, a.key), sym = c.live && c.live.vs_baseline ? AXIS_MARK[c.live.vs_baseline.axes[a.key]] : null;
        return h("td", { "data-label": axisLabel(a), class: "num" }, h("span", null,
          sp ? (sp[0] === sp[2] ? fmt(sp[1]) : [fmt(sp[1]) + " ", ciBox(sp[0], sp[2])]) : "—",
          sp && sym && view.baseline ? h("small", { class: "delta sym-" + sym[0], text: `${sym[1]} ${signed(sp[1] - view.baseline.values[a.key].value)}` }) : null));
      }),
      h("td", { "data-label": tr("참고"), class: "col-ref", text: c.status === "measured" ? refText(c) : "—" }),
      h("td", { "data-label": tr("이유"), class: "why", text: whyText(c, view) || "" }));
  });
  return h("section", { class: "card wide", "aria-label": tr("구성 표") },
    h("h2", { id: "table", tabindex: -1, text: tr("구성 표") }),
    h("div", { class: "table-wrap" }, h("table", { class: "configs" },
      h("thead", null, h("tr", null, ["id", tr("제목"), tr("종류"), tr("판정"), tr("전선")].concat(axes.map((a) => axisLabel(a) + " · Δ"), [tr("참고 (판정에 안 씀)"), tr("상충·미결의 이유")]).map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, rows.length ? rows : h("tr", null, h("td", { colspan: 7 + axes.length, text: tr("구성이 없습니다.") }))))));
}

function shelf(view) {
  const groups = SHELF.filter(([key]) => view.shelf_groups[key].length).map(([key, label]) => h("div", { class: "shelf-group" },
    h("h3", { text: label }),
    h("ul", null, view.shelf_groups[key].map((id) => {
      const c = byId(id), v = verdictOf(c);
      return h("li", null, h("button", { type: "button", class: "chip v-" + v.cls, onclick: () => { S.opener = null; select(id); } },
        icon(c), h("strong", { text: id }), " ", c.void ? tr("무효") : verdictLabel(v), h("small", { text: shelfText(c) })));
    }))));
  return h("section", { class: "card shelf", "aria-label": tr("지도 밖 선반") },
    h("h2", { text: tr("지도 밖 선반") }),
    groups.length ? groups : h("p", { class: "dim", text: tr("(없음) 미측정(도달 0 포함)·비교불가·추정 불가·무효 구성이 여기에 놓입니다.") }));
}

// 지도 크기 감시는 하나만 둔다. 다시 그리거나 화면을 옮길 때 끊지 않으면, 떼어진 옛 지도의
// 감시가 옛 view 로 redraw 를 불러 새 Dataset 의 축과 어긋난다.
let mapObserver = null;
function stopMapObserver() {
  if (mapObserver) { mapObserver.disconnect(); mapObserver = null; }
}

function renderMap() {
  stopMapObserver();
  const view = S.view, axes = view.dataset.axes, three = axes.length === 3;
  const wrap = h("div", { class: "mapwrap" + (three ? " three" : "") });
  const redraw = () => {
    hideTip();
    const w = wrap.clientWidth || 640;
    put(wrap, three ? octantView(view, w) : drawMap(view, w, axes[0], axes[1], false));   // 8칸 뷰는 3축에서만
  };
  const sel = S.route.config ? byId(S.route.config) : null;
  const detail = h("aside", { class: "detail", id: "detail", "data-sheet": S.sheet, "aria-label": tr("상세") }, sel ? detailPanel(view, sel) : summaryPanel(view));
  const stairs = h("input", { type: "checkbox", checked: S.stairs, onchange: (e) => { S.stairs = e.target.checked; redraw(); } });
  // 윗줄: 지도 | 요약(또는 상세)과 선반. 아랫줄: 구성 표. 좁은 화면에서는 한 열로 쌓인다.
  put(app,
    cohortLine(view),
    headline(view),
    h("div", { class: "layout" + (sel ? " has-sel" : "") },
      h("div", { class: "main" },
        h("section", { class: "card", "aria-label": tr("사분면 지도") },
          h("div", { class: "map-head" }, h("strong", { text: three ? tr("8칸 뷰 (판정 축 3개)") : tr("사분면 지도") }),
            three ? null : h("label", { class: "stairs-toggle" }, stairs, tr(" 전선 계단 (판정 아님)"))),
          wrap, legend(view))),
      h("div", { class: "side" }, detail, shelf(view)),
      configTable(view)));
  redraw();
  if (window.ResizeObserver) {
    let last = wrap.clientWidth;
    mapObserver = new ResizeObserver(() => { if (Math.abs(wrap.clientWidth - last) > 4) { last = wrap.clientWidth; redraw(); } });
    mapObserver.observe(wrap);
  }
  if (S.land) {
    const landed = byId(S.land);
    S.land = null;
    if (landed) {
      say(`${landed.id}: ${verdictOf(landed).name}. ${landed.verdict ? reasonText(landed.verdict, landed.measurement) : ""}`);
      const banner = detail.querySelector(".banner");
      if (banner) banner.focus();
    }
  }
}

// ── 상세 패널 ──────────────────────────────────────────────────────────────
// 요약 패널의 낱말: 판정 축이 2개면 사분면 위치, 3개면 세 축의 우열로 말한다
const PLACE = {
  2: { adopt: tr("채택(우상)"), reject: tr("탈락(좌하)"), keep: tr("상충(좌상·우하)"), where: tr("판정은 사분면 지도에서만 합니다.") },
  3: { adopt: tr("채택(세 축 모두 우세)"), reject: tr("탈락(세 축 모두 열세)"), keep: tr("상충(우열이 엇갈림)"), where: tr("판정은 세 축 전체 기준입니다.") },
};
function summaryPanel(view) {
  const s = view.summary, bv = s.by_verdict, three = view.dataset.axes.length === 3 ? 3 : 2;
  return [sheetHead(tr("Dataset 요약"), null),
    h("div", { class: "detail-body" },
      h("h2", { text: plain(view.dataset.title) }),
      view.dataset.description ? h("p", { class: "dim", text: view.dataset.description }) : null,
      h("dl", { class: "kv" }, h("dt", { text: tr("기준선") }), h("dd", { text: view.dataset.baseline_id_now || tr("없음") }),
        h("dt", { text: PLACE[three].adopt }), h("dd", { text: bv.ADOPT }), h("dt", { text: PLACE[three].reject }), h("dd", { text: bv.REJECT }),
        h("dt", { text: PLACE[three].keep }), h("dd", { text: bv.KEEP_ON_FRONT }), h("dt", { text: tr("미결(띠에 걸침)") }), h("dd", { text: bv.UNRESOLVED }),
        h("dt", { text: tr("지도 밖 선반") }), h("dd", { text: view.shelf.length }), h("dt", { text: tr("추정(실측 전)") }), h("dd", { text: s.n_predicted }),
        h("dt", { text: tr("구성") }), h("dd", { text: s.n_configs })),
      h("p", { class: "dim", text: tr("점이나 표의 행을 선택하면 8각 레이더 카드가 열립니다. ") + PLACE[three].where }),
      h("div", { class: "btn-row" }, h("a", { class: "btn", href: `#/d/${enc(S.ds)}/intake`, text: tr("후보 투입 (LLM 추정)") })))];
}

function sheetHead(title, cfg) {
  const next = { peek: "half", half: "full", full: "peek" };
  return h("div", { class: "sheet-head" },
    h("button", { type: "button", class: "sheet-toggle", "aria-label": tr("상세 시트 크기 바꾸기"), onclick: () => { S.sheet = next[S.sheet]; $("detail").setAttribute("data-sheet", S.sheet); } },
      h("span", { class: "grip", "aria-hidden": "true" }), cfg ? icon(cfg) : null, h("span", { class: "sheet-title", text: title })),
    // 폰에서는 머리 띠의 '+ 측정'이 숨으므로 시트 머리에 둔다. 지도 위에 떠서 가리는 버튼은 두지 않는다
    h("a", { class: "btn primary sheet-add", href: `#/d/${enc(S.ds)}/submit`, "aria-label": tr("측정 제출"), text: tr("+ 측정") }),
    cfg ? h("button", { type: "button", class: "btn icon-btn close", "aria-label": tr("상세 닫기"), onclick: closeDetail }, ico("close")) : null);
}
function closeDetail() {
  const back = S.opener;
  S.sheet = "peek";
  select(null);
  if (back) window.setTimeout(() => focusMarker(back), 0);
}

function drawRadar(cfg, small) {
  // 8각 레이더. 반지름·CI 띠·기호는 서버가 준 값이다. 값 없는 축은 회색 점선이고 아무것도 채우지 않는다.
  // 다각형은 채우지 않는다(면적이 판정처럼 읽히지 않게). 미측정 축에서는 선이 끊긴다.
  const card = cfg.radar, W = 328, H = 292, cx = 164, cy = 146, U = 58, g = card.gain;
  const at = (deg, k) => { const a = deg * Math.PI / 180; return [cx + k * U * Math.cos(a), cy - k * U * Math.sin(a)]; };
  const spokes = {};
  for (const s of card.spokes) spokes[s.key] = s;
  const drawn = WHEEL.filter((key) => spokes[key].state === "measured");
  // small = 8축이 전부 미측정일 때의 작은 그림. 글자 없이 회색 점선 바퀴살만 보인다(안내문이 옆에서 말한다)
  const side = LANG === "en" ? 20 : 0;   // 영어 축 이름(decisiveness)은 길다. 좌우에 자리를 더 둔다
  const svg = sv("svg", { class: "radar" + (small ? " small" : ""), viewBox: small ? `60 42 208 208` : `${-side} 0 ${W + 2 * side} ${H}`, role: "img",
    "aria-label": tr("레이더 카드 {0}. 측정된 축 {1}개, 미측정 {2}개. 값은 아래 표에 있습니다", LANG === "en" ? trs(card.title.split(" · ")[0]) + " · " + tr("성능 {0} · 운영 {1}", card.perf, card.ops) : card.title, drawn.length, WHEEL.length - drawn.length) });
  for (const k of [1 - g, 1 + g]) {
    svg.append(sv("polygon", { class: "guide", points: WHEEL.map((key) => at(REF[key].deg, k).join(",")).join(" ") }));
  }
  svg.append(sv("line", { class: "divider", x1: cx - 104, x2: cx + 104, y1: cy, y2: cy }));
  if (!small) {
    svg.append(sv("text", { class: "radar-half", x: cx, y: 12, "text-anchor": "middle", text: tr("위: 성능 (과제 평가셋)") }),
      sv("text", { class: "radar-half", x: cx, y: H - 5, "text-anchor": "middle", text: tr("아래: 운영 (인벤토리·로그)") }));
  }
  for (const key of WHEEL) {
    const s = spokes[key], tip = at(REF[key].deg, 1 + g);
    svg.append(sv("line", { class: "spoke" + (s.state === "measured" ? "" : " missing"), x1: cx, y1: cy, x2: tip[0], y2: tip[1] }));
  }
  svg.append(sv("circle", { class: "radar-base", cx, cy, r: U }));               // 기준원 = 기준선 (반지름 1)
  if (!cfg.is_baseline) {
    WHEEL.forEach((key, i) => {
      const a = spokes[key], b = spokes[WHEEL[(i + 1) % WHEEL.length]];
      if (a.state !== "measured") return;
      const p = at(REF[key].deg, a.radius);
      if (a.radius_ci) {
        const lo = at(REF[key].deg, a.radius_ci[0]), hi = at(REF[key].deg, a.radius_ci[1]);
        svg.append(sv("line", { class: "radar-ci", x1: lo[0], y1: lo[1], x2: hi[0], y2: hi[1] }));
      }
      if (b.state === "measured") {
        const q = at(REF[b.key].deg, b.radius);
        svg.append(sv("line", { class: "radar-cand", x1: p[0], y1: p[1], x2: q[0], y2: q[1] }));
      }
      svg.append(sv("circle", { class: "radar-dot", cx: p[0], cy: p[1], r: 3.5 }));
    });
  }
  for (const key of small ? [] : WHEEL) {
    const s = spokes[key], deg = REF[key].deg, p = at(deg, 1 + g + 0.16), rad = deg * Math.PI / 180;
    const anchor = Math.cos(rad) > 0.3 ? "start" : Math.cos(rad) < -0.3 ? "end" : "middle";
    const up = Math.sin(rad) > 0.5, down = Math.sin(rad) < -0.5;
    const y = up ? p[1] - 17 : down ? p[1] + 12 : p[1] - 4;
    const measured = s.state === "measured", sym = measured && s.symbol ? SPOKE_SYM[s.symbol] : null;
    svg.append(sv("text", { class: "radar-label" + (measured ? "" : " missing"), "text-anchor": anchor, "aria-hidden": "true" },
      sv("tspan", { x: p[0], y, text: REF[key].name }),
      sv("tspan", { class: sym ? "sym-" + sym[0] : null, x: p[0], y: y + 15, text: measured ? (s.symbol || (cfg.is_baseline ? tr("기준") : "")) : tr("미측정") })));
  }
  return svg;
}

const radarEmpty = (cfg) => !cfg.radar.spokes.some((s) => s.state === "measured");
function radarCard(view, cfg) {
  const card = cfg.radar, base = baselineCfg(view), baseRef = base ? base.reference : {}, axes = view.dataset.axes;
  const units = {};
  for (const d of view.dataset.reference_fields) units[d.key] = d.unit || "";
  const spokes = {};
  for (const s of card.spokes) spokes[s.key] = s;
  const val = (r) => (r ? [fmt(r.value), r.ci ? [" ", ciBox(r.ci[0], r.ci[1])] : null] : "—");
  // 수집 시점 · 출처 · n: 줄은 시점 뒤에서만 바뀐다. 짧은 출처는 n 과 한 조각이고, 긴 출처는 낱말 사이에서 접히되 n 이 끝 낱말에 붙는다
  const origin = (m) => [h("span", { class: "nb", text: m.collected_at + " ·" }), " ",
    String(m.source).length <= 24 ? h("span", { class: "nb", text: `${m.source} · n=${m.n}` }) : `${m.source}\u00a0·\u00a0n=${m.n}`];
  const rows = WHEEL.map((key) => {
    const s = spokes[key], measured = s.state === "measured", mine = cfg.reference ? cfg.reference[key] : null;
    const sym = measured && s.symbol ? SPOKE_SYM[s.symbol] : null;
    const xy = key === "accuracy" && mine ? axes.slice(0, 2).map((a) => { const sp = span(cfg, a.key); return a.name + " " + (sp ? fmt(sp[1]) : "—"); }).join(" · ") : null;
    return h("tr", { class: measured ? null : "missing" },
      h("th", { scope: "row" }, REF[key].name + (units[key] ? "(" + units[key] + ")" : ""), xy ? h("small", { class: "dim", text: " " + xy }) : null),
      h("td", { class: "num" }, val(baseRef[key])),
      h("td", { class: "num" }, cfg.is_baseline ? tr("(기준원)") : val(mine)),
      h("td", null, measured
        ? (cfg.is_baseline ? tr("기준") : [delta3(s.delta) + " ", sym ? h("b", { class: "sym-" + sym[0], text: s.symbol + " " + sym[1] }) : null])
        : tr("미측정") + (s.reason ? " (" + trs(s.reason) + ")" : "")),
      h("td", { class: "dim" }, mine ? origin(mine) : null));
  });
  // 카드 제목의 큰 글자는 반원 요약("성능 ~ · 운영 ▲")이다. 판정은 위의 콜아웃 한 곳에서 크게 말하고,
  // 여기서는 서버가 준 판정 이름을 작은 글자로만 덧붙인다(같은 판정을 여러 번 크게 되풀이하지 않는다).
  const headText = card.title.split(" · ")[0];
  const head = h("h3", null, h("span", { text: tr("성능 {0} · 운영 {1}", card.perf, card.ops) }), synthBadge(view));
  const sub = h("p", { class: "radar-sub" }, tr("사분면 판정: "), DIET_KO[headText] ? [DIET_KO[headText], h("code", { class: "enum", text: headText })] : trs(headText));
  if (radarEmpty(cfg)) {
    // 8축이 전부 미측정이면 한 줄로 접어 둔다. 펼치면 안내문과 작은 회색 점선 그림이 나온다(값은 채우지 않는다)
    return h("details", { class: "radar-card radar-collapsed", "aria-label": tr("8각 레이더 카드 — 전부 미측정") },
      h("summary", null, h("span", { text: tr("레이더 8축 — 전부 미측정") }), synthBadge(view)),
      h("div", { class: "radar-empty-row" }, drawRadar(cfg, true),
        h("p", { class: "radar-empty", text: view.dataset.reference_fields.length
          ? tr("참고 필드 실측 전입니다. 성능·운영 축을 재서 제출하면 8각 레이더가 채워집니다. 값을 대신 채워 넣지 않습니다.")
          : tr("이 Dataset은 참고 필드(레이더 8축)를 선언하지 않았습니다. 8축 모두 미측정입니다.") })));
  }
  return h("section", { class: "radar-card", "aria-label": tr("8각 레이더 카드") },
    head, sub,
    drawRadar(cfg, false),
    h("p", { class: "radar-key", text: tr("▲ 기준선보다 좋음 · ▼ 나쁨 · ~ 구간이 겹침(가릴 수 없음) · = 맞닿음 · 회색 점선 = 미측정") }),
    h("p", { class: "dim", text: tr("면적과 모양은 판정이 아닙니다. 판정은 사분면 지도에서만 합니다. 점선 원 = 기준선(반지름 1), 바깥 = 좋음(운영 축은 뒤집어 그림), 눈금 배율 {0}.", card.gain) }),
    cfg.kind === "remove" ? h("details", { class: "pair" }, h("summary", { text: tr("빼기 후보 읽는 법") }),
      h("p", { text: tr("기준원 = 현재(레이어 ON), 후보 = 레이어 OFF. 성능이 ~이고 운영이 바깥이면 덜어낼 근거입니다. 성능이 안쪽이면 유지입니다. 결정은 사람이 기록합니다. lab은 운영비를 판정 축으로 쓰지 않습니다.") })) : null,
    h("div", { class: "table-wrap" }, h("table", { class: "mini radar-table", id: "radar-table", tabindex: -1 },
      h("caption", { class: "sr", text: tr("레이더 카드의 값 (그림의 대체 표)") }),
      h("thead", null, h("tr", null, [tr("축"), tr("기준선 [CI]"), tr("후보 [CI]"), tr("Δ · 기호"), tr("수집 시점 · 출처")].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, rows))));
}

function lane(axis, mine, theirs, sym, otherId, est) {   // est: 예측 구간이면 점선·속 빈 점, 판정어 대신 "추정상"
  const W = 260, pad = 8, flip = axis.direction === "lower";
  let lo = Math.min(mine[0], theirs[0]), hi = Math.max(mine[2], theirs[2]);
  const m = hi > lo ? (hi - lo) * 0.1 : Math.max(Math.abs(hi) * 0.1, 0.5);
  lo -= m; hi += m;
  const px = (v) => pad + ((flip ? hi - v : v - lo) / (hi - lo)) * (W - 2 * pad);   // 오른쪽이 좋은 쪽
  const bar = (sp, y, cls) => sv("g", { class: cls },
    sv("line", { x1: px(sp[0]), x2: px(sp[2]), y1: y, y2: y }), sv("line", { x1: px(sp[0]), x2: px(sp[0]), y1: y - 4, y2: y + 4 }),
    sv("line", { x1: px(sp[2]), x2: px(sp[2]), y1: y - 4, y2: y + 4 }), sv("circle", { cx: px(sp[1]), cy: y, r: 3.5 }));
  const a = Math.max(mine[0], theirs[0]), b = Math.min(mine[2], theirs[2]);
  // 아래에 숫자 눈금 둘(두 구간을 합친 범위의 양 끝)을 적고, 겹친 구간에는 '겹침'이라고 쓴다
  const ends = [Math.min(mine[0], theirs[0]), Math.max(mine[2], theirs[2])].sort((p, q) => px(p) - px(q));
  const svg = sv("svg", { class: "lane", viewBox: `0 0 ${W} 60`, "aria-hidden": "true" },
    sym === "~" && b > a ? sv("rect", { class: "overlap", x: Math.min(px(a), px(b)), y: 4, width: Math.abs(px(b) - px(a)), height: 36 }) : null,
    sym === "~" && b > a ? sv("text", { class: "overlap-name", x: (px(a) + px(b)) / 2, y: 27, "text-anchor": "middle", text: tr("겹침") }) : null,
    bar(mine, 14, est ? "mine est" : "mine"), bar(theirs, 32, "theirs"),
    sv("line", { class: "lane-axis", x1: px(ends[0]), x2: px(ends[1]), y1: 44, y2: 44 }),
    ends.map((v, i) => [sv("line", { class: "lane-axis", x1: px(v), x2: px(v), y1: 41, y2: 47 }),
      sv("text", { class: "lane-tick", x: px(v), y: 58, "text-anchor": i ? "end" : "start", text: fmt(v) })]));
  return h("div", { class: "lane-row" },
    h("div", { class: "lane-title", text: tr("{0} — 위: 이 구성{1}, 아래: 기준선 {2} (오른쪽이 좋은 쪽)", axisLabel(axis), est ? tr("(추정)") : "", otherId) }),
    svg,
    h("div", { class: "lane-sym sym-" + (sym === "~" ? "unres" : sym === ">" ? "win" : sym === "<" ? "lose" : "touch") }, h("b", { text: sym }), (est ? tr(" 추정상 ") : " ") + SYMBOL[sym]),
    h("div", { class: "sr", text: tr("이 구성 {0}에서 {1}, 기준선 {2} {3}에서 {4}: {5}", fmt(mine[0]), fmt(mine[2]), otherId, fmt(theirs[0]), fmt(theirs[2]), SYMBOL[sym]) }));
}

function decisionForm(cfg, title, hint, actions) {
  const errId = "err-" + title.length + "-" + actions.length;
  const reason = h("textarea", { rows: 2, maxlength: 600, "aria-describedby": errId });
  const err = h("p", { class: "field-err", id: errId, role: "alert" });
  const send = async (action) => {
    if (reason.value.trim().length < 5) { err.textContent = tr("사유를 5자 이상 적어야 합니다."); reason.focus(); return; }
    try {
      await api(`api/datasets/${enc(S.ds)}/decisions`, { config_id: cfg.id, action, reason: reason.value.trim() });
      say(tr("{0}: {1} 기록됨", cfg.id, ACTION[action]));
      await load(true);
    } catch (e) { err.textContent = e.message; }
  };
  return h("section", { class: "decide" }, h("h3", { text: title }), hint ? h("p", { text: hint }) : null,
    h("label", null, tr("사유 (필수)"), reason), err,
    h("div", { class: "btn-row" }, actions.map(([action, label]) => h("button", { type: "button", class: "btn", onclick: () => send(action), text: label }))));
}

function detailPanel(view, cfg) {
  const axes = view.dataset.axes, v = verdictOf(cfg), measured = cfg.status === "measured";
  const base = baselineCfg(view), bid = view.dataset.baseline_id_now;
  const body = h("div", { class: "detail-body" });
  // 1 판정 배너 — 판정어는 사분면(서버 판정)에서만 온다
  if (measured) {
    const moved = cfg.live && cfg.live.verdict && cfg.live.verdict !== cfg.verdict.verdict;   // 기준선이 바뀌었다
    add(body, h("div", { class: "banner v-" + v.cls, tabindex: -1 }, icon(cfg), h("div", null, h("strong", null, verdictLabel(v)),
      h("p", { text: !moved ? reasonText(cfg.verdict, cfg.measurement) : cfg.is_baseline ? tr("이 구성이 현재 기준선입니다. 비교의 원점입니다.") : tr("현재 기준선 {0} 대비 판정입니다.", bid) }),
      v.tag === "REMOVE" ? h("p", { text: tr("사용자 승인 후 제거합니다. 앱은 아무것도 끄거나 지우지 않습니다.") }) : null)));
    if (moved) {
      add(body, h("p", { class: "dim", text: tr("제출 당시 판정: {0} 대비 {1} — {2}", cfg.verdict.baseline_id || "—", VERDICT[cfg.verdict.verdict].name, reasonText(cfg.verdict, cfg.measurement)) }));
    }
  } else {
    add(body, h("div", { class: "banner provisional", tabindex: -1 }, icon(cfg),
      h("div", null, h("strong", { text: trs(cfg.provisional.label) }), h("p", { text: tr("실측을 제출하면 확정됩니다. 이 라벨로는 아무것도 채택되거나 탈락하지 않습니다.") }),
        h("a", { class: "btn primary", href: `#/d/${enc(S.ds)}/submit/${enc(cfg.id)}`, text: tr("측정 제출") }))));
  }
  // 2 레이더 카드 (표시층. 예측 구성에는 없다). 8축이 전부 미측정이면 접힌 한 줄로 구간 블록 아래에 둔다
  const hollow = cfg.radar ? radarEmpty(cfg) : false;
  if (cfg.radar && !hollow) add(body, radarCard(view, cfg));
  if (cfg.note) add(body, h("p", { class: "dim", text: cfg.note }));
  if (measured && v.code === "UNRESOLVED") {
    add(body, h("a", { class: "btn", href: `#/new/${enc(S.ds)}/${enc(cfg.id)}`, text: tr("더 큰 코호트로 다시 재기") }));
  }
  // 3 요약 — 판정은 위 콜아웃이 이미 말했으므로 되풀이하지 않는다
  const rel = cfg.live && cfg.live.vs_baseline ? cfg.live.vs_baseline : cfg.provisional ? cfg.provisional.relation : null;
  add(body, h("dl", { class: "kv" },
    h("dt", { text: tr("종류") }), h("dd", { text: (TYPE[cfg.type] || cfg.type) + (cfg.kind ? " · " + KIND[cfg.kind] : "") }),
    h("dt", { text: tr("전선") }), h("dd", { text: stateText(cfg) }),
    measured ? [h("dt", { text: tr("참고 (판정에 안 씀)") }), h("dd", { text: refText(cfg) })] : null));
  // 4 기준선 대비 축별 구간 레인
  if (rel && base && !cfg.is_baseline) {
    add(body, h("h3", { text: tr("기준선 {0} 대비 구간", base.id) }),
      axes.map((a) => { const mine = span(cfg, a.key), theirs = span(base, a.key); return mine && theirs ? lane(a, mine, theirs, rel.axes[a.key], base.id, cfg.status === "predicted") : null; }));
  }
  if (cfg.radar && hollow) add(body, radarCard(view, cfg));
  // 5 비활성 제안
  if (cfg.suggest_deactivate_by.length && !cfg.is_baseline) {
    add(body, decisionForm(cfg, tr("비활성 제안"),
      tr("{0}{1} 이 구성을 지배합니다. 비활성화를 검토하세요. 앱은 아무것도 끄거나 지우지 않습니다. 기록만 남깁니다.", cfg.suggest_deactivate_by.join("·"), josa(cfg.suggest_deactivate_by[cfg.suggest_deactivate_by.length - 1], "이", "가")),
      [["deactivate", tr("비활성으로 기록")], ["note", tr("유지로 기록")]]));
  }
  // 6 측정값, 코호트, 겨냥셋
  if (measured) {
    const vals = (cfg.measurement.values || {});
    add(body, h("h3", { text: tr("판정 축 측정값") }), h("table", { class: "mini" }, h("thead", null, h("tr", null, [tr("축"), tr("값"), "CI", tr("분모 n"), tr("CI 방법")].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, axes.map((a) => { const x = vals[a.key]; return h("tr", null, h("th", { scope: "row", text: axisLabel(a) }), h("td", { class: "num", text: x ? fmt(x.value) : tr("없음") }), h("td", { class: "num", text: x && x.ci ? `[${fmt(x.ci[0])}, ${fmt(x.ci[1])}]` : tr("없음") }), h("td", { class: "num", text: x && x.n ? x.n : "—" }), h("td", { text: (x && x.ci_method) || "" })); }))));
    const mine = cfg.measurement.cohort, ref = view.dataset.cohort;
    const ok = mine && typeof mine === "object";
    const cell = (k, get) => { const a = ok ? get(mine) : undefined, b = get(ref); const same = String(a).toLowerCase() === String(b).toLowerCase(); return h("tr", { class: same ? null : "diff" }, h("th", { scope: "row", text: k }), h("td", { class: "mono", text: a === undefined ? tr("없음") : String(a).length > 20 ? String(a).slice(0, 8) + "…" : String(a) }), h("td", { class: "mono", text: String(b).length > 20 ? String(b).slice(0, 8) + "…" : String(b) }), h("td", { text: same ? tr("같음") : tr("다름") })); };
    const fixedKeys = Array.from(new Set(Object.keys(ref.fixed).concat(ok && mine.fixed && typeof mine.fixed === "object" ? Object.keys(mine.fixed) : [])));
    add(body, h("h3", { text: tr("코호트") }), h("table", { class: "mini" }, h("thead", null, h("tr", null, [tr("필드"), tr("이 측정"), "Dataset", ""].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, cell("eval_set_sha256", (c) => c.eval_set_sha256), cell("n_units", (c) => c.n_units), cell("n_runs", (c) => c.n_runs),
        fixedKeys.map((k) => cell("fixed." + k, (c) => (c.fixed && typeof c.fixed === "object" ? c.fixed[k] : undefined))))));
    const t = cfg.measurement.target;
    const ts = cfg.target_set;
    const reachNote = !t ? tr("기준선 — 겨냥 선언 없음") : t.scope === "all" ? tr("전체 적용 선언 (겨냥셋 없음)")
      : ts ? tr("겨냥셋 {0} — 시도 {1}문항 중 인증 {2}문항, reach {3}", ts.id, ts.n_tried, ts.n_certified, t.reach) : tr("reach 자기 신고 — 겨냥 문항 {0}개 (등록된 겨냥셋 없음)", t.reach);
    add(body, h("h3", { text: tr("겨냥셋") }), h("p", { text: reachNote }),
      t && t.scope === "targeted" && !ts ? h("a", { class: "btn", href: `#/d/${enc(S.ds)}/targets/${enc(cfg.id)}`, text: tr("겨냥셋 등록") }) : null);
    if (ts || (t && t.effect)) add(body, effectPanel(t, ts));
  }
  // 7 예측 분석
  if (cfg.prediction) add(body, analysisCard(cfg, axes, measured));
  // 8 기록
  add(body, h("h3", { text: tr("기록") }), h("ul", { class: "events" }, cfg.events.map((e) => h("li", null,
    h("span", { class: "mono", text: e.at.replace("T", " ").slice(0, 19) }), " " + (EVENT[e.type] || e.type) + (e.action ? " · " + ACTION[e.action] : "") + (e.keys ? " · " + e.keys.join(", ") : "") + " ", h("span", { class: "mono dim", text: e.input_sha256.slice(0, 12) })))));
  // 9 결정 — 앱은 제안만 하고 기록은 사람이 한다
  if (measured) {
    const actions = [];
    if (cfg.in_pool && !cfg.is_baseline) actions.push(["set_baseline", tr("기준선으로 지정")]);
    if (!cfg.void && cfg.active && !cfg.suggest_deactivate_by.length) actions.push(["deactivate", tr("비활성으로 기록")]);
    if (!cfg.void && !cfg.active) actions.push(["reactivate", tr("되살리기")]);
    if (!cfg.void) actions.push(["void", tr("무효 처리")]);
    actions.push(["note", tr("메모")]);
    add(body, decisionForm(cfg, tr("결정 기록"), tr("결정은 원장에 덧붙여질 뿐 되돌려 지워지지 않습니다. 무효 처리는 되돌릴 수 없습니다. 레이어 제거 승인도 메모로 남깁니다. 앱은 아무것도 끄지 않습니다."), actions));
  }
  // 패널 머리 = 모양 아이콘 + id + 구성 제목(넘치면 말줄임). 판정어는 콜아웃 한 곳에서만 크게 말한다
  return [sheetHead(nameOf(cfg), cfg), body];
}

// '겨냥 효과' 패널 (NC-05). 표시만 한다. 판정 축 값의 분모가 아니고 판정에 쓰지 않는다
const CERTIFIER = { oracle: tr("기준 채점기 (oracle)"), candidate: tr("후보 자신") };
const TS_CLASS = { certified: tr("인증"), regression: tr("역효과"), no_effect: tr("효과 없음"), noisy: tr("흔들림") };
const breakdownText = (ts) => (ts.breakdown ? Object.keys(TS_CLASS).map((k) => `${TS_CLASS[k]} ${ts.breakdown[k]}`).join(" · ") : tr("문항 미제출 — 서버가 세지 못한 신고값"));
const selfTag = (ts) => (ts.self_certified ? h("span", { class: "tag", text: tr("자기 인증") }) : null);
function effectPanel(t, ts) {
  return h("section", { class: "effect", "aria-label": tr("겨냥 효과") }, h("h3", { text: tr("겨냥 효과") }),
    h("p", { class: "dim", text: tr("겨냥한 문항에서만 본 참고 정보입니다. 판정은 전체 코호트의 판정 축 값으로만 하고, 이 값은 판정에 쓰지 않습니다.") }),
    h("dl", { class: "kv" },
      ts ? [h("dt", { text: tr("인증 주체") }), h("dd", null, CERTIFIER[ts.certifier] || ts.certifier, " ", selfTag(ts)),
        h("dt", { text: tr("인증 규칙") }), h("dd", { text: tr("켠(ON) {0}회 모두 통과 · 끈(OFF) {1}회 모두 실패", ts.k, ts.k) }),
        h("dt", { text: tr("문항 분류") }), h("dd", { text: breakdownText(ts) }),
        h("dt", { text: tr("reach 대조") }), h("dd", { text: ts.reach_matches ? tr("인증 문항 수와 같음") : tr("인증 문항 수와 다름 — 겨냥셋이 측정 뒤에 등록됐습니다") })] : null,
      t && t.effect ? [h("dt", { text: tr("측정에서 (자기 신고)") }), h("dd", { text: tr("인증 {0}문항 중 ON 통과 {1} / OFF 통과 {2}", t.effect.n, t.effect.on_pass, t.effect.off_pass) })] : null),
    ts && ts.self_certified ? h("p", { class: "dim", text: tr("후보 자신이 인증한 겨냥셋입니다. 독립된 채점기(oracle)로 다시 인증하기를 권합니다.") }) : null);
}

// 예측 분석 카드 (FR-11). LLM 이 쓴 글은 전부 글자로만 넣는다. 판정이 아니고 어떤 계산에도 쓰지 않는다
const EFFECT = { better: tr("좋아짐"), worse: tr("나빠짐"), none: tr("변화 없음"), unknown: tr("모름") };
const CONFIDENCE = { low: tr("낮음"), medium: tr("중간"), high: tr("높음") };
function analysisCard(cfg, axes, measured) {
  const p = cfg.prediction, an = p.analysis || {}, said = {};
  for (const a of an.axes || []) said[a.key] = a;
  const box = (r) => (r ? `[${fmt(r.lo)}, ${fmt(r.hi)}]` : tr("모름"));
  const list = (title, items, tag) => (items && items.length ? [h("h3", { text: title }), h(tag || "ul", { class: "notes" }, items.map((t) => h("li", { text: t })))] : null);
  const widened = Object.keys(p.widened || {}).map((k) => { const a = axes.find((x) => x.key === k); return `${a ? a.name : k} ${box(p.widened[k].from)} → ${box(p.widened[k].to)}`; });
  return [h("h3", { text: measured ? tr("예측 대비 실측") : tr("예측 분석") }), an.summary ? h("p", { text: an.summary }) : null,
    h("table", { class: "mini" }, h("thead", null, h("tr", null, [tr("축"), tr("예측 범위"), tr("영향"), measured ? tr("실측") : null].filter(Boolean).map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, axes.map((a) => { const r = p.ranges[a.key], m = measured ? span(cfg, a.key) : null, s = said[a.key]; return h("tr", null, h("th", { scope: "row", text: axisLabel(a) }), h("td", { class: "num", text: box(r) }), h("td", { text: s ? EFFECT[s.effect] || "" : "" }),
        measured ? h("td", { class: "num", text: m && r ? fmt(m[1]) + (m[1] >= r.lo && m[1] <= r.hi ? tr(" · 범위 안") : tr(" · 범위 밖")) : "" }) : null); }))),
    widened.length ? h("p", { class: "dim", text: tr("예측 범위가 기준선의 CI 폭보다 좁아 그 폭까지 넓혔습니다: ") + widened.join(", ") }) : null,
    list(tr("축별 근거"), axes.map((a) => (said[a.key] && said[a.key].why ? `${a.name}: ${said[a.key].why}` : null)).filter(Boolean)),
    an.touches && an.touches.length ? h("p", { class: "dim", text: tr("건드리는 곳: ") + an.touches.join(", ") }) : null,
    list(tr("위험"), an.risks),
    an.target_items && an.target_items.length ? [h("h3", { text: tr("겨냥 문항 아이디어") }), h("table", { class: "mini" }, h("thead", null, h("tr", null, [tr("문항"), tr("켰을 때"), tr("껐을 때")].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, an.target_items.map((t) => h("tr", null, h("th", { scope: "row", text: t.item }), h("td", { text: t.on_expect }), h("td", { text: t.off_expect })))))] : null,
    list(tr("측정 계획"), an.measurement_plan, "ol"),
    h("p", { class: "dim", text: tr("예측 모델: ") + p.model + (an.confidence ? tr(" · 모델 자기 평가: {0} (계산에 쓰지 않음)", CONFIDENCE[an.confidence] || an.confidence) : "") + tr(". 참고 필드(레이더)는 예측하지 않습니다.") })];
}

// ── 원장 화면 ──────────────────────────────────────────────────────────────
async function renderLedger() {
  const events = [];
  let head = null;
  for (let after = 0; ;) {
    const page = await api(`api/datasets/${enc(S.ds)}/ledger?after=${after}&limit=500`);
    head = page.head;
    events.push(...page.events);
    if (!page.events.length || events.length >= head.seq) break;
    after = events[events.length - 1].seq;
  }
  const types = Array.from(new Set(events.map((e) => e.type)));
  const ids = Array.from(new Set(events.map((e) => e.config_id).filter(Boolean)));
  const fType = h("select", { id: "f-type" }, h("option", { value: "", text: tr("전체") }), types.map((t) => h("option", { value: t, text: EVENT[t] || t })));
  const fCfg = h("select", { id: "f-cfg" }, h("option", { value: "", text: tr("전체") }), ids.map((i) => h("option", { value: i, text: i })));
  // 표 그리드: #, 시각, 종류, 구성, 판정, 사슬(이전 → 이), 입력 해시. 줄마다 접힌 페이로드가 따라온다
  const list = h("tbody");
  const copyHash = (text) => () => { if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => say(tr("해시를 복사했습니다")), () => say(text)); else say(text); };
  const draw = () => {
    const rows = events.filter((e) => (!fType.value || e.type === fType.value) && (!fCfg.value || e.config_id === fCfg.value)).reverse();
    put(list, rows.length ? rows.map((e, i) => {
      const vd = e.verdict ? VERDICT[e.verdict.verdict] : null, at = e.at.replace("T", " ").slice(0, 19);
      const same = i > 0 && rows[i - 1].at.slice(0, 19) === e.at.slice(0, 19);         // 바로 위 줄과 같은 시각은 흐리게
      return [h("tr", null,
        h("td", { class: "mono num", text: "#" + e.seq }),
        h("td", { class: "mono" + (same ? " faint" : ""), title: at + " KST", text: at }),
        h("td", null, h("strong", { text: EVENT[e.type] || e.type }),
          e.type === "decision" ? h("small", { class: "dim", text: " " + ACTION[e.payload.action] + " — " + e.payload.reason }) : null,
          h("small", { class: "dim", text: " · " + (e.actor === "agent" ? tr("에이전트") : e.actor) })),
        h("td", { class: "mono", text: e.config_id || "—" }),
        h("td", null, vd ? h("span", { class: "v-" + vd.cls }, icon({ status: "measured", verdict: e.verdict }), vd.name) : h("span", { class: "dim", text: "—" })),
        h("td", { class: "mono chain-link", title: tr("이전 {0}\n이 줄 {1}", e.prev_sha256, e.event_sha256), text: e.prev_sha256.slice(0, 6) + "… → " + e.event_sha256.slice(0, 6) + "…" }),
        h("td", null, h("button", { type: "button", class: "mono hash", title: tr("누르면 입력 해시 전체를 복사합니다"), onclick: copyHash(e.input_sha256), text: e.input_sha256.slice(0, 10) }))),
      h("tr", { class: "payload-row" }, h("td", { colspan: 7 },
        h("details", null, h("summary", { text: tr("페이로드") }), h("pre", { text: JSON.stringify(e.verdict ? { payload: e.payload, verdict: e.verdict } : e.payload, null, 2) }))))];
    }) : h("tr", null, h("td", { colspan: 7, class: "dim", text: tr("조건에 맞는 이벤트가 없습니다.") })));
  };
  fType.addEventListener("change", draw);
  fCfg.addEventListener("change", draw);
  draw();
  put(app, h("section", { class: "card page" },
    h("h1", { text: tr("원장 — ") + S.ds }),
    h("p", { class: head.chain_ok ? "chain-ok" : "chain-bad", role: "status", text: head.chain_ok ? tr("사슬 정상 · 이벤트 {0}건", head.seq) : tr("사슬 끊김 seq {0} — {1}. 원장은 자동으로 고치지 않습니다. python3 lab/server.py verify {2}", head.broken_seq, en(head.detail, head.detail_en), S.ds) }),
    h("div", { class: "btn-row filters" }, h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: tr("지도로 돌아가기") }),
      h("a", { class: "btn", href: `api/datasets/${enc(S.ds)}/ledger.jsonl`, download: S.ds + "-ledger.jsonl", text: tr("원장 내려받기 (JSONL)") }),
      h("a", { class: "btn", href: `#/d/${enc(S.ds)}/targets`, text: tr("겨냥셋") }),
      h("label", { for: "f-type" }, tr("종류 "), fType), h("label", { for: "f-cfg" }, tr("구성 "), fCfg)),
    h("div", { class: "table-wrap" }, h("table", { class: "ledger" },
      h("thead", null, h("tr", null, ["#", tr("시각 (KST)"), tr("종류"), tr("구성"), tr("판정"), tr("사슬 (이전 → 이 줄)"), tr("입력 해시")].map((t) => h("th", { scope: "col", text: t })))),
      list))));
}

// ── 폼 도우미 ──────────────────────────────────────────────────────────────
function field(label, input, hint) {
  const id = "f" + Math.random().toString(36).slice(2, 9);
  input.setAttribute("id", id);
  const err = h("span", { class: "field-err", id: id + "e" });
  input.setAttribute("aria-describedby", id + "e");
  // 라벨 위, 입력 아래, 도움말은 항상 입력 아래 한 줄 (hint 는 글자 또는 노드)
  return h("div", { class: "field" }, h("label", { for: id, text: label }), input, hint ? h("small", { class: "dim" }, hint) : null, err);
}
function cli(cmd, tail) {
  // 터미널 명령은 code + 복사 버튼으로 보인다
  const copy = () => { if (navigator.clipboard) navigator.clipboard.writeText(cmd).then(() => say(tr("명령을 복사했습니다")), () => say(cmd)); else say(cmd); };
  return h("span", { class: "cli" }, h("code", { text: cmd }),
    h("button", { type: "button", class: "copy", "aria-label": tr("명령 복사: ") + cmd, onclick: copy }, ico("copy"), tr("복사")), tail ? " " + tail : null);
}
// 짧은 숫자 칸(값·하한·상한·건수). ex 는 예시 placeholder
const num = (ex) => h("input", { type: "text", inputmode: "decimal", class: "short", placeholder: ex || null, autocomplete: "off" });
const count = (ex) => h("input", { type: "text", inputmode: "numeric", class: "short", placeholder: ex || null, autocomplete: "off" });
function checkRow(r, ratio) {
  // 화면 안내만 한다(서버 검증은 그대로다): 수인가, 0~1 인가, 하한 ≤ 값 ≤ 상한 인가
  const v = numOrNull(r.v.value), lo = numOrNull(r.lo.value), hi = numOrNull(r.hi.value);
  let msg = "";
  if ([r.v, r.lo, r.hi].some((i) => i.value.trim() !== "" && numOrNull(i.value) === null)) msg = tr("수를 적어야 합니다.");
  else if (ratio && [v, lo, hi].some((x) => x !== null && (x < 0 || x > 1))) msg = tr("0~1 사이의 비율이어야 합니다.");
  else if (lo !== null && hi !== null && lo > hi) msg = tr("하한이 상한보다 큽니다.");
  else if (v !== null && ((lo !== null && v < lo) || (hi !== null && v > hi))) msg = tr("값이 하한~상한 밖에 있습니다.");
  r.msg.textContent = msg;
}
function showError(form, e, box) {
  form.querySelectorAll(".field-err").forEach((n) => { n.textContent = ""; });
  box.textContent = e.message + (e.field ? ` (${e.field})` : "");
  box.hidden = false;
  box.focus();
  say(tr("오류: ") + e.message);
}
const numOrNull = (s) => (s.trim() === "" || !isFinite(Number(s)) ? null : Number(s));

// ── 측정 제출 화면 ─────────────────────────────────────────────────────────
function renderSubmit() {
  const view = S.view, ds = view.dataset, axes = ds.axes, pre = S.route.config ? byId(S.route.config) : null;
  const first = !view.baseline && !pre;                    // 기준선이 먼저다
  const id = h("input", { type: "text", required: true, maxlength: 64, value: pre ? pre.id : first ? ds.baseline_id : "", autocomplete: "off" });
  const title = h("input", { type: "text", maxlength: 120, value: pre ? pre.title : "" });
  const type = h("select", null, Object.keys(TYPE).map((t) => h("option", { value: t, selected: pre ? pre.type === t : first ? t === "baseline" : t === "skill", text: TYPE[t] })));
  const kind = h("select", null, Object.keys(KIND).map((k) => h("option", { value: k, selected: pre ? pre.kind === k : k === "add", text: KIND[k] + (k === "remove" ? tr(" (레이어를 끈 시스템)") : tr(" (붙인 시스템)")) })));
  const rowMsg = () => h("p", { class: "field-err row-err", role: "status" });
  const vals = axes.map((a) => ({ a, v: num("0.84"), lo: num("0.79"), hi: num("0.89"), n: count("120"), msg: rowMsg() }));
  const refs = ds.reference_fields.map((d) => ({ d, v: num(), lo: num(), hi: num(), n: count("300"), msg: rowMsg(),
    when: h("input", { type: "text", maxlength: 80, placeholder: "2026-12-01/2026-12-07" }), source: h("input", { type: "text", maxlength: 200, placeholder: tr("세션 로그, 스크립트 이름") }) }));
  const scope = h("select", null, h("option", { value: "all", text: tr("전체 적용 (평가셋 전체에 작용)") }), h("option", { value: "targeted", text: tr("겨냥형 (일부 문항만 겨냥)") }));
  const reach = count("17");
  const reachField = field(tr("reach (겨냥 문항 도달 수)"), reach, tr("겨냥형일 때만 적습니다. 0이면 미측정으로 판정됩니다."));
  reachField.hidden = true;   // 전체 적용이면 reach 는 쓰지 않는다
  const tsPick = h("select", null, h("option", { value: "", text: tr("없음 (reach 자기 신고)") }), view.target_sets.map((s) => h("option", { value: s.id, selected: pre ? s.config_id === pre.id : false, text: tr("{0} — {1} · 인증 {2}문항", s.id, s.config_id, s.n_certified) })));
  const tsField = field(tr("겨냥셋"), tsPick, h("span", null, tr("등록된 겨냥셋을 고르면 reach가 인증 문항 수와 같아야 합니다. "), h("a", { href: `#/d/${enc(S.ds)}/targets`, text: tr("겨냥셋 등록") })));
  tsField.hidden = true;
  scope.addEventListener("change", () => { reachField.hidden = scope.value !== "targeted"; tsField.hidden = reachField.hidden; });
  const sha = h("input", { type: "text", class: "mono", maxlength: 64, autocomplete: "off", placeholder: tr("64자리 16진수") });
  const nUnits = count(String(ds.cohort.n_units)), nRuns = count(String(ds.cohort.n_runs));
  const fixed = Object.keys(ds.cohort.fixed).map((k) => ({ k, input: h("input", { type: "text" }) }));
  const json = h("textarea", { rows: 16, class: "mono", spellcheck: "false" });
  const errBox = h("p", { class: "form-err", role: "alert", tabindex: -1, hidden: true });
  const result = h("div", { class: "result", "aria-live": "polite" });
  let tab = "form";

  const build = () => {
    if (tab === "json") return JSON.parse(json.value);
    const p = { contract: "pfl.measurement/2", config: { id: id.value.trim(), type: type.value }, values: {} };
    if (type.value !== "baseline") p.config.kind = kind.value;
    if (title.value.trim()) p.config.title = title.value.trim();
    for (const r of vals) {
      const v = numOrNull(r.v.value);
      if (v === null) continue;                       // 비워 둔 축은 보내지 않는다 → 미측정
      p.values[r.a.key] = { value: v };
      const lo = numOrNull(r.lo.value), hi = numOrNull(r.hi.value), n = numOrNull(r.n.value);
      if (lo !== null && hi !== null) p.values[r.a.key].ci = [lo, hi];
      if (n !== null) p.values[r.a.key].n = n;
    }
    for (const r of refs) {
      const v = numOrNull(r.v.value);
      if (v === null) continue;                       // 비워 둔 참고 필드는 보내지 않는다 → 미측정
      const lo = numOrNull(r.lo.value), hi = numOrNull(r.hi.value);
      p.reference = p.reference || {};
      p.reference[r.d.key] = { value: v, ci: r.d.key !== "simplicity" && lo !== null && hi !== null ? [lo, hi] : null,
        n: numOrNull(r.n.value), collected_at: r.when.value.trim(), source: r.source.value.trim() };
    }
    if (sha.value.trim() || nUnits.value.trim() || nRuns.value.trim() || fixed.some((f) => f.input.value.trim())) {
      p.cohort = { eval_set_sha256: sha.value.trim(), n_units: numOrNull(nUnits.value), n_runs: numOrNull(nRuns.value), fixed: {} };
      for (const f of fixed) {
        const raw = f.input.value.trim();
        if (raw !== "") p.cohort.fixed[f.k] = typeof ds.cohort.fixed[f.k] === "number" && numOrNull(raw) !== null ? Number(raw) : raw;
      }
    }
    if (scope.value === "targeted") {
      p.target = { scope: "targeted", reach: numOrNull(reach.value) === null ? -1 : numOrNull(reach.value) };
      if (tsPick.value) p.target.target_set_id = tsPick.value;
    } else if (type.value !== "baseline") p.target = { scope: "all" };
    return p;
  };
  const send = async (dry) => {
    errBox.hidden = true;
    let payload;
    try { payload = build(); } catch (e) { showError(form, { message: tr("JSON으로 읽을 수 없습니다: ") + e.message }, errBox); return; }
    try {
      const res = await api(`api/datasets/${enc(S.ds)}/measurements${dry ? "?dry_run=1" : ""}`, payload);
      if (!dry) { S.land = res.config_id; S.view = null; S.opener = null; location.hash = `#/d/${enc(S.ds)}/c/${enc(res.config_id)}`; return; }
      const vd = VERDICT[res.verdict.verdict], shown = (res.diet && DIET_KO[res.diet]) || vd.name;
      put(result, h("p", { class: "strip warn", text: tr("미리 판정 — 아직 기록되지 않았습니다") }),
        h("div", { class: "banner v-" + vd.cls }, icon({ status: "measured", verdict: res.verdict }), h("div", null, h("strong", null, verdictLabel({ name: shown, tag: res.diet })), h("p", { text: reasonText(res.verdict, payload) }))),
        en(res.warnings, res.warnings_en).map((w) => h("p", { class: "dim", text: tr("알림: ") + w })));
      say(tr("미리 판정: ") + shown);
    } catch (e) { showError(form, e, errBox); }
  };
  const copyCohort = () => {
    if (!window.confirm(tr("측정이 정말 이 Dataset의 조건(같은 평가셋·문항 수·반복·고정 조건)에서 이루어졌나요?\n\n아니라면 실제로 쓴 값을 적어야 합니다. 다른 조건의 측정은 비교불가로 판정됩니다."))) return;
    sha.value = ds.cohort.eval_set_sha256; nUnits.value = ds.cohort.n_units; nRuns.value = ds.cohort.n_runs;
    for (const f of fixed) f.input.value = ds.cohort.fixed[f.k];
  };
  const kindField = field(tr("더하기 / 빼기"), kind, tr("빼기 = 기준선에서 하네스 레이어 하나를 끈 시스템. 기준선에는 넣지 않습니다."));
  const syncKind = () => { kindField.hidden = type.value === "baseline"; };
  type.addEventListener("change", syncKind);
  syncKind();
  const formPane = h("div", { class: "pane" },
    first ? h("p", { class: "strip warn", text: tr("기준선이 아직 없습니다. 현재 시스템({0})을 먼저 등록해야 후보를 받을 수 있습니다.", ds.baseline_id) }) : null,
    h("fieldset", null, h("legend", { text: tr("구성") }), field(tr("구성 id"), id, tr("영문·숫자·점·밑줄·하이픈")), field(tr("제목"), title), field(tr("종류"), type), kindField),
    h("fieldset", null, h("legend", { text: tr("판정 축 값") }),
      h("p", { class: "dim", text: tr("0~1 비율이고 CI가 필수입니다. 비워 둔 축은 0으로 채워지지 않고 미측정으로 판정됩니다.") }),
      // 한 줄 묶음: 값 [하한 – 상한] n. 좁은 화면에서는 2열로 접힌다
      vals.map((r) => h("div", { class: "axis-row vals", oninput: () => checkRow(r, true) },
        h("strong", { text: `${axisLabel(r.a)} = ${r.a.numerator} ÷ ${r.a.denominator}` }),
        field(tr("값"), r.v), field(tr("CI 하한"), r.lo), field(tr("CI 상한"), r.hi), field(tr("분모 건수 n"), r.n), r.msg))),
    refs.length ? h("details", { class: "pair" }, h("summary", { text: tr("참고 필드 (선택 · {0}개 선언됨 · 판정에 쓰지 않음)", refs.length) }),
      h("p", { class: "dim", text: tr("레이더 카드에만 쓰입니다. 건수·수집 시점·출처가 없는 값은 받지 않습니다. 비워 둔 축은 미측정으로 남습니다.") }),
      refs.map((r) => h("div", { class: "axis-row vals", oninput: () => checkRow(r, !["simplicity", "economy", "speed"].includes(r.d.key)) },
        h("strong", { text: REF[r.d.key].name + (r.d.unit ? "(" + r.d.unit + ")" : "") + (r.d.key === "simplicity" ? tr(" — 결정적 값, CI 없음") : "") }),
        field(tr("값"), r.v), r.d.key === "simplicity" ? null : [field(tr("CI 하한"), r.lo), field(tr("CI 상한"), r.hi)],
        field(tr("건수 n"), r.n), field(tr("수집 시점"), r.when), field(tr("출처"), r.source), r.msg))) : null,
    h("fieldset", null, h("legend", { text: tr("겨냥 범위") }), field(tr("범위"), scope), reachField, tsField),
    h("fieldset", null, h("legend", { text: tr("코호트 — 이 측정이 실제로 쓴 조건") }),
      h("div", { class: "section-tools" },
        h("p", { class: "dim", text: tr("Dataset 값으로 자동으로 채우지 않습니다. 비워 두면 비교불가로 판정됩니다.") }),
        h("button", { type: "button", class: "btn", onclick: copyCohort, text: tr("Dataset 코호트 복사") })),
      field(tr("평가셋 sha256"), sha, cli("python3 lab/server.py hash FILE")),
      h("div", { class: "axis-row vals" }, field(tr("문항 수 (n_units)"), nUnits), field(tr("반복 횟수 (n_runs)"), nRuns)),
      fixed.map((f) => field(tr("고정 조건 ") + f.k, f.input))));
  const jsonPane = h("div", { class: "pane", hidden: true }, field(tr("측정 결과 JSON 계약 (pfl.measurement/2)"), json, tr("러너·어댑터가 만든 JSON을 그대로 붙여넣거나 파일을 고릅니다.")),
    field(tr("JSON 파일"), h("input", { type: "file", accept: ".json,application/json", onchange: (e) => { const f = e.target.files[0]; if (f) f.text().then((t) => { json.value = t; }); } })));
  const tabBtn = (key, label) => h("button", { type: "button", role: "tab", class: "tab", "aria-selected": key === tab ? "true" : "false", onclick: (e) => {
    tab = key; formPane.hidden = key !== "form"; jsonPane.hidden = key !== "json";
    e.currentTarget.parentNode.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", b === e.currentTarget ? "true" : "false"));
  }, text: label });
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); send(false); } },
    h("h1", { text: tr("측정 제출 — ") + plain(ds.title) }),
    h("p", { class: "dim", text: tr("측정은 사용자의 러너가 합니다. 이 앱은 제출된 값을 기준선과 견줘 판정하고 원장에 남길 뿐입니다. 판정을 받은 구성은 같은 코호트에서 다시 제출할 수 없습니다.") }),
    h("p", { class: "dim" }, tr("아직 재기 전이라면 "), h("a", { href: `#/d/${enc(S.ds)}/intake`, text: tr("후보 투입 (LLM 추정)") }), tr("으로 범위를 먼저 가늠할 수 있습니다. 추정은 판정이 아닙니다.")),
    h("div", { class: "tabs", role: "tablist" }, tabBtn("form", tr("값 입력")), tabBtn("json", tr("JSON 붙여넣기"))),
    formPane, jsonPane, errBox, result,
    // 아래에 붙어 다니는 액션 바 (미리 판정 결과는 바로 위에 뜬다)
    h("div", { class: "btn-row actions" }, h("button", { type: "button", class: "btn", onclick: () => send(true), text: tr("미리 판정") }),
      h("button", { type: "submit", class: "btn primary", text: tr("측정을 원장에 기록") }), h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: tr("지도로 돌아가기") })));
  put(app, form);
}

// ── 겨냥셋 화면 ────────────────────────────────────────────────────────────
// 인증 문항 수는 서버가 다시 센다. 여기서는 적힌 줄을 문항으로 옮겨 보내기만 한다
function renderTargets(note) {
  const view = S.view, ds = view.dataset, pre = S.route.config;
  const id = h("input", { type: "text", required: true, maxlength: 64, autocomplete: "off", value: pre ? ("ts-" + pre).slice(0, 64) : "", placeholder: "ts-mem-skill-v2" });
  const cfgId = h("input", { type: "text", required: true, maxlength: 64, autocomplete: "off", value: pre || "", placeholder: "mem-skill-v2" });
  const certifier = h("select", null, Object.keys(CERTIFIER).map((k) => h("option", { value: k, text: CERTIFIER[k] })));
  const lines = h("textarea", { rows: 8, class: "mono", spellcheck: "false", placeholder: "q01 1 1 0 0\nq02 1 0 0 0" });
  const nCert = count("17");
  const json = h("textarea", { rows: 12, class: "mono", spellcheck: "false" });
  const errBox = h("p", { class: "form-err", role: "alert", tabindex: -1, hidden: true });
  let tab = "form";
  const build = () => {
    if (tab === "json") return JSON.parse(json.value);
    const items = lines.value.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => { const w = l.split(/[\s,]+/); return { id: w[0], on: [Number(w[1]), Number(w[2])], off: [Number(w[3]), Number(w[4])] }; });
    return { id: id.value.trim(), config_id: cfgId.value.trim(), certifier: certifier.value, rule: { k: 2 }, n_tried: items.length,
      n_certified: numOrNull(nCert.value) === null ? -1 : numOrNull(nCert.value), items };
  };
  const send = async () => {
    errBox.hidden = true;
    let payload;
    try { payload = build(); } catch (e) { showError(form, { message: tr("JSON으로 읽을 수 없습니다: ") + e.message }, errBox); return; }
    try {
      const res = await api(`api/datasets/${enc(S.ds)}/targetsets`, payload);
      S.view = await api(`api/datasets/${enc(S.ds)}`);
      renderTargets(tr("원장에 기록했습니다: 겨냥셋 {0} — 시도 {1}문항 중 인증 {2}문항", res.id, res.n_tried, res.n_certified) + (res.self_certified ? tr(" · 자기 인증") : ""));
    } catch (e) { showError(form, e, errBox); }
  };
  const formPane = h("div", { class: "pane" },
    h("fieldset", null, h("legend", { text: tr("겨냥셋") }), field(tr("겨냥셋 id"), id, tr("영문·숫자·점·밑줄·하이픈. 다시 인증했으면 새 id를 씁니다.")), field(tr("겨냥하는 구성 id"), cfgId, tr("측정을 제출할 때 쓸 구성 id와 같아야 합니다.")),
      field(tr("인증 주체"), certifier, tr("후보 자신이 채점했으면 '후보 자신'을 고릅니다. 화면에 자기 인증으로 표시됩니다."))),
    h("fieldset", null, h("legend", { text: tr("문항별 실행 결과") }),
      field(tr("한 줄에 한 문항: 문항id ON1 ON2 OFF1 OFF2 (통과 1 · 실패 0)"), lines, tr("켠(ON) 2회와 끈(OFF) 2회의 결과를 적습니다. 인증되지 않은 문항도 빼지 말고 전부 적습니다.")),
      field(tr("인증 문항 수 (직접 센 값)"), nCert, tr("ON 2회 모두 통과하고 OFF 2회 모두 실패한 문항 수입니다. 서버가 다시 세어 다르면 기록하지 않습니다."))));
  const jsonPane = h("div", { class: "pane", hidden: true }, field("TargetSet JSON", json, tr("lab/examples/targetset.sample.json 과 같은 꼴입니다.")),
    field(tr("JSON 파일"), h("input", { type: "file", accept: ".json,application/json", onchange: (e) => { const f = e.target.files[0]; if (f) f.text().then((t) => { json.value = t; }); } })));
  const tabBtn = (key, label) => h("button", { type: "button", role: "tab", class: "tab", "aria-selected": key === tab ? "true" : "false", onclick: (e) => {
    tab = key; formPane.hidden = key !== "form"; jsonPane.hidden = key !== "json";
    e.currentTarget.parentNode.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", b === e.currentTarget ? "true" : "false"));
  }, text: label });
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); send(); } },
    h("h1", { text: tr("겨냥셋 — ") + plain(ds.title) }),
    h("p", { class: "dim", text: tr("겨냥셋은 후보가 겨냥하는 문항 묶음입니다. 후보를 켠 2회 모두 통과하고 끈 2회 모두 실패한 문항만 인증됩니다. 인증 문항 수는 측정의 reach와 대조하고 '겨냥 효과' 패널에 보일 뿐, 판정 축 값에는 들어가지 않습니다. 인증 문항이 0개면 그 측정은 미측정으로 판정됩니다.") }),
    note ? h("p", { class: "strip", role: "status", text: note }) : null,
    view.target_sets.length ? h("div", { class: "table-wrap" }, h("table", { class: "mini" },
      h("thead", null, h("tr", null, [tr("겨냥셋"), tr("구성"), tr("인증 주체"), tr("시도"), tr("인증"), tr("문항 분류")].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, view.target_sets.map((s) => h("tr", null, h("th", { scope: "row", class: "mono", text: s.id }),
        h("td", { class: "mono" }, byId(s.config_id) ? h("a", { href: `#/d/${enc(S.ds)}/c/${enc(s.config_id)}`, text: s.config_id }) : s.config_id),
        h("td", null, CERTIFIER[s.certifier] || s.certifier, " ", selfTag(s)), h("td", { class: "num", text: s.n_tried }), h("td", { class: "num", text: s.n_certified }),
        h("td", { text: breakdownText(s) }))))))
      : h("p", { class: "dim", text: tr("등록된 겨냥셋이 없습니다.") }),
    h("h2", { class: "sub", text: tr("겨냥셋 등록") }),
    h("div", { class: "tabs", role: "tablist" }, tabBtn("form", tr("문항 입력")), tabBtn("json", tr("JSON 붙여넣기"))),
    formPane, jsonPane, errBox,
    h("div", { class: "btn-row actions" }, h("button", { type: "submit", class: "btn primary", text: tr("겨냥셋을 원장에 기록") }), h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: tr("지도로 돌아가기") })));
  put(app, form);
  if (note) say(note);
}

// ── 후보 투입 화면 (LLM 추정) ──────────────────────────────────────────────
const STAGE = { queued: tr("대기 중"), repo: tr("레포를 읽는 중"), llm: tr("LLM 응답을 기다리는 중"), record: tr("추정을 기록하는 중") };
async function renderIntake() {
  const view = S.view, ds = view.dataset, here = `api/datasets/${enc(S.ds)}/candidates`;
  const pv = await api(here + "/preview");
  const llm = pv.llm, settings = h("a", { href: "#/settings", text: tr("LLM 설정 열기") });
  // 보낼 수 있는 상태인가는 서버가 정한다. 여기서는 그 이유를 글로 보여 줄 뿐이다
  const blocked = !llm.configured ? [tr("LLM 연결이 설정되지 않았습니다. "), settings, tr(" · 설정 없이 넣으려면 아래 \"에이전트로 직접 추정 넣기\"를 보세요.")]
    : llm.remote && !llm.remote_confirmed ? [tr("보낼 곳({0})이 이 기기 밖입니다. 원격 전송을 확인하기 전에는 아무것도 보내지 않습니다. ", llm.host), settings]
      : !pv.has_baseline ? [tr("기준선의 측정값이 없습니다. 현재 시스템을 먼저 제출해야 추정할 수 있습니다. "), h("a", { href: `#/d/${enc(S.ds)}/submit`, text: tr("측정 제출") })] : null;
  const title = h("input", { type: "text", maxlength: 80, autocomplete: "off" });
  const type = h("select", null, Object.keys(TYPE).filter((t) => t !== "baseline").map((t) => h("option", { value: t, selected: t === "skill", text: TYPE[t] })));
  const kind = h("select", null, Object.keys(KIND).map((k) => h("option", { value: k, selected: k === "add", text: KIND[k] + (k === "remove" ? tr(" (레이어를 끈 시스템)") : tr(" (붙인 시스템)")) })));
  const text = h("textarea", { rows: 12, spellcheck: "false", maxlength: pv.limits.max_text });
  const url = h("input", { type: "text", class: "mono", maxlength: 200, autocomplete: "off", spellcheck: "false", placeholder: pv.examples.github });
  const errBox = h("p", { class: "form-err", role: "alert", tabindex: -1, hidden: true });
  const status = h("div", { class: "result", "aria-live": "polite" });
  const go = h("button", { type: "submit", class: "btn primary", text: tr("추정 요청") });
  let tab = "paste", busy = false;
  const lock = (on) => { busy = on; go.classList.toggle("off", on || !!blocked); go.setAttribute("aria-disabled", on || blocked ? "true" : "false"); };
  const wait = async (id) => {
    // 추정은 오래 걸릴 수 있어 job 으로 돌고, 화면은 끝날 때까지 상태를 묻는다. 화면을 떠나면 그만 묻는다
    for (let shown = ""; ;) {
      await new Promise((done) => { window.setTimeout(done, 1500); });
      if (!form.isConnected) return null;
      let job;
      try { job = await api(`api/jobs/${enc(id)}`); } catch (e) { if (e.code === "offline") continue; throw e; }
      if (job.status !== "running") return job;
      const line = (STAGE[job.stage] || tr("처리 중")) + (job.calls ? tr(" (LLM 호출 {0}회째)", job.calls) : "");
      if (line !== shown) { shown = line; put(status, h("p", { class: "strip", text: line })); }
    }
  };
  const send = async () => {
    if (busy || blocked) return;
    errBox.hidden = true;
    const body = tab === "paste" ? { mode: "paste", title: title.value.trim(), type: type.value, kind: kind.value, text: text.value }
      : { mode: "github", url: url.value.trim(), kind: kind.value };
    lock(true);
    try {
      const res = await api(here, body);
      put(status, h("p", { class: "strip", text: tr("추정을 요청했습니다.") }));
      const job = await wait(res.job_id);
      if (!job) return;
      if (job.status === "done") { S.view = null; S.opener = null; location.hash = `#/d/${enc(S.ds)}/c/${enc(job.config_id)}`; return; }
      put(status);
      showError(form, { message: tr("추정하지 못했습니다: ") + errMsg(job.error) + tr(" (원장에 투입 실패로 남겼습니다)") }, errBox);
    } catch (e) { put(status); showError(form, e, errBox); }
    lock(false);
  };
  const pastePane = h("div", { class: "pane" }, h("fieldset", null, h("legend", { text: tr("후보") }),
    field(tr("제목"), title, tr("구성 id는 제목에서 만듭니다(영문·숫자). 한글뿐이면 candidate가 됩니다.")), field(tr("종류"), type),
    field(tr("후보 자료"), text, tr("설명, SKILL.md, diff 같은 글을 붙여넣습니다. {0}자 이상.", pv.limits.min_text))));
  const repoPane = h("div", { class: "pane", hidden: true }, h("fieldset", null, h("legend", { text: tr("공개 GitHub 레포") }),
    field(tr("레포 주소"), url, tr("공개 레포의 설명·README·파일 목록·정해진 설정 파일만 읽습니다. 내려받거나 실행하지 않습니다. 비공개 레포는 붙여넣기로 넣으세요."))));
  const tabBtn = (key, label) => h("button", { type: "button", role: "tab", class: "tab", "aria-selected": key === tab ? "true" : "false", onclick: (e) => {
    tab = key; pastePane.hidden = key !== "paste"; repoPane.hidden = key !== "github";
    e.currentTarget.parentNode.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", b === e.currentTarget ? "true" : "false"));
  }, text: label });
  // 에이전트 직접 추정: lab 이 LLM 을 부르지 않는 경로. 주소는 이 페이지가 열린 자리 기준으로 채운다
  const estimates = new URL(`api/datasets/${enc(S.ds)}/estimates`, document.baseURI).href;
  const agent = h("details", { class: "pair", open: !llm.configured }, h("summary", { text: tr("에이전트로 직접 추정 넣기 (LLM 설정 없이)") }),
    h("p", { class: "dim", text: tr("Claude Code·Hermes 같은 에이전트를 쓰고 있다면 LLM 설정 없이도 됩니다. 에이전트가 지시를 읽고 추정을 만들어 넣습니다. 추정 모델은 사용자가 쓰는 에이전트의 모델이고 기본값이 없으니, 넣을 때 모델 이름을 적습니다.") }),
    h("ul", { class: "notes" },
      h("li", null, tr("지시·출력 스키마·자료 읽기: "), h("code", { text: "GET " + estimates + "/brief" })),
      h("li", null, tr("추정 넣기: "), h("code", { text: "POST " + estimates }))),
    h("p", { class: "dim", text: tr("이렇게 넣은 추정도 지도에 속 빈 점으로만 놓이고, 원장에는 에이전트가 넣은 것으로 남습니다.") }));
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); send(); } },
    h("h1", { text: tr("후보 투입 — ") + plain(ds.title) }),
    h("p", { class: "dim", text: tr("LLM이 판정 축의 범위를 추정합니다. 추정은 지도에 속 빈 점으로만 놓이고, 아무것도 채택하거나 탈락시키지 않습니다. 판정은 실측을 제출해야 납니다. 참고 필드(레이더)는 추정하지 않습니다.") }),
    blocked ? h("p", { class: "strip warn" }, blocked)
      : h("p", { class: "dim" }, tr("보낼 곳: {0} ({1}) · 모델 {2} · ", llm.host, llm.remote ? tr("이 기기 밖 · 전송 확인됨") : tr("이 기기 안"), llm.model), h("a", { href: "#/settings", text: tr("LLM 설정") })),
    agent,
    h("details", { class: "pair" }, h("summary", { text: tr("LLM에 보내는 것과 보내지 않는 것") }),
      h("ul", { class: "notes" },
        h("li", { text: tr("판정 축 정의 {0}개 (이름·분자·분모·설명)", pv.send.axes.length) }),
        h("li", { text: tr("평가 조건: 문항 수 {0}, 반복 {1}회", pv.send.conditions.n_units, pv.send.conditions.n_runs) }),
        h("li", { text: tr("기준선과 전선 구성의 판정 축 값: ") + (pv.send.configs.map((c) => c.id).join(", ") || tr("없음")) }),
        h("li", { text: tr("여기에 넣는 후보 자료") })),
      h("p", { class: "dim", text: tr("보내지 않는 것: 평가셋 해시, 고정 조건, 원장, 참고 필드 값, 다른 Dataset.") })),
    h("div", { class: "tabs", role: "tablist" }, tabBtn("paste", tr("붙여넣기")), tabBtn("github", tr("GitHub 주소"))),
    pastePane, repoPane,
    h("fieldset", null, h("legend", { text: tr("더하기 / 빼기") }), field(tr("기준선에 견준 방향"), kind, tr("빼기 = 기준선에서 하네스 레이어 하나를 끈 시스템."))),
    errBox, status,
    h("div", { class: "btn-row actions" }, go, h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: tr("지도로 돌아가기") })));
  lock(false);
  put(app, form);
}

// ── LLM 설정 화면 ──────────────────────────────────────────────────────────
async function renderSettings(note) {
  const s = await api("api/settings");
  const tabbed = !["/", "/index.html"].includes(location.pathname);
  // 키는 서버가 되돌려 주지 않는다. 입력 칸은 늘 비어 있고, 저장 여부와 가린 꼴만 보인다
  const fromEnv = (k) => (s.sources[k] === "env" ? tr(" 지금은 환경변수 {0}의 값을 쓰고 있고, 환경변수가 저장한 값보다 우선합니다.", s.env[k]) : "");
  const base = h("input", { type: "text", class: "mono", maxlength: 300, autocomplete: "off", spellcheck: "false", value: s.base_url, placeholder: s.examples.base_url });
  const model = h("input", { type: "text", maxlength: 120, autocomplete: "off", spellcheck: "false", value: s.model });
  const key = h("input", { type: "password", maxlength: 400, autocomplete: "off", placeholder: s.key_set ? tr("저장됨 ") + s.key_masked : tr("없으면 비워 둡니다") });
  const clear = h("input", { type: "checkbox" }), confirm = h("input", { type: "checkbox", checked: s.remote_confirmed });
  const errBox = h("p", { class: "form-err", role: "alert", tabindex: -1, hidden: true });
  const result = h("div", { class: "result", "aria-live": "polite" }, note ? h("p", { class: "strip", text: note }) : null);
  const save = async () => {
    errBox.hidden = true;
    const body = { base_url: base.value.trim(), model: model.value.trim(), confirm_remote: confirm.checked };
    if (key.value) body.api_key = key.value; else if (clear.checked) body.api_key = "";
    try {
      const saved = await api("api/settings", body);
      // 주소가 이 기기 밖의 다른 곳으로 바뀌면 서버가 저장된 키를 지운다. 지워졌는지는 응답으로만 안다
      const dropped = s.sources.api_key === "file" && !saved.key_set && !("api_key" in body);
      say(tr("설정을 저장했습니다")); await renderSettings(dropped ? tr("저장했습니다. 주소가 바뀌어 저장된 키를 지웠습니다. 새 주소용 키를 적어 주세요.") : tr("저장했습니다."));
    } catch (e) { showError(form, e, errBox); }
  };
  const test = async () => {
    errBox.hidden = true;
    put(result, h("p", { class: "strip", text: tr("저장된 설정으로 연결을 확인하는 중입니다.") }));
    try {
      const r = await api("api/settings/test", {});
      put(result, r.ok ? h("p", { class: "strip" }, h("strong", { class: "chain-ok", text: tr("연결됨") }), tr(" — {0}에서 모델 {1}의 응답을 받았습니다.", r.host, r.model))
        : h("p", { class: "strip warn", text: tr("연결하지 못했습니다: ") + errMsg(r) }));
      say(r.ok ? tr("연결됨") : tr("연결하지 못했습니다"));
    } catch (e) { put(result); showError(form, e, errBox); }
  };
  const state = !s.configured ? tr("아직 설정되지 않았습니다. 주소와 모델이 있어야 후보를 투입할 수 있습니다.")
    : !s.remote ? tr("이 기기 안의 엔드포인트입니다. 자료가 기기 밖으로 나가지 않습니다.")
      : s.remote_confirmed ? tr("이 기기 밖의 엔드포인트({0})입니다. 전송을 확인했습니다.", s.host) : tr("이 기기 밖의 엔드포인트({0})입니다. 아래에서 확인하기 전에는 아무것도 보내지 않습니다.", s.host);
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); save(); } },
    h("h1", { text: tr("LLM 설정") }),
    h("p", { class: "dim", text: tr("후보 투입의 추정에만 씁니다. OpenAI 호환 chat/completions 엔드포인트 하나를 받습니다. 판정에는 LLM을 쓰지 않습니다.") }),
    h("p", { class: "strip" + (s.remote && !s.remote_confirmed ? " warn" : ""), text: state }),
    h("fieldset", null, h("legend", { text: tr("연결") }),
      field(tr("엔드포인트 주소"), base, tr("chat/completions 앞까지 적습니다. 이 기기 밖의 주소는 https만 받습니다. 이 기기 밖의 다른 주소로 바꾸면 저장된 키는 지워지니, 그 주소용 키를 아래에 같이 적으세요.") + fromEnv("base_url")),
      field(tr("모델"), model, tr("엔드포인트가 아는 모델 이름.") + fromEnv("model")),
      field(tr("API 키"), key, tr("이 기기의 파일(권한 0600)에만 저장하고 화면에 다시 보여 주지 않습니다. 비워 두면 저장된 키를 그대로 씁니다.") + fromEnv("api_key")),
      s.sources.api_key === "file" ? h("label", { class: "check" }, clear, tr("저장된 키 지우기")) : null),
    h("fieldset", null, h("legend", { text: tr("이 기기 밖으로 보내기") }),
      h("p", { class: "dim", text: tr("주소가 localhost나 127.0.0.1이 아니면 Dataset의 일부와 후보 자료가 이 기기 밖으로 나갑니다. 회사 자료를 넣기 전에 보낼 곳을 확인하세요. 확인은 그 주소에만 유효하고, 주소를 바꾸면 다시 확인해야 합니다.") }),
      h("label", { class: "check" }, confirm, tr("이 엔드포인트로 판정 축 정의, 평가 조건, 기준선·전선 구성의 값, 후보 자료를 보내는 것을 확인합니다."))),
    errBox, result,
    // 커맨드센터 탭(접두 경로 아래)에서는 읽기 전용이다. 프록시가 설정 쓰기를 막는다 (NC-11)
    tabbed ? h("p", { class: "strip warn", text: tr("커맨드센터 탭에서는 읽기 전용입니다. LLM 설정은 lab을 띄운 기기에서 직접 열어 바꿉니다.") }) : null,
    h("div", { class: "btn-row actions" }, h("button", { type: "submit", class: "btn primary", disabled: tabbed, text: tr("저장") }),
      h("button", { type: "button", class: "btn", disabled: tabbed, onclick: test, text: tr("연결 테스트") }), h("button", { type: "button", class: "btn", onclick: () => window.history.back(), text: tr("돌아가기") })));
  put(app, form);
}

// ── 기준 정의 화면 ─────────────────────────────────────────────────────────
function renderNew() {
  const from = S.route.from && S.list.some((d) => d.id === S.route.from) ? S.route.from : "";
  const id = h("input", { type: "text", required: true, maxlength: 40, autocomplete: "off", value: from ? from + "-2" : "" });
  const title = h("input", { type: "text", required: true, maxlength: 80 });
  const desc = h("textarea", { rows: 2, maxlength: 600 });
  const baseId = h("input", { type: "text", maxlength: 64, autocomplete: "off" });
  const derive = h("select", null, h("option", { value: "", text: tr("승계하지 않음 (축을 새로 정의)") }), S.list.filter((d) => d.chain_ok && !d.error).map((d) => h("option", { value: d.id, selected: d.id === from, text: d.id + " — " + plain(d.title) })));
  const fixedBox = h("div", { class: "rows" }), fixedRows = [];
  // ex = [key, 이름, 분자, 분모] 의 예시. 축마다 다르다(Y 에 X 의 예시가 나오면 안 된다). 예시는 placeholder 로만 보인다
  const axisRow = (label, hint, ex) => {
    const r = { key: h("input", { type: "text", maxlength: 32, autocomplete: "off", placeholder: ex[0] || null }), name: h("input", { type: "text", maxlength: 40, placeholder: ex[1] || null }),
      top: h("input", { type: "text", maxlength: 200, placeholder: ex[2] || null }), bottom: h("input", { type: "text", maxlength: 200, placeholder: ex[3] || null }), rubric: h("input", { type: "text", maxlength: 800 }) };
    r.node = h("div", { class: "axis-row" }, h("strong", { text: label }), h("p", { class: "dim", text: hint }),
      field(tr("key (영소문자·숫자·밑줄)"), r.key), field(tr("이름"), r.name), field(tr("분자 (건수)"), r.top), field(tr("분모 (건수)"), r.bottom), field(tr("루브릭 (선택)"), r.rubric));
    return r;
  };
  const AXIS_EXAMPLES = {
    x: ["no_miss", tr("놓치지 않기"), tr("예: 해낸 과제 수"), tr("예: 해야 할 과제 수")],
    y: ["no_false", tr("헛잡지 않기"), tr("예: 안 한 문항 수"), tr("예: 기회 문항 수")],
    z: ["", "", "", ""],
  };
  const rows = [axisRow(tr("X — 놓치지 않기"), tr("해낸 것 ÷ 해야 할 것. 0~1 비율, 높을수록 좋음, CI 필수."), AXIS_EXAMPLES.x),
    axisRow(tr("Y — 헛잡지 않기"), tr("하지 말아야 할 행동을 안 한 문항 ÷ 그런 기회가 있는 문항. 0~1 비율, 높을수록 좋음, CI 필수."), AXIS_EXAMPLES.y)];
  const third = axisRow(tr("Z — 세 번째 판정 축 (예외)"), tr("분자·분모가 건수인 비율이고, X·Y와 분모 문항 집합이 다른 실패 유형이며, 비용류(토큰·지연·부품 수)가 아닐 때만. 추천 대상은 안전성 하나입니다."), AXIS_EXAMPLES.z);
  const reason = h("textarea", { rows: 2, maxlength: 600 });
  const useThird = h("input", { type: "checkbox" });
  const thirdBox = h("div", { hidden: true }, third.node, field(tr("세 번째 축의 사유 (필수, 20자 이상)"), reason));
  useThird.addEventListener("change", () => { thirdBox.hidden = !useThird.checked; });
  // 참고 필드: 체크한 축만 단위·수집 방법 칸이 펼쳐진다
  const UNIT_EXAMPLES = { simplicity: tr("개"), economy: "tok", speed: tr("초") };
  const refRows = WHEEL.map((key) => {
    const r = { key, on: h("input", { type: "checkbox" }), unit: h("input", { type: "text", maxlength: 16, class: "short", placeholder: UNIT_EXAMPLES[key] || tr("비율이면 비움") }),
      how: h("input", { type: "text", maxlength: 400, placeholder: tr("예: 세션 로그 usage 필드, 4주") }) };
    r.more = h("div", { class: "ref-more", hidden: true }, field(tr("단위"), r.unit), field(tr("수집 방법"), r.how));
    r.on.addEventListener("change", () => { r.more.hidden = !r.on.checked; });
    return r;
  });
  const addFixed = (k) => {
    const r = { k: h("input", { type: "text", maxlength: 32, value: k || "" }), v: h("input", { type: "text", maxlength: 120 }) };
    r.node = h("div", { class: "axis-row" }, field(tr("고정 조건 키"), r.k), field(tr("값"), r.v));
    fixedRows.push(r); fixedBox.append(r.node);
  };
  addFixed("model"); addFixed("ci");
  const sha = h("input", { type: "text", class: "mono", maxlength: 64, autocomplete: "off", placeholder: tr("64자리 16진수") });
  const nUnits = count("300"), nRuns = count("3");
  const axesSet = h("fieldset", null, h("legend", { text: tr("판정 축 (2개 고정)") }), rows.map((r) => r.node),
    h("label", { class: "check" }, useThird, tr(" 세 번째 판정 축 추가 (예외 — 조건을 모두 채울 때만)")), thirdBox,
    h("p", { class: "dim", text: tr("비용·속도·부품 수는 판정 축이 아닙니다. 아래 참고 필드로 선언합니다.") }));
  const refSet = h("fieldset", null, h("legend", { text: tr("참고 필드 선언 (레이더 8축 · 판정에 쓰지 않음)") }),
    h("p", { class: "dim", text: tr("수집할 축만 고릅니다. 선언하지 않은 축은 미측정으로 남고, 만든 뒤에는 늘리거나 줄일 수 없습니다.") }),
    refRows.map((r) => h("div", { class: "ref-row" }, h("label", { class: "check" }, r.on, " " + REF[r.key].name), r.more)));
  const axisBody = (r) => { const a = { key: r.key.value.trim(), name: r.name.value.trim(), numerator: r.top.value.trim(), denominator: r.bottom.value.trim(), direction: "higher", unit: "", noise: "interval" }; if (r.rubric.value.trim()) a.rubric = r.rubric.value.trim(); return a; };
  const syncDerive = () => { axesSet.hidden = derive.value !== ""; refSet.hidden = derive.value !== ""; };
  derive.addEventListener("change", syncDerive);
  const errBox = h("p", { class: "form-err", role: "alert", tabindex: -1, hidden: true });
  const form = h("form", { class: "card page", novalidate: true, onsubmit: async (e) => {
    e.preventDefault();
    errBox.hidden = true;
    const body = { id: id.value.trim(), title: title.value.trim(), cohort: { eval_set_sha256: sha.value.trim(), n_units: numOrNull(nUnits.value), n_runs: numOrNull(nRuns.value), fixed: {} } };
    if (desc.value.trim()) body.description = desc.value.trim();
    if (baseId.value.trim()) body.baseline_id = baseId.value.trim();
    for (const r of fixedRows) if (r.k.value.trim() && r.v.value.trim()) body.cohort.fixed[r.k.value.trim()] = r.v.value.trim();
    if (derive.value) body.derived_from = derive.value;
    else {
      body.axes = rows.concat(useThird.checked ? [third] : []).map(axisBody);
      if (useThird.checked) body.third_axis_reason = reason.value.trim();
      body.reference_fields = refRows.filter((r) => r.on.checked).map((r) => { const d = { key: r.key }; if (r.unit.value.trim()) d.unit = r.unit.value.trim(); if (r.how.value.trim()) d.how = r.how.value.trim(); return d; });
    }
    try {
      const res = await api("api/datasets", body);
      S.list = await api("api/datasets");
      location.hash = `#/d/${enc(res.id)}`;
    } catch (err) { showError(form, err, errBox); }
  } },
    h("h1", { text: tr("기준 정의 — 새 Dataset") }),
    from ? remeasureList(from) : null,
    h("fieldset", null, h("legend", { text: tr("이름") }), field("id", id, tr("영소문자·숫자·밑줄·하이픈. 디렉터리 이름이 됩니다.")), field(tr("제목"), title), field(tr("설명"), desc)),
    h("fieldset", null, h("legend", { text: tr("기존 Dataset에서 승계") }), field(tr("승계 원본"), derive, tr("고르면 축·참고 필드 선언·기준선 id는 원본 그대로 복사되고 측정은 복사되지 않습니다. 코호트만 새로 적습니다."))),
    axesSet, refSet,
    h("fieldset", null, h("legend", { text: tr("기준선 (현재 시스템)") }), field(tr("기준선이 될 구성 id"), baseId, tr("이 id의 구성이 측정되기 전에는 후보를 받지 않습니다. 승계하면 비워 둘 수 있습니다."))),
    h("fieldset", null, h("legend", { text: tr("코호트") }), field(tr("평가셋 sha256"), sha, cli("python3 lab/server.py hash FILE", tr("로 계산해 붙여넣습니다. 이름을 대신 해시해 주지 않습니다."))),
      h("div", { class: "axis-row vals" }, field(tr("문항 수 (n_units)"), nUnits), field(tr("반복 횟수 (n_runs)"), nRuns)), fixedBox,
      h("button", { type: "button", class: "btn", onclick: () => addFixed(""), text: tr("고정 조건 추가") })),
    errBox,
    h("p", { class: "dim", text: tr("축·참고 필드·코호트는 만든 뒤에 바꿀 수 없습니다. 참고 필드는 판정에 쓰이지 않습니다.") }),
    h("div", { class: "btn-row actions" }, h("button", { type: "submit", class: "btn primary", text: tr("Dataset 만들기") }), h("a", { class: "btn", href: "#/", text: tr("목록으로 돌아가기") })));
  syncDerive();
  put(app, form);
}
function remeasureList(from) {
  const box = h("section", { class: "strip" }, h("strong", { text: tr("{0}의 미결을 풀려면 더 큰 코호트에서 기준선과 아래 구성을 다시 재야 합니다.", from) }));
  api(`api/datasets/${enc(from)}`).then((view) => {
    const base = view.dataset.baseline_id_now;
    const ids = Array.from(new Set((base ? [base] : []).concat(S.route.config ? [S.route.config] : [])));
    box.append(h("ul", { class: "checklist" }, ids.map((i) => h("li", null, h("label", null, h("input", { type: "checkbox" }), " " + i)))));
  }, () => {});
  return box;
}

// ── 목록 화면과 라우팅 ─────────────────────────────────────────────────────
function renderList() {
  if (!S.list.length) {
    put(app, h("section", { class: "card page" }, h("h1", { text: tr("Dataset이 없습니다") }),
      h("p", null, tr("시드를 만들어 시작하세요: "), h("code", { text: "python3 lab/server.py seed" })), h("a", { class: "btn primary", href: "#/new", text: tr("새 Dataset") })));
    return;
  }
  const info = (d) => (d.error ? tr(" 옛(v1) 원장 — 사람이 디렉터리를 옮긴 뒤 seed를 다시 돌려야 합니다") : !d.chain_ok ? tr(" 원장 손상")
    : tr(" 구성 {0} · 기준선 {1} · 판정 축 {2}", d.n_configs, d.baseline_id || tr("없음"), d.n_axes));
  put(app, h("section", { class: "card page" }, h("h1", { text: "Dataset" }),
    h("ul", { class: "ds-list" }, S.list.map((d) => h("li", null, h("a", { href: `#/d/${enc(d.id)}` }, h("strong", { text: plain(d.title) }), h("span", { class: "mono dim", text: " " + d.id })),
      h("span", { class: "dim", text: info(d) }), d.synthetic ? h("span", { class: "tag", text: SYNTH }) : null))),
    h("div", { class: "btn-row" }, h("a", { class: "btn", href: "#/settings", text: tr("LLM 설정") }))));
}

function parseRoute() {
  const p = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (p[0] === "new") return { page: "new", from: p[1] || null, config: p[2] || null };
  if (p[0] === "settings") return { page: "settings" };
  if (p[0] === "d" && p[1]) {
    if (p[2] === "ledger") return { page: "ledger", ds: p[1] };
    if (p[2] === "intake") return { page: "intake", ds: p[1] };
    if (p[2] === "targets") return { page: "targets", ds: p[1], config: p[3] || null };
    if (p[2] === "submit") return { page: "submit", ds: p[1], config: p[3] || null };
    return { page: "map", ds: p[1], config: p[2] === "c" ? p[3] || null : null };
  }
  return { page: "list" };
}

async function load(force) {
  const r = S.route;
  if (r.ds && (force || !S.view || S.ds !== r.ds)) {
    S.ds = r.ds;
    S.view = null;
    S.view = await api(`api/datasets/${enc(r.ds)}`);
  }
  if (force) render();
}

async function render() {
  hideTip();
  stopMapObserver();
  const r = S.route = parseRoute();
  try {
    if (!S.list.length || r.page === "list") S.list = await api("api/datasets");
    if (r.page === "list" && !S.home) {                    // 첫 화면은 E4 다. 없으면 하나뿐인 Dataset
      const usable = S.list.filter((d) => d.chain_ok && !d.error);
      const start = usable.find((d) => d.id === "e4") || (usable.length === 1 ? usable[0] : null);
      S.home = true;
      if (start) { location.hash = `#/d/${enc(start.id)}`; return; }
    }
    if (r.ds) {
      if (S.ds !== r.ds || !S.view) {
        S.ds = r.ds; S.view = null;
        // 사슬이 끊긴 원장도 원장 화면은 열린다(끊긴 곳 앞까지 보인다). 그 밖의 화면은 아래 오류 안내로 간다
        try { S.view = await api(`api/datasets/${enc(r.ds)}`); } catch (e) { if (!(r.page === "ledger" && e.code === "ledger_corrupt")) throw e; }
      }
    } else { S.ds = null; S.view = null; }
    const pick = $("ds-select");
    put(pick, h("option", { value: "", text: tr("Dataset 목록") }), S.list.map((d) => h("option", { value: d.id, selected: d.id === S.ds, text: plain(d.title) })));
    for (const [node, path] of [[$("nav-submit"), "/submit"], [$("nav-ledger"), "/ledger"]]) {
      node.setAttribute("href", S.ds ? `#/d/${enc(S.ds)}${path}` : "#/");
      node.classList.toggle("off", !S.ds);                 // Dataset 을 고르기 전에는 진짜 비활성으로 보인다
      node.setAttribute("aria-disabled", S.ds ? "false" : "true");
      node.setAttribute("title", S.ds ? "" : tr("Dataset을 먼저 고르세요"));
    }
    $("synthetic").hidden = !(S.view && S.view.dataset.synthetic);
    document.title = (S.view ? plain(S.view.dataset.title) + " — " : "") + "Pareto Frontier Lab";
    if (r.page === "map") renderMap();
    else if (r.page === "ledger") await renderLedger();
    else if (r.page === "submit") renderSubmit();
    else if (r.page === "intake") await renderIntake();
    else if (r.page === "targets") renderTargets();
    else if (r.page === "settings") await renderSettings();
    else if (r.page === "new") renderNew();
    else renderList();
  } catch (e) {
    if (e.code === "offline") return;                      // 마지막 화면을 흐리게 유지한다
    const corrupt = e.code === "ledger_corrupt";
    put(app, h("section", { class: "card page", role: "alert" },
      h("h1", { text: corrupt ? tr("원장이 손상됐습니다") : e.code === "ledger_version" ? tr("옛(v1) 원장입니다") : tr("열 수 없습니다") }), h("p", { text: e.message || String(e) }),
      corrupt ? h("p", null, tr("원장은 자동으로 고치지 않습니다. 확인: "), h("code", { text: `python3 lab/server.py verify ${r.ds}` })) : null,
      h("div", { class: "btn-row" }, h("a", { class: "btn", href: "#/", text: tr("Dataset 목록") }), corrupt ? h("a", { class: "btn", href: `#/d/${enc(r.ds)}/ledger`, text: tr("원장 보기") }) : null)));
  }
}

// ── 시작 ───────────────────────────────────────────────────────────────────
function setTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);   // 달·해 아이콘은 CSS 가 테마에 맞춰 바꾼다
  $("theme").setAttribute("aria-label", theme === "dark" ? tr("라이트 테마로 전환") : tr("다크 테마로 전환"));
}
function storedTheme() {
  try { return window.localStorage.getItem("pfl-theme") === "light" ? "light" : "dark"; } catch (e) { return "dark"; }
}
setTheme(storedTheme());
$("theme").addEventListener("click", () => {
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  try { window.localStorage.setItem("pfl-theme", next); } catch (e) { /* 저장 불가면 이번 화면에만 적용 */ }
  setTheme(next);
});
// 언어 전환: 고른 값을 저장하고 화면을 다시 연다(주소의 ?lang 은 뗀다). 버튼에는 바꿀 쪽 언어의 이름이 적힌다
$("lang").textContent = LANG === "en" ? "한" : "EN";
$("lang").setAttribute("aria-label", LANG === "en" ? "한국어 화면으로 전환" : "Switch to English");
$("lang").addEventListener("click", () => {
  try { window.localStorage.setItem("pfl-lang", LANG === "en" ? "ko" : "en"); } catch (e) { /* 저장 불가면 바꾸지 못한다 */ }
  const url = new URL(location.href);
  url.searchParams.delete("lang");
  if (url.href === location.href) location.reload(); else location.replace(url.href);
});
if (LANG === "en") {
  // index.html 에 적힌 글자와 aria-label 을 사전으로 옮긴다 (#app 은 아직 비어 있다)
  document.documentElement.setAttribute("lang", "en");
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) n.nodeValue = n.nodeValue.replace(n.nodeValue.trim(), trs(n.nodeValue.trim()));
  document.querySelectorAll("[aria-label]").forEach((n) => n.setAttribute("aria-label", trs(n.getAttribute("aria-label"))));
}
$("ds-select").addEventListener("change", (e) => { location.hash = e.target.value ? `#/d/${enc(e.target.value)}` : "#/"; S.home = true; });
$("retry").addEventListener("click", () => render());
document.querySelectorAll(".skip").forEach((b) => b.addEventListener("click", () => { const t = $(b.getAttribute("data-skip")); if (t) { const m = t.querySelector ? t.querySelector(".mk") : null; (m || t).focus(); } }));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && S.route && S.route.page === "map" && S.route.config) { closeDetail(); return; }
  const sheet = $("detail");
  if (e.key === "Tab" && sheet && isPhone() && S.sheet === "full" && sheet.contains(document.activeElement)) {
    const items = sheet.querySelectorAll("button, a[href], textarea, select, summary, [tabindex='-1'].banner");
    const first = items[0], last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
});
window.addEventListener("hashchange", render);
render();

// ── 영어 사전 ──────────────────────────────────────────────────────────────
// 키 = 화면의 한국어 문자열(tr 의 첫 인자, index.html 의 글자, 서버가 글자로만 주는 닫힌 어휘), 값 = 영어.
// 한 줄에 한 쌍이고 JSON 으로도 읽힌다. tests/test_i18n.py 가 빠진 키·남는 키·값에 남은 한글을 잡는다.
// 함수 선언이라 파일 끝에 두어도 위에서 쓸 수 있고, 한국어 화면에서는 불리지 않는다.
function enDict() {
  return {
    "채택": "Adopt",
    "전선 위 보존": "Kept on front",
    "탈락": "Reject",
    "미결": "Unresolved",
    "비교불가": "Incomparable",
    "미측정": "Not measured",
    "기준선": "Baseline",
    "기준선을 지배": "dominates the baseline",
    "기준선에게 지배당함": "dominated by the baseline",
    "상충 확정": "confirmed trade-off",
    "미결 (구간 겹침)": "unresolved (intervals overlap)",
    "동률 (맞닿음)": "tie (touching)",
    "이 구성이 나음": "this configuration is better",
    "기준선이 나음": "the baseline is better",
    "맞닿음": "touching",
    "겹침 · 미결": "overlap · unresolved",
    "레포": "Repo",
    "스킬": "Skill",
    "파이프라인": "Pipeline",
    "하네스": "Harness",
    "더하기": "Addition",
    "빼기": "Removal",
    "Dataset 생성": "Dataset created",
    "측정 제출": "Submit measurement",
    "예측": "Prediction",
    "참고 필드 기록 · 판정 없음": "Reference fields recorded · no verdict",
    "결정": "Decision",
    "투입 실패": "Intake failed",
    "겨냥셋 인증": "Target set certified",
    "비활성": "Inactive",
    "되살림": "Reactivated",
    "기준선 지정": "Set as baseline",
    "무효 처리": "Void",
    "메모": "Note",
    "정확성": "accuracy",
    "안정성": "stability",
    "안전성": "safety",
    "결정률": "decisiveness",
    "자동성": "autonomy",
    "속도": "speed",
    "경제성": "economy",
    "간결성": "simplicity",
    "이김": "wins",
    "짐": "loses",
    "겹침": "overlap",
    "비교 보류 (CI 없음)": "comparison withheld (no CI)",
    "상충(보존)": "Trade-off (kept)",
    "추정": "Estimate",
    "추정 불가": "Cannot estimate",
    "무효": "Void",
    "가상 값": "Made-up values",
    "제거 권고": "Removal advised",
    "유지": "Keep the layer",
    "조건부 검토": "Conditional review",
    "동률": "Tie",
    "서버에 연결할 수 없습니다": "Cannot reach the server",
    "오류 ": "Error ",
    " (동률)": " (tie)",
    "추정 (실측 전)": "Estimate (not measured yet)",
    "지도 밖": "Off the map",
    "전선 위": "On the front",
    "{0}에게 지배당함": "Dominated by {0}",
    "{0}에서 기준선보다 못해 상충입니다.": "Trade-off: worse than the baseline on {0}.",
    "{0}의 구간이 기준선과 겹쳐 미결입니다.": "Unresolved: the interval overlaps the baseline on {0}.",
    "부품 —": "parts —",
    "부품 ": "parts ",
    "건당 토큰 ": "tokens per item ",
    "건당 토큰 —": "tokens per item —",
    "미입력": "not entered",
    "사분면 지도. 기준선 {0}. 채택 {1}, 탈락 {2}, 상충 {3}, 미결 {4}, 선반 {5}, 추정 {6}": "Quadrant map. Baseline {0}. Adopt {1}, reject {2}, trade-off {3}, unresolved {4}, shelf {5}, estimates {6}",
    "사분면 지도. 기준선이 아직 없습니다": "Quadrant map. There is no baseline yet",
    "기준선이 아직 없습니다": "There is no baseline yet",
    "현재 시스템을 먼저 등록하세요": "Register the current system first",
    " (Δ vs 기준선)": " (Δ vs baseline)",
    "빼기라면 → {0} {1}": "if a removal → {0} {1}",
    " · 추정": " · estimate",
    " 기준선": " baseline",
    "{0} {1} 구간 {2}에서 {3}": "{0} {1}, interval {2} to {3}",
    ", 기준선 대비 {0}": ", against the baseline: {0}",
    "후보를 제출하면 여기에 놓입니다": "Submitted candidates are placed here",
    "참고(판정에 안 씀): ": "Reference (not used for the verdict): ",
    " — 없음": " — none",
    "{0} {1} 층": "Layer: {0} {1}",
    "우세": "ahead",
    "열세": "behind",
    " 우세": " ahead",
    " 열세": " behind",
    "8칸 표": "Eight-cell table",
    "기준선 띠에 걸침 — 미결: ": "Touching the baseline band — unresolved: ",
    "상충 확정 (한 축은 겹침): ": "Confirmed trade-off (one axis overlaps): ",
    "기준선·동률: ": "Baseline and ties: ",
    "아래 세 그림은 두 축만 본 투영입니다. 판정은 세 축 전체 기준입니다. 그림에 안 보이는 축 때문에 판정이 달라진 표식에는 느낌표가 붙습니다(표식에 올리면 이유가 나옵니다). 지배는 모든 축에서 구간이 떨어져 있을 때만 인정합니다 — 값이 같아 구간이 겹치는 축이 있으면 지배가 아닙니다.": "The three pictures below are projections onto two axes. The verdict is over all three axes. A marker whose verdict differs because of the axis not shown gets an exclamation tag (hover the marker for the reason). Dominance counts only when the intervals are apart on every axis — an axis with equal values and overlapping intervals means no dominance.",
    "기준선과 코호트": "Baseline and cohort",
    "기준선 ": "Baseline ",
    "기준선 없음": "No baseline",
    "평가셋 ": "eval set ",
    "{0}문항 · {1}회": "{0} {0|item|items} · {1} {1|run|runs}",
    "이전 코호트: ": "Previous cohort: ",
    "원장 사슬 정상 · {0}건": "Ledger chain intact · {0} {0|event|events}",
    "원장 사슬 끊김 · {0}건": "Ledger chain broken · {0} {0|event|events}",
    "채택 후보 {0}건 — {1}{2} 기준선 {3}{4} 지배합니다.": "{0|Adopt candidate|Adopt candidates} ({0}): {1} — dominating baseline {3}.",
    "미결 {0}건 — {1}{2} 기준선 {3}{4} 구간이 겹칩니다. 더 큰 코호트로 다시 재야 가릴 수 있습니다.": "Unresolved ({0}): {1} — intervals overlap baseline {3}. Only a re-measurement with a larger cohort can settle it.",
    "상충 {0}건 — {1}{2} 한 축은 낫고 한 축은 못합니다. 사람이 결정합니다.": "{0|Trade-off|Trade-offs} ({0}): {1} — better on one axis, worse on the other. A person decides.",
    "후보 {0}건 모두 탈락 — 기준선 {1}{2} 지배합니다.": "{0|The only candidate is|All {0} candidates are} rejected — baseline {1} dominates.",
    "토큰 값 없음": "No token value",
    "빼기 후보": "Removal candidate",
    "서로 지배 안 함": "Not dominated by each other",
    "다른 후보에 지배됨": "Dominated by another candidate",
    "기준선 95% CI": "Baseline 95% CI",
    "후보 95% CI": "Candidate 95% CI",
    "범례: 판정 모양": "Legend: verdict shapes",
    "범례: 표식에 덧붙는 부호": "Legend: marks added to a marker",
    "지도 읽는 법": "How to read the map",
    "빗금 띠는 기준선의 95% CI입니다. 후보의 구간이 띠에 걸치면 미결입니다.": "The hatched band is the baseline's 95% CI. A candidate whose interval touches the band is unresolved.",
    "원점은 기준선(현재 시스템)이고 축은 기준선 대비 차이입니다. 오른쪽·위쪽이 좋은 쪽입니다.": "The origin is the baseline (the current system) and the axes are differences from it. Right and up are better.",
    "후보마다 가는 십자 오차막대(95% CI)가 있습니다. 표식에 올리거나 선택하면 그 후보의 CI 상자가 그려집니다.": "Each candidate has a thin cross error bar (95% CI). Hover or select a marker to draw that candidate's CI box.",
    "띠 밖의 우상은 채택, 좌하는 탈락, 좌상·우하는 상충(전선 위 보존)입니다.": "Outside the band, upper right is adopt, lower left is reject, and upper left or lower right is a trade-off (kept on front).",
    "표식의 크기는 건당 토큰(클수록 많이 씀), 테두리 굵기는 부품 수(가늘면 줄고 굵으면 늚)입니다. 둘 다 판정에 쓰지 않습니다.": "Marker size is tokens per item (bigger means more) and border width is the part count (thin means fewer, thick means more). Neither is used for the verdict.",
    "투영은 두 축만 본 그림이고 판정은 세 축 전체 기준입니다.": "A projection shows only two axes; the verdict is over all three.",
    "{0} 상세 열기": "Open details for {0}",
    "제목": "Title",
    "종류": "Type",
    "판정": "Verdict",
    "전선": "Front",
    "참고": "Reference",
    "이유": "Reason",
    "구성 표": "Configuration table",
    "참고 (판정에 안 씀)": "Reference (not used for the verdict)",
    "상충·미결의 이유": "Why trade-off or unresolved",
    "구성이 없습니다.": "No configurations.",
    "지도 밖 선반": "Shelf (off the map)",
    "(없음) 미측정(도달 0 포함)·비교불가·추정 불가·무효 구성이 여기에 놓입니다.": "(empty) Configurations that are not measured (incl. zero reach), incomparable, impossible to estimate or void are placed here.",
    "상세": "Details",
    "사분면 지도": "Quadrant map",
    "8칸 뷰 (판정 축 3개)": "Eight-cell view (three verdict axes)",
    " 전선 계단 (판정 아님)": " Front staircase (not a verdict)",
    "채택(우상)": "Adopt (upper right)",
    "탈락(좌하)": "Reject (lower left)",
    "상충(좌상·우하)": "Trade-off (upper left, lower right)",
    "판정은 사분면 지도에서만 합니다.": "The verdict is made only on the quadrant map.",
    "채택(세 축 모두 우세)": "Adopt (ahead on all three axes)",
    "탈락(세 축 모두 열세)": "Reject (behind on all three axes)",
    "상충(우열이 엇갈림)": "Trade-off (mixed)",
    "판정은 세 축 전체 기준입니다.": "The verdict is over all three axes.",
    "Dataset 요약": "Dataset summary",
    "없음": "none",
    "미결(띠에 걸침)": "Unresolved (touching the band)",
    "추정(실측 전)": "Estimates (not measured yet)",
    "구성": "Configuration",
    "점이나 표의 행을 선택하면 8각 레이더 카드가 열립니다. ": "Select a dot or a table row to open the eight-spoke radar card. ",
    "후보 투입 (LLM 추정)": "Candidate intake (LLM estimate)",
    "상세 시트 크기 바꾸기": "Resize the detail sheet",
    "+ 측정": "+ Measure",
    "상세 닫기": "Close details",
    "레이더 카드 {0}. 측정된 축 {1}개, 미측정 {2}개. 값은 아래 표에 있습니다": "Radar card {0}. {1} {1|axis|axes} measured, {2} not measured. Values are in the table below",
    "성능 {0} · 운영 {1}": "Performance {0} · Operations {1}",
    "위: 성능 (과제 평가셋)": "Upper half: performance (task eval set)",
    "아래: 운영 (인벤토리·로그)": "Lower half: operations (inventory, logs)",
    "기준": "base",
    "(기준원)": "(base circle)",
    "사분면 판정: ": "Quadrant verdict: ",
    "8각 레이더 카드 — 전부 미측정": "Eight-spoke radar card — nothing measured",
    "레이더 8축 — 전부 미측정": "Radar, 8 axes — nothing measured",
    "참고 필드 실측 전입니다. 성능·운영 축을 재서 제출하면 8각 레이더가 채워집니다. 값을 대신 채워 넣지 않습니다.": "The reference fields are not measured yet. Measure and submit the performance and operations axes to fill in the radar. No value is filled in for you.",
    "이 Dataset은 참고 필드(레이더 8축)를 선언하지 않았습니다. 8축 모두 미측정입니다.": "This Dataset declares no reference fields (the eight radar axes). All eight axes are not measured.",
    "8각 레이더 카드": "Eight-spoke radar card",
    "▲ 기준선보다 좋음 · ▼ 나쁨 · ~ 구간이 겹침(가릴 수 없음) · = 맞닿음 · 회색 점선 = 미측정": "▲ better than the baseline · ▼ worse · ~ intervals overlap (cannot tell) · = touching · grey dashed = not measured",
    "면적과 모양은 판정이 아닙니다. 판정은 사분면 지도에서만 합니다. 점선 원 = 기준선(반지름 1), 바깥 = 좋음(운영 축은 뒤집어 그림), 눈금 배율 {0}.": "Area and shape are not a verdict. The verdict is made only on the quadrant map. Dashed circle = baseline (radius 1), outward = better (operations axes are drawn flipped), scale gain {0}.",
    "빼기 후보 읽는 법": "How to read a removal candidate",
    "기준원 = 현재(레이어 ON), 후보 = 레이어 OFF. 성능이 ~이고 운영이 바깥이면 덜어낼 근거입니다. 성능이 안쪽이면 유지입니다. 결정은 사람이 기록합니다. lab은 운영비를 판정 축으로 쓰지 않습니다.": "Base circle = now (layer ON), candidate = layer OFF. Performance at ~ with operations outward is grounds for removing the layer. Performance inward means keep it. A person records the decision. The lab does not use operating cost as a verdict axis.",
    "레이더 카드의 값 (그림의 대체 표)": "Values of the radar card (table alternative to the picture)",
    "축": "Axis",
    "기준선 [CI]": "Baseline [CI]",
    "후보 [CI]": "Candidate [CI]",
    "Δ · 기호": "Δ · symbol",
    "수집 시점 · 출처": "Collected at · source",
    "{0} — 위: 이 구성{1}, 아래: 기준선 {2} (오른쪽이 좋은 쪽)": "{0} — top: this configuration{1}, bottom: baseline {2} (right is better)",
    "(추정)": " (estimate)",
    " 추정상 ": " estimated: ",
    "이 구성 {0}에서 {1}, 기준선 {2} {3}에서 {4}: {5}": "This configuration {0} to {1}, baseline {2} {3} to {4}: {5}",
    "사유를 5자 이상 적어야 합니다.": "Enter a reason of at least 5 characters.",
    "{0}: {1} 기록됨": "{0}: recorded — {1}",
    "사유 (필수)": "Reason (required)",
    "이 구성이 현재 기준선입니다. 비교의 원점입니다.": "This configuration is the current baseline. It is the origin of the comparison.",
    "현재 기준선 {0} 대비 판정입니다.": "This verdict is against the current baseline {0}.",
    "사용자 승인 후 제거합니다. 앱은 아무것도 끄거나 지우지 않습니다.": "Remove it only after the user approves. The app turns nothing off and deletes nothing.",
    "제출 당시 판정: {0} 대비 {1} — {2}": "Verdict at submission: {1} against {0} — {2}",
    "실측을 제출하면 확정됩니다. 이 라벨로는 아무것도 채택되거나 탈락하지 않습니다.": "It is settled once a measurement is submitted. Nothing is adopted or rejected on this label.",
    "더 큰 코호트로 다시 재기": "Re-measure with a larger cohort",
    "기준선 {0} 대비 구간": "Intervals against baseline {0}",
    "비활성 제안": "Deactivation suggested",
    "{0}{1} 이 구성을 지배합니다. 비활성화를 검토하세요. 앱은 아무것도 끄거나 지우지 않습니다. 기록만 남깁니다.": "{0} dominates this configuration. Consider deactivating it. The app turns nothing off and deletes nothing; it only keeps the record.",
    "비활성으로 기록": "Record as inactive",
    "유지로 기록": "Record as kept",
    "판정 축 측정값": "Verdict-axis measurements",
    "값": "Value",
    "분모 n": "Denominator n",
    "CI 방법": "CI method",
    "같음": "same",
    "다름": "different",
    "코호트": "Cohort",
    "필드": "Field",
    "이 측정": "This measurement",
    "기준선 — 겨냥 선언 없음": "Baseline — no target declared",
    "전체 적용 선언 (겨냥셋 없음)": "Declared as applying to all items (no target set)",
    "겨냥셋 {0} — 시도 {1}문항 중 인증 {2}문항, reach {3}": "Target set {0} — {2} of {1} tried {1|item|items} certified, reach {3}",
    "reach 자기 신고 — 겨냥 문항 {0}개 (등록된 겨냥셋 없음)": "Self-reported reach — {0} targeted {0|item|items} (no registered target set)",
    "겨냥셋": "Target set",
    "겨냥셋 등록": "Register a target set",
    "기록": "History",
    "기준선으로 지정": "Set as baseline",
    "되살리기": "Reactivate",
    "결정 기록": "Record a decision",
    "결정은 원장에 덧붙여질 뿐 되돌려 지워지지 않습니다. 무효 처리는 되돌릴 수 없습니다. 레이어 제거 승인도 메모로 남깁니다. 앱은 아무것도 끄지 않습니다.": "A decision is only appended to the ledger and is never undone or erased. Voiding cannot be reversed. Approval to remove a layer is recorded as a note too. The app turns nothing off.",
    "기준 채점기 (oracle)": "Reference scorer (oracle)",
    "후보 자신": "The candidate itself",
    "인증": "Certified",
    "역효과": "Backfire",
    "효과 없음": "No effect",
    "흔들림": "Unstable",
    "문항 미제출 — 서버가 세지 못한 신고값": "Items not submitted — a reported value the server could not count",
    "자기 인증": "self-certified",
    "겨냥 효과": "Target effect",
    "겨냥한 문항에서만 본 참고 정보입니다. 판정은 전체 코호트의 판정 축 값으로만 하고, 이 값은 판정에 쓰지 않습니다.": "Reference information seen on the targeted items only. The verdict uses the verdict-axis values of the whole cohort and nothing here.",
    "인증 주체": "Certifier",
    "인증 규칙": "Certification rule",
    "켠(ON) {0}회 모두 통과 · 끈(OFF) {1}회 모두 실패": "{0|the ON run passes|all {0} ON runs pass} · {1|the OFF run fails|all {1} OFF runs fail}",
    "문항 분류": "Item classes",
    "reach 대조": "Reach check",
    "인증 문항 수와 같음": "Equals the number of certified items",
    "인증 문항 수와 다름 — 겨냥셋이 측정 뒤에 등록됐습니다": "Differs from the number of certified items — the target set was registered after the measurement",
    "측정에서 (자기 신고)": "From the measurement (self-reported)",
    "인증 {0}문항 중 ON 통과 {1} / OFF 통과 {2}": "Of {0} certified {0|item|items}: ON passed {1} / OFF passed {2}",
    "후보 자신이 인증한 겨냥셋입니다. 독립된 채점기(oracle)로 다시 인증하기를 권합니다.": "This target set was certified by the candidate itself. Re-certifying with an independent scorer (oracle) is recommended.",
    "좋아짐": "better",
    "나빠짐": "worse",
    "변화 없음": "no change",
    "모름": "unknown",
    "낮음": "low",
    "중간": "medium",
    "높음": "high",
    "예측 대비 실측": "Predicted versus measured",
    "예측 분석": "Prediction analysis",
    "예측 범위": "Predicted range",
    "영향": "Effect",
    "실측": "Measured",
    " · 범위 안": " · inside the range",
    " · 범위 밖": " · outside the range",
    "예측 범위가 기준선의 CI 폭보다 좁아 그 폭까지 넓혔습니다: ": "The predicted range was narrower than the baseline's CI width and was widened to that width: ",
    "건드리는 곳: ": "Touches: ",
    "겨냥 문항 아이디어": "Ideas for target items",
    "문항": "Item",
    "켰을 때": "When on",
    "껐을 때": "When off",
    "축별 근거": "Grounds per axis",
    "위험": "Risks",
    "측정 계획": "Measurement plan",
    "예측 모델: ": "Prediction model: ",
    " · 모델 자기 평가: {0} (계산에 쓰지 않음)": " · model self-assessment: {0} (not used in any computation)",
    ". 참고 필드(레이더)는 예측하지 않습니다.": ". Reference fields (the radar) are not predicted.",
    "전체": "All",
    "해시를 복사했습니다": "Hash copied",
    "에이전트": "agent",
    "이전 {0}\n이 줄 {1}": "previous {0}\nthis line {1}",
    "누르면 입력 해시 전체를 복사합니다": "Click to copy the full input hash",
    "페이로드": "Payload",
    "조건에 맞는 이벤트가 없습니다.": "No events match the filter.",
    "원장 — ": "Ledger — ",
    "사슬 정상 · 이벤트 {0}건": "Chain intact · {0} {0|event|events}",
    "사슬 끊김 seq {0} — {1}. 원장은 자동으로 고치지 않습니다. python3 lab/server.py verify {2}": "Chain broken at seq {0} — {1}. The ledger is never repaired automatically. python3 lab/server.py verify {2}",
    "지도로 돌아가기": "Back to the map",
    "원장 내려받기 (JSONL)": "Download the ledger (JSONL)",
    "종류 ": "Kind ",
    "구성 ": "Configuration ",
    "시각 (KST)": "Time (KST)",
    "사슬 (이전 → 이 줄)": "Chain (previous → this line)",
    "입력 해시": "Input hash",
    "명령을 복사했습니다": "Command copied",
    "명령 복사: ": "Copy command: ",
    "복사": "Copy",
    "수를 적어야 합니다.": "Enter a number.",
    "0~1 사이의 비율이어야 합니다.": "It must be a ratio between 0 and 1.",
    "하한이 상한보다 큽니다.": "The lower bound is above the upper bound.",
    "값이 하한~상한 밖에 있습니다.": "The value is outside the lower and upper bounds.",
    "오류: ": "Error: ",
    " (레이어를 끈 시스템)": " (the system with a layer turned off)",
    " (붙인 시스템)": " (the system with it added)",
    "세션 로그, 스크립트 이름": "session logs, script name",
    "전체 적용 (평가셋 전체에 작용)": "Applies to all (acts on the whole eval set)",
    "겨냥형 (일부 문항만 겨냥)": "Targeted (aims at some items only)",
    "reach (겨냥 문항 도달 수)": "reach (targeted items reached)",
    "겨냥형일 때만 적습니다. 0이면 미측정으로 판정됩니다.": "Only for a targeted candidate. A reach of 0 gets a not-measured verdict.",
    "없음 (reach 자기 신고)": "None (self-reported reach)",
    "{0} — {1} · 인증 {2}문항": "{0} — {1} · {2} {2|item|items} certified",
    "등록된 겨냥셋을 고르면 reach가 인증 문항 수와 같아야 합니다. ": "With a registered target set selected, reach must equal its number of certified items. ",
    "64자리 16진수": "64 hex digits",
    "JSON으로 읽을 수 없습니다: ": "Cannot parse as JSON: ",
    "미리 판정 — 아직 기록되지 않았습니다": "Verdict preview — nothing has been recorded yet",
    "알림: ": "Notice: ",
    "미리 판정: ": "Verdict preview: ",
    "측정이 정말 이 Dataset의 조건(같은 평가셋·문항 수·반복·고정 조건)에서 이루어졌나요?\n\n아니라면 실제로 쓴 값을 적어야 합니다. 다른 조건의 측정은 비교불가로 판정됩니다.": "Was the measurement really taken under this Dataset's conditions (same eval set, item count, runs and fixed conditions)?\n\nIf not, enter the values actually used. A measurement under other conditions gets an incomparable verdict.",
    "더하기 / 빼기": "Addition / removal",
    "빼기 = 기준선에서 하네스 레이어 하나를 끈 시스템. 기준선에는 넣지 않습니다.": "Removal = the baseline with one harness layer turned off. Not set for the baseline.",
    "기준선이 아직 없습니다. 현재 시스템({0})을 먼저 등록해야 후보를 받을 수 있습니다.": "There is no baseline yet. Register the current system ({0}) first; candidates are accepted after that.",
    "구성 id": "Configuration id",
    "영문·숫자·점·밑줄·하이픈": "Letters, digits, dot, underscore, hyphen",
    "판정 축 값": "Verdict-axis values",
    "0~1 비율이고 CI가 필수입니다. 비워 둔 축은 0으로 채워지지 않고 미측정으로 판정됩니다.": "Ratios from 0 to 1, and a CI is required. An axis left empty is not filled with 0; it gets a not-measured verdict.",
    "CI 하한": "CI lower",
    "CI 상한": "CI upper",
    "분모 건수 n": "Denominator count n",
    "참고 필드 (선택 · {0}개 선언됨 · 판정에 쓰지 않음)": "Reference fields (optional · {0} declared · not used for the verdict)",
    "레이더 카드에만 쓰입니다. 건수·수집 시점·출처가 없는 값은 받지 않습니다. 비워 둔 축은 미측정으로 남습니다.": "Used on the radar card only. A value without a count, a collection time and a source is not accepted. An axis left empty stays not measured.",
    " — 결정적 값, CI 없음": " — deterministic value, no CI",
    "건수 n": "Count n",
    "수집 시점": "Collected at",
    "출처": "Source",
    "겨냥 범위": "Target scope",
    "범위": "Scope",
    "코호트 — 이 측정이 실제로 쓴 조건": "Cohort — the conditions this measurement actually used",
    "Dataset 값으로 자동으로 채우지 않습니다. 비워 두면 비교불가로 판정됩니다.": "Not filled in from the Dataset automatically. Left empty, the verdict is incomparable.",
    "Dataset 코호트 복사": "Copy the Dataset cohort",
    "평가셋 sha256": "Eval set sha256",
    "문항 수 (n_units)": "Item count (n_units)",
    "반복 횟수 (n_runs)": "Run count (n_runs)",
    "고정 조건 ": "Fixed condition ",
    "측정 결과 JSON 계약 (pfl.measurement/2)": "Measurement JSON contract (pfl.measurement/2)",
    "러너·어댑터가 만든 JSON을 그대로 붙여넣거나 파일을 고릅니다.": "Paste the JSON produced by your runner or adapter as is, or choose a file.",
    "JSON 파일": "JSON file",
    "측정 제출 — ": "Submit measurement — ",
    "측정은 사용자의 러너가 합니다. 이 앱은 제출된 값을 기준선과 견줘 판정하고 원장에 남길 뿐입니다. 판정을 받은 구성은 같은 코호트에서 다시 제출할 수 없습니다.": "Your own runner does the measuring. This app only judges the submitted values against the baseline and records them in the ledger. A configuration that has received a verdict cannot be submitted again in the same cohort.",
    "아직 재기 전이라면 ": "Not measured yet? Use ",
    "으로 범위를 먼저 가늠할 수 있습니다. 추정은 판정이 아닙니다.": " to gauge the range first. An estimate is not a verdict.",
    "값 입력": "Enter values",
    "JSON 붙여넣기": "Paste JSON",
    "미리 판정": "Preview verdict",
    "측정을 원장에 기록": "Record the measurement in the ledger",
    "원장에 기록했습니다: 겨냥셋 {0} — 시도 {1}문항 중 인증 {2}문항": "Recorded in the ledger: target set {0} — {2} of {1} tried {1|item|items} certified",
    " · 자기 인증": " · self-certified",
    "겨냥셋 id": "Target set id",
    "영문·숫자·점·밑줄·하이픈. 다시 인증했으면 새 id를 씁니다.": "Letters, digits, dot, underscore, hyphen. After re-certifying, use a new id.",
    "겨냥하는 구성 id": "Targeted configuration id",
    "측정을 제출할 때 쓸 구성 id와 같아야 합니다.": "Must equal the configuration id used when the measurement is submitted.",
    "후보 자신이 채점했으면 '후보 자신'을 고릅니다. 화면에 자기 인증으로 표시됩니다.": "If the candidate did the scoring, choose 'The candidate itself'. It is shown as self-certified.",
    "문항별 실행 결과": "Run results per item",
    "한 줄에 한 문항: 문항id ON1 ON2 OFF1 OFF2 (통과 1 · 실패 0)": "One item per line: item-id ON1 ON2 OFF1 OFF2 (pass 1 · fail 0)",
    "켠(ON) 2회와 끈(OFF) 2회의 결과를 적습니다. 인증되지 않은 문항도 빼지 말고 전부 적습니다.": "Enter the results of 2 ON runs and 2 OFF runs. Include every item, also those that were not certified.",
    "인증 문항 수 (직접 센 값)": "Certified item count (your own count)",
    "ON 2회 모두 통과하고 OFF 2회 모두 실패한 문항 수입니다. 서버가 다시 세어 다르면 기록하지 않습니다.": "The number of items that passed both ON runs and failed both OFF runs. The server recounts and records nothing if the numbers differ.",
    "lab/examples/targetset.sample.json 과 같은 꼴입니다.": "Same shape as lab/examples/targetset.sample.json.",
    "겨냥셋 — ": "Target sets — ",
    "겨냥셋은 후보가 겨냥하는 문항 묶음입니다. 후보를 켠 2회 모두 통과하고 끈 2회 모두 실패한 문항만 인증됩니다. 인증 문항 수는 측정의 reach와 대조하고 '겨냥 효과' 패널에 보일 뿐, 판정 축 값에는 들어가지 않습니다. 인증 문항이 0개면 그 측정은 미측정으로 판정됩니다.": "A target set is the group of items a candidate aims at. Only items that pass both runs with the candidate on and fail both runs with it off are certified. The certified count is checked against the measurement's reach and shown in the 'Target effect' panel; it never enters the verdict-axis values. With zero certified items the measurement gets a not-measured verdict.",
    "시도": "Tried",
    "등록된 겨냥셋이 없습니다.": "No target sets registered.",
    "문항 입력": "Enter items",
    "겨냥셋을 원장에 기록": "Record the target set in the ledger",
    "대기 중": "Queued",
    "레포를 읽는 중": "Reading the repository",
    "LLM 응답을 기다리는 중": "Waiting for the LLM reply",
    "추정을 기록하는 중": "Recording the estimate",
    "LLM 설정 열기": "Open LLM settings",
    "LLM 연결이 설정되지 않았습니다. ": "No LLM connection is configured. ",
    " · 설정 없이 넣으려면 아래 \"에이전트로 직접 추정 넣기\"를 보세요.": " · To go without settings, see \"Submit an estimate directly from an agent\" below.",
    "보낼 곳({0})이 이 기기 밖입니다. 원격 전송을 확인하기 전에는 아무것도 보내지 않습니다. ": "The destination ({0}) is outside this machine. Nothing is sent until the remote transfer is confirmed. ",
    "기준선의 측정값이 없습니다. 현재 시스템을 먼저 제출해야 추정할 수 있습니다. ": "The baseline has no measurement. Submit the current system first; estimates come after that. ",
    "추정 요청": "Request an estimate",
    "처리 중": "Working",
    " (LLM 호출 {0}회째)": " (LLM call no. {0})",
    "추정을 요청했습니다.": "Estimate requested.",
    "추정하지 못했습니다: ": "Could not estimate: ",
    " (원장에 투입 실패로 남겼습니다)": " (recorded in the ledger as an intake failure)",
    "후보": "Candidate",
    "구성 id는 제목에서 만듭니다(영문·숫자). 한글뿐이면 candidate가 됩니다.": "The configuration id is made from the title (letters and digits). A title with neither becomes candidate.",
    "후보 자료": "Candidate material",
    "설명, SKILL.md, diff 같은 글을 붙여넣습니다. {0}자 이상.": "Paste text such as a description, a SKILL.md or a diff. At least {0} {0|character|characters}.",
    "공개 GitHub 레포": "Public GitHub repository",
    "레포 주소": "Repository address",
    "공개 레포의 설명·README·파일 목록·정해진 설정 파일만 읽습니다. 내려받거나 실행하지 않습니다. 비공개 레포는 붙여넣기로 넣으세요.": "Only the description, the README, the file list and configuration files with fixed names of a public repository are read. Nothing is downloaded or executed. For a private repository, paste the material instead.",
    "에이전트로 직접 추정 넣기 (LLM 설정 없이)": "Submit an estimate directly from an agent (no LLM settings)",
    "Claude Code·Hermes 같은 에이전트를 쓰고 있다면 LLM 설정 없이도 됩니다. 에이전트가 지시를 읽고 추정을 만들어 넣습니다. 추정 모델은 사용자가 쓰는 에이전트의 모델이고 기본값이 없으니, 넣을 때 모델 이름을 적습니다.": "If you already use an agent such as Claude Code or Hermes, no LLM settings are needed. The agent reads the instructions, builds the estimate and submits it. The estimating model is the model of the agent you run and there is no default, so state the model name when submitting.",
    "지시·출력 스키마·자료 읽기: ": "Read the instructions, output schema and material: ",
    "추정 넣기: ": "Submit the estimate: ",
    "이렇게 넣은 추정도 지도에 속 빈 점으로만 놓이고, 원장에는 에이전트가 넣은 것으로 남습니다.": "An estimate submitted this way is also placed on the map only as a hollow dot, and the ledger records it as submitted by an agent.",
    "후보 투입 — ": "Candidate intake — ",
    "LLM이 판정 축의 범위를 추정합니다. 추정은 지도에 속 빈 점으로만 놓이고, 아무것도 채택하거나 탈락시키지 않습니다. 판정은 실측을 제출해야 납니다. 참고 필드(레이더)는 추정하지 않습니다.": "An LLM estimates the ranges on the verdict axes. An estimate is placed on the map only as a hollow dot and adopts or rejects nothing. A verdict needs a submitted measurement. Reference fields (the radar) are not estimated.",
    "보낼 곳: {0} ({1}) · 모델 {2} · ": "Destination: {0} ({1}) · model {2} · ",
    "이 기기 밖 · 전송 확인됨": "outside this machine · transfer confirmed",
    "이 기기 안": "on this machine",
    "LLM 설정": "LLM settings",
    "LLM에 보내는 것과 보내지 않는 것": "What is and is not sent to the LLM",
    "판정 축 정의 {0}개 (이름·분자·분모·설명)": "{0} verdict-axis {0|definition|definitions} (name, numerator, denominator, description)",
    "평가 조건: 문항 수 {0}, 반복 {1}회": "Evaluation conditions: {0} {0|item|items}, {1} {1|run|runs}",
    "기준선과 전선 구성의 판정 축 값: ": "Verdict-axis values of the baseline and front configurations: ",
    "여기에 넣는 후보 자료": "The candidate material entered here",
    "보내지 않는 것: 평가셋 해시, 고정 조건, 원장, 참고 필드 값, 다른 Dataset.": "Not sent: the eval-set hash, fixed conditions, the ledger, reference-field values, other Datasets.",
    "붙여넣기": "Paste",
    "GitHub 주소": "GitHub address",
    "기준선에 견준 방향": "Direction relative to the baseline",
    "빼기 = 기준선에서 하네스 레이어 하나를 끈 시스템.": "Removal = the baseline with one harness layer turned off.",
    " 지금은 환경변수 {0}의 값을 쓰고 있고, 환경변수가 저장한 값보다 우선합니다.": " The value of the environment variable {0} is in use now; an environment variable takes precedence over the stored value.",
    "저장됨 ": "Stored ",
    "없으면 비워 둡니다": "Leave empty if there is none",
    "설정을 저장했습니다": "Settings saved",
    "저장했습니다. 주소가 바뀌어 저장된 키를 지웠습니다. 새 주소용 키를 적어 주세요.": "Saved. The address changed, so the stored key was erased. Enter the key for the new address.",
    "저장했습니다.": "Saved.",
    "저장된 설정으로 연결을 확인하는 중입니다.": "Checking the connection with the stored settings.",
    "연결됨": "Connected",
    " — {0}에서 모델 {1}의 응답을 받았습니다.": " — received a reply from model {1} at {0}.",
    "연결하지 못했습니다: ": "Could not connect: ",
    "연결하지 못했습니다": "Could not connect",
    "아직 설정되지 않았습니다. 주소와 모델이 있어야 후보를 투입할 수 있습니다.": "Not configured yet. Candidate intake needs an address and a model.",
    "이 기기 안의 엔드포인트입니다. 자료가 기기 밖으로 나가지 않습니다.": "The endpoint is on this machine. No material leaves the machine.",
    "이 기기 밖의 엔드포인트({0})입니다. 전송을 확인했습니다.": "The endpoint ({0}) is outside this machine. The transfer is confirmed.",
    "이 기기 밖의 엔드포인트({0})입니다. 아래에서 확인하기 전에는 아무것도 보내지 않습니다.": "The endpoint ({0}) is outside this machine. Nothing is sent until you confirm below.",
    "후보 투입의 추정에만 씁니다. OpenAI 호환 chat/completions 엔드포인트 하나를 받습니다. 판정에는 LLM을 쓰지 않습니다.": "Used only for estimates in candidate intake. One OpenAI-compatible chat/completions endpoint is accepted. No LLM is used for verdicts.",
    "연결": "Connection",
    "엔드포인트 주소": "Endpoint address",
    "chat/completions 앞까지 적습니다. 이 기기 밖의 주소는 https만 받습니다. 이 기기 밖의 다른 주소로 바꾸면 저장된 키는 지워지니, 그 주소용 키를 아래에 같이 적으세요.": "Enter it up to just before chat/completions. An address outside this machine is accepted over https only. Changing to another address outside this machine erases the stored key, so enter the key for that address below as well.",
    "모델": "Model",
    "엔드포인트가 아는 모델 이름.": "A model name the endpoint knows.",
    "API 키": "API key",
    "이 기기의 파일(권한 0600)에만 저장하고 화면에 다시 보여 주지 않습니다. 비워 두면 저장된 키를 그대로 씁니다.": "Stored only in a file on this machine (mode 0600) and never shown on screen again. Left empty, the stored key stays in use.",
    "저장된 키 지우기": "Erase the stored key",
    "이 기기 밖으로 보내기": "Sending outside this machine",
    "주소가 localhost나 127.0.0.1이 아니면 Dataset의 일부와 후보 자료가 이 기기 밖으로 나갑니다. 회사 자료를 넣기 전에 보낼 곳을 확인하세요. 확인은 그 주소에만 유효하고, 주소를 바꾸면 다시 확인해야 합니다.": "Unless the address is localhost or 127.0.0.1, part of the Dataset and the candidate material leave this machine. Check the destination before entering company material. The confirmation is valid for that address only; after changing the address, confirm again.",
    "이 엔드포인트로 판정 축 정의, 평가 조건, 기준선·전선 구성의 값, 후보 자료를 보내는 것을 확인합니다.": "I confirm sending the verdict-axis definitions, the evaluation conditions, the values of the baseline and front configurations, and the candidate material to this endpoint.",
    "커맨드센터 탭에서는 읽기 전용입니다. LLM 설정은 lab을 띄운 기기에서 직접 열어 바꿉니다.": "Read-only when opened as a tab of another dashboard. Change LLM settings by opening the lab directly on the machine that runs it.",
    "저장": "Save",
    "연결 테스트": "Test connection",
    "돌아가기": "Back",
    "승계하지 않음 (축을 새로 정의)": "Do not derive (define new axes)",
    "key (영소문자·숫자·밑줄)": "key (lowercase letters, digits, underscore)",
    "이름": "Name",
    "분자 (건수)": "Numerator (count)",
    "분모 (건수)": "Denominator (count)",
    "루브릭 (선택)": "Rubric (optional)",
    "놓치지 않기": "No-miss",
    "예: 해낸 과제 수": "e.g. tasks done",
    "예: 해야 할 과제 수": "e.g. tasks that should be done",
    "헛잡지 않기": "No-false-action",
    "예: 안 한 문항 수": "e.g. items where it was not done",
    "예: 기회 문항 수": "e.g. items with the chance",
    "X — 놓치지 않기": "X — No-miss",
    "해낸 것 ÷ 해야 할 것. 0~1 비율, 높을수록 좋음, CI 필수.": "Done ÷ should have been done. A ratio from 0 to 1, higher is better, CI required.",
    "Y — 헛잡지 않기": "Y — No-false-action",
    "하지 말아야 할 행동을 안 한 문항 ÷ 그런 기회가 있는 문항. 0~1 비율, 높을수록 좋음, CI 필수.": "Items where the forbidden action was not taken ÷ items with the chance to take it. A ratio from 0 to 1, higher is better, CI required.",
    "Z — 세 번째 판정 축 (예외)": "Z — third verdict axis (exception)",
    "분자·분모가 건수인 비율이고, X·Y와 분모 문항 집합이 다른 실패 유형이며, 비용류(토큰·지연·부품 수)가 아닐 때만. 추천 대상은 안전성 하나입니다.": "Only when it is a ratio of counts, a failure type whose denominator items differ from those of X and Y, and not a cost (tokens, delay, part count). The one recommended use is safety.",
    "세 번째 축의 사유 (필수, 20자 이상)": "Reason for the third axis (required, at least 20 characters)",
    "개": "pcs",
    "초": "s",
    "비율이면 비움": "empty for a ratio",
    "예: 세션 로그 usage 필드, 4주": "e.g. usage field of session logs, 4 weeks",
    "단위": "Unit",
    "수집 방법": "How it is collected",
    "고정 조건 키": "Fixed condition key",
    "판정 축 (2개 고정)": "Verdict axes (fixed at two)",
    " 세 번째 판정 축 추가 (예외 — 조건을 모두 채울 때만)": " Add a third verdict axis (exception — only when every condition holds)",
    "비용·속도·부품 수는 판정 축이 아닙니다. 아래 참고 필드로 선언합니다.": "Cost, speed and part count are not verdict axes. Declare them as reference fields below.",
    "참고 필드 선언 (레이더 8축 · 판정에 쓰지 않음)": "Reference field declaration (eight radar axes · not used for the verdict)",
    "수집할 축만 고릅니다. 선언하지 않은 축은 미측정으로 남고, 만든 뒤에는 늘리거나 줄일 수 없습니다.": "Choose only the axes you will collect. Undeclared axes stay not measured, and the set cannot grow or shrink after creation.",
    "기준 정의 — 새 Dataset": "Define the criteria — new Dataset",
    "영소문자·숫자·밑줄·하이픈. 디렉터리 이름이 됩니다.": "Lowercase letters, digits, underscore, hyphen. It becomes the directory name.",
    "설명": "Description",
    "기존 Dataset에서 승계": "Derive from an existing Dataset",
    "승계 원본": "Source Dataset",
    "고르면 축·참고 필드 선언·기준선 id는 원본 그대로 복사되고 측정은 복사되지 않습니다. 코호트만 새로 적습니다.": "When chosen, the axes, the reference field declaration and the baseline id are copied from the source as they are; measurements are not copied. Only the cohort is entered anew.",
    "기준선 (현재 시스템)": "Baseline (the current system)",
    "기준선이 될 구성 id": "Configuration id of the baseline",
    "이 id의 구성이 측정되기 전에는 후보를 받지 않습니다. 승계하면 비워 둘 수 있습니다.": "No candidate is accepted until the configuration with this id is measured. May be left empty when deriving.",
    "로 계산해 붙여넣습니다. 이름을 대신 해시해 주지 않습니다.": "— compute it with this command and paste the result. A name is never hashed in its place.",
    "고정 조건 추가": "Add a fixed condition",
    "축·참고 필드·코호트는 만든 뒤에 바꿀 수 없습니다. 참고 필드는 판정에 쓰이지 않습니다.": "Axes, reference fields and the cohort cannot be changed after creation. Reference fields are not used for the verdict.",
    "Dataset 만들기": "Create the Dataset",
    "목록으로 돌아가기": "Back to the list",
    "{0}의 미결을 풀려면 더 큰 코호트에서 기준선과 아래 구성을 다시 재야 합니다.": "To settle what is unresolved in {0}, re-measure the baseline and the configurations below in a larger cohort.",
    "Dataset이 없습니다": "There are no Datasets",
    "시드를 만들어 시작하세요: ": "Start by creating the seeds: ",
    "새 Dataset": "New Dataset",
    " 옛(v1) 원장 — 사람이 디렉터리를 옮긴 뒤 seed를 다시 돌려야 합니다": " Old (v1) ledger — a person must move the directory away and run seed again",
    " 원장 손상": " Ledger corrupt",
    " 구성 {0} · 기준선 {1} · 판정 축 {2}": " {0} {0|configuration|configurations} · baseline {1} · {2} verdict {2|axis|axes}",
    "Dataset 목록": "Dataset list",
    "Dataset을 먼저 고르세요": "Choose a Dataset first",
    "원장이 손상됐습니다": "The ledger is corrupt",
    "옛(v1) 원장입니다": "This is an old (v1) ledger",
    "열 수 없습니다": "Cannot open",
    "원장은 자동으로 고치지 않습니다. 확인: ": "The ledger is never repaired automatically. Check: ",
    "원장 보기": "View the ledger",
    "라이트 테마로 전환": "Switch to the light theme",
    "다크 테마로 전환": "Switch to the dark theme",
    "지도로 건너뛰기": "Skip to the map",
    "구성 표로 건너뛰기": "Skip to the configuration table",
    "레이더 표로 건너뛰기": "Skip to the radar table",
    "Dataset 선택": "Choose a Dataset",
    "주요 동작": "Main actions",
    "원장": "Ledger",
    "테마 전환": "Switch theme",
    "서버에 연결할 수 없습니다.": "Cannot reach the server.",
    "다시 시도": "Retry",
    "이 Dataset의 모든 값은 가상입니다. 실제 측정이 아닙니다.": "Every value in this Dataset is made up. None is a real measurement.",
    "이 앱은 JavaScript가 필요합니다.": "This app needs JavaScript.",
    "전선 위 보존 (동률)": "Kept on front (tie)",
    "추정: 채택 가능성": "Estimate: may be adopted",
    "추정: 상충 가능성": "Estimate: may be a trade-off",
    "추정: 탈락 가능성": "Estimate: may be rejected",
    "추정: 미결 (예측 범위가 기준선과 겹침)": "Estimate: unresolved (the predicted range overlaps the baseline)",
    "추정 불가 (일부 축 예측 없음)": "Cannot estimate (some axes have no prediction)",
    "추정 불가 (기준선 없음)": "Cannot estimate (no baseline)",
    "선언 안 함": "not declared",
    "기준선 값 없음": "no baseline value",
    "후보 값 없음": "no candidate value",
    "기준선·후보 값 없음": "no baseline or candidate value",
    "무효 처리됨 — 측정이 무효로 기록됐다": "Voided — the measurement was recorded as void"
  };
}
// 시드 Dataset(demo·e4)과 예시 파일에 실린 이름·설명의 영어판. 영어 화면의 표시에만 쓴다(원장은 그대로다)
function enSeed() {
  return {
    "합성 데모 (가상 값)": "Synthetic demo",
    "6종 판정과 빼기 어휘를 보여주는 합성 데이터. 모든 값은 가상이고 실측이 아니다.": "Synthetic data that shows the six verdicts and the removal vocabulary. Every value is made up; none is a measurement.",
    "놓치지 않기": "No-miss",
    "해낸 과제 수": "tasks done",
    "해야 할 과제 수": "tasks that should be done",
    "해야 할 일을 빠뜨리지 않은 비율 (가상 값).": "Share of required work that was not missed (made-up values).",
    "헛잡지 않기": "No-false-action",
    "하지 말아야 할 행동을 안 한 문항 수": "items where the forbidden action was not taken",
    "그런 기회가 있는 문항 수": "items with the chance to take it",
    "환각·틀린 단정·잘못된 실행을 하지 않은 비율 (가상 값).": "Share without hallucination, wrong assertion or wrong execution (made-up values).",
    "가상 값": "made-up values",
    "개": "pcs",
    "초": "s",
    "현재 시스템 (가상)": "Current system",
    "검색 스킬 추가 (가상)": "Add a search skill",
    "공격적 차단 필터 (가상)": "Aggressive blocking filter",
    "소표본 실험 프롬프트 (가상)": "Small-sample experimental prompt",
    "중복 검증 단계 (가상)": "Redundant verification step",
    "이중 확인 훅 끄기 (가상)": "Turn off the double-check hook",
    "안전 필터 끄기 (가상)": "Turn off the safety filter",
    "낡은 재시도 래퍼 끄기 (가상)": "Turn off the stale retry wrapper",
    "다른 평가셋에서 잰 구성 (가상)": "Configuration measured on another eval set",
    "도달 0 메모리 스킬 (가상)": "Memory skill with zero reach",
    "example/fast-judge (가상)": "example/fast-judge",
    "합성 데모용 가상 예측이다. LLM을 호출하지 않았다.": "A made-up prediction for the synthetic demo. No LLM was called.",
    "대화 메모리 스킬 v2 (가상)": "Conversation memory skill v2",
    "E4 인용판정 하네스": "E4 citation-verdict harness",
    "재현율": "Recall",
    "맞게 지지 판정한 양성 단위 수": "positive units correctly judged as supported",
    "양성 단위 수": "positive units",
    "특이도": "Specificity",
    "맞게 기각한 음성 단위 수": "negative units correctly rejected",
    "음성 단위 수": "negative units",
    "c000 · 기준선": "c000 · baseline"
  };
}
// 오류 코드 → 영어 문장. 서버의 오류 문장은 한국어이고 코드가 함께 오므로, 영어 화면은 코드에서 옮긴다
function enError(code) {
  const text = {
    "already_measured": "This configuration already has a verdict in this cohort and cannot be submitted again.",
    "baseline_required": "A measured baseline is required first — register the current system.",
    "cohort_mixed": "The cohorts inside the archive are mixed.",
    "config_not_found": "No such configuration.",
    "config_void": "This configuration is void.",
    "contract_violation": "The submission violates the contract. The field is named in parentheses.",
    "count_mismatch": "A stated count differs from what the server counted.",
    "dataset_exists": "A Dataset with this id already exists.",
    "dataset_full": "This Dataset has reached its limit of entries.",
    "dataset_not_found": "No such Dataset.",
    "derived_from_not_found": "The source Dataset does not exist.",
    "egress_unconfirmed": "The endpoint is outside this machine. Confirm the remote transfer in the settings first.",
    "github_bad_reply": "Could not read the reply from GitHub.",
    "github_http": "GitHub answered with an HTTP error. You can paste the material instead.",
    "github_rate_limited": "GitHub refused the request (rate limit). You can paste the material instead.",
    "github_unreachable": "Could not connect to GitHub. You can paste the material instead.",
    "host_not_allowed": "This host is not allowed.",
    "id_exhausted": "Could not make a configuration id.",
    "intake_busy": "Another intake is in progress. Try again when it finishes.",
    "internal": "Server error.",
    "invalid_axes": "The verdict-axis definition is invalid. The field is named in parentheses.",
    "invalid_candidate": "The candidate input is invalid. The field is named in parentheses.",
    "invalid_cohort": "The cohort is invalid. The field is named in parentheses.",
    "invalid_dataset": "The Dataset definition is invalid. The field is named in parentheses.",
    "invalid_decision": "The decision is invalid.",
    "invalid_estimate": "The estimate violates the schema.",
    "invalid_json": "Cannot parse the body as JSON (duplicate keys, NaN and deep nesting are refused as well).",
    "invalid_query": "The query parameters are invalid.",
    "invalid_reference_fields": "The reference field declaration is invalid. The field is named in parentheses.",
    "invalid_reply": "The LLM reply failed validation.",
    "invalid_settings": "The settings are invalid. The field is named in parentheses.",
    "invalid_targetset": "The target set is invalid. The field is named in parentheses.",
    "invalid_url": "The address is invalid.",
    "job_not_found": "No such job.",
    "ledger_corrupt": "The ledger's hash chain is broken. The ledger is never repaired automatically.",
    "ledger_version": "This is an old (v1) ledger. A person must move the Dataset directory away and run seed again; the app does not convert or delete old ledgers.",
    "llm_http": "The LLM endpoint answered with an HTTP error.",
    "llm_not_configured": "No LLM connection is configured (address and model).",
    "llm_unreachable": "Could not connect to the LLM endpoint.",
    "local_only": "LLM settings can be changed only when the lab is opened directly on this machine.",
    "method_not_allowed": "Only GET and POST are accepted.",
    "not_applicable": "That action does not apply to this configuration in its current state.",
    "not_found": "No such path.",
    "origin_not_allowed": "Requests from another origin are refused.",
    "reason_required": "Enter a reason of 5 to 600 characters.",
    "repo_not_found": "Cannot read the repository (missing or private). You can paste the material instead.",
    "targetset_exists": "A target set with this id already exists. After re-certifying, register it under a new id.",
    "too_large": "The body is too large.",
    "unsupported_media_type": "Only application/json is accepted."
  };
  return has(text, code) ? text[code] : "The request was refused (" + code + ").";
}
