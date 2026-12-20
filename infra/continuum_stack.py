"""Continuum on AWS: one stack, minimum deployment from the design specification.

  S3            evidence bucket (raw reports + 12 months of issues) and the web bucket
  DynamoDB      balances, reservations, plans, approvals, audit (single table + GSI)
  Lambda        API (HTTP API), planning agent (Function URL), workflow tasks
  Bedrock       Amazon Nova Lite via the Strands Agents SDK
  Step Functions Standard approval workflow with a callback for the officer's review
  EventBridge + SQS  dispatch adapter queue with a dead-letter queue
  CloudFront    serves the React officer workspace
"""
from pathlib import Path

from aws_cdk import (
    CfnOutput, Duration, RemovalPolicy, Stack,
    aws_apigatewayv2 as apigw,
    aws_apigatewayv2_integrations as integ,
    aws_cloudfront as cf,
    aws_cloudfront_origins as origins,
    aws_dynamodb as ddb,
    aws_events as events,
    aws_events_targets as targets,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
    aws_sqs as sqs,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as tasks,
)
from constructs import Construct

ROOT = Path(__file__).resolve().parents[1]
BACKEND = str(ROOT / "backend")
LAYER = ROOT / "infra" / "build" / "agent_layer"
WEB_DIST = ROOT / "frontend" / "dist"
CODE_EXCLUDE = [".venv", ".venv/**", "tests", "tests/**", "scripts", "scripts/**", ".localdb.json", "**/__pycache__",
                "**/*.pyc", ".pytest_cache", ".pytest_cache/**", "dev_server.py"]


def nova_lite(region: str) -> str:
    """Nova Lite's cross-region inference profile for the region the stack is deployed to."""
    geo = {"ap": "apac", "eu": "eu"}.get(region.split("-")[0], "us")
    return f"{geo}.amazon.nova-lite-v1:0"


class ContinuumStack(Stack):
    def __init__(self, scope: Construct, cid: str, **kw):
        super().__init__(scope, cid, **kw)
        model_id = nova_lite(self.region)

        # ------------------------------------------------------------ storage
        table = ddb.TableV2(
            self, "Table", partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing=ddb.Billing.on_demand(), removal_policy=RemovalPolicy.DESTROY,
            global_secondary_indexes=[ddb.GlobalSecondaryIndexPropsV2(
                index_name="gsi1", partition_key=ddb.Attribute(name="gsi1pk", type=ddb.AttributeType.STRING),
                sort_key=ddb.Attribute(name="gsi1sk", type=ddb.AttributeType.STRING))],
        )

        evidence = s3.Bucket(self, "Evidence", versioned=True, enforce_ssl=True,
                             block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                             encryption=s3.BucketEncryption.S3_MANAGED,
                             removal_policy=RemovalPolicy.DESTROY, auto_delete_objects=True)
        s3deploy.BucketDeployment(self, "EvidenceFiles", destination_bucket=evidence,
                                  sources=[s3deploy.Source.asset(str(ROOT / "data" / "evidence")),
                                           s3deploy.Source.asset(str(ROOT / "backend" / "continuum" / "fixtures"))],
                                  destination_key_prefix="raw/2026-12-18/")

        code = lambda_.Code.from_asset(BACKEND, exclude=CODE_EXCLUDE)
        common_env = {"TABLE_NAME": table.table_name, "EVIDENCE_BUCKET": evidence.bucket_name}

        def fn(name, handler, timeout=30, memory=512, layers=None, env=None):
            f = lambda_.Function(
                self, name, runtime=lambda_.Runtime.PYTHON_3_12, architecture=lambda_.Architecture.X86_64,
                handler=handler, code=code, timeout=Duration.seconds(timeout), memory_size=memory,
                environment={**common_env, **(env or {})}, layers=layers or [],
                log_group=logs.LogGroup(self, f"{name}Logs", retention=logs.RetentionDays.ONE_WEEK,
                                        removal_policy=RemovalPolicy.DESTROY),
                tracing=lambda_.Tracing.ACTIVE)
            table.grant_read_write_data(f)
            return f

        # ------------------------------------------------------------ workflow
        register_fn = fn("RegisterReviewFn", "handlers.sfn_tasks.register_review")
        reserve_fn = fn("ReserveFn", "handlers.sfn_tasks.reserve")
        expire_fn = fn("ExpireFn", "handlers.sfn_tasks.expire")

        bus = events.EventBus.from_event_bus_name(self, "DefaultBus", "default")
        dlq = sqs.Queue(self, "DispatchDLQ", retention_period=Duration.days(14), enforce_ssl=True)
        dispatch_q = sqs.Queue(self, "DispatchQueue", enforce_ssl=True,
                               dead_letter_queue=sqs.DeadLetterQueue(queue=dlq, max_receive_count=3))
        events.Rule(self, "TransferReservedRule", event_bus=bus,
                    event_pattern=events.EventPattern(source=["continuum.workflow"],
                                                      detail_type=["TransferReserved"]),
                    targets=[targets.SqsQueue(dispatch_q)])

        review = tasks.LambdaInvoke(
            self, "Await officer review", lambda_function=register_fn,
            integration_pattern=sfn.IntegrationPattern.WAIT_FOR_TASK_TOKEN,
            payload=sfn.TaskInput.from_object({"approvalId.$": "$.approvalId", "taskToken": sfn.JsonPath.task_token}),
            task_timeout=sfn.Timeout.duration(Duration.hours(24)), result_path="$.decision")
        reserve = tasks.LambdaInvoke(
            self, "Recheck and reserve stock", lambda_function=reserve_fn,
            payload=sfn.TaskInput.from_object({"approvalId.$": "$.approvalId"}),
            result_selector={"status.$": "$.Payload.status", "transferIds.$": "$.Payload.transferIds"},
            result_path="$.result", retry_on_service_exceptions=True)
        publish = tasks.EventBridgePutEvents(self, "Publish TransferReserved", entries=[
            tasks.EventBridgePutEventsEntry(
                event_bus=bus, source="continuum.workflow", detail_type="TransferReserved",
                detail=sfn.TaskInput.from_object({"approvalId.$": "$.approvalId",
                                                  "transferIds.$": "$.result.transferIds"}))],
            result_path=sfn.JsonPath.DISCARD)
        expire = tasks.LambdaInvoke(self, "Expire review", lambda_function=expire_fn,
                                    payload=sfn.TaskInput.from_object({"approvalId.$": "$.approvalId"}),
                                    result_path=sfn.JsonPath.DISCARD)
        review.add_catch(expire.next(sfn.Succeed(self, "Expired")), errors=["States.Timeout"], result_path="$.error")
        done = sfn.Succeed(self, "Done")
        definition = review.next(reserve).next(
            sfn.Choice(self, "Reserved?")
            .when(sfn.Condition.string_equals("$.result.status", "RESERVED"), publish.next(done))
            .otherwise(sfn.Succeed(self, "Not reserved (rejected or conflict)")))
        machine = sfn.StateMachine(
            self, "ApprovalWorkflow", state_machine_type=sfn.StateMachineType.STANDARD,
            definition_body=sfn.DefinitionBody.from_chainable(definition), tracing_enabled=True,
            logs=sfn.LogOptions(destination=logs.LogGroup(self, "WorkflowLogs", retention=logs.RetentionDays.ONE_WEEK,
                                                          removal_policy=RemovalPolicy.DESTROY),
                                level=sfn.LogLevel.ERROR))

        # ------------------------------------------------------------ API
        api_fn = fn("ApiFn", "handlers.api.handler", timeout=29, memory=1024,
                    env={"STATE_MACHINE_ARN": machine.state_machine_arn})
        machine.grant_start_execution(api_fn)
        machine.grant_task_response(api_fn)
        http = apigw.HttpApi(
            self, "HttpApi", api_name="continuum-api",
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=["*"], allow_headers=["content-type", "x-officer"],
                allow_methods=[apigw.CorsHttpMethod.GET, apigw.CorsHttpMethod.POST, apigw.CorsHttpMethod.OPTIONS],
                max_age=Duration.hours(1)))
        http.add_routes(path="/{proxy+}", methods=[apigw.HttpMethod.GET, apigw.HttpMethod.POST],
                        integration=integ.HttpLambdaIntegration("ApiInteg", api_fn))
        default_stage = http.default_stage.node.default_child
        default_stage.default_route_settings = {"throttlingBurstLimit": 50, "throttlingRateLimit": 20}

        # ------------------------------------------------------------ agent
        if not (LAYER / "python").exists():
            raise SystemExit("Build the agent layer first: python infra/build_agent_layer.py")
        layer = lambda_.LayerVersion(self, "StrandsLayer", code=lambda_.Code.from_asset(str(LAYER)),
                                     compatible_runtimes=[lambda_.Runtime.PYTHON_3_12],
                                     compatible_architectures=[lambda_.Architecture.X86_64],
                                     description="strands-agents and dependencies")
        agent_fn = fn("AgentFn", "handlers.agent.handler", timeout=90, memory=1024, layers=[layer],
                      env={"BEDROCK_MODEL_ID": model_id, "BEDROCK_REGION": self.region,
                           "OTEL_SDK_DISABLED": "true"})
        agent_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream",
                     "bedrock:Converse", "bedrock:ConverseStream"],
            resources=["arn:aws:bedrock:*::foundation-model/amazon.nova-lite-v1:0",
                       f"arn:aws:bedrock:*:{self.account}:inference-profile/{model_id}"]))
        agent_url = agent_fn.add_function_url(
            auth_type=lambda_.FunctionUrlAuthType.NONE,
            cors=lambda_.FunctionUrlCorsOptions(allowed_origins=["*"], allowed_headers=["content-type", "x-officer"],
                                                allowed_methods=[lambda_.HttpMethod.POST]))
        # Public function URLs also need InvokeFunction, limited to calls that arrive via the URL.
        agent_fn.add_permission("PublicUrlInvoke", principal=iam.AnyPrincipal(), action="lambda:InvokeFunction",
                                invoked_via_function_url=True)

        # ------------------------------------------------------------ web
        site = s3.Bucket(self, "Site", block_public_access=s3.BlockPublicAccess.BLOCK_ALL, enforce_ssl=True,
                         removal_policy=RemovalPolicy.DESTROY, auto_delete_objects=True)
        dist = cf.Distribution(
            self, "Web", default_root_object="index.html",
            default_behavior=cf.BehaviorOptions(origin=origins.S3BucketOrigin.with_origin_access_control(site),
                                                viewer_protocol_policy=cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS),
            error_responses=[cf.ErrorResponse(http_status=404, response_http_status=200, response_page_path="/index.html"),
                             cf.ErrorResponse(http_status=403, response_http_status=200, response_page_path="/index.html")])
        if not (WEB_DIST / "index.html").exists():
            raise SystemExit("Build the web app first: cd frontend && npm run build")
        s3deploy.BucketDeployment(
            self, "WebFiles", destination_bucket=site, distribution=dist, distribution_paths=["/*"],
            sources=[s3deploy.Source.asset(str(WEB_DIST)),
                     s3deploy.Source.json_data("config.json", {"apiUrl": http.api_endpoint,
                                                               "agentUrl": agent_url.url})])

        CfnOutput(self, "SiteUrl", value=f"https://{dist.distribution_domain_name}")
        CfnOutput(self, "ApiUrl", value=http.api_endpoint)
        CfnOutput(self, "AgentUrl", value=agent_url.url)
        CfnOutput(self, "TableName", value=table.table_name)
        CfnOutput(self, "StateMachineArn", value=machine.state_machine_arn)
        CfnOutput(self, "EvidenceBucket", value=evidence.bucket_name)
        CfnOutput(self, "DispatchQueueUrl", value=dispatch_q.queue_url)
