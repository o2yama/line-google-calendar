#!/usr/bin/env python3
"""CDK app entrypoint."""
import os

import aws_cdk as cdk
from dotenv import load_dotenv

from line_calendar_stack import LineCalendarStack

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

stage = os.getenv("DEPLOYMENT_STAGE", "dev")

app = cdk.App()
LineCalendarStack(app, f"LineGoogleCalendar-{stage}", stage=stage)
app.synth()
