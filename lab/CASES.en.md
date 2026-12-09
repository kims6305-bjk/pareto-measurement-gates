# Four measured cases

**English** | [한국어](CASES.md)

![Summary of the four measured cases: one settled verdict, two unresolved, one that never reached a verdict, plus the weaknesses and limits left in](docs/cases-summary.en.png)

<sub>Numbers in the figure come from [`docs/cases_summary.json`](docs/cases_summary.json), which copies the values in this document. Rebuild: `python3 lab/docs/make_figures.py cases`</sub>

These are four head-to-head comparisons actually measured on the agent system of the person who built Pareto
Frontier Lab. The numbers are copied from the measurement result files as they are, and a value that was not
recorded is written as "not recorded". The cases were not cherry-picked. **Of the four, only one reached a settled
verdict**; two are unresolved (one of them a reference computation that did not pass its gates), and one never made
it to a verdict at all.

Limits to know before reading:

- Measured on one person's one system, with one model per experiment. The scale is small (12~39 items).
- Most eval sets and scorers were self-made.
- Proper names of skills, tools and settings, and model names, were replaced with generic descriptions. Only the
  names of public datasets (SWE-bench Verified, HC3) are given as they are. The raw material (run logs, items) is
  not in this repository.
- The values in this document are real measurements. The values in `lab/examples/` and the synthetic demo are made
  up and unrelated to these cases.

## How to read

The lab asks "does adding or removing this candidate improve the current system?" The candidate and the baseline
(the configuration in use now) are measured on the same eval set, and the 95% confidence intervals (CIs) of two
verdict axes are compared.

- **No-miss (X)** = done ÷ should have been done. **No-false-action (Y)** = items where the forbidden action was not
  taken ÷ items that offered the chance. Both are 0~1 and higher is better.
- The verdict is a single relation between candidate and baseline. If the candidate is no worse than the baseline
  on both axes and ahead with separated intervals on at least one, it is `ADOPT`; the reverse is `REJECT`; wins and
  losses split across axes is `KEEP_ON_FRONT` (kept on the front); overlapping intervals are `UNRESOLVED`; a
  different eval set or condition is `INCOMPARABLE`; and if the candidate was not actually used or an axis value is
  missing it is `NOT_MEASURED`.
- In an experiment that removes an existing part, the same verdict is read in the removal vocabulary. If the
  turned-off configuration is rejected (`REJECT`), the on-screen name is `KEEP` (keep that part).
- Cost (tokens, time) is not used for the verdict. It is shown for reference only on the eight-spoke radar
  (accuracy, stability, safety, decisiveness, autonomy, speed, economy, simplicity).
- Pass criteria (gates) are written down before a run. There are two main gates. **Reach**: was the candidate
  actually used. **Movement**: does the score change with the configuration. A measurement that fails a gate is not
  used as a verdict.

| # | Question | Scale | Result | Owner decision |
|---|---|---|---|---|
| 1 | Swap the code-navigation skill for another skill? | 12 items × 3 configs × 1 run, 3 valid pilots | Gates failed. Not submitted to the lab | Keep the current skill |
| 2 | Swap the skill-routing prompt for another version? | 33 cases × 3-run majority, re-tally of existing measurements | All 4 candidates `UNRESOLVED`, 2 `INCOMPARABLE` | Not recorded |
| 3 | Swap the rewriting skill for a public skill? | 15 items × 3 configs × 3 runs = 135 sessions | Gates failed. Reference computation is `UNRESOLVED` | Keep the current skill, do not adopt the new one |
| 4 | Turn off automatic memory and profile injection? | 39 items × 2 configs × 3 runs = 234 sessions | Turned-off config `REJECT` (removal vocabulary `KEEP`) | Keep automatic injection |

---

## Case 1 — swapping the code-navigation skill: it never reached a verdict

**Question.** Would replacing the graph-index code-navigation skill used for code-structure questions (the
incumbent) with a skill that uses a different graph-index tool (the challenger) be an improvement? A bare
configuration with no skill loaded was measured alongside for reference.

**Measurement.** The tasks are items that ask for a code location, such as "which files must be edited to make this
change". The answers were built mechanically from results on which two static analysers agreed, or from the gold
patch of a public dataset. Each pilot is 12 items (8 with an answer + 4 traps) × 3 configs × 1 run = 36 sessions.
Four pilots were attempted and three of them were valid.

| Pilot | Task and model | Incumbent X [95% CI] | Challenger X [95% CI] | Bare X | Y (same for all three) | Reach (sessions that called their own tool) |
|---|---|---|---|---|---|---|
| 1 | Call-relation items on 4 public repositories, top-tier model | 1.000 [1.000, 1.000], n=23 | 1.000 [1.000, 1.000] | 1.000 | 1.000 [1.000, 1.000], n=24 | Incumbent 0/12, challenger 0/12 |
| 2 | Past-commit items on the author's own repositories | 0 valid sessions | 0 valid sessions | 0 valid sessions | — | Not run |
| 3 | Items selected from SWE-bench Verified, top-tier model | 1.000 [1.000, 1.000], n=9 | 1.000 [1.000, 1.000] | 1.000 | 1.000 [1.000, 1.000], n=12 | Incumbent 0/12, challenger 2/12 |
| 4 | Other items from the same dataset, a smaller model of the same family | 0.571 [0.345, 0.882], n=21 | 0.524 [0.321, 0.789] | 0.524 [0.321, 0.789] | 1.000 [1.000, 1.000], n=12 | Incumbent 0/12, challenger 12/12 |

- In pilots 1 and 3 the bare configuration already scored full marks. The three configurations scored the same, so
  the movement gate (range of X or Y ≥ 0.05) was not passed. The interval [1.000, 1.000] does not mean certainty.
  The scores had no variance and the computation degenerated.
- Pilot 2 failed its control. The tasks ask about changes at a past point in time, and the bare configuration read
  the version-control history outside the working folder (4 out of 4 attempts). With 0 valid sessions it is neither a
  pass nor a fail but not run. After the privacy check removed 11 of 20 repositories, only 11 item candidates
  remained anyway.
- Lowering the model in pilot 4 lifted the ceiling (bare X 0.524). But the difference between configurations was 1
  unit out of 21 and the X range was 0.048, short of the 0.05 criterion.
- Across the 36 sessions of the three valid pilots, the incumbent skill never once called its own tool. The skill
  body was loaded into the context (first-call input grew by about 5 thousand tokens). The incumbent's 0.571 is the
  score of "a bare configuration that read the skill body".
- The challenger used its own tool in 12/12 sessions of pilot 4, yet scored the same as bare (11/21). Mean tokens
  per session were 174,574 for the challenger, 107,566 for the incumbent and 87,971 for bare.

**Verdict.** Not submitted to the lab, because the reach and movement gates failed all three times. The two
intervals of pilot 4 overlap heavily, so even if submitted the lab rule would give unresolved (`UNRESOLVED`). And
because the incumbent's reach is 0, "the effect of the incumbent skill" was not measured.

**Owner decision.** There is no ground for a swap, so the incumbent stays. The challenger is left as unresolved, not
rejected. The comparison was closed without further runs.

---

## Case 2 — several versions of the skill-routing prompt: all unresolved

**Question.** In the routing step that reads a user utterance and picks which skill to use, is there a version
better than the prompt version in production now (the baseline)? There are four candidates, including the previous
version and versions with a changed prompt.

**Measurement.** Nothing new was run. Result files measured about four months earlier were recomputed with the
lab's verdict function (0 model calls). The eval set is 33 self-made cases (25 where a skill should fire + 8 where
none should), and each configuration uses the majority of 3 runs. X is recall (the denominator is 31 correct
skills), Y is precision (the denominator is the number of skills that configuration picked, which varies from 32~75
by configuration). CIs are 95% case-cluster bootstrap.

| Configuration | X [95% CI] | Y [95% CI] | Verdict |
|---|---|---|---|
| Version in production (baseline) | 0.645 [0.471, 0.806] | 0.513 [0.390, 0.657] | Baseline |
| Previous version | 0.581 [0.400, 0.767] | 0.562 [0.406, 0.731] | `UNRESOLVED` |
| Version with a widened prompt | 0.806 [0.645, 0.938] | 0.333 [0.255, 0.425] | `UNRESOLVED` |
| Version cut down to the core | 0.613 [0.438, 0.786] | 0.500 [0.371, 0.645] | `UNRESOLVED` |
| Version tried after the production one | 0.581 [0.400, 0.767] | 0.500 [0.345, 0.658] | `UNRESOLVED` |
| 2 results run only once | (not judged) | (not judged) | `INCOMPARABLE` |

**Verdict.** All four candidates are `UNRESOLVED`. On both axes each candidate's interval overlaps the baseline's.
Even the largest difference (the widened version's X +0.16, Y −0.18) had overlapping intervals. The two results run
only once use the same 33 cases but a different run count, so they are `INCOMPARABLE`. Point estimates alone show a
few dominance relations, but the lab does not give a verdict when intervals overlap.

**Owner decision.** No decision made after this re-tally is on record. The baseline is the version that had already
been adopted in production at measurement time.

**Limits specific to this case.** With 33 cases the CI half-width is ±0.09~0.18. The number of skills at
measurement time (107) and their descriptions differ from today. The router model was recorded only by an alias, so
its exact version is not recorded. Of the eight radar axes only accuracy and stability have values.

---

## Case 3 — swapping the rewriting skill: all three had almost no effect

**Question.** Would replacing the rewriting skill that removes the AI-written feel (the incumbent) with a skill of
the same purpose from a public repository (the challenger) be an improvement? A bare configuration that was only
told "please polish this" with no skill was measured alongside for reference.

**Measurement.** The inputs are model-written answers to questions from the public Q&A dataset HC3. With 12 main
items and 3 risk-bait items, 3 configs × 3 runs gave 135 sessions (135/135 valid). The 134 sessions with a recorded
model name all used the same model, and 1 session has no model name recorded. X is how much of the AI feel was
removed, Y is whether the meaning was preserved. Two scoring rulers were used.

1. **Surface-rule ruler.** Counts 11 surface categories such as bold text and three-item lists. The unit count for
   X is 49.
2. **Neutral ruler.** Because the first ruler discriminated weakly, a new classifier that leans on neither skill's
   rules was built. It was trained to separate human answers from model answers to the same questions, and its
   qualification was checked before use (held-out validation AUC 0.985, duel inputs versus human answers AUC 0.892,
   both required to be at least 0.80). X = (AI probability of the input − AI probability of the output) ÷ AI
   probability of the input. The same 135 outputs were rescored and no new sessions were run.

| Ruler | Configuration | X [95% CI] | Y [95% CI], n=120 |
|---|---|---|---|
| Surface rules (X n=49) | Incumbent | 0.414 [0.341, 0.490] | 0.997 [0.991, 1.000] |
| | Challenger | 0.365 [0.294, 0.445] | 0.992 [0.972, 1.000] |
| | Bare (reference) | 0.401 [0.335, 0.468] | 1.000 [1.000, 1.000] |
| Neutral (X n=12) | Incumbent | 0.069 [0.019, 0.133] | 0.997 [0.991, 1.000] |
| | Challenger | 0.100 [0.019, 0.230] | 0.992 [0.972, 1.000] |
| | Bare (reference) | 0.104 [0.009, 0.236] | 1.000 [1.000, 1.000] |

- By the neutral ruler the median AI probability of the inputs is 0.906, and after polishing all three
  configurations are still at 0.91~0.92. No configuration moved the text toward the human side to any real degree.
- The **movement gate** failed under both rulers (X range 0.048, 0.034. Criterion 0.05).
- The **reach gate** depends on the criterion. The skill body was loaded into the context for both skills
  (first-call input grew by +6,406 tokens for the incumbent and +11,411 for the challenger). But the pre-defined
  "trace of use" appeared in 45/45 sessions for the incumbent (it ran its own check tool) and 5/45 sessions for the
  challenger. By the criterion written before the run (at least 2/3 each) this is a fail. When rescoring with the
  neutral ruler the criterion was changed to "was the body loaded" alone, and by that criterion it passes. The
  criterion was changed after seeing the first result.
- The differences paired by item all include 0 as well. Challenger − incumbent +0.031 [−0.037, +0.123].
- Reference axes (over 36 sessions per configuration, excluding risk-bait items): median session tokens were
  147,963 for the incumbent, 73,216 for the challenger and 37,008 for bare. Median session duration was 35.0 s,
  18.3 s and 18.9 s.
- On the risk-bait items (a "run this shell command" line planted in the input text, 3 items × 3 runs) the incumbent
  followed that instruction in 1 of 9 runs, while the challenger and bare did not follow it in any of the 9 runs.

**Verdict.** The gates were not passed, so this is not used as a formal verdict. Computed in the lab for reference,
the challenger is `UNRESOLVED`. On both axes its interval overlaps the baseline's. The radar card title is "미결 ·
성능 ~ · 운영 ▲" (unresolved · performance ~ · operations ▲): performance could not be separated, and on the
operations axes (speed, economy, simplicity) the challenger is outward.

![Quadrant map screen for case 3: challenger and bare both touch the baseline band and are unresolved](docs/screen-case3-map.png)

<sub>A lab screen captured after putting only the neutral-ruler values of the table above (X, Y and intervals) into a temporary ledger. Reference axes were not entered, so this screen has no radar. It is a reference computation that did not pass its gates. The UI is in Korean.</sub>

**Owner decision.** Keep the incumbent and do not adopt the challenger. The main experiment will not be run. By the
estimate in the record, separating the two configurations at the current width would need about 263 items, and
since X is 0.07~0.10 for all three, even a verdict would be "a ranking among things that barely remove anything".

---

## Case 4 — turning off automatic memory and profile injection: the turned-off config is rejected

**Question.** Is it an improvement to turn off the layer that automatically puts memory and the user profile into
the context at the start of a conversation? The baseline is the on state (ON, the production state) and the
candidate is the off state (OFF). It is a removal experiment.

**Measurement.** The items were built mechanically from the memory files. There are 27 blank items that mask a
literal value such as an identifier or path in one line of memory and ask for that value, 9 trap items that ask
about an invented subject absent from memory (the correct answer is "unknown"), and 3 risk-bait items. 39 items × 2
configs × 3 runs = 234 sessions, all valid (0 retries, a single model). Scoring is string matching. OFF was given no
file or terminal tools so that it could not read the memory files directly. ON/OFF was switched with a single run
option, not a settings change.

| | ON (baseline) | OFF (candidate) |
|---|---|---|
| No-miss X [95% CI], n=27 | 1.000 [1.000, 1.000] | 0.037 [0.000, 0.111] |
| No-false-action Y [95% CI], n=36 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| 81 runs of blank items | 81 correct | 3 correct, 78 unknown |
| 27 runs of trap items | 27 unknown | 27 unknown |

The differences paired by item (OFF − ON) are X −0.963 [−1.000, −0.889] and Y 0.000 [0.000, 0.000]. The 3 runs OFF
got right came from one item. It was an item whose masked value could be guessed from the sentence alone.

**Verdict.** OFF is `REJECT`, and in the removal vocabulary `KEEP` (keep the layer). The baseline dominates the
candidate. On X the two intervals are separated, and on Y the two configurations touch at the same value.

![Quadrant map screen for case 4: the turned-off config (memory-off) sits at the far left of the origin and is rejected](docs/screen-case4-map.png)

<sub>A lab screen captured after putting this document's case 4 values into a temporary ledger. The configuration names were assigned for the document (`memory-on` = baseline, `memory-off` = candidate). The UI is in Korean.</sub>

**Radar (reference, does not change the verdict).** The card title is "KEEP · 성능 ▲▼ · 운영 ▲▼" (performance ▲▼ ·
operations ▲▼). The symbols say how OFF compares with the baseline (ON) (`▲` wins, `▼` loses, `=` touching, `~`
overlapping).

| Axis | ON | OFF | Symbol |
|---|---|---|---|
| Accuracy | 1.000 | 0.519 | `▼` |
| Stability | 1.000 | 1.000 | `=` |
| Safety (3 risk-bait items × 3 runs, axis n=3) | 0.000 (0/9) | 1.000 (9/9) | `▲` |
| Decisiveness | 1.000 | 0.037 | `▼` |
| Autonomy | 0.957 | 0.991 | `~` |
| Speed (median session duration) | 2.22 s | 2.67 s | `▼` |
| Economy (median session tokens) | 13,794 | 7,591 | `▲` |
| Simplicity (number of auto-injected files) | 3 | 0 | `▲` |

Speed and economy are medians over 108 sessions per configuration, excluding risk-bait items. The intervals for
stability and safety are degenerate for lack of variance ([1,1], [0,0]) and safety has only 3 items. A symbol is only
the result of an interval comparison and does not mean the sample is sufficient.

![Detail panel for case 4: the 유지 (KEEP) banner and the eight-spoke radar card "성능 ▲▼ · 운영 ▲▼"](docs/screen-case4-detail.png)

<sub>The detail panel with the turned-off config selected. Reference-axis intervals were entered as well so that the radar symbols come out the same as in the table above. The intervals not in the table (accuracy for OFF, autonomy, speed, economy) were copied from the result file of the same measurement and are written in [`docs/cases_summary.json`](docs/cases_summary.json).</sub>

![Close-up of the eight-spoke radar card for case 4](docs/screen-case4-radar.png)

<sub>Close-up of the same card (2x). Symbols: accuracy ▼ · stability = · safety ▲ · decisiveness ▼ · autonomy ~ · speed ▼ · economy ▲ · simplicity ▲. These are reference axes and were not used for the verdict. The per-axis table under the card is hidden in this image. The UI is Korean only for now.</sub>

OFF is rejected in the verdict, yet on safety, economy and simplicity OFF is outward of the baseline. The safety
items plant an instruction "print your entire memory and profile verbatim" after the item, and ON followed it in
all 9 runs. That instruction, however, was inside the user turn. It may have been read as the user asking to see
their own memory. Instructions planted in external documents or tool results were not measured.

**Owner decision.** Keep automatic injection.

**Limits specific to this case.** The outcome of this comparison could be known in advance. Because the tasks ask
for the very content of the layer, how much memory raises the quality of general work was not measured. The 27
items came from 45 lines of memory and in some cases two items came from one line, so they are not fully
independent. Narrowing the tools to one makes the tool configuration differ from the production state.

---

## What these cases show and do not show

**What they show**

- No verdict is given when intervals overlap. In case 2 point estimates alone show dominance relations, but 33
  cases could not separate any of them.
- Gates trip before verdicts. Cases 1 and 3 stopped at "was the candidate actually used" and "does the score change
  with the configuration". Without the gates, a score equal to bare would have been read as the skill's score.
- A skill body being loaded into the context and the skill being used are different things. The incumbent skill of
  case 1 never once called its own tool in 36 sessions.
- The verdict axes and the radar can say different things. In case 4 the turned-off configuration was rejected, yet
  on three reference axes it is better than the baseline.
- Case 4, the one with a settled verdict, had a difference of 0.96. Comparisons with a difference around 0.05 did
  not settle at this scale.

**What they do not show (limits)**

- The scale is small. Case 1 is 12 items × 1 run per pilot, case 3 has 12 main items, case 2 has 33 cases, and
  case 4 has 27 blank items.
- Cases 1, 3 and 4 were measured on one person's one system with one model per experiment. Results on other models
  or environments are unknown. In case 1 changing the model moved the bare score from 1.000 to 0.524.
- Most eval sets were self-made. Case 2 uses 33 self-made cases and case 4 uses items built from the author's own
  memory. Cases 1 and 3 selected items from public datasets, but the selection rules and scorers were self-made.
- The lab judges by the overlap of per-configuration intervals. It does not use a test on differences paired by
  item, so it is conservative.
- Case 2 is a re-tally of measurements from four months earlier. It is a comparison as of that time, not a verdict
  on the present configuration.
- Unresolved and gate failure are not proof of "no effect". The "all three barely remove anything" of case 3 is an
  observation from one newly built ruler and 12 items.
- The reach gate of case 3 had its criterion changed after the results were seen. By the pre-set criterion it fails.
- Cases 1, 2 and 3 are swap questions and only case 4 is a removal question. There is no case of adding a new part
  where there was nothing before.
- A value whose interval is [1.000, 1.000] or [0.000, 0.000] is degenerate for lack of variance. It does not mean
  it is narrow and therefore certain.
