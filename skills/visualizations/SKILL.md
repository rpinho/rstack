---
name: visualizations
description: Starting point for any visual work. Use for "visualize this", "make a chart", "plot this", "draw a diagram", "build a dashboard" or "make this report easier to read". Picks the right form, the page layout and the checks, and uses house-style-charts for styling.
---

# Visualizations

One starting point for charts, diagrams, dashboards and visual reports.

## 1. Pick the form

Keep an existing page's story and layout unless asked to change them. If a format was requested, use it.

| Need | Use |
|---|---|
| One number, or two to four | A sentence or a small table |
| Comparable values in the same columns | A native table |
| A path, a drop, a recovery | A line chart |
| A comparison the eye should see | Bars, 36 at most |
| How a whole splits over time | A stacked share chart |
| Two measures that change a decision | A two-axis map |
| A test result with a tradeoff | The two-panel A/B layout |
| Several options scored on the same tests | A scorecard (section 4) |
| Steps or parts and how they connect | A simple diagram |
| The reader needs to explore | An interactive page with filters and drill-downs |

Style charts with `house-style-charts`. Don't add controls just because a web page allows them.

## 2. Lay out the page: simple first, detail later

1. **First screen, five seconds.** One plain headline, one short takeaway, three big numbers at most, and one main chart. No tables, paragraphs or methods here. If there is more below, link to it.
2. **Scroll, fifteen seconds.** Two to four cards that connect the headline to the evidence, in short sentences.
3. **Scroll further, everything.** Tables, downloads, tests, caveats and raw evidence, kept in full in tabs or collapsed sections.

Skip this for a single chart, a raw table or a small edit.

**Every heading gets a direct link.** Give each heading a stable lowercase id and a small `#` link that shows on hover, so people can share an exact section. Set `scroll-margin-top` so the jump isn't hidden under a fixed header.

**Page craft.** Body text 16px or larger, lines under 80 characters. Use the height of the screen on purpose. Avoid rows of identical rounded cards and decorative all-caps labels.

## 3. Show uncertainty honestly

- **Interval chart:** one shared scale per unit, one dashed "no difference" line, a line for the interval and a dot for the estimate. The "no difference" value is 0 for changes and correlations, 0.5 for AUC, and 1 for ratios (use a log scale).
- **Color shows the result:** green when the whole interval is on the good side, rust or crimson on the bad side, hollow gray when it crosses the line, amber when the sample is too small or the split looks wrong.
- **Never color a small sample green or red.** Mark it "too few" and give the count.
- **Don't let one wild row squash the rest.** Fit the scale to typical rows and mark the outlier with an edge arrow and its real numbers.
- **Every row shows** a plain name, its definition, the estimate, the interval and the count. Never write `p = 0.000`; write `p < 0.001`.
- **When testing whether a measure predicts something,** add two checks: one measure that should show nothing, and one that should go the other way. If they don't behave, don't trust the rest.
- **8 to 14 rows on view.** Put the full list in a collapsed section.
- **For a summary card,** add one line on what is safe to say and one on what to avoid saying.

## 4. Scorecards that compare several options

- **Top:** title, a one-line verdict with the reason, then a four-column strip: what version was tested, how pass and fail are decided, who or what was sampled, and what was left out.
- **Main table:** only fair, like-for-like comparisons. Highlight your main option's column and the best cell in each row. Show the count for each row.
- **Weak cells:** a small `?` that explains the cause. Position it against the window, so a scrolling table can't cut it off. It should close with Escape.
- **Below:** the full population, including the cases that got no score. The totals should add up.
- **One measure per view.** Never blend two measures into one score or one toggle.
- **Then:** ranked bars per test set, and a picker that compares any two options side by side.
- **Unfair test sets** (picked because something failed) go in a separate dashed box labeled "not head-to-head", with the reason.

## 5. Interactive pages

- Filters, labels and numbers have to agree at every step. A detail view adds up to its parent.
- Never invent missing values or detail rows.
- Steps between pages are not the same as one person's path through all of them. Say which one it is.
- Going back should restore the filters and the place on the page.
- On maps people discuss live, let them drag a dot to test a guess, show where it started, and offer a reset.

## 6. Check before sharing

1. Check every claim and number against its source before writing the title, and again on the final image.
2. Look at the real render at 1440x900 and at 390x844. Nothing should scroll sideways on a phone.
3. Read the titles, axes, labels, units, dates and footnotes together.
4. Click every control. Change a filter while a detail view is open. Recompute one total by hand.
5. Look at the exported image too. It can't carry drill-downs.
6. For image galleries, cut a tall page at blank space into images that are wider than tall.

Making a visual doesn't mean permission to post it. Say what was made, what was checked and what couldn't be checked.
