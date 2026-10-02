---
version: 1
slug: "frontend-src-app-bandeja-page-tsx"
primary_target: "frontend/src/app/bandeja/page.tsx"
related_targets: ["frontend/src/app/bitacora/page.tsx"]
---

## Scope and mode

Decision inbox (Bandeja) with alert detail and audit log (Bitácora) of Centinela. Mode: Operate. Users: general manager scanning money at risk; process leads deciding their area's alerts; jury watching on a projector.

## Direction contract

THESIS: Every alert is a committee case file. The inbox is a drawer of case tabs ranked by pesos at risk; the open file is a memo whose every figure carries an exhibit letter (A, B, C) that opens the recorded query behind it. It refuses the KPI-tiles-plus-table admin dashboard.

OWN-WORLD: White paper on a cool light-gray desk (#EEF0F2). Ink #1A1A1A. Kraft #D8C39A only as the folder-tab edge and exhibit tab. Stamp violet #5B2A86 for the approval stamp and primary action; reject stamp red #A4161A. Chart ink #6E44A5. Source Sans 3 for all reading and figures (tabular numerals); Courier Prime only for typed file numbers, exhibit labels and query ids. One radius: 2px. Hairline rules, no card shadows except the open file sheet (one soft offset shadow).

STORY: The manager sees the money at risk today and the ranked files; opens the top one, reads one sentence, checks the exhibit behind each figure, and stamps a decision that lands in the log.

FIRST VIEWPORT: Top band: wordmark, simulated cut-off date as a form field, "Avanzar un día", total at risk. Left 380px: case tabs (typed No., title, pesos at risk large, severity as a boxed word, state). Right: the open memo sheet (No. and subject, 1-sentence summary at 28px, figures with exhibit markers, exhibits, decision block with the stamp at the bottom).

FORM: Expediente de comité, position 1 on my ordered list (chosen as IMPECCABLE’S PICK over the roll), seed key c87c00d9. Signature interaction: the stamp press — on approve/reject the stamp drops onto the memo (scale 1.12 to 1, 200ms ease-out, -3deg), and the case tab updates its state in place.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Constraints

Severity never by color alone (boxed word plus weight). Keyboard operable, visible focus in stamp violet. Mobile: tabs list first, file opens as its own page. UI copy in Spanish (Colombia), pesos with thousands separators. Sample data is real query output from the kit, labeled as sample.
