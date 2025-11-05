"""CDK stack definition for the LINE Google Calendar bot."""
from __future__ import annotations

import os
from typing import Dict

import aws_cdk as cdk
from aws_cdk import Duration
from aws_cdk import aws_apigateway as apigateway
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk.aws_lambda_python_alpha import PythonFunction
from constructs import Construct


class LineCalendarStack(cdk.Stack):
    """Define infrastructure resources."""

    def __init__(self, scope: Construct, construct_id: str, *, stage: str = "dev", **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        removal_policy = cdk.RemovalPolicy.RETAIN if stage == "prod" else cdk.RemovalPolicy.DESTROY

        table = dynamodb.Table(
            self,
            "LineGoogleCalendarTable",
            partition_key=dynamodb.Attribute(name="pk", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="sk", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="expires_at",
            removal_policy=removal_policy,
        )

        lambda_env: Dict[str, str] = {
            "DYNAMODB_TABLE_NAME": table.table_name,
            "AWS_REGION": self.region,
            "DEPLOYMENT_STAGE": stage,
        }

        optional_env_keys = [
            "LINE_CHANNEL_SECRET",
            "LINE_CHANNEL_ACCESS_TOKEN",
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "GOOGLE_SCOPES",
            "GOOGLE_CALENDAR_ID",
            "LLM_API_BASE",
            "LLM_API_KEY",
            "LLM_MODEL",
            "AUTH_SESSION_TTL",
        ]

        for key in optional_env_keys:
            value = os.getenv(key)
            if value:
                lambda_env[key] = value

        function = PythonFunction(
            self,
            "LineCalendarHandler",
            entry="..",
            index="app/main.py",
            handler="lambda_handler",
            runtime=lambda_.Runtime.PYTHON_3_11,
            timeout=Duration.seconds(30),
            environment=lambda_env,
            log_retention=logs.RetentionDays.ONE_MONTH,
        )

        table.grant_read_write_data(function)

        api = apigateway.LambdaRestApi(
            self,
            "LineCalendarApi",
            handler=function,
            proxy=False,
            deploy_options=apigateway.StageOptions(stage_name=stage),
        )

        callback_resource = api.root.add_resource("callback")
        callback_resource.add_method("POST")

        health_resource = api.root.add_resource("healthz")
        health_resource.add_method("GET")

        oauth_resource = api.root.add_resource("oauth")
        oauth_start = oauth_resource.add_resource("start")
        oauth_start.add_method("GET")
        oauth_callback = oauth_resource.add_resource("callback")
        oauth_callback.add_method("GET")

        api_url = api.url[:-1] if api.url.endswith("/") else api.url

        function.add_environment("PUBLIC_BASE_URL", api_url)
        function.add_environment("GOOGLE_REDIRECT_URI", f"{api_url}/oauth/callback")

        cdk.CfnOutput(self, "ApiEndpoint", value=api_url)
        cdk.CfnOutput(self, "DynamoTableName", value=table.table_name)
