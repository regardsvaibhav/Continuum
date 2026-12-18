# Demo video script (target 2:50, hard limit 3:00)

The rules require the video to show AWS being used. Record the app from the **CloudFront URL**, not localhost, and
keep these four console tabs open, already signed in:

1. Step Functions → `ApprovalWorkflow` → Executions
2. DynamoDB → Explore items → the Continuum table
3. Lambda → `AgentFn` → Monitor (or its CloudWatch log group)
4. CloudFormation → `Continuum` stack → Resources

Before recording, click **Reset demo**. Open `<SiteUrl>/?preset=snow-07`.

| Time | On screen | Say |
|---|---|---|
| 0:00–0:15 | Situation map, usual conditions | "Every winter, snow closes NH-44 at Banihal. Kashmir's hospitals lose deliveries just as respiratory illness peaks. Continuum helps the district supply officer act before a hospital runs out." |
| 0:15–0:40 | Switch to the snow-07 preset. The map turns red. Click Kokernag (Hospital A). | "With the storm, Kokernag uses 800 units a day instead of 500, and its delivery moves from day 3 to day 7. The stock runs out 18 hours before the truck arrives. To keep its reserve, it needs 1,600 more units." |
| 0:40–1:05 | Stock projection chart, then Nearby stock | "Continuum looks for authorised hospitals nearby that can spare stock after their own use and reserve. It takes 1,200 units from Anantnag and 400 from Pahalgam. Excluded sources are listed with the reason, such as a road closed or a lot on hold." |
| 1:05–1:35 | Planner tab. Ask: *"Can Kokernag get through the storm? Draft a plan."* Expand the tool trace. | "The planner is a Strands agent on **Amazon Bedrock**, running Nova Lite. It calls the same functions as the screens, and every number it quotes is checked against the tool output. It can draft a plan, but it has no tool to approve one." |
| 1:35–1:45 | Lambda / CloudWatch tab showing the AgentFn invocation | "The agent runs in Lambda behind a Function URL." |
| 1:45–2:20 | Approvals: submit → approve as the Anantnag officer. Cut to Step Functions; the execution graph goes green through *Await officer review → Recheck and reserve → Publish TransferReserved*. | "Approval is not the model's job. **Step Functions** waits for a named officer. Then it rechecks stock and reserves it in one conditional **DynamoDB** transaction, and **EventBridge** queues the dispatch." |
| 2:20–2:35 | Click **Replay same request**: nothing doubles. Switch officer to another district and try to approve: refused. Show the transfer item in DynamoDB. | "Replaying the request reserves nothing twice, and an officer from another district is refused. Every step is written to the audit log." |
| 2:35–2:50 | Switch to the snow-07-C-closed preset | "If the Lidder road also closes, Continuum drops Pahalgam and drafts a requisition for the remaining 400 units. It also warns that the depot can't arrive before the reserve deadline." |
| 2:50–3:00 | CloudFormation resource list | "All of it is one CDK stack on AWS. Continuum: nothing moves without a named approval." |

## Recording tips

- Use 1080p, browser zoom 110%, and close other tabs. Turn notifications off.
- Record each section separately and join them. Re-record any section that runs long instead of talking faster.
- If Bedrock is still unavailable, the planner returns its fixed fallback answer. In that case, don't claim it is
  Bedrock on screen. Say "the planner" and spend the time on Step Functions and DynamoDB instead.
- Destroy the stack after the final take: `npx aws-cdk@latest destroy`.
