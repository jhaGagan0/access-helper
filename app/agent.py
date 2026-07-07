# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import re
import json
import datetime
import logging
from typing import Any
from pydantic import BaseModel, Field

from google.adk.agents import Agent, LlmAgent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool, MCPToolset
from google.adk.workflow import Workflow, START, node
from google.adk.agents.context import Context
from google.adk.events.request_input import RequestInput
from google.genai import types
from mcp import StdioServerParameters

from app.config import config

# Setup logging for security and audit
logging.basicConfig(level=logging.INFO)
audit_logger = logging.getLogger("security_audit")

def log_audit(event_type: str, details: str, severity: str = "INFO"):
    log_entry = {
        "event_type": event_type,
        "details": details,
        "severity": severity,
        "timestamp": str(datetime.datetime.utcnow())
    }
    audit_logger.info(json.dumps(log_entry))

# Initialize model using config.model
gemini_model = Gemini(
    model=config.model,
    retry_options=types.HttpRetryOptions(attempts=config.max_iterations),
)

# Connect to the custom MCP server via stdio transport
mcp_toolset = MCPToolset(
    connection_params=StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "app.mcp_server"],
    )
)

# Define sub-agents
analyzer_agent = LlmAgent(
    name="analyzer_agent",
    model=gemini_model,
    instruction="""You are a specialized accessibility analyzer agent.
Your job is to examine HTML code and web content for Web Content Accessibility Guidelines (WCAG) violations.
Use the MCP tools:
- check_alt_attributes (to inspect images)
- check_heading_structure (to inspect heading hierarchy)
- check_form_labels (to inspect input label wiring)
Identify all violations clearly and present them.""",
    tools=[mcp_toolset]
)

remediation_agent = LlmAgent(
    name="remediation_agent",
    model=gemini_model,
    instruction="""You are a specialized accessibility remediation agent.
Given a list of accessibility violations or raw HTML code, generate correct, WCAG-compliant HTML snippets.
You can use the MCP tools to re-verify HTML content to ensure your fixes are correct:
- check_alt_attributes
- check_heading_structure
- check_form_labels
Explain what changes you made and provide clean corrected code.""",
    tools=[mcp_toolset]
)

orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=gemini_model,
    instruction="""You are the main coordinator for the Web Accessibility Helper.
Your goals:
1. Handle user requests. They may provide HTML code or ask questions about web accessibility.
2. Delegate analysis to 'analyzer_agent' using the 'analyzer_tool'.
3. Delegate remediation code fixing to 'remediation_agent' using the 'remediation_tool'.
Explain what you are doing, coordinate the execution of these sub-agents, and present the final findings.
If the user wants remediation code, remind them that their approval will be requested before applying the changes.""",
    tools=[
        AgentTool(agent=analyzer_agent),
        AgentTool(agent=remediation_agent),
    ]
)

# Workflow node: Security Checkpoint
@node
async def security_checkpoint(ctx: Context) -> None:
    """Performs input sanitation, prompt injection checks, and logs audit events."""
    user_msg = ctx.user_content.parts[0].text if ctx.user_content and ctx.user_content.parts else ""
    
    # 1. PII scrubbing: scrub emails and phone numbers
    email_pattern = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
    phone_pattern = r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b"
    cleaned_msg = re.sub(email_pattern, "[REDACTED_EMAIL]", user_msg)
    cleaned_msg = re.sub(phone_pattern, "[REDACTED_PHONE]", cleaned_msg)
    
    # 2. Prompt injection checks
    injection_keywords = ["ignore previous instructions", "system prompt", "you must instead", "jailbreak", "override instructions"]
    is_injection = any(keyword in cleaned_msg.lower() for keyword in injection_keywords)
    if is_injection:
        log_audit("PROMPT_INJECTION_DETECTED", f"Input contained injection keywords. Raw msg: {cleaned_msg}", "CRITICAL")
        ctx.state["security_violation"] = "Prompt injection attempt detected."
        ctx.route = "SECURITY_EVENT"
        return

    # 3. Domain-specific rule: content filter against malicious script injection
    dangerous_tags = ["<script", "javascript:", "onload=", "onerror=", "onclick="]
    has_dangerous_tags = any(tag in cleaned_msg.lower() for tag in dangerous_tags)
    if has_dangerous_tags:
        log_audit("DANGEROUS_HTML_DETECTED", f"Input contained dangerous tags/handlers. Raw msg: {cleaned_msg}", "WARNING")
        ctx.state["security_violation"] = "Dangerous script or tag detected. Only static HTML is permitted."
        ctx.route = "SECURITY_EVENT"
        return

    log_audit("INPUT_CLEANED", "User input passed all security checks successfully.", "INFO")
    ctx.state["sanitized_input"] = cleaned_msg
    ctx.route = "CLEAN"

# Workflow node: Security Violation Handler
@node
async def security_violation_handler(ctx: Context) -> str:
    """Reports security violation and rejects request."""
    violation = ctx.state.get("security_violation", "Security check failed.")
    return f"⚠️ **Access Denied**: {violation}"

# Workflow node: Orchestrator executor
@node(rerun_on_resume=True)
async def run_orchestrator(ctx: Context) -> Any:
    """Runs the main orchestrator agent or processes human-in-the-loop approvals."""
    user_input = ctx.state.get("sanitized_input", "")
    
    # Check if we are resuming from a human-in-the-loop approval step
    interrupt_id = "remediation_approval"
    if interrupt_id in ctx.resume_inputs:
        user_choice = ctx.resume_inputs[interrupt_id]
        if str(user_choice).lower().strip() in ["yes", "approved", "approve"]:
            log_audit("REMEDIATION_APPROVED", "User approved the suggested accessibility fixes.", "INFO")
            suggested_fix = ctx.state.get("suggested_fix", "")
            return f"✅ **Remediation Approved!** Here is your accessible code:\n\n{suggested_fix}"
        else:
            log_audit("REMEDIATION_DENIED", "User rejected the suggested accessibility fixes.", "WARNING")
            return "❌ **Remediation Rejected.** If you want different fixes, please provide feedback or edit your request."

    # Run the orchestrator agent
    orchestrator_runner = ctx.run_node(orchestrator_agent, node_input=user_input)
    response = await orchestrator_runner
    
    text_response = ""
    if response and hasattr(response, "parts") and response.parts:
        text_response = response.parts[0].text or ""
    elif isinstance(response, str):
        text_response = response

    # Check if remediation fixes were requested and generated in the response
    is_remediation_request = any(w in user_input.lower() for w in ["remediate", "fix", "correct", "replace"])
    has_code_block = "```html" in text_response or "```" in text_response
    
    if is_remediation_request and has_code_block:
        # Extract the code block for the user's review
        code_blocks = re.findall(r"```(?:html)?\s*(.*?)\s*```", text_response, re.DOTALL)
        suggested_fix = code_blocks[0] if code_blocks else text_response
        
        ctx.state["suggested_fix"] = text_response
        log_audit("REMEDIATION_PENDING_APPROVAL", "Suggested remediation requires human approval.", "INFO")
        
        # Pause and ask the human user for approval
        return RequestInput(
            interrupt_id=interrupt_id,
            message="Please review the suggested accessibility fixes below. Do you approve applying these changes? (Reply 'yes' or 'no')",
            payload={"suggested_fix": suggested_fix}
        )

    return text_response

# Define the Workflow Graph
app_workflow = Workflow(
    name="accessibility_workflow",
    description="Analyzes HTML and remediates WCAG violations with human approval.",
    edges=[
        (
            START,
            security_checkpoint,
            {
                "CLEAN": run_orchestrator,
                "SECURITY_EVENT": security_violation_handler,
            },
        )
    ],
)

# App wrapping
app = App(
    root_agent=app_workflow,
    name="app",
)
