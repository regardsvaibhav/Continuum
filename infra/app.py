#!/usr/bin/env python3
import os

import aws_cdk as cdk

from continuum_stack import ContinuumStack

app = cdk.App()
ContinuumStack(
    app, "Continuum",
    env=cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region=os.environ.get("CDK_DEFAULT_REGION", "ap-southeast-2")),
    description="Continuum - winter medical supply planning (AWS Winter Hacks prototype, synthetic data)",
)
cdk.Tags.of(app).add("project", "continuum-winter-hacks")
app.synth()
