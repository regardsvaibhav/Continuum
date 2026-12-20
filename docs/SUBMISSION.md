# Continuum: winter medical supply planning on AWS

**Repo:** https://github.com/regardsvaibhav/Continuum · **Demo video:** _<YouTube link>_ · **Live app (AWS):** https://d2edlam6wryna8.cloudfront.net · **Mirror:** https://continuum-production-66890a23.up.railway.app

## The problem

Every winter, snow closes the Jammu–Srinagar highway (NH-44) at Banihal, and hospitals in the Kashmir valley lose their
regular deliveries. Respiratory illness peaks in the same weeks, so stock runs down faster. A district supply officer
has to answer three questions quickly:

1. Which facilities will run out before their next delivery?
2. How much stock has to move today?
3. Which nearby hospital can spare it without putting its own patients at risk?

Today the officer answers them from spreadsheets and phone calls. Mistakes go both ways. Moving too little leaves a
hospital empty. Moving too much leaves the hospital that gave the stock short in turn.

## What we built

Continuum is a planning workspace for that officer. A worked example:

- Hospital A has 5,000 units of amoxicillin, which lasts 10 days at its usual 500 a day.
- Winter illness pushes use to 800 a day, and snow moves the next delivery from day 3 to day 7.
- At that rate the stock lasts 6.25 days, so the hospital runs out 18 hours before the truck arrives.
- Keeping the 1,000-unit safety reserve needs 1,600 more units, and 600 of those are needed just to meet demand.

Continuum finds those 1,600 units:

- 1,200 from Hospital B (45 minutes away) and 400 from Hospital C (90 minutes away).
- Each source keeps enough for its own use and its own reserve.
- Sources it can't use are listed with the reason: road closed, lot on hold, expires before use, or no spare stock.
- If the Lidder road to C also closes, the plan drops C and drafts a requisition for the remaining 400. It also warns
  that the depot cannot deliver before day 5, when Hospital A drops below its reserve.

The officer can:

- **Situation map:** see 30 hospitals and 5 stores, change road closures, delays and demand, and watch the risk change.
- **Stock projection:** compare the stock curve under usual conditions, the snowstorm, and the snowstorm with the
  transfers, with the reserve line and the shortfall time marked.
- **Planner:** ask an AI agent, for example "Can Kokernag get through the storm?". The agent calls the same calculation
  functions as the UI. Every number in its answer is checked against the tool output, and the agent can draft a plan
  but cannot approve one.
- **Approvals:** move a plan through draft → review → reserve → dispatch → receipt. Every action is tied to a named
  officer and limited to that officer's district.
- **Cold chain:** for a cold box held at Banihal, compare waiting with diverting to a cold store.
- **Data lineage:** trace how "120 cartons of RX17" became "2,400 units of amoxicillin". A duplicate report is ignored
  and an unknown pack code is quarantined.

All data is synthetic. Town names are used only for geography.

## Where AWS fits

| Service | What it does in Continuum |
|---|---|
| **Amazon Bedrock (Nova Lite)** + **Strands Agents SDK** | The planning agent. It has drafting-only tools, a limit of 10 tool calls per turn, and a check that every number it quotes appears in tool output. |
| **AWS Lambda** | The API, the agent (via a Function URL) and the workflow tasks. All of them share one Python calculation engine. |
| **Amazon DynamoDB** | Stock balances, lots, plans, approvals and the audit log in one table. A reservation is a single conditional transaction: if another plan took the stock first, it fails instead of overselling. |
| **AWS Step Functions** (Standard) | The approval workflow. It waits for the officer's decision with a task token (time-limited to 24 hours), rechecks stock, reserves it, then publishes the result. |
| **Amazon EventBridge + SQS** | Sends a `TransferReserved` event to the dispatch queue, which has a dead-letter queue. |
| **Amazon API Gateway** (HTTP API) | The officer workspace API. |
| **Amazon S3 + CloudFront** | The React web app, plus an evidence bucket of raw facility reports and 12 months of issue history. |
| **AWS CDK** | The whole deployment is one Python stack (`infra/continuum_stack.py`). |

The safety-critical step is approving a transfer and reserving the stock. It runs on Step Functions and a DynamoDB
transaction, not on the language model. The model helps the officer think the plan through; deterministic code moves
the stock.

## How we checked it

- Release tests in `backend/tests` reproduce every figure in the worked example, including the Lidder-closed case.
- They also cover a replayed approval (no double reservation), a conflicting plan (rejected), and an officer from
  another district (refused).
- The same tests run against DynamoDB through moto.

## AI tools used

- **Claude Code (Anthropic):** helped write the backend, the frontend, the CDK stack and these docs, working from our
  design spec.
- **GPT-OSS 120B on Groq:** runs the planning agent on the Railway mirror, with the same tools and number check.
- **Claude Sonnet (Anthropic), through Claude Code headless:** an alternative planner model for local runs. It calls the
  planner's tools through an MCP bridge.
- **Amazon Nova Lite on Bedrock:** runs the planning agent in the live app on AWS.

## Hosting note

The live app runs on AWS in Sydney (`ap-southeast-2`), deployed from `infra/continuum_stack.py`. A mirror runs on Railway
as a single container, with the same engine, approval rules and planner tools. It keeps stock in a local store instead of
DynamoDB, runs the approval workflow in-process instead of on Step Functions, and uses Groq instead of Bedrock.

## What's next

- Sign-in through Amazon Cognito; the API already reads the officer ID from Cognito claims.
- Forecasts that use the surveillance data.
- Real telemetry from IoT cold boxes.
- A pilot with one district's real stock reports.
