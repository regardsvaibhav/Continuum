# Continuum

**[Open Continuum India](https://d13hnuwq6v4r9u.cloudfront.net/) · [Pilot guide](docs/INDIA.md) · [Synthetic data](backend/continuum/synthetic/README.md)**

The default app is a nationwide medical supply simulation. The compact release covers 790 districts, 2,370 service sites, six products and 90 days. It uses GLM 5 on Amazon Bedrock for tool selection and translation, and Amazon Chronos-3 for probabilistic forecasting. All operational records are fictional. Only synthetic scenarios belong in this workspace.

Use the isolated CloudFormation deployment in the pilot guide for the national app. The earlier district demo and CDK instructions below are historical. Its Lambda routes are disabled in the current source and its web interface is available only through the development build with `?legacy`.

## Original district demonstration

**Winter medical supply planning for a district supply officer, built on AWS.**

A hospital in Kashmir has ten days of stock at its usual rate of use. A rise in respiratory illness cuts that
to just over six days. Snow on the Banihal stretch of NH-44 pushes the next delivery from day 3 to day 7.
Continuum shows the officer which facilities will run out before their delivery, how much stock must move
today, which authorised nearby hospital can spare it without hurting its own patients, and turns that into a
transfer the officer approves. Nothing moves without a named approval.

> All facilities, health trends, stock records and shipment readings are **synthetic**. Town names are used
> for geography only. The figures illustrate the calculations and are not measured outcomes in Jammu & Kashmir.

## What it does

| Screen | Decision it supports |
|---|---|
| **Situation** | Map of 30 hospitals and 5 stores. Change the delivery delay, the daily use and the road closures, then see which facilities run out before their next delivery. |
| **Stock projection** | Usual conditions, the winter scenario and the scenario with proposed transfers, with the reserve line, the shortfall time and the full calculation table. |
| **Nearby stock** | Ranked authorised sources with surplus after their own use and reserve. Excluded sources are listed with the reason: route closed, lot on hold, expires before use, or no surplus. |
| **Planner** | A Strands agent on Amazon Bedrock (Nova Lite) that calls the same typed functions. It shows a tool trace and checks every figure in its answer against the tool output. It can draft a plan but cannot approve one. |
| **Approvals** | Draft → review → **reserve** (a conditional DynamoDB transaction run by Step Functions) → dispatch → receipt. Replaying a request is idempotent, and conflicting plans are rejected. |
| **Cold chain** | A shipment twin for a passive cold box held at Banihal. It compares waiting with diverting to a cold store and shows the earliest temperature excursion. |
| **Data lineage** | Shows how *120 cartons of RX17* became *2,400 units of amoxicillin*. A duplicate event is ignored and an unknown pack code is quarantined. |

### The worked example (release tests in `backend/tests`)

| | Usual | Snowstorm |
|---|---|---|
| Daily use | 500 | 800 |
| Next delivery | day 3 | day 7 |
| Coverage | 10 days | 6.25 days (runs out 18 h before delivery) |
| Gap to keep the 1,000-unit reserve | 0 | **1,600** (600 of it unmet demand) |

The plan moves 1,200 units from Hospital B (45 min) and 400 from Hospital C (90 min), leaving 1,000 units on
day 7. If the Lidder road to C closes, B alone covers demand, but a **400-unit reserve gap** remains. A
requisition is drafted, and it is flagged because the depot can't arrive before the day-5 reserve deadline.

## Architecture

```
Officer workspace (React, CloudFront + S3)
   │ HTTP API                        │ Function URL
   ▼                                 ▼
API Lambda ── typed functions ◄── Planning agent Lambda (Strands Agents SDK → Bedrock Nova Lite)
   │   (forecast, project_stock,          tools: resolve_scope, create_scenario, project_stock,
   │    plan_transfers, trace_impact)            plan_transfers, trace_impact, get_position, save_draft_plan
   │                                       (no approve / reserve / dispatch tools)
   ├── DynamoDB: balances, lots, plans, approvals, audit (single table + GSI)
   └── Step Functions (Standard): await officer review (task token kept server-side)
            → recheck + reserve (TransactWriteItems with version conditions)
            → EventBridge "TransferReserved" → SQS dispatch queue (+ DLQ)
S3 evidence bucket: raw facility reports and 12 months of issue history
```

* `backend/continuum/engine.py`: pure calculations (projection, gaps, allocation, thermal model).
* `backend/continuum/service.py`: the object queries shared by the UI and the agent.
* `backend/continuum/workflow.py`: the only code that changes inventory.
* `backend/continuum/repo.py`: DynamoDB implementation, plus an in-memory twin for local runs and tests.
* `infra/continuum_stack.py`: the whole AWS deployment as one CDK stack.

## Run locally (no AWS needed)

```bash
# backend (Python 3.12+)
cd backend
uv venv .venv && uv pip install --python .venv -r requirements.txt   # or: python -m venv .venv && pip install -r requirements.txt
.venv/Scripts/python -m pytest -q          # release tests
.venv/Scripts/python dev_server.py         # http://localhost:8787

# frontend
cd frontend && npm install && npm run dev  # http://localhost:5173
```

Useful URLs: `http://localhost:5173/?preset=snow-07` and `?preset=snow-07-C-closed&tab=approvals`.
Locally the planner uses Groq if `GROQ_API_KEY` is set. Otherwise it uses Claude Sonnet through Claude Code headless
(`claude -p`), which calls the planning tools through an MCP bridge (`backend/mcp_server.py`) and uses your Claude Code
login. Set `AGENT_PROVIDER=bedrock` to use Amazon Bedrock instead. If the model is unavailable, the planner says so and returns the deterministic answer.

## Deploy on Railway (hosted demo)

One container serves the web app, the API and the planner (`Dockerfile`, `railway.json`).

The hosted planner runs on Groq (`openai/gpt-oss-120b` by default) through its OpenAI-compatible API, using the same
tools, prompt and number check.

1. Create an API key at https://console.groq.com/keys.
2. In Railway, choose **New Project → Deploy from GitHub repo**, then pick this repository. Railway builds the Dockerfile.
3. Under **Variables**, add `GROQ_API_KEY`.
4. Under **Settings → Networking**, choose **Generate Domain**. Open the URL and click **Reset demo**.

Optional variables: `GROQ_MODEL`, `AGENT_RATE_LIMIT` (planner questions per client per hour, default 20) and
`AGENT_DAILY_CAP` (default 300). The demo store lives in the container, so a redeploy resets it.

## Deploy to AWS (ap-southeast-2)

```bash
python infra/build_agent_layer.py            # Linux wheels for the Strands layer, no Docker
cd frontend && npm run build && cd ..
cd infra
uv venv .venv && uv pip install --python .venv -r requirements.txt
npx aws-cdk@latest bootstrap                 # once per account/region
npx aws-cdk@latest deploy                    # prints SiteUrl, ApiUrl, AgentUrl
```

Tear down after recording: `npx aws-cdk@latest destroy`.

## Submission

* [docs/SUBMISSION.md](docs/SUBMISSION.md): hackathon writeup (problem, build, AWS, AI tools used)
* [docs/VIDEO_SCRIPT.md](docs/VIDEO_SCRIPT.md): 3-minute demo script

## Regenerating the synthetic data

`python backend/scripts/generate_fixtures.py` (seeded, deterministic).

## Limits of the prototype

* The prototype has no sign-in. The officer comes from an `X-Officer` header, and district and role checks run on
  every write. A pilot would take the identity from Cognito claims (the API already reads `custom:officerId`).
* The demand forecast is a seven-day average plus the officer's explicit override. Surveillance signals are shown
  but do not change the forecast automatically.
* The thermal model is labelled uncalibrated. It cannot decide whether a batch is usable.
* Requisitions are simulated. No external orders are sent.
* Glue pipelines, Neptune, IoT telemetry and SageMaker training are deliberately deferred (see the design spec).
