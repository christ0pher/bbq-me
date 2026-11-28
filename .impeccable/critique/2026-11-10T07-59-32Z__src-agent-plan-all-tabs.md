---
target: all tabs
total_score: 21
p0_count: 0
p1_count: 8
timestamp: 2026-11-10T07-59-32Z
slug: src-bbq-me-all-tabs
---
# Critique: bbq-me web UI (all tabs), 2026-11-10

Score 21/40 (Acceptable). Visibility 2 · Real world 3 · Control 2 · Consistency 2 · Error prevention 3 · Recognition 2 · Flexibility 1 · Minimalism 2 · Recovery 2 · Help 2.

Verdict: not AI slop, but reads as a stock daisyUI kit (corporate/business themes, badge soup, emoji icons, radius differs per theme). One ban: side-stripe on agent replies (feedback/thread.html).

Detector (browser, 26 screens): real hits are nested cards (grill questions, execution commits), ~99ch meta lines in the session list, and a single default font. False positives: layout-transition (daisyUI collapse internals), cramped-padding (daisyUI btn uses height), gradient-text/theater on body (stylesheet-wide), ai-color-palette (vendored highlight.js github-dark), text-overflow (intentional truncate).

## P1
1. Mermaid renders empty in hidden tabs (plan approved, execute phase); no re-render on OS theme change.
2. Dark mode diffs: invert filter + github-dark hljs give white blocks.
3. Grill code blocks: heavy black frame (prose pre + light hljs); overflow on phone.
4. No keyboard reordering of plan steps.
5. Approval underweighted (btn-sm), unconfirmed, no lock-in state.
6. No glanceable "waiting for you" state (tabs, list, title).
7. Contrast: risk:medium soft badge, xs/opacity-60 hints, soft error alert.
8. Stepper duplicates and contradicts tabs; header 3 lines on phone (full repo path, id).

## P2
9. Badge soup on plan step rows; "1 files" plurals.
10. Internal keys leak ("moved cli-due").
11. Grill: textarea + "You decide" always shown; "Accept all" far from Send; black number badges; raw backticks in titles.
12. Nested cards (grill, ADR, execution).
13. ADR h1 louder than page h1; full-width prose.
14. Execution: status encoded 3x; comment button on every step; "Now" chip looks like an input.
15. Side-by-side diffs waste half the width for added files; unusable on phone.
16. Files overview colour-only chips.
17. Phase badge colours misused (plan = warning yellow).
18. Modal comments (kept for now).
19. Reduced motion not honoured.

## P3
Emoji icons; header prefs chrome; sessions list copy/empty state; saved-comment copy; revision select ✓; theme radius.
