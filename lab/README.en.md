# Pareto Frontier Lab

**English** | [한국어](README.md)

![Pareto Frontier Lab overview: a quadrant verdict map with the baseline at the origin, the measure → judge → ledger flow, target sets, six verdicts](docs/overview.en.png)

<sub>Numbers in the figure are filled from the test run and the verification log below. Rebuild: `python3 lab/docs/make_figures.py`</sub>

A local web app that answers **"does adding or removing this candidate beat the current system?"** Candidates
are plotted on a quadrant map whose origin is the current system (the baseline), and each gets a verdict (adopt /
kept on front / reject / unresolved / incomparable / not measured). Clicking a candidate opens an eight-spoke radar
card that shows where it wins and loses. The verdict rule is the same sound interval dominance as
`gate/scripts/mh_front.py`. Planning documents are in [`PRD/`](PRD/README.md) (Korean). The UI comes in Korean
and English; the screenshots and the UI strings quoted below are the English screen.

Implemented: the quadrant map and verdicts, the eight-spoke radar card, a hash-chained ledger (Phase 1R), LLM and
agent estimates (Phase 2), target-set certification support and the `/pareto/` tab behind a front server (Phase 3).
There is no three-axis isometric cube (it will be built when a three-axis Dataset exists).

| Goal | Where to look |
|---|---|
| Get it running in five minutes | [Quick start](#quick-start) |
| Learn to read the picture | [Reading the screen](#reading-the-screen) |
| Feed in your own measurements | [Plugging in your own system](#plugging-in-your-own-system), [Contract summary](#contract-summary) |
| Have a targeted candidate's reached items verified | [Target sets](#target-sets-verifying-reach-for-targeted-candidates) |
| Gauge the range before measuring | [Candidate intake](#candidate-intake-llm-estimate-phase-2), [Direct agent estimate](#direct-agent-estimate-no-llm-settings) |
| Mount it as a tab of another dashboard | [The `/pareto/` tab](#the-pareto-tab-mounting-under-a-front-server) |
| See results that were actually measured | [Four measured cases](CASES.en.md) — one settled verdict, two unresolved, one that never reached a verdict, and the limits |

## Quick start

Only the Python 3.9+ standard library is used. There is no pip install, no build step and no CDN. Run the commands
from the repository root.

```bash
python3 lab/server.py seed                 # creates the E4 ledger and a synthetic demo (made-up values) in lab/data/
python3 lab/server.py serve --port 5190    # http://127.0.0.1:5190/  (127.0.0.1 only, Ctrl-C to stop)
```

The first screen is `e4`. Every number in the synthetic demo (`demo`) is a **made-up value**, and a "Made-up values"
badge sits on the top strip of every screen and on the radar card. Only the two E4 axes are real
measurements.

With the server running, submit one candidate from another terminal (the values in the example file are made up).

```bash
python3 lab/server.py submit demo lab/examples/measurement.targeted.json --dry-run   # verdict only
python3 lab/server.py submit demo lab/examples/measurement.targeted.json             # record in the ledger
python3 lab/server.py front demo                                                     # front and shelf in one line
python3 lab/server.py verify demo                                                    # check the hash chain
```

Switch the Dataset to `demo` in the browser and the candidate just submitted is on the map. The synthetic demo's
map reads roughly like this (made-up values, origin = baseline S0).

```
  no-false-action Δ ↑
   trade-off (kept)  │        adopt
        B            │   R3      A
  ───────────────── S0 ─────────────────→ no-miss Δ
     D               │
        R2           │
   reject            │        trade-off (kept)
  shelf (off the map): G incomparable · I not measured (zero reach)      K = estimate (hollow dot)
```

The screen uses the Yooseong CI tokens (ink navy, amber as the single accent, warm paper for the light theme). Dark
is the default; the button in the header strip switches it. The `EN` / `한` button next to it switches the
screen language between Korean (the default) and English; the choice is kept in the browser, and `?lang=en` in the
address forces it. Text you entered (Dataset and configuration names) and sentences already stored in the ledger are
not translated. Fonts fall back from an installed Pretendard to the
system Korean font (no web font is downloaded).

| Command | What it does |
|---|---|
| `seed [--only e4\|demo]` | Creates the seed Datasets. Existing ones are left untouched |
| `submit DATASET FILE [--dry-run]` | Submits a measurement contract. Exit code 0 / 2 contract violation / 4 conflict (409) |
| `reference DATASET FILE [--dry-run]` | Submits a reference-field contract. No verdict is run |
| `front DATASET [--json]` | Baseline, front, dominance map and shelf in one line |
| `verify DATASET` | Checks the ledger hash chain. Exit code 1 if it is broken |
| `hash FILE` | sha256 of a file (goes into the cohort's `eval_set_sha256`) |

The ledger location is changed with `--data DIR` (before the subcommand) or the `PFL_DATA` environment variable.
The port is `PFL_PORT`, and the radar scale gain is `PFL_RADAR_GAIN` (default 0.5). The app never deletes or
overwrites a ledger. To rebuild a seed, a person moves `lab/data/{id}` away and runs `seed` again. Old (v1) ledgers
are not read and produce the same instruction.

## Reading the screen

### Quadrant map (the only place a verdict is made)

![Quadrant map screen of the synthetic demo](docs/screen-map-demo.en.png)

<sub>The synthetic demo (`demo`, made-up values) with the targeted example candidate `mem-skill-v2` added. Dark theme, 1280 px wide.</sub>

- **Origin = baseline** (the current system). The axes are differences from the baseline. X = no-miss (done ÷
  should have been done), Y = no-false-action (share of chances where the forbidden action was not taken). Higher is
  better on both, and a CI is required.
- **Hatched cross band = the baseline's 95% CI.** A candidate whose CI box touches the band is unresolved.

| Position | Verdict | Name for a removal candidate |
|---|---|---|
| Upper right (outside the band) | Adopt | `REMOVE` — better turned off |
| Lower left (outside the band) | Reject | `KEEP` — keep the layer |
| Upper left / lower right (outside the band) | Trade-off, kept on the front. A person decides | `TEST_THIN` |
| Box touches the band | Unresolved. Re-measure with a larger cohort | `UNRESOLVED` |
| Shelf off the map | Not measured (incl. zero reach) / incomparable | `NOT_MEASURED` / `INCOMPARABLE` |

- Bubble **size = tokens per item** (bigger means more), **border width = part count** (thin means fewer, thick
  means more), `?` = no value. Size and border are not used for the verdict. Cost is not a verdict axis.
- Each candidate has a thin cross error bar (95% CI); the CI box is drawn only for the marker under the pointer or
  the selected candidate. Labels show the id only (on a phone, only labels that collide are hidden).
- The frame colour of the one-line summary above the map follows its content (an adopt candidate exists = green,
  only unresolved = amber, otherwise neutral).
- For a removal candidate the main label is the meaning in words (Removal advised, Keep the layer, Conditional
  review) and the verdict word (`REMOVE`, `KEEP`, `TEST_THIN`) is a small tag beside it.
- The legend has two rows. The first shows the verdict shapes that actually occur in that Dataset; the second shows
  small chips for the marks that actually occur on the map (question mark = no token value, horizontal dash =
  removal candidate, ring, dimmed, hatching = baseline 95% CI, cross = candidate 95% CI). The long explanation is
  folded under "How to read the map".
- A trailing "(가상)" (made-up) in a seed name is dropped on screen only. The top strip and the radar card badge carry
  the made-up-values notice.
- Ring = configurations not dominated by each other (the front). The "Front staircase" toggle is off
  by default and is not a verdict.
- Hollow dot and dashed box = a prediction. A verdict needs a submitted measurement.

<img src="docs/screen-phone-demo.en.png" width="300" alt="Quadrant map screen at phone portrait width">

<sub>The same screen at phone portrait width (390 px). The detail panel moves into the sheet at the bottom.</sub>

### Eight-spoke radar card (display only)

![Detail panel with candidate R1 selected: verdict banner and the eight-spoke radar card](docs/screen-detail-demo.en.png)

<sub>Removal candidate R1 of the synthetic demo (made-up values). The right panel shows the verdict banner, the half summary "Performance ~ · Operations ▲" and a symbol per axis.</sub>

![Close-up of R1's eight-spoke radar card](docs/screen-radar-demo.en.png)

<sub>Close-up of the same card (2x). The upper half holds the 4 performance axes, the lower half the 4 operations axes, and the dotted circle is the baseline. Area and shape are not a verdict. The per-axis table under the card is hidden in this image (it is visible in the panel screenshot above).</sub>

- The dashed circle is the baseline (radius 1) and the candidate is on a scale relative to it. Outward is better
  on all eight axes.
- The upper half holds four performance axes (accuracy, stability, safety, decisiveness), the lower half four
  operations axes (autonomy, speed, economy, simplicity).
- Symbol beside an axis: `▲` wins, `▼` loses, `~` intervals overlap, `=` touching, `·` comparison withheld because
  there is no CI.
- **Area and shape are not a verdict.** The polygon is not filled. An axis without a value is a grey dashed
  "Not measured" and the line breaks at that axis. No value is filled in.
- The large text in the card title is the performance summary and the operations summary, and the quadrant
  verdict is the small text below it (the callout above states the verdict large, once). Example: R1 of the
  synthetic demo improves on operations axes but its performance intervals overlap, so it reads
  "Performance ~ · Operations ▲" / "Quadrant verdict: Unresolved `UNRESOLVED`".
- If all eight axes are unmeasured the card folds into one line ("Radar, 8 axes — nothing measured") and sits below
  the interval block.
- The table under the card is the alternative representation of the picture (value, CI, collection time, source).
  Each axis takes two lines so that it fits the narrow panel: axis, baseline and candidate on the first, Δ with
  its symbol and the collection time and source on the second.

### Three-axis Datasets, input forms, the ledger

- The verdict of a three-axis Dataset is over **all three axes** (adopt = ahead on all three, reject = behind on
  all three, trade-off = mixed). A projection shows only two axes, so a marker in the upper right of the picture is
  still a trade-off if it loses on the hidden axis. Such markers get an exclamation tag, and the tooltip and the
  "Why trade-off or unresolved" column of the configuration table say in one line which axis is responsible.
- The range hints in the input form (0 to 1, lower ≤ value ≤ upper) are only advance hints; the server validates.
- The ledger screen is a table (#, time, kind, configuration, verdict, chain `previous → this line`, input hash).
  Click a hash to copy it.

![Ledger screen: kind, configuration, verdict and hash chain on one line per event](docs/screen-ledger-demo.en.png)

<sub>Ledger of the synthetic demo (15 events). Seeding, target-set certification and measurement submissions stay in the order they were appended.</sub>

### Removal candidates (trimming the harness)

The baseline is the current system with the layer on, and a removal candidate is the system with one layer turned
off. Set `config.kind` to `"remove"` in the contract. The verdict computation is the same as for additions; only the
on-screen names change to the vocabulary of `gate/harness_diet.py`. Even on `REMOVE` the app turns nothing off and
deletes nothing. A person records approval of the removal as a "Note" decision with a reason. The lab does not
use operating cost as a verdict axis, so a candidate whose performance overlaps and only operations improve is
`UNRESOLVED`, unlike in `harness_diet`.

## Plugging in your own system

The user's runner does the measuring. The lab touches it through two contracts
([PRD/02_DATA_MODEL.md §4](PRD/02_DATA_MODEL.md)). Examples are in `examples/`.

1. **Create a Dataset** ("New Dataset" in the web UI). Write down two verdict axes (numerator and
   denominator definitions are required), the reference fields to collect (a choice among the eight radar axes),
   the baseline id and the cohort. It cannot be changed afterwards.
2. **Submit the baseline first.** A `pfl.measurement/2` whose `config.type` is `baseline`. Without a baseline a
   candidate is refused with 409 `baseline_required`.
3. **Submit candidates.** `config.kind` is `add` (addition) or `remove` (removal).
4. **Reference fields ride in `reference` of the same contract** or are sent later on their own as
   `pfl.reference/1`. Each value requires a count `n`, a collection time `collected_at` and a `source`.

```bash
python3 lab/examples/adapter_csv.py lab/examples/runs.sample.csv \
    --id my-skill --type skill --kind add --title "내 스킬" --axis no_miss --axis no_false \
    --eval-set-sha256 dededededededededededededededededededededededededededededededede \
    --fixed model=demo-model --fixed ci=bootstrap-95 > my-skill.json
python3 lab/server.py submit demo my-skill.json --dry-run     # verdict only, ledger untouched
python3 lab/server.py submit demo my-skill.json
python3 lab/server.py reference demo lab/examples/reference.sample.json --dry-run
```

The adapter reads a CSV (`unit_id`, `run`, one column of 0-to-1 values per verdict axis) and attaches an item-level
bootstrap CI. It is one example of how to produce a CI, and the values in the sample CSV are made up.

It fails closed. A missing or different cohort is `INCOMPARABLE`; a missing axis value or CI, or a reach of 0, is
`NOT_MEASURED`; overlapping CIs are `UNRESOLVED`. Malformed values (NaN, `lo > hi`, outside [0,1], an unknown axis,
an undeclared reference field) are a 400 and leave nothing in the ledger. A configuration that has received a
verdict cannot be submitted again in the same cohort (409). A person changes the baseline with a "Set as baseline"
decision, after which current verdicts are recomputed against the new baseline (the verdict at
submission time stays in the ledger as it was).

## Contract summary

The canonical text is [PRD/02_DATA_MODEL.md](PRD/02_DATA_MODEL.md). Below is the minimum needed to write one by hand.

| Contract | Where | Required | Verdict |
|---|---|---|---|
| `pfl.measurement/2` | `POST api/datasets/{id}/measurements`, CLI `submit` | `config{id,type,kind}`, `cohort`, `values{axis: {value, ci[lo,hi]}}`, and `target` unless it is the baseline | Yes |
| `pfl.reference/1` | `POST api/datasets/{id}/references`, CLI `reference` | `config_id`, `reference{axis: {value, ci, n, collected_at, source}}` | No |
| TargetSet | `POST api/datasets/{id}/targetsets` | `id`, `config_id`, `certifier`, `rule{k:2}`, `n_tried`, `n_certified`, `items` or `items_sha256` | No |
| Estimate | `POST api/datasets/{id}/estimates` | `title`, `type`, `kind`, `text`, `model`, `estimate` | No (estimate label only) |

- Verdict-axis values are ratios from 0 to 1 and a CI is required. Higher is better.
- `cohort` is `eval_set_sha256`, `n_units`, `n_runs`, `fixed{}`; a single character of difference from the Dataset
  makes it incomparable.
- `target` is `{"scope": "all"}` or `{"scope": "targeted", "reach": N, "target_set_id"?, "effect"?}`.
- Every write uses `Content-Type: application/json` with a body of at most 256KB. Errors are
  `{"error": {"code", "message", "field"?}}`.
- `measurements` and `references` do not write to the ledger when `?dry_run=1` is appended.

## Target sets (verifying reach for targeted candidates)

A candidate that targets only some items (`target.scope: "targeted"`) must first show that it actually reached the
items it targets. A net effect of 0 from a candidate that reached nothing is not "no effect" but "not measured".

- **Certification rule.** Each item is run twice with the candidate on (ON) and twice with it off (OFF). Only items
  with ON `[1,1]` and OFF `[0,0]` are certified. A single disagreement means no certification.
- **The server recounts.** When per-item results (`items`) are submitted the server counts the certified items, and
  refuses with 400 `count_mismatch` if the stated `n_tried` or `n_certified` differ. Submitting only `items_sha256`
  without the items is allowed, but the screen then shows it as "a reported value the server could not
  count".
- **Reach cross-check.** If a measurement's `target.target_set_id` points to a registered target set, `reach` must
  equal the number of certified items (400 otherwise). With zero certified items reach is 0 as well and the verdict
  is not measured. If the id is not registered, reach stays self-reported and carries a warning.
- **Who certifies.** `certifier` is `oracle` (a scorer independent of the candidate) or `candidate` (the candidate
  itself). For the candidate itself `self_certified: true` is set and a "self-certified" tag is shown.
- **Not used for the verdict.** The target set and the "Target effect" panel (item classification, ON
  and OFF pass counts in the measurement) are only shown in the detail panel. Verdict-axis values are always
  measured on the whole cohort, and the target set is not their denominator.

```bash
curl -s -X POST -H "Content-Type: application/json" \
    --data-binary @lab/examples/targetset.sample.json \
    http://127.0.0.1:5190/api/datasets/demo/targetsets
```

The example is a target set where 20 items were tried and 17 certified (made-up values), and it pairs with reach 17
in `measurement.targeted.json`. Registration comes before the measurement submission. On screen, register through
the "Target set" button on the ledger screen or at `#/d/{id}/targets`, one item per line
(`item-id ON1 ON2 OFF1 OFF2`). A target set cannot be edited or deleted; after re-certifying, register it under a
new id.

![The target-effect box in the detail panel](docs/screen-target-effect.en.png)

<sub>The "Target effect" box shown in the detail panel after registering the example above (made-up values) and submitting the measurement. It is not used for the verdict.</sub>

## Candidate intake (LLM estimate, Phase 2)

An LLM estimates the **verdict-axis ranges** of a candidate that has not been measured yet. An estimate is placed on
the map only as a hollow dot with a label starting with "Estimate", and does not enter the front, the
verdicts, deactivation suggestions or the radar. When a measurement is submitted under the same configuration id,
the verdict comes from the measurement alone and the prediction stays as a record ("Predicted versus
measured").

1. **LLM settings** ("LLM settings" under the Dataset list, or `#/settings`). Enter the address and model of an
   OpenAI-compatible `chat/completions` endpoint, and an API key if needed. They are stored in
   `lab/data/settings.json` (mode 0600, not committed), and the environment variables `PFL_LLM_BASE_URL`,
   `PFL_LLM_MODEL` and `PFL_LLM_API_KEY` take precedence when set. The key is never returned to the screen, a
   response, the ledger or a log (only whether it is stored and a masked form are shown).
   Changing the address to another one outside this machine erases the stored key (an environment-variable key is
   kept). Enter the key for that address along with it.
2. **An endpoint outside this machine** (the address is not `localhost` or a loopback IP) is accepted over https
   only, and until the transfer is confirmed on the settings screen both the connection test and intake are refused
   with 409 `egress_unconfirmed`. The confirmation is valid for that address only.
   What leaves the machine is the verdict-axis definitions, the item and run counts, the verdict-axis values of the
   baseline and front configurations, and the candidate material. The eval-set hash, fixed conditions, the ledger,
   reference-field values and other Datasets are not sent.
3. **Intake** ("Candidate intake" in the Dataset summary panel, or `#/d/{id}/intake`). Paste text or
   enter a public GitHub repository address (`https://github.com/{owner}/{repo}`) and choose addition or removal.
   For a repository only the description, the README (40KB), the file list (300 entries) and configuration files
   with fixed names (6KB each) are read. Nothing is downloaded or executed.
4. An estimate runs as a job (one at a time). If the LLM response violates the schema it is asked once more with the
   reason attached; on a second violation no configuration is created and `intake_failed` is left in the ledger.
   Network and HTTP errors are not retried.

Changing LLM settings and running the connection test return 403 `local_only` for a request that came through a
proxy (`X-Forwarded-For` and the like).

### Direct agent estimate (no LLM settings)

If an agent (Claude Code, Hermes, Codex and so on) is already in use, the lab does not need to call an LLM. The
agent reads the instructions and builds and submits the estimate JSON itself. No address, key or remote-transfer
confirmation is needed, and the estimating model is **the model of the agent the user runs** (there is no default).

1. `GET /api/datasets/{id}/estimates/brief` — the same instructions (`system`), output schema (`schema`) and
   material (`send`) as the LLM path.
2. `POST /api/datasets/{id}/estimates` — `{title, type, kind, text, model, estimate}`. `model` is the name of the
   model that produced the estimate (required, 1 to 120 characters), and `estimate` is an object that follows the
   schema. Validation, CI widening and ledger recording are the same as on the LLM path; the ledger actor is
   `agent` and the configuration's `source.mode` is `agent`. A schema violation is 400 `invalid_estimate` (no re-ask).

## The `/pareto/` tab (mounting under a front server)

The lab binds to 127.0.0.1 only. To view it from another device (a phone), an existing dashboard or reverse proxy
forwards requests under `/pareto/`. Static files and API calls are all relative URLs and navigation uses the hash
(`#/…`), so the lab does not need to know the prefix. The rules the proxy must keep are in
[PRD/04_PROJECT_SPEC.md §2.4](PRD/04_PROJECT_SPEC.md).

| Item | Rule |
|---|---|
| Upstream | `127.0.0.1:5190` (or the address the lab was started on) |
| `/pareto` | 302 → `/pareto/` |
| Path | Strip the `/pareto` prefix before forwarding (`/pareto/api/x` → `/api/x`). Rewrite `Host` to the upstream address and do not forward `Origin` |
| Reads (GET) | Forward as they are |
| Writes (POST) | Only `api/datasets`, `…/measurements`, `…/references`, `…/decisions`, `…/candidates`, `…/targetsets`. Forward only when the request comes from a same-origin page and from the owner's device |
| Blocked | POST to `api/settings` and `api/settings/test` is 403. LLM settings are changed by opening the lab directly on the machine that runs it |
| Limits | 256KB body, 15 s response wait |
| When the lab is down | 502 and a "server is off" notice. Other screens of the front server are unaffected |

Opened as a tab, the LLM settings screen is read-only. The POST for direct agent estimates (`…/estimates`) is not on
the allow list, so send it straight to the lab address (`127.0.0.1:5190`). How "the owner's device" is recognised is
up to the front server (for example device identity on a private network). The lab has no authentication, so do not
put it behind an unguarded proxy.

## Tests

```bash
python3 -m unittest discover -s lab/tests -t lab
python3 -m unittest discover -s lab/tests -t lab -p "test_parity.py" -v
python3 -m unittest discover -s lab/tests -t lab -p "test_targetset.py" -v
python3 -m unittest discover -s lab/tests -t lab -k NegativeControl -v
node --check lab/static/app.js             # optional. front-end syntax check (when Node is available)
```

The parity tests import `gate/scripts/mh_front.py` read-only and compare the front, the dominance map and pairwise
relations on the E4 ledger, a synthetic pool and random interval pairs. The negative controls break the rules on
purpose (overlap = tie, verdict by radar area, filling unmeasured axes and so on) and check that the tests fail. The
tests create their temporary ledgers under `lab/.tmp/` and remove them.

## Layout

| File | Role |
|---|---|
| `judge.py` | Pure verdict functions (the only import is `math`). Two or three verdict axes, six verdicts against the baseline, the removal vocabulary |
| `radar.py` | Display computation for the radar card (relative scale, symbols). Produces no verdict |
| `store.py` | Ledger append and replay, canonical-JSON hash chain, contract validation, `mh_archive` mapping |
| `intake.py` | LLM settings, reading public repositories, LLM calls and response validation, intake jobs. Writes only predictions and intake failures to the ledger |
| `server.py` | HTTP server (127.0.0.1, Host and Origin guards, CSP `script-src 'self'`) and the CLI |
| `static/` | `index.html`, `app.js`, `app.css`. The browser only draws the verdicts and scales the server sends |
| `examples/` | Example adapter, sample CSV, four contract examples, one target-set example. All values are made up (only the E4 c302 example uses values from the public ledger) |
| `data/` | Runtime ledgers (`{dataset}/ledger.jsonl`). Not committed |
| `docs/` | Figures for this document and [CASES.en.md](CASES.en.md). Infographic sources (HTML templates, data JSON) and the scripts that rebuild them, `make_figures.py` and `capture_screens.py` |

## Implementation notes and limits

- **Where it departs from the PRD.**
  - The configurations that go into the staircase on the map are sent by the server as `stairs` (no dominance
    computation lives in the browser).
  - The candidate polygon of the radar is **not filled**, and axis labels carry only the name and the symbol (values
    are in the table below). This avoids the area reading as a verdict and text overflowing the 380px panel (PRD 04
    §4.3 was aligned to this).
  - The eight-cell table and three projections for a three-axis Dataset exist only as code; with no three-axis
    Dataset in the seeds they have not been checked on screen. There is no isometric cube (it will be built when a
    Dataset with three verdict axes actually exists).
  - The TargetSet item format (`items[{id, on[2], off[2]}]`) and the four item classes (certified, backfire, no
    effect, unstable) are in PRD 02 §2.9. Registration with only `items_sha256` and no `items` is accepted as well
    (shown as unverified).
- **Python versions.** The tests were run on 3.9 and 3.14.
- **Target sets are not executed.** The lab does not run items; it only recounts the submitted ON and OFF results.
  Whether the results themselves are honest is up to the certifier (`certifier`). The reach of a measurement with no
  registered target set is still self-reported. A measurement's `target.effect` is self-reported too. If a target
  set is registered after the measurement, reach is not verified retroactively and only the comparison result is
  shown in the detail panel.
- **The `/pareto/` tab** was checked with one dashboard's proxy implementation (302/200/403/502, including a phone
  in portrait).
- **LLM intake** was tested only against a fake endpoint (a stdlib server inside the tests). It has never been run
  against a real LLM or the real GitHub. Intake job state lives in memory only, so a job in progress is lost when
  the server stops (only finished results are in the ledger). The fake server in the tests binds to 127.0.0.1 only.
- **The bottom sheet** switches collapsed → half → full with a button. There is no drag gesture.
- **There is no automated browser verification.** Checking the real screen for the map, radar, sheet, keyboard and
  contrast means a person walking the V1R-10 checklist in PRD 03. It is recorded in the log below.
- The hash chain only exposes mistakes and simple tampering; it does not stop an attacker who can edit the file
  directly.

## Verification log

| Date | Item | Result |
|---|---|---|
| 2026-12-08 | Phase 1R automated verification (unittest, parity, negative controls) | Run as tests. Counts are in the implementation report |
| — | V1R-10 screen checklist (person) | Not done |
| 2026-12-08 | Phase 2 automated verification V2-1 (`test_intake.py`, fake endpoint) | Run as tests. Counts are in the implementation report |
| — | V2-2 connection test and intake against a real local endpoint (person) | Not done |
| 2026-12-09 | Phase 3 V3-1 proxy path (copy of the server), V3-3 `test_targetset.py` | Run. Counts are in the implementation report |
| 2026-12-09 | V3-2 tab checked on a phone (person) | Passed |
| 2026-12-09 | SC-11 clean-environment reproduction: `python:3.12-slim` and `python:3.9-slim`, no network, zero pip runs. Quick start → adapter → verdict for one's own candidate | Both exit 0, 1~2 s to a verdict, unittest 215 OK (re-run at `188a9e7`) |
| 2026-12-09 | Eight documentation screenshots (`docs/capture_screens.py`, headless Chrome, temporary ledger) | Kept as figures. They only capture the screen and do not replace the V1R-10 checklist |
| 2026-12-09 | English screen (`?lang=en`): the same ten screenshots as `*.en.png` (`capture_screens.py --lang en`), `tests/test_i18n.py` | Kept as figures; counts are in the implementation report. On the captured screens the only Korean left is the `한` switch button |
