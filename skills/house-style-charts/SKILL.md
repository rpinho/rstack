---
name: house-style-charts
description: Make chart, plot and illustration images in a warm cream-paper editorial style. Use when a finding is a path, a comparison, a split or a tradeoff the eye should see. Check first whether a plain table says it better.
---

# House-style charts (warm cream-paper look)


A standalone, reusable chart-styling skill for clean editorial figures (time series, diagnostic comparisons, before/after splits, and shareable PNGs).

## First question: is this a table?

A handful of comparable values across the same columns is a job for a native Markdown table, not a chart image. Native tables can be copied, sorted, and read by screen readers; rasterized tables cannot.

Use a chart image for what a table flattens: a time series, a distribution, a recovery or dip, a path over hours or days, or a visual comparison the eye has to see before the numbers land. If the finding is a single count or rate, send text.

## Core philosophy

- **One finding per image**, asserted in the title, carried by the marks, defended in the footnote — so the image works standalone when pasted into chat or a doc with one lead sentence.
- **Form follows the finding. Time series are first-class.** A path over hours or days is a line (or a few lines). Do not flatten a path into a KPI card row. Numbers sit *on* the series (last point, peak, called-out hour); they do not replace the curve. A three-number KPI strip is only for a single-cut comparison with no path to show.

## Anatomy (top to bottom)

1. **Kicker** — small caps, letter-spaced (~0.12em), 14–15px bold, muted green `#2E5E3F` (or warm gray `#8a8577` for neutral sections).
2. **Title** — Georgia serif, 40–48px, bold, ink (`#1c1c28`). Written as a **complete sentence with a period** carrying the finding, never a topic label ("The new route cut the drive." not "Route comparison results").
3. **Subtitle** — system sans, 16–18px, muted gray (`#6b675c` / `#8a8577`). Plain metric definition including rate denominator, grain, time window, and scope. Keep lines short.
4. **The chart** — few marks, thick rounded bars or crisp lines, generous whitespace. Place data numbers directly on the marks in Georgia bold serif (24–56px, colored to match their series), never in a separate table or distant legend.
5. **Footnote** — sans 13–14px muted gray, 1–5 lines of receipts: exact measure definitions in plain words, sample sizes (`n`), windows, exclusions, and caveats. Clauses separated by middle dot (`·`), never em dashes.

## Warm-paper palette

| Role | Hex | Usage |
|---|---|---|
| Canvas background | `#FBF7EF` (alt `#F5F1E8`) | Draw directly on warm paper; avoid heavy boxed cards around every subplot |
| Tracks / unfilled | `#EAE1CF` – `#EDE5D4` | Progress tracks, subtle bar backgrounds |
| Axis hairlines & rules | `#E5DFD3` / `#EDE5D4` | Header rule, light gridlines |
| Primary ink & text | `#1c1c28` | Titles, primary series, key labels |
| Rust / orange | `#C2542C` | Deltas, "before", regressions, warning accent strips |
| Editorial green | `#2f6f4f` (kicker `#2E5E3F`) | Improvements, "after", highlighted entity, takeaway strips |
| Gold / tan | `#C4A35A` | Secondary series, reference / parity lines |
| Steel blue | `#4A6A85` | Secondary / split category series, cutoff markers |
| Muted label gray | `#8a8577` (body sub `#6b675c`) | Axis labels, subtitles, footnotes |
| Window tint (before) | `#EFEBE1` | Shaded baseline comparison band |
| Window tint (after) | `#E7EFE9` | Shaded post-change comparison band |

**Color discipline:** Use **1 hero color + ink + track** per chart. Extra reference series go thin and tan (`#C4A35A`).

## Typography

- **Serif:** `Georgia` — titles and **all data numbers**.
- **Sans:** `-apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif` — kickers, subtitles, axis labels, annotations, footnotes.
- Never use monospace or a third typeface.
- Axes themselves should be near-invisible; let the marks and direct labels carry the eye.

## High-craft composition patterns

1. **Draw directly on warm paper before reaching for boxes.** Skip heavy white card borders around subplots. Use one hairline rule (`#E5DFD3`) under the header and an optional thin vertical divider between panels; reserve bordered cards for distinct A/B scorecards.
2. **Pair cause and effect (or symptom and proof) in two linked panels.**
   - *Stacked panels sharing one x-axis* when an upstream change drives a downstream metric — run the same dashed vertical change marker straight through both panels.
   - *Side-by-side panels* for rate vs volume, or timeline vs distribution proof.
3. **Shade matched before/after comparison windows.** Highlight equal pre/post spans with `#EFEBE1` (before) and `#E7EFE9` (after), with one large Georgia serif figure centered in each band and the delta directly underneath (e.g. `-12 min (-30%)`).
4. **Add a bold inline `Why:` line under the subtitle** when the mechanism is known (one crisp sans line in `#2f6f4f` above the plot).
5. **Stack direct endpoint callouts instead of legends.** At the right end of each line, stack the big Georgia serif number above the colored series name and key detail so the reader never bounces to a legend box.
6. **Anchor caveats and takeaways with left-bordered strips.** Use a 3–4px left accent bar on a softly tinted strip along the bottom (`#C2542C` for caveats/bugs, `#4A6A85` for cutoffs, `#2f6f4f` for `Bottom line:`).
7. **State small `n` plainly** in the subtitle or footnote (e.g. "timed by hand, n=1").

## Judgment rules

- Annotate the takeaway directly ON the chart; never force the reader to subtract two bars mentally.
- Keep controls and caveats visible but subordinate (muted gray or thin tan).
- No em dashes in prose lines; use `·` between footnote clauses.
- Every number on the image must match any accompanying prose exactly.

## Production recipe (self-contained HTML + inline SVG → 2x PNG)

Author a self-contained HTML file with one inline `<svg>` (no external fonts, scripts, or network assets), then rasterize at 2x scale using headless Chrome:

```bash
CHART_HTML="$(mktemp "${TMPDIR:-/tmp}/chart.XXXXXX").html"
# write self-contained HTML with inline SVG to "$CHART_HTML"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless=new --disable-gpu --force-device-scale-factor=2 \
  --window-size=1360,820 --screenshot=out.png "file://$CHART_HTML"
```

### Fit budget on a 1360px canvas
Because SVG `<text>` does not auto-wrap:
- A 44px Georgia bold title line holds roughly **54 characters** before clipping the right edge. Break longer titles into two short lines.
- A 17px sans subtitle line holds roughly **140 characters**; wrap onto a second or third line when needed.
- Always open and visually inspect the rendered PNG (especially the right margin and endpoint label spacing) before using it.

## Chart density limit

- **At most 36 bars (or paired bar-and-dot marks) and one family of measures per image.** Over that, make two or more images.
- Two linked panels are still fine when they share one finding and have few marks (cause and effect, or rate next to volume).
- Open every image at the size people will read it. Look for clear space between groups, no overlapping labels and no text cut off at the right edge. If it feels tight under 36 bars, widen the margins or split it anyway.

## Coloring named things

- When a chart compares named brands, products or teams, give each one a fixed color and use it everywhere, value labels included. Don't reuse the "good" green or the "bad" rust for a named thing.
- Merge the long tail into one muted "Other".
- Never recolor a logo or put it on a colored chip. If it isn't readable at that size, use a colored dot and the name.

## Two-panel A/B result

Use it when a test result needs both a full scorecard and a view of two things that pull against each other, such as speed and reliability. For two to four numbers, use a table. For a change over days, use a line with a marker.

**Header.** The title names the main win and any loss in the same sentence. Never leave a loss for the footnote. The subtitle gives sample size, split, dates and the interval used.

**Left panel: scorecard with intervals.** Four columns:

| Column | What goes in it |
|---|---|
| Measure | Bold name, with its definition in small gray text below |
| Before to after | Both raw values, the second one colored by outcome |
| Change | A dot with a horizontal interval line, on a shared scale with one dotted zero line |
| Change and interval | The change in bold serif, the interval in small gray text |

- Win: `#2f6f4f`. Loss: `#C2542C`, with a light warm row tint `#FBF0EB`. Unclear: hollow gray dot, `#8a8577`.
- The main measure's row gets a light green tint `#EEF5F0` and a 3px green bar on its left.
- Every row on the same scale uses the same unit. Color means good or bad, not up or down: a rise in errors sits to the right of zero and is rust.

**Right panel: tradeoff map.** One arrow per group, from an open circle (before) to a filled dot (after). Shade the corner where both things improve and label it. Put the key above the plot, not inside it, and label each arrow directly.

**Below.** Two tinted cards: how the breakdowns moved, and what got worse with exact counts. Then a two-line footnote: group sizes, definitions and the cutoff time.

## Stacked share over time

Use it when the finding is how a whole splits into parts and whether that split holds. If only the latest split matters, use a table. If one part is the story, draw that part as a line.

- Largest or most central part at the bottom, so it sits on a flat base.
- Color order: `#2f6f4f`, `#4A6A85`, `#C2542C`, `#C4A35A`. Eight parts at most; merge the smallest first.
- "Other" goes on top in `#EAE1CF`, however big it is.
- Gold is too light for text: label gold bands in `#9a742c` and the leftover band in `#6b675c`.
- Put each part's recent share in a column on the right, weighted by size, not a plain average. The shares should add up to 100, give or take one.
- A spike near the end usually has a cause. Say it in the footnote.

## Two-axis maps

Use one when two measures together change a decision. With fewer than four points, try a table first.

| Map | Axes | Good for |
|---|---|---|
| Four quadrants | Two measures with dashed cut lines | Comparing options on size and quality |
| Diagonal | Same unit on both, dashed equal line | Share of value against share of problems |
| Opportunity | Effort against return, with a vertical range line for doubt | Choosing what to do next |
| Fix first | How bad against how much is at stake, one green corner | Ranking what to fix |

- Four signals per mark at most: across, up, size, and color or shape.
- Tint only the corner that calls for action. Keep the others neutral.
- Zero and negative values can't go on a log scale. Filter them and say so, or use a normal scale.
- On a fix-first map, put the bottleneck under the name in small italics ("fix: slow start").
- If people need a strict order, add the same data as a ranked list below.

## Other looks, same anatomy

Pick one per page and don't mix them.
- **Paper:** the default above.
- **Sage, for flow diagrams:** the same colors drawn as see-through bands. Main flow green at 43%, other named flows amber `#9a742c` at 23%, leftovers gray at 12%.
- **White:** for public posts where cream clashes with the page. White background, one accent color plus green.
