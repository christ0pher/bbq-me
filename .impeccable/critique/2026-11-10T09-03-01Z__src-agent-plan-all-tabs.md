---
target: all tabs
total_score: 27
p0_count: 0
p1_count: 4
timestamp: 2026-11-10T09-03-01Z
slug: src-bbq-me-all-tabs
---
# Critique: bbq-me web UI (all tabs), pass 2, 2026-11-10

Score 27/40 (was 21). Visibility 3 · Real world 3 · Control 3 · Consistency 2 · Error prevention 3 · Recognition 2 · Flexibility 3 · Minimalism 3 · Recovery 3 · Help 2.

Verdict: not slop; restrained palette, one typeface. Execution is the weakest surface (diff colours, 13px Menlo diffs).

Detector (browser, 30 screens, before → now): line-length 34→0, overused/single font 30→0, ai-color-palette 42→0, cramped-padding 84→50, text-overflow 24→14, layout-transition 102→72 (daisyUI collapse), nested-cards 54→60. New false positives: border-accent-on-rounded (daisyUI kbd), Mermaid low-contrast (detector cannot read SVG foreignObject backgrounds).

## P1
1. Diff colours drift to blue/cyan: color-mix in oklch interpolates hue toward base-100 (hue 255). Use oklab/srgb.
2. Diffs (13px Menlo, 10px tags) and Mermaid (13px, ~8px on phones) ignore the reading size and the A/A/A switch.
3. Question numbers shift silently when a follow-up is inserted before the current question; no announcement; follow-ups behind the user only reached on wrap.
4. Plan step summaries truncated to one line; no "expand all"; inline code loses styling when collapsed.

## P2
5. File-impact chips N4/M1 (10px) plus legend; inconsistent with words in the Impact tab.
6. Dependency graph duplicates linear chains; "after 2, 3" bare numbers; two legends.
7. Too many controls on an open question (agent-decides checkbox vs "Send the recommendation").
8. Global Enter sends from anywhere; no prev/next keys; no shortcut sheet.
9. Tabs: bold current phase competes with the selected tab.
10. Execution progress counts skipped as finished ("2 of 4"); line-through also strikes the status word.
11. Comments: internal key labels ("Step cli-due"), labels not links, no count on the tab.
12. Phone: accept-all label overflows, no text-size switch, comment icons wrap, Approve on its own row.

## P3
13. Nested cards (grill question > choice cards; execution commit > diff > comment).
14. Repeated hint copy (per commit, always visible).
15. Mermaid shadows still render; skipped node below 3:1.
16. Session id at /60 below AA.
17. .arrive fades whole regions on first load.
18. Plan tab signals "waiting" three times.
