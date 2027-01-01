# Learn More Words

A power-prompting dictionary with 75 terms for builders who work with agents.

A chart can look crowded for two different reasons. If six lines cross, ask for **small multiples**. If the reader has to hunt for the result, ask for **visual hierarchy**. The term tells the agent what to change. A check tells it when to stop.

Find the symptom in the middle column. Pair the term on the left with the instruction on the right. Add your own data, limits, and acceptance test.

> Turn the six lines into small multiples. Use one panel per region and the same axes throughout. At phone width, make the peaks comparable without a separate legend.

Jump to [Video](#video) · [UI and charts](#ui) · [Statistics](#statistics) · [AI evaluation](#evaluation) · [Agent systems](#systems) · [Editorial and outreach](#editorial)

<a id="video"></a>

## 1. Video, Motion & Visual Storytelling

| Pro Term | Plain-English / Roundabout Description | What It Unlocks When Prompting an Agent |
| --- | --- | --- |
| **Cold open** | The best moment comes after eight seconds of introductions. | Open on the bridge flexing under load. Put the title after the first bend. |
| **Pattern interrupt** | The viewer has seen the same shot long enough to stop noticing changes. | At the first reversal, freeze the frame, mark the turning point, then resume at normal speed. |
| **Kinetic typography** | The movement of the words should help explain their meaning. | Compress the letter spacing as the gap narrows. Hold the final phrase still long enough to read. |
| **Semantic zoom** | Each step closer should reveal a new level of detail. | Replace regional totals with station counts, then individual readings. Keep the selected station centered. |
| **Powers-of-ten zoom** | I want the audience to feel how far apart these sizes are. | Widen the field of view tenfold at each beat. Update the scale bar and keep one landmark fixed. |
| **Split screen** | I keep rewinding to compare the two attempts. | Align both clips on first contact, match their scales, and label each side throughout playback. |
| **B-roll** | The narrator describes a process while we stare at a talking head. | Cut to verified footage of each step as it is named. Flag any step without a matching shot. |
| **Lower third** | Viewers need a short label without losing sight of the action. | Put the test condition and units in the lower part of the frame. Fade them after the setup. |
| **Safe zone** | The caption looks fine in the editor, then the player controls cover it. | Preview the final crop with the target player's controls visible. Keep essential text inside the unobstructed area. |
| **Color grading** | The shots should feel like one warm editorial sequence. | Match exposure and white balance first. Warm the midtones gently and check that neutral labels stay neutral. |
| **Narration pace** | The voice sounds rushed even though the script fits the runtime. | Measure words per minute by scene. Trim the densest sentence and leave a beat after the key number. |
| **Ambient bed** | The room goes unnaturally silent between lines. | Lay continuous room tone under the edit. Check the joins on headphones and speech clarity on a phone. |
| **Stinger** | I need a brief sound to mark the reveal. | Place one short audio accent on the reveal frame. Let it decay before the next spoken word. |
| **Perceptual hash** | Two exports look identical even though their files differ. | Compare hashes of corresponding frames and review close matches side by side. A fresh encode can preserve visual similarity. |

<a id="ui"></a>

## 2. UI, Web & Data Visualization

| Pro Term | Plain-English / Roundabout Description | What It Unlocks When Prompting an Agent |
| --- | --- | --- |
| **Information architecture** | Readers can't guess where to download the data or check the rules. | Group pages by task. Test whether a newcomer can find the data download and the scoring rules from the home page. |
| **Inverted pyramid** | Readers have to work through the history of the project to find the answer. | Start each tab with its finding, follow with the strongest evidence, then give the method and background. |
| **Above the fold** | I want the result visible the moment the page opens. | Show the finding, unit, and time window before the first scroll. Check both short phone and laptop viewports. |
| **Visual hierarchy** | The badge, title, and number all compete for attention. | Make the result the strongest element, the comparator second, and the source third. Check the reading order at thumbnail size. |
| **KPI hero card** | One key performance indicator should anchor the page. | Show completion rate, completed and eligible counts, and the change in percentage points since last week. |
| **Bento grid** | The overview needs a few tiles of different sizes that still line up. | Give the main trend two columns. Align the smaller breakdowns to the same grid and keep their gutters equal. |
| **Responsive stacking** | The desktop comparison turns into tiny columns on a phone. | Stack cards in reading order when their labels stop fitting. Test at 320 pixels wide and at 200% text size. |
| **Progressive disclosure** | Experts need the scoring details, but the first screen is packed. | Keep the result and its main limitation visible. Put the full rubric behind a keyboard-accessible disclosure button. |
| **Scrollytelling** | I want the chart to explain itself as the reader moves down the page. | Pin one plot and reveal one comparison per paragraph. Provide a static version for readers who prefer reduced motion. |
| **Small multiples** | The lines cross so often that I keep losing my group. | Draw one panel per group with shared scales, the same time window, and a direct label on each panel. |
| **Waffle chart** | I want readers to see what a percentage means out of a hundred. | Fill one square per percentage point in a 10 by 10 grid. Print the exact share and original counts beside it. |
| **Error bars** | The dots look equally precise even though some groups have very little data. | Draw intervals around the estimates. State what the bars represent, how you computed them, and the sample size for each group. |
| **Sparkline** | I need a tiny history next to each current value in a table. | Add a 12-week line to each row. Preserve gaps for missing weeks and use a common scale when comparing magnitudes. |
| **Radar chart** | Two systems tie overall, but their strengths differ by task. | Plot a few distinct skills on fixed, consistently oriented axes. Check for redundant skills and show exact scores alongside. Avoid ranking by polygon area. |

<a id="statistics"></a>

## 3. Statistics, Meta-Science & Hidden-Rate Estimation

| Pro Term | Plain-English / Roundabout Description | What It Unlocks When Prompting an Agent |
| --- | --- | --- |
| **Dark figure** | The incident log only includes problems somebody noticed and reported. | Define which incidents count. Separate recorded cases from an estimated unseen range and explain what supports that range. |
| **Capture-recapture** | Two teams found overlapping sets of defects. How many might both have missed? | Match records in one closed window. Check list dependence and unequal detection chances before estimating the unseen count. |
| **Detection-controlled estimation (DCE)** | Reports rose after inspections doubled. Did failures rise too? | Model occurrence and detection given occurrence separately. Identify what evidence distinguishes them. If the data can't, show scenarios. |
| **Multilevel regression and poststratification (MRP)** | Our survey overrepresents large teams, and some smaller groups barely replied. | Fit a multilevel model, predict each group, then weight predictions by target population counts. Flag groups with little support. |
| **Base-rate neglect** | A detector catches most defects, so I assume most alerts are real. | Build a table of true and false alerts per 10,000 checks using prevalence, sensitivity, and specificity. |
| **Denominator neglect** | The busiest site has the most failures. Is it also the least reliable? | Compare failures per thousand requests over the same period. Show counts and exposure beside each rate. |
| **Selection bias** | We asked only people who finished the tutorial what made it difficult. | Map who entered the sample and who dropped out. Show how plausible answers from nonfinishers would change the conclusion. |
| **Leave-one-out sensitivity** | I suspect a single large study carries the whole result. | Refit once per omitted study. Report the largest shift and any change in the conclusion. Keep the full analysis visible. |
| **Random-effects meta-analysis** | Several studies measure the same outcome, but the true effect may differ by setting. | Harmonize effect scales, justify pooling, and report the estimated mean effect and between-study variance. |
| **Heterogeneity (I²)** | How much of the variation across study estimates exceeds what sampling error would explain? | Estimate the proportion attributable to heterogeneity. Report its uncertainty and give the spread of effects in meaningful units too. |
| **Confidence interval** | How precisely have we estimated the average effect? | Give a 95% interval for the mean effect. Name the method and account for repeated observations from the same unit. |
| **Prediction interval** | How different could the effect be at the next comparable site? | Estimate a range for the true effect in a new setting. Show it beside the interval for the mean and flag sparse evidence. |
| **Stock vs. flow** | The backlog grew even though the team closed more tickets this week. | Reconcile the opening backlog plus arrivals minus closures with the ending backlog. Account for reopened tickets. |
| **Confounding** | The teams using the new tool also had more experience before rollout. | Sketch how experience affects both adoption and results. State which pre-rollout variables you would adjust for and why. |
| **Exchangeability** | Would these groups have had comparable outcomes under the same treatment? | State what must be true after adjustment for a causal comparison. List plausible unmeasured differences that could break it. |
| **Randomized response** | Respondents may hide a sensitive answer if someone can tie it to them. | Specify a private random draw and response rule. Derive the aggregate estimate and its uncertainty without inferring individual answers. |

For method details, see the [two-list assumptions](https://stacks.cdc.gov/view/cdc/104533/cdc_104533_DS1.pdf#page=116), [poststratification examples](https://mc-stan.org/docs/stan-users-guide/regression-and-poststratification.html), and [guide to pooling studies and interpreting intervals](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10).

<a id="evaluation"></a>

## 4. AI Benchmarking & Evaluation

| Pro Term | Plain-English / Roundabout Description | What It Unlocks When Prompting an Agent |
| --- | --- | --- |
| **Ceiling effect** | Nearly every system gets full marks, so the test struggles to separate them. | Inspect item pass rates on development data. Pilot harder tasks and freeze the next test before collecting scores. |
| **Canary model** | I want a cheap way to notice when the benchmark might be broken. | Include a known baseline. If its behavior changes sharply, inspect inputs, scoring, and routing before interpreting the rankings. |
| **Blinded evaluation** | A familiar model label might sway the judge. | Strip provider identifiers, assign random labels, vary answer order, and lock scores before revealing identities. |
| **Unblinded control** | How much does seeing a model name change the score? | Randomly assign independent reviewers to labeled or masked versions of the same answers. Compare scores for each answer across conditions. |
| **Execution-based grading** | A solution can sound convincing and still fail when run. | Run fixed tests in an isolated environment. Record each pass or failure and list infrastructure errors separately. |
| **Prompt leakage** | The task gives away a shortcut to the expected answer. | Inspect examples, filenames, and starter code for answer clues. Check that an empty submission earns no credit. |
| **Test contamination** | The model might have encountered these exact problems during training. | Check for overlap with accessible training material and test fresh variants. Report what you could check and what remains unknown. |
| **Abstention** | The system can decline to predict when it is unsure. | Vary the threshold and report both coverage and accuracy on answered items. Keep timeouts in a separate count. |
| **Calibration** | When the system says 80% confident, how often is it right? | Group held-out predictions by confidence. Plot observed success against predicted probability and include bin sizes. |
| **False-refusal rate** | A model declines harmless tasks it should have attempted. | Divide unwarranted refusals by eligible benign requests with valid responses. Show counts, missing calls, and accuracy on attempts separately. |
| **Partial pooling** | A perfect score on two examples beats a strong score on hundreds. | Fit a hierarchical model across comparable groups. Show raw and shrunken estimates, sample sizes, and intervals side by side. |
| **Jagged frontier** | The same model can solve a demanding task and fail a nearby, simpler one. | Test matched task variants that change one skill at a time. Map where performance drops and score writing style separately. |

<a id="systems"></a>

## 5. Agent Harness & Systems Architecture

| Pro Term | Plain-English / Roundabout Description | What It Unlocks When Prompting an Agent |
| --- | --- | --- |
| **Single source of truth** | The chart, download, and summary show three values for the same result. | Generate every view from one versioned dataset. Compare IDs, values, units, and rounding across the outputs. |
| **Shift-left enforcement** | A cheap input check would have saved an overnight run. | Validate schemas, required fields, and file references before scheduling workers. Name the offending field in each diagnostic. |
| **Fail-closed gate** | If the system cannot verify approval, it must keep the draft local. | Test missing, expired, and unreadable approval records. Verify that none can trigger a send and that the draft remains editable. |
| **Graceful degradation** | An optional scoring service went offline and stalled the entire workflow. | Continue local checks, mark the remote score unavailable, and preserve every required approval check. |
| **Three-tier intelligence ladder** | Some questions need a rule, others a probability, and a few need investigation. | Follow [rstack's three tiers](THREE_TIER_INTELLIGENCE.md). Run local checks, use optional probability estimates to prioritize review, and investigate disputed claims in depth. |
| **Prefill-only scoring** | I need an estimate for a fixed choice without generating a written answer. | On a supported endpoint, request scores with zero generated tokens. Measure input cost and check calibration against labeled examples. |
| **Throughput vs. WIP** | The queue is full and workers are busy. How much actually ships? | Count completed deliverables per week and work in progress at week's end. Define completion once and exclude retries from the total. |
| **Idempotency** | A background worker restarted and processed the same job twice. | Give each logical job a stable key. Replay it after a simulated crash and verify that only one result becomes visible. |
| **Preemption** | An urgent job needs a worker that is busy on a long, lower-priority task. | Checkpoint the running task, free its worker, and resume it after the urgent job. Verify that no completed step repeats. |
| **Egress gate** | A public export could carry private material embedded in the build. | Scan the exact export, inspect metadata and embedded files, and hold the release for review if anything sensitive remains. |

<a id="editorial"></a>

## 6. Editorial, Outreach & GTM

| Pro Term | Plain-English / Roundabout Description | What It Unlocks When Prompting an Agent |
| --- | --- | --- |
| **Burying the lede** | The most newsworthy sentence is halfway down the draft. | Move the finding and its essential qualifier into the opening line. Put the project history later. |
| **Nut graf** | The opening caught my attention. What's at stake for the reader? | Follow the hook with two sentences identifying who is affected, what changed, and which decision it could alter. |
| **And, But, Therefore (ABT)** | The facts are in order, but the story has no turning point. | Connect the setup to a complication, then show what follows. Check that the evidence supports the final inference. |
| **Right of reply** | The subject of a critical report hasn't had a chance to respond. | Draft the specific finding, supporting evidence, and a fair response window. Hold for outreach approval and represent any response accurately. |
| **Register mirroring** | The reply sounds like a press release in a casual technical conversation. | Match the recipient's formality, technical depth, and paragraph length. Answer their question in the first sentence. |
| **Reciprocity** | We're asking for someone else's time. What would be useful to them? | Include a reproducible example they can use immediately. Make the request specific, optional, and easy to answer. |
| **Zombie citation** | Several articles repeat the same claim, but the original evidence may have been corrected or withdrawn. | Trace the claim to its primary source, check corrections and retractions, and replace unsupported wording. |
| **Staggered scheduling** | Two batches look fine separately but would contact the same audience at once. | Merge the proposed schedules, deduplicate recipients, and preview conflicts across time zones before requesting approval. |
| **Visibility audit** | A post got fewer views than usual. Is it actually hidden? | Check public visibility, account notices, and comparable posts over equal windows. Treat a suspected shadow ban or duplicate filter as a hypothesis. |

## Put two terms to work

- Pair **blinded evaluation** with an **unblinded control**. Keep the answers fixed. Change only whether reviewers see the label. Report the score difference and its uncertainty.
- Use **stock vs. flow** to design a **KPI hero card**. Show today's open backlog alongside weekly arrivals and closures. Check that the numbers reconcile.
- Follow a **cold open** with a **nut graf**. Start with the surprising frame. Use the next two sentences to explain who needs the result and what they can do with it.
