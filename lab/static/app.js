/* Pareto Frontier Lab — 화면 로직과 SVG (사분면 지도, 8각 레이더 카드).
 *
 * 이 파일은 그리기만 한다. 지배·전선·판정·레이더 눈금은 서버(judge.py, radar.py)가 계산해
 * `verdict`·`live`·`stairs`·`radar`·`bubble`로 내려주고, 여기서는 그 값을 읽어 놓을 뿐이다.
 * 서버·사용자에게서 온 문자열은 textContent 와 setAttribute 로만 DOM 에 들어간다.
 */
"use strict";

const SVG = "http://www.w3.org/2000/svg";
const VERDICT = {
  "ADOPT": { name: "채택", cls: "adopt", shape: "diamond" },
  "KEEP_ON_FRONT": { name: "전선 위 보존", cls: "keep", shape: "circle" },
  "REJECT": { name: "탈락", cls: "reject", shape: "square" },
  "UNRESOLVED": { name: "미결", cls: "unres", shape: "triangle" },
  "INCOMPARABLE": { name: "비교불가", cls: "incomp", shape: "hatch" },
  "NOT_MEASURED": { name: "미측정", cls: "notm", shape: "dotted" },
  "BASELINE": { name: "기준선", cls: "base", shape: "origin" },      // 판정이 아니라 표식
};
const RELATION = {
  "dominates": "기준선을 지배", "dominated": "기준선에게 지배당함", "tradeoff": "상충 확정",
  "unresolved": "미결 (구간 겹침)", "tie": "동률 (맞닿음)",
};
const SYMBOL = { ">": "이 구성이 나음", "<": "기준선이 나음", "=": "맞닿음", "~": "겹침 · 미결" };
const TYPE = { baseline: "기준선", repo: "레포", skill: "스킬", pipeline: "파이프라인", harness: "하네스" };
const KIND = { add: "더하기", remove: "빼기" };
const EVENT = {
  dataset_created: "Dataset 생성", config_measured: "측정 제출", candidate_predicted: "예측",
  reference_recorded: "참고 필드 기록 · 판정 없음", decision: "결정", intake_failed: "투입 실패",
  target_set_certified: "겨냥셋 인증",
};
const ACTION = { deactivate: "비활성", reactivate: "되살림", set_baseline: "기준선 지정", void: "무효 처리", note: "메모" };
// 레이더 바퀴살: 위 반원 성능 4, 아래 반원 운영 4. 순서와 각도는 고정이다 (04 §4.3).
const WHEEL = ["accuracy", "stability", "safety", "decisiveness", "autonomy", "speed", "economy", "simplicity"];
const REF = {
  accuracy: { name: "정확성", deg: 157.5 }, stability: { name: "안정성", deg: 112.5 },
  safety: { name: "안전성", deg: 67.5 }, decisiveness: { name: "결정률", deg: 22.5 },
  autonomy: { name: "자동성", deg: -22.5 }, speed: { name: "속도", deg: -67.5 },
  economy: { name: "경제성", deg: -112.5 }, simplicity: { name: "간결성", deg: -157.5 },
};
const SPOKE_SYM = {
  "▲": ["win", "이김"], "▼": ["lose", "짐"], "~": ["unres", "겹침"], "=": ["touch", "맞닿음"], "·": ["touch", "비교 보류 (CI 없음)"],
};
// 범례 첫 줄에 나올 수 있는 판정 모양 (기준선·채택·상충·탈락·미결·추정)
const SHAPES = [["BASELINE", "기준선"], ["ADOPT", "채택"], ["KEEP_ON_FRONT", "상충(보존)"], ["REJECT", "탈락"], ["UNRESOLVED", "미결"], ["PREDICTED", "추정"]];
const SHELF = [["not_measured", "미측정"], ["incomparable", "비교불가"], ["unknown", "추정 불가"], ["void", "무효"]];
const SYNTH = "가상 값";
// 빼기 후보의 판정어(harness_diet 어휘)는 한국어 뜻을 주 라벨로, 영문은 작은 태그로 병기한다
const DIET_KO = {
  "REMOVE": "제거 권고", "KEEP": "유지", "TEST_THIN": "조건부 검토", "EQUAL": "동률",
  "UNRESOLVED": "미결", "NOT_MEASURED": "미측정", "INCOMPARABLE": "비교불가",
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
    throw { code: "offline", message: "서버에 연결할 수 없습니다" };
  }
  $("offline").hidden = true;
  app.classList.remove("stale");
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok) throw (data && data.error) || { code: "http_" + res.status, message: "오류 " + res.status };
  return data;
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
  if (cfg.status !== "measured") return { code: null, name: cfg.provisional.label, tag: null, cls: cfg.provisional.kind, shape: "hollow" };
  const live = cfg.live || {};
  const code = live.verdict || cfg.verdict.verdict;
  const v = VERDICT[code] || VERDICT.NOT_MEASURED;
  const rel = live.vs_baseline ? live.vs_baseline.relation : null;
  let name = v.name + (code === "KEEP_ON_FRONT" && rel === "tie" ? " (동률)" : ""), tag = null;
  if (live.diet) tag = live.diet;                          // 빼기 후보는 harness_diet 어휘를 태그로 병기
  else if (cfg.kind === "remove" && (code === "NOT_MEASURED" || code === "INCOMPARABLE")) tag = code;
  if (tag) name = DIET_KO[tag] || name;
  return { code, name, tag, cls: v.cls, shape: v.shape };
}
function stateText(cfg) {
  if (cfg.void) return "무효";
  if (cfg.status === "predicted") return "추정 (실측 전)";
  if (!cfg.active) return "비활성";
  if (!cfg.in_pool) return "지도 밖";
  return cfg.live.on_front ? "전선 위" : cfg.live.dominated_by.join("·") + "에게 지배당함";
}
const byId = (id) => S.view.configs.find((c) => c.id === id);
function whyText(c, view) {
  // 판정의 이유 한 줄: 어느 축에서 기준선보다 못한가 / 구간이 겹치는가. 서버가 준 축별 기호를 글로 옮길 뿐이다
  const rel = c.live && c.live.vs_baseline ? c.live.vs_baseline.axes : null;
  if (!rel || !view.baseline) return null;
  const pick = (sym) => view.dataset.axes.filter((a) => rel[a.key] === sym && span(c, a.key))
    .map((a) => a.name + " " + signed(span(c, a.key)[1] - view.baseline.values[a.key].value));
  if (c.live.verdict === "KEEP_ON_FRONT" && pick("<").length) return `${pick("<").join(", ")}에서 기준선보다 못해 상충입니다.`;
  if (c.live.verdict === "UNRESOLVED" && pick("~").length) return `${pick("~").join(", ")}의 구간이 기준선과 겹쳐 미결입니다.`;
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
  if (!p) return "부품 —";
  return "부품 " + fmt(p.value) + (typeof p.diff === "number" && !cfg.is_baseline ? ` (${p.diff > 0 ? "+" : p.diff < 0 ? "−" : ""}${fmt(Math.abs(p.diff))})` : "");
}
function tokenText(cfg) {
  const e = cfg.bubble ? cfg.bubble.economy : null;
  return e ? "건당 토큰 " + fmt(e.value) : "건당 토큰 —";
}
const hasRef = (cfg) => Boolean(cfg.bubble && (cfg.bubble.economy || cfg.bubble.simplicity));
const refText = (cfg) => (hasRef(cfg) ? tokenText(cfg) + " · " + partsText(cfg) : "미입력");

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
      ? `사분면 지도. 기준선 ${base.id}. 채택 ${bv.ADOPT}, 탈락 ${bv.REJECT}, 상충 ${bv.KEEP_ON_FRONT}, 미결 ${bv.UNRESOLVED}, 선반 ${view.shelf.length}, 추정 ${sum.n_predicted}`
      : "사분면 지도. 기준선이 아직 없습니다",
  });
  svg.append(sv("defs", null,
    sv("pattern", { id: "hatch", width: 12, height: 12, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" },
      sv("line", { class: "hatch-line", x1: 0, y1: 0, x2: 0, y2: 12 }))));
  if (!base) {                               // 원점이 없으면 아무것도 놓지 않는다
    svg.append(sv("rect", { class: "frame", x: L, y: T, width: R - L, height: B - T }),
      sv("text", { class: "empty", x: (L + R) / 2, y: (T + B) / 2 - 10, "text-anchor": "middle", text: "기준선이 아직 없습니다" }),
      sv("text", { class: "empty", x: (L + R) / 2, y: (T + B) / 2 + 12, "text-anchor": "middle", text: "현재 시스템을 먼저 등록하세요" }));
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
  const title = (a) => a.name + (narrow ? " (Δ)" : " (Δ vs 기준선)");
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
    const sub = (word) => (diet ? `빼기라면 → ${DIET_KO[word]} ${word}` : null);
    const corners = [
      ["adopt", "채택", sub("REMOVE"), R - 10, T + 20, "end", 16],
      ["reject", "탈락", sub("KEEP"), L + 10, B - 10, "start", -18],
      ["keep", "상충(보존)", sub("TEST_THIN"), L + 10, T + 20, "start", 16],
      ["keep", "상충(보존)", null, R - 10, B - 10, "end", -18],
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
    text: c.status === "predicted" ? (narrow ? c.id : c.id + " · 추정") : c.id + (c.is_baseline && !narrow ? " 기준선" : "") }));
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
      `${ax.name} ${fmt(sx[1])} 구간 ${fmt(sx[0])}에서 ${fmt(sx[2])}` + (rel ? `, 기준선 대비 ${SYMBOL[rel[ax.key]]}` : ""),
      `${ay.name} ${fmt(sy[1])} 구간 ${fmt(sy[0])}에서 ${fmt(sy[2])}` + (rel ? `, 기준선 대비 ${SYMBOL[rel[ay.key]]}` : ""),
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
  if (onMap.length === 1) svg.append(sv("text", { class: "empty", x: (L + R) / 2, y: B - 30, "text-anchor": "middle", text: "후보를 제출하면 여기에 놓입니다" }));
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
    c.status === "measured" ? h("div", { class: "dim", text: "참고(판정에 안 씀): " + refText(c) }) : null);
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
  const meaning = (cell) => (cell === "+++" ? "채택" : cell === "---" ? "탈락" : "상충(보존)");
  // 두 층은 같은 격자 틀(.oct-grid)을 써서 열 경계가 맞는다. 빈 칸은 옅은 '—' 하나만 둔다
  const cellBox = (key) => {
    const list = placed[key] || [];
    return h("div", { class: "oct-cell" + (key === "+++" ? " is-adopt" : key === "---" ? " is-reject" : ""), role: "cell", "aria-label": meaning(key) + (list.length ? "" : " — 없음") },
      list.length ? [h("small", { class: "oct-kind", text: meaning(key) }), list.map(configChip)] : h("span", { class: "oct-empty", "aria-hidden": "true", text: "—" }));
  };
  const layer = (z) => h("div", { class: "oct-layer", role: "table", "aria-label": `${axes[2].name} ${z === "+" ? "우세" : "열세"} 층` },
    h("div", { class: "oct-title", text: `${axes[2].name} ${z === "+" ? "우세" : "열세"}` }),
    h("div", { class: "oct-grid" },
      h("span", { "aria-hidden": "true" }), h("span", { class: "oct-head", text: axes[0].name + " 열세" }), h("span", { class: "oct-head", text: axes[0].name + " 우세" }),
      ["+", "-"].map((y) => [h("span", { class: "oct-head side", text: axes[1].name + (y === "+" ? " 우세" : " 열세") }), cellBox("-" + y + z), cellBox("+" + y + z)])));
  const pairs = [[axes[0], axes[1]], [axes[0], axes[2]], [axes[1], axes[2]]];
  // 넓은 화면은 세 장을 나란히(한 장의 실제 폭으로 그려 눈금 글자가 작아지지 않게), 좁은 화면은 한 장씩
  const per = width >= 700 ? Math.max(300, Math.floor((width - 24) / 3)) : width;
  return [
    h("section", { class: "octants", "aria-label": "8칸 표" }, layer("+"), layer("-"),
      h("p", null, h("strong", { text: "기준선 띠에 걸침 — 미결: " }), chips(rest.cross)),
      h("p", null, h("strong", { text: "상충 확정 (한 축은 겹침): " }), chips(rest.mixed)),
      h("p", null, h("strong", { text: "기준선·동률: " }), chips(rest.origin))),
    h("p", { class: "dim proj-note", text: "아래 세 그림은 두 축만 본 투영입니다. 판정은 세 축 전체 기준입니다. 그림에 안 보이는 축 때문에 판정이 달라진 표식에는 느낌표가 붙습니다(표식에 올리면 이유가 나옵니다). 지배는 모든 축에서 구간이 떨어져 있을 때만 인정합니다 — 값이 같아 구간이 겹치는 축이 있으면 지배가 아닙니다." }),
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
  return h("section", { class: "cohort", "aria-label": "기준선과 코호트" },
    h("strong", { text: base ? "기준선 " + nameOf(base).replace(/ · 기준선$/, "") : "기준선 없음" }),
    h("span", { class: "mono", title: c.eval_set_sha256, text: "평가셋 " + c.eval_set_sha256.slice(0, 4) + "…" + c.eval_set_sha256.slice(-4) }),
    h("span", { text: `${c.n_units}문항 · ${c.n_runs}회` }), fixed ? h("span", { text: fixed }) : null,
    view.dataset.derived_from ? h("a", { href: `#/d/${enc(view.dataset.derived_from)}`, text: "이전 코호트: " + view.dataset.derived_from }) : null,
    // 정상은 초록 체크 + 보통 글자(링크 밑줄은 호버 때만). 끊겼을 때만 빨강이다. 앰버는 쓰지 않는다
    h("a", { class: "chain " + (head.chain_ok ? "positive" : "negative"), href: `#/d/${enc(S.ds)}/ledger` },
      ico(head.chain_ok ? "check" : "alert"), (head.chain_ok ? "원장 사슬 정상 · " : "원장 사슬 끊김 · ") + head.seq + "건"));
}

function headline(view) {
  // 결과 콜아웃. 틀의 색은 내용의 판정을 따른다: 채택 있음 = 초록, 미결만 = 황색, 그 밖 = 중립. 앰버 경고 틀은 쓰지 않는다.
  // 문장은 서버가 준 현재 판정(live.verdict)을 세어 만든다. 조사는 여기서 맞춘다(서버 알림은 조사가 고정이다).
  const bid = view.dataset.baseline_id_now, out = [];
  const line = (tone, mark, text) => out.push(h("p", { class: "notice tone-" + tone, role: "status" }, ico(mark), h("span", { text })));
  const ids = (code) => view.configs.filter((c) => c.live && c.live.verdict === code).map((c) => c.id);
  const adopt = ids("ADOPT"), unres = ids("UNRESOLVED"), keep = ids("KEEP_ON_FRONT"), reject = ids("REJECT");
  if (view.baseline && adopt.length) {
    line("adopt", "check", `채택 후보 ${adopt.length}건 — ${adopt.join("·")}${josa(adopt[adopt.length - 1], "이", "가")} 기준선 ${bid}${josa(bid, "을", "를")} 지배합니다.`);
  } else if (view.baseline && unres.length) {
    line("unres", "info", `미결 ${unres.length}건 — ${unres.join("·")}${josa(unres[unres.length - 1], "은", "는")} 기준선 ${bid}${josa(bid, "과", "와")} 구간이 겹칩니다. 더 큰 코호트로 다시 재야 가릴 수 있습니다.`);
  } else if (view.baseline && keep.length) {
    line("plain", "info", `상충 ${keep.length}건 — ${keep.join("·")}${josa(keep[keep.length - 1], "은", "는")} 한 축은 낫고 한 축은 못합니다. 사람이 결정합니다.`);
  } else if (view.baseline && reject.length) {
    line("plain", "info", `후보 ${reject.length}건 모두 탈락 — 기준선 ${bid}${josa(bid, "이", "가")} 지배합니다.`);
  }
  for (const text of view.notices) {
    if (!(text.startsWith("기준선 ") && text.endsWith("지배합니다"))) line("unres", "alert", text);   // 위 문장과 겹치는 알림은 뺀다
  }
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
  if (shown.some((c) => c.status === "measured" && !c.is_baseline && c.kind !== "remove" && !(c.bubble && c.bubble.economy))) mark("unknown", "토큰 값 없음");
  if (shown.some((c) => c.kind === "remove")) mark("minus", "빼기 후보");
  if (shown.some((c) => c.live && c.live.on_front && !c.is_baseline)) mark("ring", "서로 지배 안 함");
  if (shown.some((c) => fadedByOthers(c, view))) mark("faded", "다른 후보에 지배됨");
  if (view.baseline) mark("band", "기준선 95% CI");
  if (shown.some((c) => !c.is_baseline)) mark("errbar", "후보 95% CI");
  const three = view.dataset.axes.length === 3;
  return h("div", { class: "legend" },
    chips.length ? h("ul", { class: "legend-chips", "aria-label": "범례: 판정 모양" }, chips) : null,
    marks.length ? h("ul", { class: "legend-marks", "aria-label": "범례: 표식에 덧붙는 부호" }, marks) : null,
    h("details", { class: "howto" }, h("summary", null, ico("info"), h("span", { text: "지도 읽는 법" })),
      h("ul", null,
        h("li", { text: "빗금 띠는 기준선의 95% CI입니다. 후보의 구간이 띠에 걸치면 미결입니다." }),
        h("li", { text: "원점은 기준선(현재 시스템)이고 축은 기준선 대비 차이입니다. 오른쪽·위쪽이 좋은 쪽입니다." }),
        h("li", { text: "후보마다 가는 십자 오차막대(95% CI)가 있습니다. 표식에 올리거나 선택하면 그 후보의 CI 상자가 그려집니다." }),
        h("li", { text: "띠 밖의 우상은 채택, 좌하는 탈락, 좌상·우하는 상충(전선 위 보존)입니다." }),
        h("li", { text: "표식의 크기는 건당 토큰(클수록 많이 씀), 테두리 굵기는 부품 수(가늘면 줄고 굵으면 늚)입니다. 둘 다 판정에 쓰지 않습니다." }),
        three ? h("li", { text: "투영은 두 축만 본 그림이고 판정은 세 축 전체 기준입니다." }) : null)));
}

function configTable(view) {
  const axes = view.dataset.axes;
  const rows = view.configs.map((c) => {
    const v = verdictOf(c);
    return h("tr", { class: S.route.config === c.id ? "selected" : null },
      h("th", { scope: "row" }, h("button", { type: "button", class: "rowbtn v-" + v.cls, "aria-label": `${c.id} 상세 열기`, onclick: () => { S.opener = null; select(c.id); } }, icon(c), c.id)),
      h("td", { "data-label": "제목", text: plain(c.title) }),
      h("td", { "data-label": "종류", text: (TYPE[c.type] || c.type) + (c.kind ? " · " + KIND[c.kind] : "") }),
      h("td", { "data-label": "판정", class: "v-" + v.cls }, h("span", null, verdictLabel(v))),
      h("td", { "data-label": "전선", text: stateText(c) }),
      axes.map((a) => {
        // 값 [CI] 아래에 기준선 대비 Δ 와 축별 기호(서버 값)를 색·글리프로 함께 적는다
        const sp = span(c, a.key), sym = c.live && c.live.vs_baseline ? AXIS_MARK[c.live.vs_baseline.axes[a.key]] : null;
        return h("td", { "data-label": axisLabel(a), class: "num" }, h("span", null,
          sp ? (sp[0] === sp[2] ? fmt(sp[1]) : `${fmt(sp[1])} [${fmt(sp[0])}, ${fmt(sp[2])}]`) : "—",
          sp && sym && view.baseline ? h("small", { class: "delta sym-" + sym[0], text: `${sym[1]} ${signed(sp[1] - view.baseline.values[a.key].value)}` }) : null));
      }),
      h("td", { "data-label": "참고", text: c.status === "measured" ? refText(c) : "—" }),
      h("td", { "data-label": "이유", class: "why", text: whyText(c, view) || "" }));
  });
  return h("section", { class: "card wide", "aria-label": "구성 표" },
    h("h2", { id: "table", tabindex: -1, text: "구성 표" }),
    h("div", { class: "table-wrap" }, h("table", { class: "configs" },
      h("thead", null, h("tr", null, ["id", "제목", "종류", "판정", "전선"].concat(axes.map((a) => axisLabel(a) + " · Δ"), ["참고 (판정에 안 씀)", "상충·미결의 이유"]).map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, rows.length ? rows : h("tr", null, h("td", { colspan: 7 + axes.length, text: "구성이 없습니다." }))))));
}

function shelf(view) {
  const groups = SHELF.filter(([key]) => view.shelf_groups[key].length).map(([key, label]) => h("div", { class: "shelf-group" },
    h("h3", { text: label }),
    h("ul", null, view.shelf_groups[key].map((id) => {
      const c = byId(id), v = verdictOf(c);
      return h("li", null, h("button", { type: "button", class: "chip v-" + v.cls, onclick: () => { S.opener = null; select(id); } },
        icon(c), h("strong", { text: id }), " ", c.void ? "무효" : verdictLabel(v), h("small", { text: c.shelf_reason })));
    }))));
  return h("section", { class: "card shelf", "aria-label": "지도 밖 선반" },
    h("h2", { text: "지도 밖 선반" }),
    groups.length ? groups : h("p", { class: "dim", text: "(없음) 미측정(도달 0 포함)·비교불가·추정 불가·무효 구성이 여기에 놓입니다." }));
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
  const detail = h("aside", { class: "detail", id: "detail", "data-sheet": S.sheet, "aria-label": "상세" }, sel ? detailPanel(view, sel) : summaryPanel(view));
  const stairs = h("input", { type: "checkbox", checked: S.stairs, onchange: (e) => { S.stairs = e.target.checked; redraw(); } });
  // 윗줄: 지도 | 요약(또는 상세)과 선반. 아랫줄: 구성 표. 좁은 화면에서는 한 열로 쌓인다.
  put(app,
    cohortLine(view),
    headline(view),
    h("div", { class: "layout" + (sel ? " has-sel" : "") },
      h("div", { class: "main" },
        h("section", { class: "card", "aria-label": "사분면 지도" },
          h("div", { class: "map-head" }, h("strong", { text: three ? "8칸 뷰 (판정 축 3개)" : "사분면 지도" }),
            three ? null : h("label", { class: "stairs-toggle" }, stairs, " 전선 계단 (판정 아님)")),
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
      say(`${landed.id}: ${verdictOf(landed).name}. ${landed.verdict ? landed.verdict.reason : ""}`);
      const banner = detail.querySelector(".banner");
      if (banner) banner.focus();
    }
  }
}

// ── 상세 패널 ──────────────────────────────────────────────────────────────
// 요약 패널의 낱말: 판정 축이 2개면 사분면 위치, 3개면 세 축의 우열로 말한다
const PLACE = {
  2: { adopt: "채택(우상)", reject: "탈락(좌하)", keep: "상충(좌상·우하)", where: "판정은 사분면 지도에서만 합니다." },
  3: { adopt: "채택(세 축 모두 우세)", reject: "탈락(세 축 모두 열세)", keep: "상충(우열이 엇갈림)", where: "판정은 세 축 전체 기준입니다." },
};
function summaryPanel(view) {
  const s = view.summary, bv = s.by_verdict, three = view.dataset.axes.length === 3 ? 3 : 2;
  return [sheetHead("Dataset 요약", null),
    h("div", { class: "detail-body" },
      h("h2", { text: plain(view.dataset.title) }),
      view.dataset.description ? h("p", { class: "dim", text: view.dataset.description }) : null,
      h("dl", { class: "kv" }, h("dt", { text: "기준선" }), h("dd", { text: view.dataset.baseline_id_now || "없음" }),
        h("dt", { text: PLACE[three].adopt }), h("dd", { text: bv.ADOPT }), h("dt", { text: PLACE[three].reject }), h("dd", { text: bv.REJECT }),
        h("dt", { text: PLACE[three].keep }), h("dd", { text: bv.KEEP_ON_FRONT }), h("dt", { text: "미결(띠에 걸침)" }), h("dd", { text: bv.UNRESOLVED }),
        h("dt", { text: "지도 밖 선반" }), h("dd", { text: view.shelf.length }), h("dt", { text: "추정(실측 전)" }), h("dd", { text: s.n_predicted }),
        h("dt", { text: "구성" }), h("dd", { text: s.n_configs })),
      h("p", { class: "dim", text: "점이나 표의 행을 선택하면 8각 레이더 카드가 열립니다. " + PLACE[three].where }),
      h("div", { class: "btn-row" }, h("a", { class: "btn", href: `#/d/${enc(S.ds)}/intake`, text: "후보 투입 (LLM 추정)" })))];
}

function sheetHead(title, cfg) {
  const next = { peek: "half", half: "full", full: "peek" };
  return h("div", { class: "sheet-head" },
    h("button", { type: "button", class: "sheet-toggle", "aria-label": "상세 시트 크기 바꾸기", onclick: () => { S.sheet = next[S.sheet]; $("detail").setAttribute("data-sheet", S.sheet); } },
      h("span", { class: "grip", "aria-hidden": "true" }), cfg ? icon(cfg) : null, h("span", { class: "sheet-title", text: title })),
    // 폰에서는 머리 띠의 '+ 측정'이 숨으므로 시트 머리에 둔다. 지도 위에 떠서 가리는 버튼은 두지 않는다
    h("a", { class: "btn primary sheet-add", href: `#/d/${enc(S.ds)}/submit`, "aria-label": "측정 제출", text: "+ 측정" }),
    cfg ? h("button", { type: "button", class: "btn icon-btn close", "aria-label": "상세 닫기", onclick: closeDetail }, ico("close")) : null);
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
  const svg = sv("svg", { class: "radar" + (small ? " small" : ""), viewBox: small ? `60 42 208 208` : `0 0 ${W} ${H}`, role: "img",
    "aria-label": `레이더 카드 ${card.title}. 측정된 축 ${drawn.length}개, 미측정 ${WHEEL.length - drawn.length}개. 값은 아래 표에 있습니다` });
  for (const k of [1 - g, 1 + g]) {
    svg.append(sv("polygon", { class: "guide", points: WHEEL.map((key) => at(REF[key].deg, k).join(",")).join(" ") }));
  }
  svg.append(sv("line", { class: "divider", x1: cx - 104, x2: cx + 104, y1: cy, y2: cy }));
  if (!small) {
    svg.append(sv("text", { class: "radar-half", x: cx, y: 12, "text-anchor": "middle", text: "위: 성능 (과제 평가셋)" }),
      sv("text", { class: "radar-half", x: cx, y: H - 5, "text-anchor": "middle", text: "아래: 운영 (인벤토리·로그)" }));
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
      sv("tspan", { class: sym ? "sym-" + sym[0] : null, x: p[0], y: y + 15, text: measured ? (s.symbol || (cfg.is_baseline ? "기준" : "")) : "미측정" })));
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
  const val = (r) => (r ? fmt(r.value) + (r.ci ? ` [${fmt(r.ci[0])}, ${fmt(r.ci[1])}]` : "") : "—");
  const rows = WHEEL.map((key) => {
    const s = spokes[key], measured = s.state === "measured", mine = cfg.reference ? cfg.reference[key] : null;
    const sym = measured && s.symbol ? SPOKE_SYM[s.symbol] : null;
    const xy = key === "accuracy" && mine ? axes.slice(0, 2).map((a) => { const sp = span(cfg, a.key); return a.name + " " + (sp ? fmt(sp[1]) : "—"); }).join(" · ") : null;
    return h("tr", { class: measured ? null : "missing" },
      h("th", { scope: "row" }, REF[key].name + (units[key] ? "(" + units[key] + ")" : ""), xy ? h("small", { class: "dim", text: " " + xy }) : null),
      h("td", { class: "num", text: val(baseRef[key]) }),
      h("td", { class: "num", text: cfg.is_baseline ? "(기준원)" : val(mine) }),
      h("td", null, measured
        ? (cfg.is_baseline ? "기준" : [signed(s.delta) + " ", sym ? h("b", { class: "sym-" + sym[0], text: s.symbol + " " + sym[1] }) : null])
        : "미측정" + (s.reason ? " (" + s.reason + ")" : "")),
      h("td", { class: "dim", text: mine ? `${mine.collected_at} · ${mine.source} · n=${mine.n}` : "" }));
  });
  // 카드 제목의 큰 글자는 반원 요약("성능 ~ · 운영 ▲")이다. 판정은 위의 콜아웃 한 곳에서 크게 말하고,
  // 여기서는 서버가 준 판정 이름을 작은 글자로만 덧붙인다(같은 판정을 여러 번 크게 되풀이하지 않는다).
  const headText = card.title.split(" · ")[0];
  const head = h("h3", null, h("span", { text: `성능 ${card.perf} · 운영 ${card.ops}` }), synthBadge(view));
  const sub = h("p", { class: "radar-sub" }, "사분면 판정: ", DIET_KO[headText] ? [DIET_KO[headText], h("code", { class: "enum", text: headText })] : headText);
  if (radarEmpty(cfg)) {
    // 8축이 전부 미측정이면 한 줄로 접어 둔다. 펼치면 안내문과 작은 회색 점선 그림이 나온다(값은 채우지 않는다)
    return h("details", { class: "radar-card radar-collapsed", "aria-label": "8각 레이더 카드 — 전부 미측정" },
      h("summary", null, h("span", { text: "레이더 8축 — 전부 미측정" }), synthBadge(view)),
      h("div", { class: "radar-empty-row" }, drawRadar(cfg, true),
        h("p", { class: "radar-empty", text: view.dataset.reference_fields.length
          ? "참고 필드 실측 전입니다. 성능·운영 축을 재서 제출하면 8각 레이더가 채워집니다. 값을 대신 채워 넣지 않습니다."
          : "이 Dataset은 참고 필드(레이더 8축)를 선언하지 않았습니다. 8축 모두 미측정입니다." })));
  }
  return h("section", { class: "radar-card", "aria-label": "8각 레이더 카드" },
    head, sub,
    drawRadar(cfg, false),
    h("p", { class: "radar-key", text: "▲ 기준선보다 좋음 · ▼ 나쁨 · ~ 구간이 겹침(가릴 수 없음) · = 맞닿음 · 회색 점선 = 미측정" }),
    h("p", { class: "dim", text: `면적과 모양은 판정이 아닙니다. 판정은 사분면 지도에서만 합니다. 점선 원 = 기준선(반지름 1), 바깥 = 좋음(운영 축은 뒤집어 그림), 눈금 배율 ${card.gain}.` }),
    cfg.kind === "remove" ? h("details", { class: "pair" }, h("summary", { text: "빼기 후보 읽는 법" }),
      h("p", { text: "기준원 = 현재(레이어 ON), 후보 = 레이어 OFF. 성능이 ~이고 운영이 바깥이면 덜어낼 근거입니다. 성능이 안쪽이면 유지입니다. 결정은 사람이 기록합니다. lab은 운영비를 판정 축으로 쓰지 않습니다." })) : null,
    h("div", { class: "table-wrap" }, h("table", { class: "mini radar-table", id: "radar-table", tabindex: -1 },
      h("caption", { class: "sr", text: "레이더 카드의 값 (그림의 대체 표)" }),
      h("thead", null, h("tr", null, ["축", "기준선 [CI]", "후보 [CI]", "Δ · 기호", "수집 시점 · 출처"].map((t) => h("th", { scope: "col", text: t })))),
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
    sym === "~" && b > a ? sv("text", { class: "overlap-name", x: (px(a) + px(b)) / 2, y: 27, "text-anchor": "middle", text: "겹침" }) : null,
    bar(mine, 14, est ? "mine est" : "mine"), bar(theirs, 32, "theirs"),
    sv("line", { class: "lane-axis", x1: px(ends[0]), x2: px(ends[1]), y1: 44, y2: 44 }),
    ends.map((v, i) => [sv("line", { class: "lane-axis", x1: px(v), x2: px(v), y1: 41, y2: 47 }),
      sv("text", { class: "lane-tick", x: px(v), y: 58, "text-anchor": i ? "end" : "start", text: fmt(v) })]));
  return h("div", { class: "lane-row" },
    h("div", { class: "lane-title", text: `${axisLabel(axis)} — 위: 이 구성${est ? "(추정)" : ""}, 아래: 기준선 ${otherId} (오른쪽이 좋은 쪽)` }),
    svg,
    h("div", { class: "lane-sym sym-" + (sym === "~" ? "unres" : sym === ">" ? "win" : sym === "<" ? "lose" : "touch") }, h("b", { text: sym }), (est ? " 추정상 " : " ") + SYMBOL[sym]),
    h("div", { class: "sr", text: `이 구성 ${fmt(mine[0])}에서 ${fmt(mine[2])}, 기준선 ${otherId} ${fmt(theirs[0])}에서 ${fmt(theirs[2])}: ${SYMBOL[sym]}` }));
}

function decisionForm(cfg, title, hint, actions) {
  const errId = "err-" + title.length + "-" + actions.length;
  const reason = h("textarea", { rows: 2, maxlength: 600, "aria-describedby": errId });
  const err = h("p", { class: "field-err", id: errId, role: "alert" });
  const send = async (action) => {
    if (reason.value.trim().length < 5) { err.textContent = "사유를 5자 이상 적어야 합니다."; reason.focus(); return; }
    try {
      await api(`api/datasets/${enc(S.ds)}/decisions`, { config_id: cfg.id, action, reason: reason.value.trim() });
      say(`${cfg.id}: ${ACTION[action]} 기록됨`);
      await load(true);
    } catch (e) { err.textContent = e.message; }
  };
  return h("section", { class: "decide" }, h("h3", { text: title }), hint ? h("p", { text: hint }) : null,
    h("label", null, "사유 (필수)", reason), err,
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
      h("p", { text: !moved ? cfg.verdict.reason : cfg.is_baseline ? "이 구성이 현재 기준선입니다. 비교의 원점입니다." : `현재 기준선 ${bid} 대비 판정입니다.` }),
      v.tag === "REMOVE" ? h("p", { text: "사용자 승인 후 제거합니다. 앱은 아무것도 끄거나 지우지 않습니다." }) : null)));
    if (moved) {
      add(body, h("p", { class: "dim", text: `제출 당시 판정: ${cfg.verdict.baseline_id || "—"} 대비 ${VERDICT[cfg.verdict.verdict].name} — ${cfg.verdict.reason}` }));
    }
  } else {
    add(body, h("div", { class: "banner provisional", tabindex: -1 }, icon(cfg),
      h("div", null, h("strong", { text: cfg.provisional.label }), h("p", { text: "실측을 제출하면 확정됩니다. 이 라벨로는 아무것도 채택되거나 탈락하지 않습니다." }),
        h("a", { class: "btn primary", href: `#/d/${enc(S.ds)}/submit/${enc(cfg.id)}`, text: "측정 제출" }))));
  }
  // 2 레이더 카드 (표시층. 예측 구성에는 없다). 8축이 전부 미측정이면 접힌 한 줄로 구간 블록 아래에 둔다
  const hollow = cfg.radar ? radarEmpty(cfg) : false;
  if (cfg.radar && !hollow) add(body, radarCard(view, cfg));
  if (cfg.note) add(body, h("p", { class: "dim", text: cfg.note }));
  if (measured && v.code === "UNRESOLVED") {
    add(body, h("a", { class: "btn", href: `#/new/${enc(S.ds)}/${enc(cfg.id)}`, text: "더 큰 코호트로 다시 재기" }));
  }
  // 3 요약 — 판정은 위 콜아웃이 이미 말했으므로 되풀이하지 않는다
  const rel = cfg.live && cfg.live.vs_baseline ? cfg.live.vs_baseline : cfg.provisional ? cfg.provisional.relation : null;
  add(body, h("dl", { class: "kv" },
    h("dt", { text: "종류" }), h("dd", { text: (TYPE[cfg.type] || cfg.type) + (cfg.kind ? " · " + KIND[cfg.kind] : "") }),
    h("dt", { text: "전선" }), h("dd", { text: stateText(cfg) }),
    measured ? [h("dt", { text: "참고 (판정에 안 씀)" }), h("dd", { text: refText(cfg) })] : null));
  // 4 기준선 대비 축별 구간 레인
  if (rel && base && !cfg.is_baseline) {
    add(body, h("h3", { text: `기준선 ${base.id} 대비 구간` }),
      axes.map((a) => { const mine = span(cfg, a.key), theirs = span(base, a.key); return mine && theirs ? lane(a, mine, theirs, rel.axes[a.key], base.id, cfg.status === "predicted") : null; }));
  }
  if (cfg.radar && hollow) add(body, radarCard(view, cfg));
  // 5 비활성 제안
  if (cfg.suggest_deactivate_by.length && !cfg.is_baseline) {
    add(body, decisionForm(cfg, "비활성 제안",
      `${cfg.suggest_deactivate_by.join("·")}${josa(cfg.suggest_deactivate_by[cfg.suggest_deactivate_by.length - 1], "이", "가")} 이 구성을 지배합니다. 비활성화를 검토하세요. 앱은 아무것도 끄거나 지우지 않습니다. 기록만 남깁니다.`,
      [["deactivate", "비활성으로 기록"], ["note", "유지로 기록"]]));
  }
  // 6 측정값, 코호트, 겨냥셋
  if (measured) {
    const vals = (cfg.measurement.values || {});
    add(body, h("h3", { text: "판정 축 측정값" }), h("table", { class: "mini" }, h("thead", null, h("tr", null, ["축", "값", "CI", "분모 n", "CI 방법"].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, axes.map((a) => { const x = vals[a.key]; return h("tr", null, h("th", { scope: "row", text: axisLabel(a) }), h("td", { class: "num", text: x ? fmt(x.value) : "없음" }), h("td", { class: "num", text: x && x.ci ? `[${fmt(x.ci[0])}, ${fmt(x.ci[1])}]` : "없음" }), h("td", { class: "num", text: x && x.n ? x.n : "—" }), h("td", { text: (x && x.ci_method) || "" })); }))));
    const mine = cfg.measurement.cohort, ref = view.dataset.cohort;
    const ok = mine && typeof mine === "object";
    const cell = (k, get) => { const a = ok ? get(mine) : undefined, b = get(ref); const same = String(a).toLowerCase() === String(b).toLowerCase(); return h("tr", { class: same ? null : "diff" }, h("th", { scope: "row", text: k }), h("td", { class: "mono", text: a === undefined ? "없음" : String(a).length > 20 ? String(a).slice(0, 8) + "…" : String(a) }), h("td", { class: "mono", text: String(b).length > 20 ? String(b).slice(0, 8) + "…" : String(b) }), h("td", { text: same ? "같음" : "다름" })); };
    const fixedKeys = Array.from(new Set(Object.keys(ref.fixed).concat(ok && mine.fixed && typeof mine.fixed === "object" ? Object.keys(mine.fixed) : [])));
    add(body, h("h3", { text: "코호트" }), h("table", { class: "mini" }, h("thead", null, h("tr", null, ["필드", "이 측정", "Dataset", ""].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, cell("eval_set_sha256", (c) => c.eval_set_sha256), cell("n_units", (c) => c.n_units), cell("n_runs", (c) => c.n_runs),
        fixedKeys.map((k) => cell("fixed." + k, (c) => (c.fixed && typeof c.fixed === "object" ? c.fixed[k] : undefined))))));
    const t = cfg.measurement.target;
    const ts = cfg.target_set;
    const reachNote = !t ? "기준선 — 겨냥 선언 없음" : t.scope === "all" ? "전체 적용 선언 (겨냥셋 없음)"
      : ts ? `겨냥셋 ${ts.id} — 시도 ${ts.n_tried}문항 중 인증 ${ts.n_certified}문항, reach ${t.reach}` : `reach 자기 신고 — 겨냥 문항 ${t.reach}개 (등록된 겨냥셋 없음)`;
    add(body, h("h3", { text: "겨냥셋" }), h("p", { text: reachNote }),
      t && t.scope === "targeted" && !ts ? h("a", { class: "btn", href: `#/d/${enc(S.ds)}/targets/${enc(cfg.id)}`, text: "겨냥셋 등록" }) : null);
    if (ts || (t && t.effect)) add(body, effectPanel(t, ts));
  }
  // 7 예측 분석
  if (cfg.prediction) add(body, analysisCard(cfg, axes, measured));
  // 8 기록
  add(body, h("h3", { text: "기록" }), h("ul", { class: "events" }, cfg.events.map((e) => h("li", null,
    h("span", { class: "mono", text: e.at.replace("T", " ").slice(0, 19) }), " " + (EVENT[e.type] || e.type) + (e.action ? " · " + ACTION[e.action] : "") + (e.keys ? " · " + e.keys.join(", ") : "") + " ", h("span", { class: "mono dim", text: e.input_sha256.slice(0, 12) })))));
  // 9 결정 — 앱은 제안만 하고 기록은 사람이 한다
  if (measured) {
    const actions = [];
    if (cfg.in_pool && !cfg.is_baseline) actions.push(["set_baseline", "기준선으로 지정"]);
    if (!cfg.void && cfg.active && !cfg.suggest_deactivate_by.length) actions.push(["deactivate", "비활성으로 기록"]);
    if (!cfg.void && !cfg.active) actions.push(["reactivate", "되살리기"]);
    if (!cfg.void) actions.push(["void", "무효 처리"]);
    actions.push(["note", "메모"]);
    add(body, decisionForm(cfg, "결정 기록", "결정은 원장에 덧붙여질 뿐 되돌려 지워지지 않습니다. 무효 처리는 되돌릴 수 없습니다. 레이어 제거 승인도 메모로 남깁니다. 앱은 아무것도 끄지 않습니다.", actions));
  }
  // 패널 머리 = 모양 아이콘 + id + 구성 제목(넘치면 말줄임). 판정어는 콜아웃 한 곳에서만 크게 말한다
  return [sheetHead(nameOf(cfg), cfg), body];
}

// '겨냥 효과' 패널 (NC-05). 표시만 한다. 판정 축 값의 분모가 아니고 판정에 쓰지 않는다
const CERTIFIER = { oracle: "기준 채점기 (oracle)", candidate: "후보 자신" };
const TS_CLASS = { certified: "인증", regression: "역효과", no_effect: "효과 없음", noisy: "흔들림" };
const breakdownText = (ts) => (ts.breakdown ? Object.keys(TS_CLASS).map((k) => `${TS_CLASS[k]} ${ts.breakdown[k]}`).join(" · ") : "문항 미제출 — 서버가 세지 못한 신고값");
const selfTag = (ts) => (ts.self_certified ? h("span", { class: "tag", text: "자기 인증" }) : null);
function effectPanel(t, ts) {
  return h("section", { class: "effect", "aria-label": "겨냥 효과" }, h("h3", { text: "겨냥 효과" }),
    h("p", { class: "dim", text: "겨냥한 문항에서만 본 참고 정보입니다. 판정은 전체 코호트의 판정 축 값으로만 하고, 이 값은 판정에 쓰지 않습니다." }),
    h("dl", { class: "kv" },
      ts ? [h("dt", { text: "인증 주체" }), h("dd", null, CERTIFIER[ts.certifier] || ts.certifier, " ", selfTag(ts)),
        h("dt", { text: "인증 규칙" }), h("dd", { text: `켠(ON) ${ts.k}회 모두 통과 · 끈(OFF) ${ts.k}회 모두 실패` }),
        h("dt", { text: "문항 분류" }), h("dd", { text: breakdownText(ts) }),
        h("dt", { text: "reach 대조" }), h("dd", { text: ts.reach_matches ? "인증 문항 수와 같음" : "인증 문항 수와 다름 — 겨냥셋이 측정 뒤에 등록됐습니다" })] : null,
      t && t.effect ? [h("dt", { text: "측정에서 (자기 신고)" }), h("dd", { text: `인증 ${t.effect.n}문항 중 ON 통과 ${t.effect.on_pass} / OFF 통과 ${t.effect.off_pass}` })] : null),
    ts && ts.self_certified ? h("p", { class: "dim", text: "후보 자신이 인증한 겨냥셋입니다. 독립된 채점기(oracle)로 다시 인증하기를 권합니다." }) : null);
}

// 예측 분석 카드 (FR-11). LLM 이 쓴 글은 전부 글자로만 넣는다. 판정이 아니고 어떤 계산에도 쓰지 않는다
const EFFECT = { better: "좋아짐", worse: "나빠짐", none: "변화 없음", unknown: "모름" };
const CONFIDENCE = { low: "낮음", medium: "중간", high: "높음" };
function analysisCard(cfg, axes, measured) {
  const p = cfg.prediction, an = p.analysis || {}, said = {};
  for (const a of an.axes || []) said[a.key] = a;
  const box = (r) => (r ? `[${fmt(r.lo)}, ${fmt(r.hi)}]` : "모름");
  const list = (title, items, tag) => (items && items.length ? [h("h3", { text: title }), h(tag || "ul", { class: "notes" }, items.map((t) => h("li", { text: t })))] : null);
  const widened = Object.keys(p.widened || {}).map((k) => { const a = axes.find((x) => x.key === k); return `${a ? a.name : k} ${box(p.widened[k].from)} → ${box(p.widened[k].to)}`; });
  return [h("h3", { text: measured ? "예측 대비 실측" : "예측 분석" }), an.summary ? h("p", { text: an.summary }) : null,
    h("table", { class: "mini" }, h("thead", null, h("tr", null, ["축", "예측 범위", "영향", measured ? "실측" : null].filter(Boolean).map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, axes.map((a) => { const r = p.ranges[a.key], m = measured ? span(cfg, a.key) : null, s = said[a.key]; return h("tr", null, h("th", { scope: "row", text: axisLabel(a) }), h("td", { class: "num", text: box(r) }), h("td", { text: s ? EFFECT[s.effect] || "" : "" }),
        measured ? h("td", { class: "num", text: m && r ? fmt(m[1]) + (m[1] >= r.lo && m[1] <= r.hi ? " · 범위 안" : " · 범위 밖") : "" }) : null); }))),
    widened.length ? h("p", { class: "dim", text: "예측 범위가 기준선의 CI 폭보다 좁아 그 폭까지 넓혔습니다: " + widened.join(", ") }) : null,
    list("축별 근거", axes.map((a) => (said[a.key] && said[a.key].why ? `${a.name}: ${said[a.key].why}` : null)).filter(Boolean)),
    an.touches && an.touches.length ? h("p", { class: "dim", text: "건드리는 곳: " + an.touches.join(", ") }) : null,
    list("위험", an.risks),
    an.target_items && an.target_items.length ? [h("h3", { text: "겨냥 문항 아이디어" }), h("table", { class: "mini" }, h("thead", null, h("tr", null, ["문항", "켰을 때", "껐을 때"].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, an.target_items.map((t) => h("tr", null, h("th", { scope: "row", text: t.item }), h("td", { text: t.on_expect }), h("td", { text: t.off_expect })))))] : null,
    list("측정 계획", an.measurement_plan, "ol"),
    h("p", { class: "dim", text: "예측 모델: " + p.model + (an.confidence ? ` · 모델 자기 평가: ${CONFIDENCE[an.confidence] || an.confidence} (계산에 쓰지 않음)` : "") + ". 참고 필드(레이더)는 예측하지 않습니다." })];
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
  const fType = h("select", { id: "f-type" }, h("option", { value: "", text: "전체" }), types.map((t) => h("option", { value: t, text: EVENT[t] || t })));
  const fCfg = h("select", { id: "f-cfg" }, h("option", { value: "", text: "전체" }), ids.map((i) => h("option", { value: i, text: i })));
  // 표 그리드: #, 시각, 종류, 구성, 판정, 사슬(이전 → 이), 입력 해시. 줄마다 접힌 페이로드가 따라온다
  const list = h("tbody");
  const copyHash = (text) => () => { if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => say("해시를 복사했습니다"), () => say(text)); else say(text); };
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
          h("small", { class: "dim", text: " · " + (e.actor === "agent" ? "에이전트" : e.actor) })),
        h("td", { class: "mono", text: e.config_id || "—" }),
        h("td", null, vd ? h("span", { class: "v-" + vd.cls }, icon({ status: "measured", verdict: e.verdict }), vd.name) : h("span", { class: "dim", text: "—" })),
        h("td", { class: "mono chain-link", title: `이전 ${e.prev_sha256}\n이 줄 ${e.event_sha256}`, text: e.prev_sha256.slice(0, 6) + "… → " + e.event_sha256.slice(0, 6) + "…" }),
        h("td", null, h("button", { type: "button", class: "mono hash", title: "누르면 입력 해시 전체를 복사합니다", onclick: copyHash(e.input_sha256), text: e.input_sha256.slice(0, 10) }))),
      h("tr", { class: "payload-row" }, h("td", { colspan: 7 },
        h("details", null, h("summary", { text: "페이로드" }), h("pre", { text: JSON.stringify(e.verdict ? { payload: e.payload, verdict: e.verdict } : e.payload, null, 2) }))))];
    }) : h("tr", null, h("td", { colspan: 7, class: "dim", text: "조건에 맞는 이벤트가 없습니다." })));
  };
  fType.addEventListener("change", draw);
  fCfg.addEventListener("change", draw);
  draw();
  put(app, h("section", { class: "card page" },
    h("h1", { text: "원장 — " + S.ds }),
    h("p", { class: head.chain_ok ? "chain-ok" : "chain-bad", role: "status", text: head.chain_ok ? `사슬 정상 · 이벤트 ${head.seq}건` : `사슬 끊김 seq ${head.broken_seq} — ${head.detail}. 원장은 자동으로 고치지 않습니다. python3 lab/server.py verify ${S.ds}` }),
    h("div", { class: "btn-row filters" }, h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: "지도로 돌아가기" }),
      h("a", { class: "btn", href: `api/datasets/${enc(S.ds)}/ledger.jsonl`, download: S.ds + "-ledger.jsonl", text: "원장 내려받기 (JSONL)" }),
      h("a", { class: "btn", href: `#/d/${enc(S.ds)}/targets`, text: "겨냥셋" }),
      h("label", { for: "f-type" }, "종류 ", fType), h("label", { for: "f-cfg" }, "구성 ", fCfg)),
    h("div", { class: "table-wrap" }, h("table", { class: "ledger" },
      h("thead", null, h("tr", null, ["#", "시각 (KST)", "종류", "구성", "판정", "사슬 (이전 → 이 줄)", "입력 해시"].map((t) => h("th", { scope: "col", text: t })))),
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
  const copy = () => { if (navigator.clipboard) navigator.clipboard.writeText(cmd).then(() => say("명령을 복사했습니다"), () => say(cmd)); else say(cmd); };
  return h("span", { class: "cli" }, h("code", { text: cmd }),
    h("button", { type: "button", class: "copy", "aria-label": "명령 복사: " + cmd, onclick: copy }, ico("copy"), "복사"), tail ? " " + tail : null);
}
// 짧은 숫자 칸(값·하한·상한·건수). ex 는 예시 placeholder
const num = (ex) => h("input", { type: "text", inputmode: "decimal", class: "short", placeholder: ex || null, autocomplete: "off" });
const count = (ex) => h("input", { type: "text", inputmode: "numeric", class: "short", placeholder: ex || null, autocomplete: "off" });
function checkRow(r, ratio) {
  // 화면 안내만 한다(서버 검증은 그대로다): 수인가, 0~1 인가, 하한 ≤ 값 ≤ 상한 인가
  const v = numOrNull(r.v.value), lo = numOrNull(r.lo.value), hi = numOrNull(r.hi.value);
  let msg = "";
  if ([r.v, r.lo, r.hi].some((i) => i.value.trim() !== "" && numOrNull(i.value) === null)) msg = "수를 적어야 합니다.";
  else if (ratio && [v, lo, hi].some((x) => x !== null && (x < 0 || x > 1))) msg = "0~1 사이의 비율이어야 합니다.";
  else if (lo !== null && hi !== null && lo > hi) msg = "하한이 상한보다 큽니다.";
  else if (v !== null && ((lo !== null && v < lo) || (hi !== null && v > hi))) msg = "값이 하한~상한 밖에 있습니다.";
  r.msg.textContent = msg;
}
function showError(form, e, box) {
  form.querySelectorAll(".field-err").forEach((n) => { n.textContent = ""; });
  box.textContent = e.message + (e.field ? ` (${e.field})` : "");
  box.hidden = false;
  box.focus();
  say("오류: " + e.message);
}
const numOrNull = (s) => (s.trim() === "" || !isFinite(Number(s)) ? null : Number(s));

// ── 측정 제출 화면 ─────────────────────────────────────────────────────────
function renderSubmit() {
  const view = S.view, ds = view.dataset, axes = ds.axes, pre = S.route.config ? byId(S.route.config) : null;
  const first = !view.baseline && !pre;                    // 기준선이 먼저다
  const id = h("input", { type: "text", required: true, maxlength: 64, value: pre ? pre.id : first ? ds.baseline_id : "", autocomplete: "off" });
  const title = h("input", { type: "text", maxlength: 120, value: pre ? pre.title : "" });
  const type = h("select", null, Object.keys(TYPE).map((t) => h("option", { value: t, selected: pre ? pre.type === t : first ? t === "baseline" : t === "skill", text: TYPE[t] })));
  const kind = h("select", null, Object.keys(KIND).map((k) => h("option", { value: k, selected: pre ? pre.kind === k : k === "add", text: KIND[k] + (k === "remove" ? " (레이어를 끈 시스템)" : " (붙인 시스템)") })));
  const rowMsg = () => h("p", { class: "field-err row-err", role: "status" });
  const vals = axes.map((a) => ({ a, v: num("0.84"), lo: num("0.79"), hi: num("0.89"), n: count("120"), msg: rowMsg() }));
  const refs = ds.reference_fields.map((d) => ({ d, v: num(), lo: num(), hi: num(), n: count("300"), msg: rowMsg(),
    when: h("input", { type: "text", maxlength: 80, placeholder: "2026-12-01/2026-12-07" }), source: h("input", { type: "text", maxlength: 200, placeholder: "세션 로그, 스크립트 이름" }) }));
  const scope = h("select", null, h("option", { value: "all", text: "전체 적용 (평가셋 전체에 작용)" }), h("option", { value: "targeted", text: "겨냥형 (일부 문항만 겨냥)" }));
  const reach = count("17");
  const reachField = field("reach (겨냥 문항 도달 수)", reach, "겨냥형일 때만 적습니다. 0이면 미측정으로 판정됩니다.");
  reachField.hidden = true;   // 전체 적용이면 reach 는 쓰지 않는다
  const tsPick = h("select", null, h("option", { value: "", text: "없음 (reach 자기 신고)" }), view.target_sets.map((s) => h("option", { value: s.id, selected: pre ? s.config_id === pre.id : false, text: `${s.id} — ${s.config_id} · 인증 ${s.n_certified}문항` })));
  const tsField = field("겨냥셋", tsPick, h("span", null, "등록된 겨냥셋을 고르면 reach가 인증 문항 수와 같아야 합니다. ", h("a", { href: `#/d/${enc(S.ds)}/targets`, text: "겨냥셋 등록" })));
  tsField.hidden = true;
  scope.addEventListener("change", () => { reachField.hidden = scope.value !== "targeted"; tsField.hidden = reachField.hidden; });
  const sha = h("input", { type: "text", class: "mono", maxlength: 64, autocomplete: "off", placeholder: "64자리 16진수" });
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
    try { payload = build(); } catch (e) { showError(form, { message: "JSON으로 읽을 수 없습니다: " + e.message }, errBox); return; }
    try {
      const res = await api(`api/datasets/${enc(S.ds)}/measurements${dry ? "?dry_run=1" : ""}`, payload);
      if (!dry) { S.land = res.config_id; S.view = null; S.opener = null; location.hash = `#/d/${enc(S.ds)}/c/${enc(res.config_id)}`; return; }
      const vd = VERDICT[res.verdict.verdict], shown = (res.diet && DIET_KO[res.diet]) || vd.name;
      put(result, h("p", { class: "strip warn", text: "미리 판정 — 아직 기록되지 않았습니다" }),
        h("div", { class: "banner v-" + vd.cls }, icon({ status: "measured", verdict: res.verdict }), h("div", null, h("strong", null, verdictLabel({ name: shown, tag: res.diet })), h("p", { text: res.verdict.reason }))),
        res.warnings.map((w) => h("p", { class: "dim", text: "알림: " + w })));
      say("미리 판정: " + shown);
    } catch (e) { showError(form, e, errBox); }
  };
  const copyCohort = () => {
    if (!window.confirm("측정이 정말 이 Dataset의 조건(같은 평가셋·문항 수·반복·고정 조건)에서 이루어졌나요?\n\n아니라면 실제로 쓴 값을 적어야 합니다. 다른 조건의 측정은 비교불가로 판정됩니다.")) return;
    sha.value = ds.cohort.eval_set_sha256; nUnits.value = ds.cohort.n_units; nRuns.value = ds.cohort.n_runs;
    for (const f of fixed) f.input.value = ds.cohort.fixed[f.k];
  };
  const kindField = field("더하기 / 빼기", kind, "빼기 = 기준선에서 하네스 레이어 하나를 끈 시스템. 기준선에는 넣지 않습니다.");
  const syncKind = () => { kindField.hidden = type.value === "baseline"; };
  type.addEventListener("change", syncKind);
  syncKind();
  const formPane = h("div", { class: "pane" },
    first ? h("p", { class: "strip warn", text: `기준선이 아직 없습니다. 현재 시스템(${ds.baseline_id})을 먼저 등록해야 후보를 받을 수 있습니다.` }) : null,
    h("fieldset", null, h("legend", { text: "구성" }), field("구성 id", id, "영문·숫자·점·밑줄·하이픈"), field("제목", title), field("종류", type), kindField),
    h("fieldset", null, h("legend", { text: "판정 축 값" }),
      h("p", { class: "dim", text: "0~1 비율이고 CI가 필수입니다. 비워 둔 축은 0으로 채워지지 않고 미측정으로 판정됩니다." }),
      // 한 줄 묶음: 값 [하한 – 상한] n. 좁은 화면에서는 2열로 접힌다
      vals.map((r) => h("div", { class: "axis-row vals", oninput: () => checkRow(r, true) },
        h("strong", { text: `${axisLabel(r.a)} = ${r.a.numerator} ÷ ${r.a.denominator}` }),
        field("값", r.v), field("CI 하한", r.lo), field("CI 상한", r.hi), field("분모 건수 n", r.n), r.msg))),
    refs.length ? h("details", { class: "pair" }, h("summary", { text: `참고 필드 (선택 · ${refs.length}개 선언됨 · 판정에 쓰지 않음)` }),
      h("p", { class: "dim", text: "레이더 카드에만 쓰입니다. 건수·수집 시점·출처가 없는 값은 받지 않습니다. 비워 둔 축은 미측정으로 남습니다." }),
      refs.map((r) => h("div", { class: "axis-row vals", oninput: () => checkRow(r, !["simplicity", "economy", "speed"].includes(r.d.key)) },
        h("strong", { text: REF[r.d.key].name + (r.d.unit ? "(" + r.d.unit + ")" : "") + (r.d.key === "simplicity" ? " — 결정적 값, CI 없음" : "") }),
        field("값", r.v), r.d.key === "simplicity" ? null : [field("CI 하한", r.lo), field("CI 상한", r.hi)],
        field("건수 n", r.n), field("수집 시점", r.when), field("출처", r.source), r.msg))) : null,
    h("fieldset", null, h("legend", { text: "겨냥 범위" }), field("범위", scope), reachField, tsField),
    h("fieldset", null, h("legend", { text: "코호트 — 이 측정이 실제로 쓴 조건" }),
      h("div", { class: "section-tools" },
        h("p", { class: "dim", text: "Dataset 값으로 자동으로 채우지 않습니다. 비워 두면 비교불가로 판정됩니다." }),
        h("button", { type: "button", class: "btn", onclick: copyCohort, text: "Dataset 코호트 복사" })),
      field("평가셋 sha256", sha, cli("python3 lab/server.py hash FILE")),
      h("div", { class: "axis-row vals" }, field("문항 수 (n_units)", nUnits), field("반복 횟수 (n_runs)", nRuns)),
      fixed.map((f) => field("고정 조건 " + f.k, f.input))));
  const jsonPane = h("div", { class: "pane", hidden: true }, field("측정 결과 JSON 계약 (pfl.measurement/2)", json, "러너·어댑터가 만든 JSON을 그대로 붙여넣거나 파일을 고릅니다."),
    field("JSON 파일", h("input", { type: "file", accept: ".json,application/json", onchange: (e) => { const f = e.target.files[0]; if (f) f.text().then((t) => { json.value = t; }); } })));
  const tabBtn = (key, label) => h("button", { type: "button", role: "tab", class: "tab", "aria-selected": key === tab ? "true" : "false", onclick: (e) => {
    tab = key; formPane.hidden = key !== "form"; jsonPane.hidden = key !== "json";
    e.currentTarget.parentNode.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", b === e.currentTarget ? "true" : "false"));
  }, text: label });
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); send(false); } },
    h("h1", { text: "측정 제출 — " + plain(ds.title) }),
    h("p", { class: "dim", text: "측정은 사용자의 러너가 합니다. 이 앱은 제출된 값을 기준선과 견줘 판정하고 원장에 남길 뿐입니다. 판정을 받은 구성은 같은 코호트에서 다시 제출할 수 없습니다." }),
    h("p", { class: "dim" }, "아직 재기 전이라면 ", h("a", { href: `#/d/${enc(S.ds)}/intake`, text: "후보 투입 (LLM 추정)" }), "으로 범위를 먼저 가늠할 수 있습니다. 추정은 판정이 아닙니다."),
    h("div", { class: "tabs", role: "tablist" }, tabBtn("form", "값 입력"), tabBtn("json", "JSON 붙여넣기")),
    formPane, jsonPane, errBox, result,
    // 아래에 붙어 다니는 액션 바 (미리 판정 결과는 바로 위에 뜬다)
    h("div", { class: "btn-row actions" }, h("button", { type: "button", class: "btn", onclick: () => send(true), text: "미리 판정" }),
      h("button", { type: "submit", class: "btn primary", text: "측정을 원장에 기록" }), h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: "지도로 돌아가기" })));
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
    try { payload = build(); } catch (e) { showError(form, { message: "JSON으로 읽을 수 없습니다: " + e.message }, errBox); return; }
    try {
      const res = await api(`api/datasets/${enc(S.ds)}/targetsets`, payload);
      S.view = await api(`api/datasets/${enc(S.ds)}`);
      renderTargets(`원장에 기록했습니다: 겨냥셋 ${res.id} — 시도 ${res.n_tried}문항 중 인증 ${res.n_certified}문항` + (res.self_certified ? " · 자기 인증" : ""));
    } catch (e) { showError(form, e, errBox); }
  };
  const formPane = h("div", { class: "pane" },
    h("fieldset", null, h("legend", { text: "겨냥셋" }), field("겨냥셋 id", id, "영문·숫자·점·밑줄·하이픈. 다시 인증했으면 새 id를 씁니다."), field("겨냥하는 구성 id", cfgId, "측정을 제출할 때 쓸 구성 id와 같아야 합니다."),
      field("인증 주체", certifier, "후보 자신이 채점했으면 '후보 자신'을 고릅니다. 화면에 자기 인증으로 표시됩니다.")),
    h("fieldset", null, h("legend", { text: "문항별 실행 결과" }),
      field("한 줄에 한 문항: 문항id ON1 ON2 OFF1 OFF2 (통과 1 · 실패 0)", lines, "켠(ON) 2회와 끈(OFF) 2회의 결과를 적습니다. 인증되지 않은 문항도 빼지 말고 전부 적습니다."),
      field("인증 문항 수 (직접 센 값)", nCert, "ON 2회 모두 통과하고 OFF 2회 모두 실패한 문항 수입니다. 서버가 다시 세어 다르면 기록하지 않습니다.")));
  const jsonPane = h("div", { class: "pane", hidden: true }, field("TargetSet JSON", json, "lab/examples/targetset.sample.json 과 같은 꼴입니다."),
    field("JSON 파일", h("input", { type: "file", accept: ".json,application/json", onchange: (e) => { const f = e.target.files[0]; if (f) f.text().then((t) => { json.value = t; }); } })));
  const tabBtn = (key, label) => h("button", { type: "button", role: "tab", class: "tab", "aria-selected": key === tab ? "true" : "false", onclick: (e) => {
    tab = key; formPane.hidden = key !== "form"; jsonPane.hidden = key !== "json";
    e.currentTarget.parentNode.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", b === e.currentTarget ? "true" : "false"));
  }, text: label });
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); send(); } },
    h("h1", { text: "겨냥셋 — " + plain(ds.title) }),
    h("p", { class: "dim", text: "겨냥셋은 후보가 겨냥하는 문항 묶음입니다. 후보를 켠 2회 모두 통과하고 끈 2회 모두 실패한 문항만 인증됩니다. 인증 문항 수는 측정의 reach와 대조하고 '겨냥 효과' 패널에 보일 뿐, 판정 축 값에는 들어가지 않습니다. 인증 문항이 0개면 그 측정은 미측정으로 판정됩니다." }),
    note ? h("p", { class: "strip", role: "status", text: note }) : null,
    view.target_sets.length ? h("div", { class: "table-wrap" }, h("table", { class: "mini" },
      h("thead", null, h("tr", null, ["겨냥셋", "구성", "인증 주체", "시도", "인증", "문항 분류"].map((t) => h("th", { scope: "col", text: t })))),
      h("tbody", null, view.target_sets.map((s) => h("tr", null, h("th", { scope: "row", class: "mono", text: s.id }),
        h("td", { class: "mono" }, byId(s.config_id) ? h("a", { href: `#/d/${enc(S.ds)}/c/${enc(s.config_id)}`, text: s.config_id }) : s.config_id),
        h("td", null, CERTIFIER[s.certifier] || s.certifier, " ", selfTag(s)), h("td", { class: "num", text: s.n_tried }), h("td", { class: "num", text: s.n_certified }),
        h("td", { text: breakdownText(s) }))))))
      : h("p", { class: "dim", text: "등록된 겨냥셋이 없습니다." }),
    h("h2", { class: "sub", text: "겨냥셋 등록" }),
    h("div", { class: "tabs", role: "tablist" }, tabBtn("form", "문항 입력"), tabBtn("json", "JSON 붙여넣기")),
    formPane, jsonPane, errBox,
    h("div", { class: "btn-row actions" }, h("button", { type: "submit", class: "btn primary", text: "겨냥셋을 원장에 기록" }), h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: "지도로 돌아가기" })));
  put(app, form);
  if (note) say(note);
}

// ── 후보 투입 화면 (LLM 추정) ──────────────────────────────────────────────
const STAGE = { queued: "대기 중", repo: "레포를 읽는 중", llm: "LLM 응답을 기다리는 중", record: "추정을 기록하는 중" };
async function renderIntake() {
  const view = S.view, ds = view.dataset, here = `api/datasets/${enc(S.ds)}/candidates`;
  const pv = await api(here + "/preview");
  const llm = pv.llm, settings = h("a", { href: "#/settings", text: "LLM 설정 열기" });
  // 보낼 수 있는 상태인가는 서버가 정한다. 여기서는 그 이유를 글로 보여 줄 뿐이다
  const blocked = !llm.configured ? ["LLM 연결이 설정되지 않았습니다. ", settings, " · 설정 없이 넣으려면 아래 \"에이전트로 직접 추정 넣기\"를 보세요."]
    : llm.remote && !llm.remote_confirmed ? [`보낼 곳(${llm.host})이 이 기기 밖입니다. 원격 전송을 확인하기 전에는 아무것도 보내지 않습니다. `, settings]
      : !pv.has_baseline ? ["기준선의 측정값이 없습니다. 현재 시스템을 먼저 제출해야 추정할 수 있습니다. ", h("a", { href: `#/d/${enc(S.ds)}/submit`, text: "측정 제출" })] : null;
  const title = h("input", { type: "text", maxlength: 80, autocomplete: "off" });
  const type = h("select", null, Object.keys(TYPE).filter((t) => t !== "baseline").map((t) => h("option", { value: t, selected: t === "skill", text: TYPE[t] })));
  const kind = h("select", null, Object.keys(KIND).map((k) => h("option", { value: k, selected: k === "add", text: KIND[k] + (k === "remove" ? " (레이어를 끈 시스템)" : " (붙인 시스템)") })));
  const text = h("textarea", { rows: 12, spellcheck: "false", maxlength: pv.limits.max_text });
  const url = h("input", { type: "text", class: "mono", maxlength: 200, autocomplete: "off", spellcheck: "false", placeholder: pv.examples.github });
  const errBox = h("p", { class: "form-err", role: "alert", tabindex: -1, hidden: true });
  const status = h("div", { class: "result", "aria-live": "polite" });
  const go = h("button", { type: "submit", class: "btn primary", text: "추정 요청" });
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
      const line = `${STAGE[job.stage] || "처리 중"}${job.calls ? ` (LLM 호출 ${job.calls}회째)` : ""}`;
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
      put(status, h("p", { class: "strip", text: "추정을 요청했습니다." }));
      const job = await wait(res.job_id);
      if (!job) return;
      if (job.status === "done") { S.view = null; S.opener = null; location.hash = `#/d/${enc(S.ds)}/c/${enc(job.config_id)}`; return; }
      put(status);
      showError(form, { message: "추정하지 못했습니다: " + job.error.message + " (원장에 투입 실패로 남겼습니다)" }, errBox);
    } catch (e) { put(status); showError(form, e, errBox); }
    lock(false);
  };
  const pastePane = h("div", { class: "pane" }, h("fieldset", null, h("legend", { text: "후보" }),
    field("제목", title, "구성 id는 제목에서 만듭니다(영문·숫자). 한글뿐이면 candidate가 됩니다."), field("종류", type),
    field("후보 자료", text, `설명, SKILL.md, diff 같은 글을 붙여넣습니다. ${pv.limits.min_text}자 이상.`)));
  const repoPane = h("div", { class: "pane", hidden: true }, h("fieldset", null, h("legend", { text: "공개 GitHub 레포" }),
    field("레포 주소", url, "공개 레포의 설명·README·파일 목록·정해진 설정 파일만 읽습니다. 내려받거나 실행하지 않습니다. 비공개 레포는 붙여넣기로 넣으세요.")));
  const tabBtn = (key, label) => h("button", { type: "button", role: "tab", class: "tab", "aria-selected": key === tab ? "true" : "false", onclick: (e) => {
    tab = key; pastePane.hidden = key !== "paste"; repoPane.hidden = key !== "github";
    e.currentTarget.parentNode.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", b === e.currentTarget ? "true" : "false"));
  }, text: label });
  // 에이전트 직접 추정: lab 이 LLM 을 부르지 않는 경로. 주소는 이 페이지가 열린 자리 기준으로 채운다
  const estimates = new URL(`api/datasets/${enc(S.ds)}/estimates`, document.baseURI).href;
  const agent = h("details", { class: "pair", open: !llm.configured }, h("summary", { text: "에이전트로 직접 추정 넣기 (LLM 설정 없이)" }),
    h("p", { class: "dim", text: "Claude Code·Hermes 같은 에이전트를 쓰고 있다면 LLM 설정 없이도 됩니다. 에이전트가 지시를 읽고 추정을 만들어 넣습니다. 추정 모델은 사용자가 쓰는 에이전트의 모델이고 기본값이 없으니, 넣을 때 모델 이름을 적습니다." }),
    h("ul", { class: "notes" },
      h("li", null, "지시·출력 스키마·자료 읽기: ", h("code", { text: "GET " + estimates + "/brief" })),
      h("li", null, "추정 넣기: ", h("code", { text: "POST " + estimates }))),
    h("p", { class: "dim", text: "이렇게 넣은 추정도 지도에 속 빈 점으로만 놓이고, 원장에는 에이전트가 넣은 것으로 남습니다." }));
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); send(); } },
    h("h1", { text: "후보 투입 — " + plain(ds.title) }),
    h("p", { class: "dim", text: "LLM이 판정 축의 범위를 추정합니다. 추정은 지도에 속 빈 점으로만 놓이고, 아무것도 채택하거나 탈락시키지 않습니다. 판정은 실측을 제출해야 납니다. 참고 필드(레이더)는 추정하지 않습니다." }),
    blocked ? h("p", { class: "strip warn" }, blocked)
      : h("p", { class: "dim" }, `보낼 곳: ${llm.host} (${llm.remote ? "이 기기 밖 · 전송 확인됨" : "이 기기 안"}) · 모델 ${llm.model} · `, h("a", { href: "#/settings", text: "LLM 설정" })),
    agent,
    h("details", { class: "pair" }, h("summary", { text: "LLM에 보내는 것과 보내지 않는 것" }),
      h("ul", { class: "notes" },
        h("li", { text: `판정 축 정의 ${pv.send.axes.length}개 (이름·분자·분모·설명)` }),
        h("li", { text: `평가 조건: 문항 수 ${pv.send.conditions.n_units}, 반복 ${pv.send.conditions.n_runs}회` }),
        h("li", { text: "기준선과 전선 구성의 판정 축 값: " + (pv.send.configs.map((c) => c.id).join(", ") || "없음") }),
        h("li", { text: "여기에 넣는 후보 자료" })),
      h("p", { class: "dim", text: "보내지 않는 것: 평가셋 해시, 고정 조건, 원장, 참고 필드 값, 다른 Dataset." })),
    h("div", { class: "tabs", role: "tablist" }, tabBtn("paste", "붙여넣기"), tabBtn("github", "GitHub 주소")),
    pastePane, repoPane,
    h("fieldset", null, h("legend", { text: "더하기 / 빼기" }), field("기준선에 견준 방향", kind, "빼기 = 기준선에서 하네스 레이어 하나를 끈 시스템.")),
    errBox, status,
    h("div", { class: "btn-row actions" }, go, h("a", { class: "btn", href: `#/d/${enc(S.ds)}`, text: "지도로 돌아가기" })));
  lock(false);
  put(app, form);
}

// ── LLM 설정 화면 ──────────────────────────────────────────────────────────
async function renderSettings(note) {
  const s = await api("api/settings");
  const tabbed = !["/", "/index.html"].includes(location.pathname);
  // 키는 서버가 되돌려 주지 않는다. 입력 칸은 늘 비어 있고, 저장 여부와 가린 꼴만 보인다
  const fromEnv = (k) => (s.sources[k] === "env" ? ` 지금은 환경변수 ${s.env[k]}의 값을 쓰고 있고, 환경변수가 저장한 값보다 우선합니다.` : "");
  const base = h("input", { type: "text", class: "mono", maxlength: 300, autocomplete: "off", spellcheck: "false", value: s.base_url, placeholder: s.examples.base_url });
  const model = h("input", { type: "text", maxlength: 120, autocomplete: "off", spellcheck: "false", value: s.model });
  const key = h("input", { type: "password", maxlength: 400, autocomplete: "off", placeholder: s.key_set ? "저장됨 " + s.key_masked : "없으면 비워 둡니다" });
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
      say("설정을 저장했습니다"); await renderSettings(dropped ? "저장했습니다. 주소가 바뀌어 저장된 키를 지웠습니다. 새 주소용 키를 적어 주세요." : "저장했습니다.");
    } catch (e) { showError(form, e, errBox); }
  };
  const test = async () => {
    errBox.hidden = true;
    put(result, h("p", { class: "strip", text: "저장된 설정으로 연결을 확인하는 중입니다." }));
    try {
      const r = await api("api/settings/test", {});
      put(result, r.ok ? h("p", { class: "strip" }, h("strong", { class: "chain-ok", text: "연결됨" }), ` — ${r.host}에서 모델 ${r.model}의 응답을 받았습니다.`)
        : h("p", { class: "strip warn", text: "연결하지 못했습니다: " + r.message }));
      say(r.ok ? "연결됨" : "연결하지 못했습니다");
    } catch (e) { put(result); showError(form, e, errBox); }
  };
  const state = !s.configured ? "아직 설정되지 않았습니다. 주소와 모델이 있어야 후보를 투입할 수 있습니다."
    : !s.remote ? "이 기기 안의 엔드포인트입니다. 자료가 기기 밖으로 나가지 않습니다."
      : s.remote_confirmed ? `이 기기 밖의 엔드포인트(${s.host})입니다. 전송을 확인했습니다.` : `이 기기 밖의 엔드포인트(${s.host})입니다. 아래에서 확인하기 전에는 아무것도 보내지 않습니다.`;
  const form = h("form", { class: "card page", novalidate: true, onsubmit: (e) => { e.preventDefault(); save(); } },
    h("h1", { text: "LLM 설정" }),
    h("p", { class: "dim", text: "후보 투입의 추정에만 씁니다. OpenAI 호환 chat/completions 엔드포인트 하나를 받습니다. 판정에는 LLM을 쓰지 않습니다." }),
    h("p", { class: "strip" + (s.remote && !s.remote_confirmed ? " warn" : ""), text: state }),
    h("fieldset", null, h("legend", { text: "연결" }),
      field("엔드포인트 주소", base, "chat/completions 앞까지 적습니다. 이 기기 밖의 주소는 https만 받습니다. 이 기기 밖의 다른 주소로 바꾸면 저장된 키는 지워지니, 그 주소용 키를 아래에 같이 적으세요." + fromEnv("base_url")),
      field("모델", model, "엔드포인트가 아는 모델 이름." + fromEnv("model")),
      field("API 키", key, "이 기기의 파일(권한 0600)에만 저장하고 화면에 다시 보여 주지 않습니다. 비워 두면 저장된 키를 그대로 씁니다." + fromEnv("api_key")),
      s.sources.api_key === "file" ? h("label", { class: "check" }, clear, "저장된 키 지우기") : null),
    h("fieldset", null, h("legend", { text: "이 기기 밖으로 보내기" }),
      h("p", { class: "dim", text: "주소가 localhost나 127.0.0.1이 아니면 Dataset의 일부와 후보 자료가 이 기기 밖으로 나갑니다. 회사 자료를 넣기 전에 보낼 곳을 확인하세요. 확인은 그 주소에만 유효하고, 주소를 바꾸면 다시 확인해야 합니다." }),
      h("label", { class: "check" }, confirm, "이 엔드포인트로 판정 축 정의, 평가 조건, 기준선·전선 구성의 값, 후보 자료를 보내는 것을 확인합니다.")),
    errBox, result,
    // 커맨드센터 탭(접두 경로 아래)에서는 읽기 전용이다. 프록시가 설정 쓰기를 막는다 (NC-11)
    tabbed ? h("p", { class: "strip warn", text: "커맨드센터 탭에서는 읽기 전용입니다. LLM 설정은 lab을 띄운 기기에서 직접 열어 바꿉니다." }) : null,
    h("div", { class: "btn-row actions" }, h("button", { type: "submit", class: "btn primary", disabled: tabbed, text: "저장" }),
      h("button", { type: "button", class: "btn", disabled: tabbed, onclick: test, text: "연결 테스트" }), h("button", { type: "button", class: "btn", onclick: () => window.history.back(), text: "돌아가기" })));
  put(app, form);
}

// ── 기준 정의 화면 ─────────────────────────────────────────────────────────
function renderNew() {
  const from = S.route.from && S.list.some((d) => d.id === S.route.from) ? S.route.from : "";
  const id = h("input", { type: "text", required: true, maxlength: 40, autocomplete: "off", value: from ? from + "-2" : "" });
  const title = h("input", { type: "text", required: true, maxlength: 80 });
  const desc = h("textarea", { rows: 2, maxlength: 600 });
  const baseId = h("input", { type: "text", maxlength: 64, autocomplete: "off" });
  const derive = h("select", null, h("option", { value: "", text: "승계하지 않음 (축을 새로 정의)" }), S.list.filter((d) => d.chain_ok && !d.error).map((d) => h("option", { value: d.id, selected: d.id === from, text: d.id + " — " + plain(d.title) })));
  const fixedBox = h("div", { class: "rows" }), fixedRows = [];
  // ex = [key, 이름, 분자, 분모] 의 예시. 축마다 다르다(Y 에 X 의 예시가 나오면 안 된다). 예시는 placeholder 로만 보인다
  const axisRow = (label, hint, ex) => {
    const r = { key: h("input", { type: "text", maxlength: 32, autocomplete: "off", placeholder: ex[0] || null }), name: h("input", { type: "text", maxlength: 40, placeholder: ex[1] || null }),
      top: h("input", { type: "text", maxlength: 200, placeholder: ex[2] || null }), bottom: h("input", { type: "text", maxlength: 200, placeholder: ex[3] || null }), rubric: h("input", { type: "text", maxlength: 800 }) };
    r.node = h("div", { class: "axis-row" }, h("strong", { text: label }), h("p", { class: "dim", text: hint }),
      field("key (영소문자·숫자·밑줄)", r.key), field("이름", r.name), field("분자 (건수)", r.top), field("분모 (건수)", r.bottom), field("루브릭 (선택)", r.rubric));
    return r;
  };
  const AXIS_EXAMPLES = {
    x: ["no_miss", "놓치지 않기", "예: 해낸 과제 수", "예: 해야 할 과제 수"],
    y: ["no_false", "헛잡지 않기", "예: 안 한 문항 수", "예: 기회 문항 수"],
    z: ["", "", "", ""],
  };
  const rows = [axisRow("X — 놓치지 않기", "해낸 것 ÷ 해야 할 것. 0~1 비율, 높을수록 좋음, CI 필수.", AXIS_EXAMPLES.x),
    axisRow("Y — 헛잡지 않기", "하지 말아야 할 행동을 안 한 문항 ÷ 그런 기회가 있는 문항. 0~1 비율, 높을수록 좋음, CI 필수.", AXIS_EXAMPLES.y)];
  const third = axisRow("Z — 세 번째 판정 축 (예외)", "분자·분모가 건수인 비율이고, X·Y와 분모 문항 집합이 다른 실패 유형이며, 비용류(토큰·지연·부품 수)가 아닐 때만. 추천 대상은 안전성 하나입니다.", AXIS_EXAMPLES.z);
  const reason = h("textarea", { rows: 2, maxlength: 600 });
  const useThird = h("input", { type: "checkbox" });
  const thirdBox = h("div", { hidden: true }, third.node, field("세 번째 축의 사유 (필수, 20자 이상)", reason));
  useThird.addEventListener("change", () => { thirdBox.hidden = !useThird.checked; });
  // 참고 필드: 체크한 축만 단위·수집 방법 칸이 펼쳐진다
  const UNIT_EXAMPLES = { simplicity: "개", economy: "tok", speed: "초" };
  const refRows = WHEEL.map((key) => {
    const r = { key, on: h("input", { type: "checkbox" }), unit: h("input", { type: "text", maxlength: 16, class: "short", placeholder: UNIT_EXAMPLES[key] || "비율이면 비움" }),
      how: h("input", { type: "text", maxlength: 400, placeholder: "예: 세션 로그 usage 필드, 4주" }) };
    r.more = h("div", { class: "ref-more", hidden: true }, field("단위", r.unit), field("수집 방법", r.how));
    r.on.addEventListener("change", () => { r.more.hidden = !r.on.checked; });
    return r;
  });
  const addFixed = (k) => {
    const r = { k: h("input", { type: "text", maxlength: 32, value: k || "" }), v: h("input", { type: "text", maxlength: 120 }) };
    r.node = h("div", { class: "axis-row" }, field("고정 조건 키", r.k), field("값", r.v));
    fixedRows.push(r); fixedBox.append(r.node);
  };
  addFixed("model"); addFixed("ci");
  const sha = h("input", { type: "text", class: "mono", maxlength: 64, autocomplete: "off", placeholder: "64자리 16진수" });
  const nUnits = count("300"), nRuns = count("3");
  const axesSet = h("fieldset", null, h("legend", { text: "판정 축 (2개 고정)" }), rows.map((r) => r.node),
    h("label", { class: "check" }, useThird, " 세 번째 판정 축 추가 (예외 — 조건을 모두 채울 때만)"), thirdBox,
    h("p", { class: "dim", text: "비용·속도·부품 수는 판정 축이 아닙니다. 아래 참고 필드로 선언합니다." }));
  const refSet = h("fieldset", null, h("legend", { text: "참고 필드 선언 (레이더 8축 · 판정에 쓰지 않음)" }),
    h("p", { class: "dim", text: "수집할 축만 고릅니다. 선언하지 않은 축은 미측정으로 남고, 만든 뒤에는 늘리거나 줄일 수 없습니다." }),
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
    h("h1", { text: "기준 정의 — 새 Dataset" }),
    from ? remeasureList(from) : null,
    h("fieldset", null, h("legend", { text: "이름" }), field("id", id, "영소문자·숫자·밑줄·하이픈. 디렉터리 이름이 됩니다."), field("제목", title), field("설명", desc)),
    h("fieldset", null, h("legend", { text: "기존 Dataset에서 승계" }), field("승계 원본", derive, "고르면 축·참고 필드 선언·기준선 id는 원본 그대로 복사되고 측정은 복사되지 않습니다. 코호트만 새로 적습니다.")),
    axesSet, refSet,
    h("fieldset", null, h("legend", { text: "기준선 (현재 시스템)" }), field("기준선이 될 구성 id", baseId, "이 id의 구성이 측정되기 전에는 후보를 받지 않습니다. 승계하면 비워 둘 수 있습니다.")),
    h("fieldset", null, h("legend", { text: "코호트" }), field("평가셋 sha256", sha, cli("python3 lab/server.py hash FILE", "로 계산해 붙여넣습니다. 이름을 대신 해시해 주지 않습니다.")),
      h("div", { class: "axis-row vals" }, field("문항 수 (n_units)", nUnits), field("반복 횟수 (n_runs)", nRuns)), fixedBox,
      h("button", { type: "button", class: "btn", onclick: () => addFixed(""), text: "고정 조건 추가" })),
    errBox,
    h("p", { class: "dim", text: "축·참고 필드·코호트는 만든 뒤에 바꿀 수 없습니다. 참고 필드는 판정에 쓰이지 않습니다." }),
    h("div", { class: "btn-row actions" }, h("button", { type: "submit", class: "btn primary", text: "Dataset 만들기" }), h("a", { class: "btn", href: "#/", text: "목록으로 돌아가기" })));
  syncDerive();
  put(app, form);
}
function remeasureList(from) {
  const box = h("section", { class: "strip" }, h("strong", { text: `${from}의 미결을 풀려면 더 큰 코호트에서 기준선과 아래 구성을 다시 재야 합니다.` }));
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
    put(app, h("section", { class: "card page" }, h("h1", { text: "Dataset이 없습니다" }),
      h("p", null, "시드를 만들어 시작하세요: ", h("code", { text: "python3 lab/server.py seed" })), h("a", { class: "btn primary", href: "#/new", text: "새 Dataset" })));
    return;
  }
  const info = (d) => (d.error ? " 옛(v1) 원장 — 사람이 디렉터리를 옮긴 뒤 seed를 다시 돌려야 합니다" : !d.chain_ok ? " 원장 손상"
    : ` 구성 ${d.n_configs} · 기준선 ${d.baseline_id || "없음"} · 판정 축 ${d.n_axes}`);
  put(app, h("section", { class: "card page" }, h("h1", { text: "Dataset" }),
    h("ul", { class: "ds-list" }, S.list.map((d) => h("li", null, h("a", { href: `#/d/${enc(d.id)}` }, h("strong", { text: plain(d.title) }), h("span", { class: "mono dim", text: " " + d.id })),
      h("span", { class: "dim", text: info(d) }), d.synthetic ? h("span", { class: "tag", text: SYNTH }) : null))),
    h("div", { class: "btn-row" }, h("a", { class: "btn", href: "#/settings", text: "LLM 설정" }))));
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
    if (r.ds) { if (S.ds !== r.ds || !S.view) { S.ds = r.ds; S.view = null; S.view = await api(`api/datasets/${enc(r.ds)}`); } } else { S.ds = null; S.view = null; }
    const pick = $("ds-select");
    put(pick, h("option", { value: "", text: "Dataset 목록" }), S.list.map((d) => h("option", { value: d.id, selected: d.id === S.ds, text: plain(d.title) })));
    for (const [node, path] of [[$("nav-submit"), "/submit"], [$("nav-ledger"), "/ledger"]]) {
      node.setAttribute("href", S.ds ? `#/d/${enc(S.ds)}${path}` : "#/");
      node.classList.toggle("off", !S.ds);                 // Dataset 을 고르기 전에는 진짜 비활성으로 보인다
      node.setAttribute("aria-disabled", S.ds ? "false" : "true");
      node.setAttribute("title", S.ds ? "" : "Dataset을 먼저 고르세요");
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
      h("h1", { text: corrupt ? "원장이 손상됐습니다" : e.code === "ledger_version" ? "옛(v1) 원장입니다" : "열 수 없습니다" }), h("p", { text: e.message || String(e) }),
      corrupt ? h("p", null, "원장은 자동으로 고치지 않습니다. 확인: ", h("code", { text: `python3 lab/server.py verify ${r.ds}` })) : null,
      h("div", { class: "btn-row" }, h("a", { class: "btn", href: "#/", text: "Dataset 목록" }), corrupt ? h("a", { class: "btn", href: `#/d/${enc(r.ds)}/ledger`, text: "원장 보기" }) : null)));
  }
}

// ── 시작 ───────────────────────────────────────────────────────────────────
function setTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);   // 달·해 아이콘은 CSS 가 테마에 맞춰 바꾼다
  $("theme").setAttribute("aria-label", theme === "dark" ? "라이트 테마로 전환" : "다크 테마로 전환");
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
