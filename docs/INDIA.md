# Continuum India pilot

[Open the pilot](https://d13hnuwq6v4r9u.cloudfront.net/) · [Synthetic data guide](../backend/continuum/synthetic/README.md) · [Geographic provenance](../backend/continuum/synthetic/geography.json)

The default workspace is a simulation of medical supply operations. Keep real health, personal and confidential operational data out of it. All decisions affect only the simulation. The operator site, service and evidence store use the isolated `ContinuumIndiaPilot` stack in Sydney. The previous district demo runs separately.

## First access

Select [Create account](https://d13hnuwq6v4r9u.cloudfront.net/?signup) and supply a unique lowercase username and an email address. Choose at least eight characters including uppercase, lowercase, a digit and a symbol. Enter the six-digit email code once, then sign in with your username and password. If you leave before confirmation, choose **Create account** and **Already have a verification code?** to finish verification or request another code.

New accounts have no data access until an administrator grants a role. After independently confirming the person's identity, an AWS administrator can assign an initial role with the command below. Replace the sample username, email and role. Add `--state` and `--district` to restrict geography. The command checks the exact verified email and will not overwrite an existing role.

```powershell
.\backend\.venv\Scripts\python.exe infra/onboard.py example.officer analyst --assign-verified example@your-domain.example
```

After approval, choose **Check access**. New accounts don't need the initial planner's password. Use the in-app registration form because the legacy hosted page doesn't collect email in this pool.

## Initial planner

The deployed planner account has completed its first login. Use its current password directly. The following steps apply only to a newly provisioned planner with a temporary password. In Windows Command Prompt under `F:\WeMakeDevs`, run `continuum\infra\first-login.cmd` and go to step 2.

1. Sign in to the existing AWS CLI profile. From the repository root, run `./infra/first-login.ps1` in PowerShell. The script reads the encrypted temporary password from the pilot's SSM parameter and copies it to the clipboard. It attempts to clear the clipboard after 60 seconds. Clear clipboard history if enabled.
2. On the pilot welcome screen, enter `continuum.planner`, paste the temporary password and select **Sign in**. Choose a new password with at least eight characters. A temporary password normally expires after seven days. This initial account has the national planner role.
3. After successful rotation, an AWS administrator should remove the consumed parameter `/continuum-india/first-login/continuum.planner`. Use Cognito's administrator password-reset flow to reissue an expired first login. The bootstrap script never emails passwords.
4. Use a separate account for every officer. The frontend never assigns roles on AWS. The API checks a current `PRINCIPAL` assignment keyed by Cognito subject on every request. Disable the assignment before revoking an account.

To create another officer, install the Python dependencies below and run the following from the project root. Omit the area arguments for national access. The script prompts for a temporary password in the terminal unless you pass `--secure-parameter`. The secure parameter option requires an operator with SSM read access to retrieve the temporary password with `./infra/first-login.ps1 -Username <username>`.

```powershell
.\backend\.venv\Scripts\python.exe infra/onboard.py odisha.reviewer reviewer --state 21 --district 369
```

The available roles are planner, reviewer, dispatcher, receiver, quality, procurement, steward and analyst. An independent reviewer approves a planner's work or publishes a steward's branch. Schema changes and corridor recalls require national access. The independent review workflow can be rehearsed offline using the loopback role selector.

## Walk through a disruption

1. **Network** opens at Puri Referral Hospital 01 with amoxicillin and four additional days of transit. The India layer shows the regional backbone. Select a hub and open **Districts**, then **Facilities** for the current product’s candidate lanes. The moving dots indicate simulated direction. The eight depots use illustrative city anchors. Select a disruption below the map to highlight its linked areas, or enable **Disruptions** in Map layers. Use **Inventory** and **Scenario** to compare the committed path against the proposed transfers. **Ctrl K** searches views and objects in scope. [Map sources and rebuild instructions](../frontend/src/atlas/SOURCES.md) document the offline layers.
2. **Explorer** connects IDs to lots, shipments and advisories. The resupply simulator finds a directed path from the catalog supplier across depots, hubs and service sites. Block a lane to test the next available path or disconnection. This upstream transit experiment is separate from emergency transfer commitments.
3. **Allocation** compares three sites in a district, sharing donor-lot capacity. The API can compare up to 40 authorized sites. It prioritizes unmet demand, then reserve gaps. Candidates respect closures, arrival times, expiry, capacity and donor minimums. This is a greedy scenario comparison. Each actionable draft is evaluated again on current inventory.
4. **Agent** opens the operations assistant as a right-hand panel or full workspace. Start with *Review disruptions across India*, inspect a linked facility and select *Plan relief transfers*. Ask *What if the shipment is delayed by seven days?* Inspect the plan steps, links and sources before applying a scenario or saving a draft. Choose **Forecast demand** to request computation. Transport delays change the delivery timeline, while demand steering changes the usage projection. An example demand hypothesis is *Outreach at Puri Referral Hospital is expected to raise demand by 40 percent from 19 to 22 December 2026 inclusive, then return to normal.*
5. **Forecast lab** accepts a hypothesis or eligible demand notice. Compare the time-series-only forecast and the text-conditioned forecast. Check the interpreted dates, quantities and sign of the change. A translation can change or omit details. Reject a mismatch by using the baseline or running a revised hypothesis. Review is required before applying the steered median. Reopen the last 20 runs for a site and product after a reload. The 14-day holdout scores only reported, uncensored days. A single window gives a diagnostic, not evidence of real-world accuracy.
6. **Decisions** saves a preview bound to the scenario and inventory revisions. Submit it for independent approval. Reservations and incoming commitments are recorded atomically. Dispatch removes donor stock. A receiver records missing and held quantities. Quality staff release or dispose of held units. Procurement acknowledges and ships a residual requisition. A receiver confirms full inspected receipt before the ledger credits it. Partial procurement receipts require separate investigation.
7. **Cold chain** follows the isolated Odisha insulin scenario through a split batch, a sensor gap and a possible recall. A national quality officer can hold every received descendant. The exercise is separate from service-site stock. There is no validated thermal model.
8. **Lineage** identifies reports, dates, ingestion times, quality flags, plan hashes and releases. **Governance** shows permissions and the audit trail. Use **Ontology** to inspect keys, interfaces, links and cardinalities. A steward creates a mapped view over supported objects. **Workshop** supports dashboard compositions, rules, read-only analyses and transforms using allowlisted operations. A reviewer publishes changes. Published assets run against the current scoped preview.

## Operations agent

The agent uses the selected facility, product and transit scenario. [Palantir’s map layers](https://www.palantir.com/docs/foundry/workshop-widgets/map) and [application context for assistants](https://www.palantir.com/docs/foundry/chatbot-studio/overview) informed the shared selection. We applied the manager pattern from [OpenAI’s guide](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/) and the emphasis on small, well-defined interfaces in [Anthropic’s tool guidance](https://www.anthropic.com/engineering/writing-tools-for-agents).

GLM 5 receives a bounded task-selection request in Bedrock. It is allowed a single typed delegation. Four deterministic specialists execute the selected work and calculate the response. The assistant shows its actual model or rules fallback. No arbitrary SQL, code execution, web access or role assignment is available to the model.

| Specialist | Evidence and capabilities |
| --- | --- |
| Ontology | Resolve a selected position, batch and product or locate authorized disruptions and their linked destinations. |
| Logistics | Compare delays, trace supplier lanes and check donor lots, arrival times, capacity and reserve targets. |
| Forecast | Inspect dated issue history, notices and existing runs. Start a Chronos-3 comparison only on explicit request. |
| Decisions | Identify remaining shortfalls, propose a version-bound draft and read linked decisions and procurement status. |

The service validates each traversal against the registered edges in [the graph adapter](../backend/continuum/agent_graph.py). Normal questions stay bound to the current facility and product. A new focus starts a new conversation. The server retains up to eight turns of compact task and scenario context per thread, scoped by Cognito subject. The browser keeps the conversation in memory. Forecast notes remain part of the evidence record. Review a proposed draft and explicitly save it to enter the Decisions workflow. Submission, independent review and simulated movements follow existing role rules.

## How the ontology is used

The design follows [Palantir’s explanation of an operational ontology](https://www.palantir.com/docs/foundry/ontology/why-ontology) and the [ontology system overview](https://www.palantir.com/docs/foundry/architecture-center/ontology-system). It binds identity, relationships, calculations, permissions and audited actions in the same decision. The implementation is independent.

For example, inspect a Facility, follow the Position for one product and batch, then examine the ordered quantity, available units and evidence. An Issue belongs to a time series. A Forecast records its input history hash and optional Advisory. The scenario chooses one branch. The Decision captures the preview, actor, demand curve, lots, shipment alternatives and a reviewable interpretation. An approval validates the current preview, reserves donor inventory and records the receiving commitment. Event records retain who acted and why.

To try a custom projection, sign in as a steward, choose **Ontology**, enter `ReserveWatch`, use Position as the source and Batch as the target, and select the lot, quantity, reserve and version fields. Create a branch. A separate reviewer opens the version history and publishes it. The linked projection appears in Explorer. For an alert, open Workshop, name a rule `UnmetDemand` and set its specification to `{"metric":"unmet","threshold":0}`. After review and publication, a location with projected unmet demand will display the alert. The editor stores versioned definitions and only executes supported operations. Existing mappings depend on their source identity and field names.

## Data and model boundaries

The pinned snapshot uses the December 8, 2026 LGD release and a simulated December 18 decision cutoff at 08:00 IST. It spans 36 states and union territories, 790 districts, 2,370 service sites, 790 district stores, 14,220 site-product histories and 90 days. The six SKUs are AMX500, PCM500, ORS, INSR, PCV and MRVAC. All facilities, stocks, shipments, service changes and observations are synthetic. The 20 substitute district anchors and all facility locations are for display only.

The dedicated simulation sub-agent authored the scenario and generation package. The compact snapshot contains 1,279,800 observations, 413,458 movement records, 7,900 local lanes and 4,740 store-product positions. The full virtual topology has larger counts. Only the compact data was materialized. The AWS API reads the checked 90-day histories in private S3, recomputes starting positions from the pinned simulator, and overlays committed DynamoDB movements. A different dataset needs a new prefix, checksums and ledger namespace.

The planner and translator use the regional `zai.glm-5` model. Amazon's [Chronos-3 text interface](https://amazon-science.github.io/chronos-forecasting/latest/chronos-3/forecasting-with-text/) converts the note to dated statements and then encodes them for `amazon/chronos-3-base`. The [Bedrock translator](https://amazon-science.github.io/chronos-forecasting/latest/chronos-3/api-text/) sends a note and series summaries to Bedrock. Chronos and Qwen embedding revisions are pinned in `infra/forecast/weights.py`. Two CPU Lambdas separate the forecasting and text encoder memory budgets. Cold starts may take several minutes. The system retains the baseline, P10/P50/P90 daily estimates, translator ID and statements. It never substitutes a guessed numeric percentage for failed text conditioning.

A transaction stores each job, its history fingerprint, an index and an event. A filtered DynamoDB stream delivers inserts to a relay, which verifies the evidence before queueing. SQS limits worker concurrency to two. Results are written once to S3 and attached to the run on retrieval. The worker retries inference failures and a CloudWatch alarm monitors dead letters. The app caps planner requests at 30 and forecast jobs at 12 per subject per UTC hour. The API rejects local role headers in AWS. The pilot uses Cognito SRP with optional MFA. New accounts skip authenticator setup. Accounts with an active authenticator still use it. Before a production rollout, restore required MFA and test enrollment. The existing OAuth code flow with PKCE remains compatible with older sessions. API Gateway checks the issuer and client, the handler requires an access token, and an active assignment controls data access.

## Local verification

Python 3.12, Node.js 22, Chrome and the AWS CLI were used. The CLI is needed for cloud operations only. These commands are for PowerShell at the repository root.

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt pyarrow
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
Push-Location backend
.\.venv\Scripts\python.exe -B -m pytest -q
Pop-Location
.\backend\.venv\Scripts\python.exe -B infra/test_workspace.py
```

For manual use, set `$env:STATIC_DIR=(Resolve-Path frontend/dist).Path`, `$env:HOST='127.0.0.1'` and run `.\backend\.venv\Scripts\python.exe -B backend/dev_server.py`. Open [localhost](http://127.0.0.1:8787/). Keep AWS application environment variables unset. Offline forecasting uses a clearly labeled seven-day control and does not steer forecasts. The loopback server is for development.

## AWS release

The pilot uses `infra/forecast-build.yaml` and `infra/india.yaml`. No always-on inference endpoint or EC2 fleet is required. Compute, storage, Bedrock calls, delivery and logs can incur charges. Keep this stack separate from the earlier CDK stack. For a new account, verify Bedrock access to GLM 5, the chosen region, the generated domain, service quotas and the CloudFormation changeset before deployment.

```powershell
aws cloudformation deploy --region ap-southeast-2 --template-file infra/forecast-build.yaml --stack-name ContinuumIndiaForecastBuild --capabilities CAPABILITY_IAM
.\backend\.venv\Scripts\python.exe infra/build_forecast.py
# Use the immutable build number printed by the previous command.
.\backend\.venv\Scripts\python.exe infra/deploy_india.py --only api --build 3
# Generate once in an empty directory. Reuse the verified release on subsequent deployments.
.\backend\.venv\Scripts\python.exe backend/scripts/generate_india.py --profile compact --format parquet --output infra/build/india-compact
.\backend\.venv\Scripts\python.exe infra/publish_india.py --publish
.\backend\.venv\Scripts\python.exe infra/publish_india.py
.\backend\.venv\Scripts\python.exe infra/deploy_india.py --only web
.\backend\.venv\Scripts\python.exe infra/check_access.py
```

The cloud configuration contains only public login, client and API addresses. Publish hashed static assets before the HTML entry point. The publishing tool writes only the allowlisted snapshot after validation and publishes the manifest last. Never upload the optional truth directory. The API checks the manifest fingerprint and per-district SHA-256 on first use. For rollback, redeploy a tested previous API package and immutable image tag with the matching frontend. Preserve ledger data, audit and evidence. Validate data compatibility before switching versions.

## Verified pilot run · December 20, 2026

The new workspace passed 58 backend tests. Browser checks covered the signed-in views, keyboard search, mobile navigation, map drilldown, ontology traversal, a seven-day delay comparison, explicit draft review and forecast controls. The agent's live Bedrock calls returned `zai.glm-5` for nationwide disruption discovery, relief planning, route tracing and recent forecast inspection.

In the Puri amoxicillin simulation with seven additional days of transit, the proposed transfer was 5,100 units. The plan also called for 36 units of procurement. Early unmet demand remained at 32 units. These are scenario results only. No reservations were made in the pilot.

The seven-day agent forecast `9e25157d79cb49b19ef1bc48a26ae429` used an outreach hypothesis of 40% higher amoxicillin demand on December 19–22, 2026. Chronos-3 returned both series, and GLM 5 translated the requested interval and magnitude. The UI kept application of the steered forecast disabled until review. The run is available under **Forecast lab** in the Puri example below.

Open Forecast lab with Odisha, Puri, Referral Hospital 01 and AMX500 selected. In Recent comparisons choose `9e2d7cc06e85`. The full run ID is `9e2d7cc06e854729b9eb86df6deef45f`. The worker processed 90 days of synthetic history and a hypothesis of 40% more demand for December 19–22. The final GLM 5 translation covered the correct dates and kept the approximately 40% increase. During a separate translation trial the same wording yielded 30.2%. Always review the interpretation.

| Date | Baseline P50 | Steered P50 |
| --- | ---: | ---: |
| December 19 | 540 | 713 |
| December 20 | 522 | 713 |
| December 21 | 471 | 675 |
| December 22 | 518 | 703 |
| Sum of daily medians | 2,051 | 2,804 |

These sums describe the scenario. They are not quantiles of cumulative demand. The paired 28-day run took about 248 seconds including cold starts. An encoder warning about a read-only Hugging Face tree cache appeared in the logs. The worker still produced both series. The December 4–17 holdout had ten eligible observations, a baseline median forecast MAE of 106.90 units, a seven-day control MAE of 108.73 and 80% P10–P90 coverage. This one example is insufficient for a model promotion decision.

Both GET and POST preflights returned 204 and unsigned requests returned 401. Direct Lambda integration tests with the pilot planner assignment verified history, calculation, GLM 5 tool use, job delivery, retrieval and application to a scenario. The application rejected the unreviewed branch with HTTP 409 and accepted the reviewed branch with HTTP 200. No stock was reserved by this check. Browser tests covered 11 local views and the mobile layout. A live temporary account completed an eight-character password change. The test verified denial without an assignment, workspace access after a scoped assignment, and sign-out. Both test records were removed. Self-registration email delivery was simulated locally. The backend suite passed 42 tests. All 798 S3 object checksums matched the local release.

### Troubleshooting first sign-in

If a stale hosted sign-in link shows a generic page error, return to [Continuum](https://d13hnuwq6v4r9u.cloudfront.net/) and start a fresh session with the blue **Sign in** button. Close an old password-change tab instead of resubmitting its form. If the password was already changed, sign in again with your new password. Choose [Create account](https://d13hnuwq6v4r9u.cloudfront.net/?signup) only for a new username. No workspace permissions are granted during self-registration.

For a browser network error after sign-in, run `python infra/check_access.py` from the repository root. This checks the application's origin and authorization preflight for both GET and POST. The CloudFormation template declares explicit authenticated methods so API Gateway can respond to preflights before the browser sends the access token. Avoid a catch-all authenticated route that also captures OPTIONS.

## Remaining production gates

* Run a real multi-user acceptance exercise with the intended identity provider, group provisioning, account lifecycle, adversarial permission tests and a reviewed data residency decision.
* Add globally constrained optimization, explicit upstream shared inventory, full batch genealogy across the main ledger, order discrepancies, and external ERP and sensor connectors before using anything beyond simulation.
* Exercise forecast accuracy across regions, horizons, product classes, translated notices, multiple cutoffs and missing-report patterns. Record training-cutoff availability and forecast calibration. The current holdout is retrospective.
* Run load and failure drills, stream replay, dead-letter recovery, point-in-time restore and regional failover. Route alarms to an on-call destination and set a reviewed cost limit. The current alarm has no notification subscriber.
* Add audit retention enforcement, indexed and paged case histories, a separate production account, dependency and image review, release approvals and rollback rehearsals. The current builder offers constrained views and modules. General-purpose connectors, custom actions and a full ontology migration system remain outside this pilot.
