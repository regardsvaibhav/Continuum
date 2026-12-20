# Thirty-Two   /   Private operator sheet

**Keep this sheet, the raw browser recordings and all sign-in details out of the public export.** The public handoff is `Continuum-Film.zip`. It contains the timed script, spoken copy, score, captions and an offline cuebook with embedded music. Open `Cuebook.html` in Chrome. Press Space to rehearse. Select a sentence to play from that point. Use ← and → to move between chapters.

## Give the recording agent this assignment

> Produce a three-minute Continuum India launch film using the supplied Script.md, score and captions. Run the Playwright recorder in this repository. Use the AWS workspace for the map, graph, agent and saved Chronos-3 comparison. Use the disposable local ledger for role handoffs. Keep all account menus, identities, credentials and source IDs outside the final crop. Record genuine UI, then cut for pace. Use the words DIGITAL TWIN · INDIA on data shots. Don’t present this as an observed event, an autonomous dispatch or an achieved patient outcome. Preserve the distinction between the supply delay, demand outlook and insulin incident. Compare the visible numbers with the continuity sheet below. Flag mismatches and use the alternate copy provided. Deliver a 4,320-frame master, clean instrumental, narration and SRT. Keep raw files private. Do not publish.

## Access

- Sign in at [Continuum India on AWS](https://d13hnuwq6v4r9u.cloudfront.net/). Use **continuum.planner** with the planner password supplied separately by the owner. The scoped role is national planner. Administration access is unnecessary.
- The launcher accepts an interactive hidden password prompt or the process secret `CONTINUUM_PASSWORD` from the agent’s secret store. Keep the value out of scripts, arguments, prompts, chat transcripts, filenames, captures and version control. There is no persistent browser profile or saved login file. Keep the same tab throughout.
- The recorder signs in using `input[name=username]`, `input[name=password]` and the exact **Sign in** button. It waits for the **India supply map** group, **Plan relief transfers** and web fonts before filming. It closes the context after filming. If asked to change a password or confirm identity, stop before capture and return control to the account holder.
- The local sequence uses a loopback-only server and fresh temporary ledger. It never takes the cloud password. Role switching is confined to that sequence. No AWS draft, permission change, purchase, shipment, recall, publication or new forecast job is needed.

## Run from the repository root in PowerShell

Use the existing Chrome installation, Node, Python and project dependencies. If needed, install dependencies with `npm --prefix frontend ci`, build with `npm --prefix frontend run build`, and install the recorder binary with `node frontend/node_modules/playwright-core/cli.js install ffmpeg`. The project’s backend virtual environment is used automatically when present.

```powershell
python docs/film/record.py --aws
python docs/film/record.py --local
```

Add `--stills` for PNGs only. To include fresh GLM 5 responses in the AWS pass, use `python docs/film/record.py --aws --ask` in place of the first command. This sends two questions, uses Bedrock and can add audit events. Obtain the owner's agreement for those calls. The default AWS pass reopens the existing comparison without invoking the model. The local planning trace shows the tool path but does not establish cloud model use.

Each pass writes private 1920 × 1080 PNGs, separate WebM takes and `takes.json` under `infra/build/film/<source>-<timestamp>/`. Clip durations include network and reading time. Conform by cutting on the specified actions, extending static frames when needed. Use a still with a two-percent push when a screen needs a longer hold. The recorder gathers material, not a finished timeline. The additional close-ups below can also be filmed manually in the same order.

## Continuity lock

Begin in **Odisha → Puri → Puri · Referral Hospital 01 → Amoxicillin 500 mg capsule**. Keys are `21`, `369`, `FAC-369-001`, `AMX500`. The starting inventory date is 18 December 2026. Deep links restore facility and product. A fresh navigation resets the delay, thread and selected comparison. For continuity, use the left rail after the initial load. The recording order differs from the final edit.

| Film time | View and take | What the operator does | What the viewer sees |
|---|---|---|---|
| 00:00–00:10 | Original title | Draw 32 vector capsule outlines in four rows of eight. Rotate each −30°. Place the facility ring in the same spot as the upper-right capsule. | A question without an answer. Only the number 32. |
| 00:10–00:24 | [[Network]] · 01 | Hold India for four seconds. Toggle **Map layers → Disruptions** off and back on. Close layers. Select **Districts**, **Facilities**, **India**. For inserts, use **Pause flow animation**, **Zoom in**, **Fit map**, then resume. | Moving lane directions, eight regional depots, national coverage, then the selected state. Use the directional flow as a network graphic. Do not label it vehicle tracking. |
| 00:24–00:30 | [[Network]] · 02 | Pick **Odisha coastal cyclone → View affected facility**. Additional inserts can use **Supply lanes**, **Inbound** and the event feed. | Amber event, affected route, point at Puri. Leave two beats on the alert. |
| 00:30–00:36 and 01:14–01:28 | [[Inventory]] · 02 | Set **Additional delay** to 7. Clear **Daily use override** and keep zero lane closures. Wait for **Time to receipt 8 days** and **4,336 → 32**. Hold on **Facility position**, expiry, scheduled inbound, the line chart and its table. | First cut shows the product and zero. Second cut reveals the delay, 542 per day and 4,336 unmet. Hide the comparison footer until 02:47 by framing the top of the chart. |
| 00:36–00:40 | [[Explorer]] · 03 | Locate the selected hospital under **Find a facility**. In **Upstream resupply** click the first **Block lane**. Hold **Destination disconnected**. Click **Reopen LN-…**. Capture **Linked objects**. | A route breaks and returns. This is a separate interruption check. Do not leave a lane closed for the transfer shot. |
| 00:40–00:50 | [[Ontology]] · 04 | Start on Position. **Position tracks Batch → Batch identifies Product → Previous object type**. Frame **Browse object types**. Scroll to **Define a linked object**. | Center the active node and its property pane. Show relationship direction, source fields, link name, target and cardinality. The graph and the later rule are different features. |
| 00:50–01:00 | [[Lineage]] · 05 and [[Forecast lab]] · 08-history | Show **Calculation lineage** and **Source evidence**. Match the event to **Observed issues**. | 90-day history, missing reports, true zero and stockout-censored days. Retain column names. |
| 01:00–01:14 | [[Planner]] · 06 | The rail reads **Agent**. In **Ask the operations agent**, ask the supply question below. Open **Plan · … steps → Resolve linked objects**. Show a path, Sources, then **Review proposal → Cancel**. | A readable question, real answer and typed hops. Use an edit across model latency. Preserve the plan and evidence. Do not show hidden reasoning. |
| 01:28–01:40 | [[Allocation]] · 09 and [[Inventory]] · 02-sources | Press **Ctrl+K**, enter **District allocation**, Enter, then **Compare district**. Wait for three facilities. Return to the saved Inventory shot for the **Supply alternatives** row. | Competing sites share one donor ledger. Show donor protection, capacity, proposed quantity and procurement separately. |
| 01:40–01:56 | [[Planner]] · 07 | **New thread → Forecast demand**. Set **Forecast horizon** to 7 days. Fill **Steering note** with the exact text below. Pause on **Run forecast** without clicking it. | Select four dates in the edit. Cut to the matching stored run. A separate editorial card says DEMAND SCENARIO. |
| 01:56–02:08 | [[Forecast lab]] · 08 and [[Planner]] · 06-read-forecast | Select **Recent comparisons → 9e25157d79cb**. Capture the model, baseline, steered line, interval, Original note, Model interpretation and 14-day holdout. Keep review unchecked. Show the forecast inspection answer only if it matches the selected run. | Use the chart’s **Table** to verify all seven daily values. Show the disabled **Use steered** and **Use baseline** controls. The reviewer chooses what to apply. |
| 02:08–02:22 | [[Cold chain]] · 10 | Start at **Batch quantity**. Follow the custody legs, **Shipment genealogy** and **Notices**. Find SHP-OD-06 and the sensor evidence. Point to **Quality hold** and **Recall batch**. | Hyderabad to Odisha, split packages, usable status and 1,500 on hold. No click on recall. Keep the insulin storyline separate. |
| 02:22–02:29 | [[Ontology]] · 04-definition and [[Workshop]] · 11 | In the builder frame Position, available, held, tracks, Batch and N:1. In Workshop show the **Artifact** menu with module, pipeline, rule and logic. Select **rule**, name it **ReserveWatch**, set `{"metric":"reserveGap","threshold":500}`. | The actual configuration, then a branch appearing in Version history. Only the local steward creates it and the local reviewer selects **Publish**. |
| 02:29–02:34 | [[Governance]] · 13 | Frame **Action permissions** and **Audit trail**. Use the local trail for the branch and decision events. | Show role, action, reason and time. Crop actor IDs and unrelated activity. |
| 02:34–02:44 | [[Decisions]] · 12 and Inventory · 02-sources | On the temporary ledger only, save the seven-day plan from Inventory. Record **submit**, **approve**, then **dispatch** under separate roles. Keep the 84m donor cell for the last three seconds. | DRAFT → IN_REVIEW → RESERVED → IN_TRANSIT. Cut before the receipt. Keep the motion on one horizontal baseline. |
| 02:44–02:54 | [[Inventory]] · 02-delay and [[Decisions]] · 12-history | Freeze for the number. At 02:47 use the captured **Unmet demand 4,336 → 32** footer. Then reveal the receiver’s **receive** and **Execution history** from the local ledger. | The proposed transfer still leaves 32 units of early demand unmet. Receipt does not retroactively erase that interval. |
| 02:54–03:00 | [[Network]] · 01 | Cut from the Puri pin to India. Match the same ring to the Continuum mark. | Wordmark by 02:56. Last spoken word by 02:59. End at 03:00 exactly. |

## Exact agent input

**Supply plan**

> What if the shipment is delayed by 7 days? Trace the supplier route, give me a transfer plan and check for decision updates.

**Forecast steering note**

> At Puri Referral Hospital 01, outreach is expected to raise amoxicillin demand by 40 percent from 19 to 22 December 2026 inclusive. Demand returns to normal after the 22nd.

**Read an existing forecast**

> Inspect the recent demand forecast for this facility and product. What does it show?

The four specialist tools are `inspect_objects` for scoped objects and links, `compare_supply` for transfer options, `inspect_forecast` for recent demand runs and `review_decisions` for queue updates. Only show tool output the app actually returned. The four names may appear as a capability list even when a request uses fewer. Optional additional takes use **Review disruptions across India**, **Trace the supply route**, **Check decision updates**, **Plan relief transfers** and a follow-up question in the same thread. Each request may use Bedrock.

## Numerical checks and alternate cuts

- The transfer case uses issue history. Eight days × 542 units = 4,336 demand with no usable stock. Add 800 reserve for the initial reserve gap of 5,136. Puri District Store can offer 7,225 − 2,125 = 5,100. The remaining procurement request is 36. Travel takes 84 minutes. Demand during transit rounds to 32. After the proposed transfer, the displayed peak reserve gap is 832. Use **unmet demand** for the closing number. It counts capsules, never patients.
- The demand comparison is a different branch. Its seven-day ID is `9e25157d79cb49b19ef1bc48a26ae429`. The daily baseline medians are 523, 525, 520, 510, 519, 525, 528. The steered medians are 485, 731, 745, 720, 732, 497, 509. Their sums are 3,650 and 4,419. The difference is 769. Forty percent is the requested four-day change. The week’s total differs by about 21.1%. Keep the caption **sum of daily medians**. Avoid claims of guaranteed accuracy.
- If the run is missing or its values have changed, omit the totals and replace that line with “See where demand rises, and how wide the uncertainty gets.” Use only a verified comparison for both curves. If the transfer data differ, pause the numerical edit until a matching capture is available. Never paint values into the app.
- For extra operational footage on a separate temporary ledger, cover **reject** with a reason, **cancel** before dispatch, procurement **acknowledge → ship → Confirm full inspected receipt**, and partial receipt with **Received**, **Held**, **Condition**, then quality **release** or **dispose**. Show discrepancies in the queue. These are alternatives to the main successful handoff. Do not splice incompatible outcomes into the same decision.

## Edit and delivery

1. Open the cuebook and rehearse the spoken copy against the original score. Record the narrator in short chapters using the SRT for starts. Read “GLM Five”, “Chronos Three” and “Puri” as “POO-ree”. Replace subtitle timings if the performance changes.
2. In Resolve, Premiere or a code-driven editor, build a 1920 × 1080, 24 fps sequence with a 48 kHz audio bus. Put the music at frame 0. Align cuts to the cuebook. A second is 24 frames, one beat is 12 frames and one bar is 48. The silent break is frames 3,936–4,007 inclusive. Put the final mark at frame 4,224.
3. Crop to the content area below the account bar. Keep the digital twin identifier legible. Center a single active row or graph. Use 8–12 frame ease-outs, hard cuts on action and no decorative overlays obscuring units. Use the existing orbit mark, app palette and typography. No other company’s logos or footage.
4. Review once muted for comprehension and once audio-only for cadence. Check all subtitles against speech and every unit against the source. Export exactly 180 seconds, H.264 High Profile, Rec.709, AAC stereo 48 kHz. Deliver the SRT as a separate track.
5. To revise the kit, edit `cut.py`, `cuebook.template.html` and `operator.template.md`. Run `python docs/film/cut.py`. To regenerate the instrumental, run `python docs/film/score.py` first using NumPy, SciPy and PyAV. The public ZIP is built from a fixed file list that excludes this sheet and the recorder.
