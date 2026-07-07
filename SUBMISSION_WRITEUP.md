# Project Submission Write-Up: Access Helper

## Problem Statement

Web accessibility is a critical requirement under ADA compliance and WCAG standards. However, developers often overlook accessibility features like image alt text, heading hierarchy, and input form labels due to lack of specialized knowledge, time constraints, or oversight. This creates major access barriers for visually impaired users relying on screen readers or keyboard navigation. 

Access Helper addresses this gap by providing an intelligent, secure, and automated agent system that scans code, detects WCAG violations, and suggests ready-to-apply fixes while maintaining human supervision over code modifications.

## Solution Architecture

```mermaid
graph TD
    START -->|Input Message| SC[Security Checkpoint]
    SC -->|SECURITY_EVENT| SVH[Security Violation Handler]
    SC -->|CLEAN| RO[Run Orchestrator]
    
    RO -->|Delegates| OA[Orchestrator Agent]
    OA -->|check_alt_attributes / check_heading_structure / check_form_labels| MCP[MCP Server]
    OA -->|AgentTool| AA[Analyzer Agent]
    OA -->|AgentTool| RA[Remediation Agent]
    
    RO -->|remediation_approval| HITL{Human Approval?}
    HITL -->|Yes / Approved| Final[Approved Code Output]
    HITL -->|No / Rejected| Reject[Rejection Notification]
```

## Concepts Used

1. **ADK Workflow Graph**: Implemented in [agent.py](file:///c:/Users/91997/Downloads/adk-workspace/access-helper/app/agent.py#L198) using `Workflow` and conditional routing edges to structure the execution flow from input validation to orchestration.
2. **LlmAgent**: Three specialized agents (`orchestrator_agent`, `analyzer_agent`, `remediation_agent`) are defined in [agent.py](file:///c:/Users/91997/Downloads/adk-workspace/access-helper/app/agent.py#L54) to encapsulate analyzer, remediation, and coordination tasks.
3. **AgentTool**: Used in [agent.py](file:///c:/Users/91997/Downloads/adk-workspace/access-helper/app/agent.py#L88) to register sub-agents as tools for the orchestrator agent, enabling hierarchal delegation.
4. **MCP Server**: Implemented in [mcp_server.py](file:///c:/Users/91997/Downloads/adk-workspace/access-helper/app/mcp_server.py) and registered as an `MCPToolset` in [agent.py](file:///c:/Users/91997/Downloads/adk-workspace/access-helper/app/agent.py#L53) to perform regex-based, deterministic HTML checks.
5. **Security Checkpoint**: Implemented in [agent.py](file:///c:/Users/91997/Downloads/adk-workspace/access-helper/app/agent.py#L95) to clean inputs, detect injection attempts, check domain safety rules, and write structured audit logs.
6. **Agents CLI**: Project scaffolded and dependencies handled via the `agents-cli` framework.

## Security Design

- **PII Scrubbing**: Built-in regex matches and redacts emails and phone numbers from user messages, preventing accidental leakage of user PII to public LLMs.
- **Prompt Injection Detection**: Monitors input for common override patterns (e.g. "ignore previous instructions") and reroutes attempts to the `security_violation_handler`.
- **Domain Content Filtering**: Rejects HTML inputs containing executable script tags (`<script>`) or inline event handlers (`onload`, `onerror`), protecting the execution environment from malicious code execution.
- **Structured Audit Logging**: Outputs structured JSON audit logs detailing every security result and severity level, maintaining a robust security ledger.

## MCP Server Design

The server is built using the standard Python MCP SDK with stdio transport, exposing three helper tools:
- **`check_alt_attributes`**: Scans HTML code to ensure all `<img>` tags have descriptive `alt` attributes, flagging any tags lacking it or containing empty values.
- **`check_heading_structure`**: Verifies that heading levels (`<h1>` through `<h6>`) progress sequentially, warning if the hierarchy skips levels.
- **`check_form_labels`**: Inspects form input fields to verify programmatic linkage (matching `id` and `for`) with corresponding `<label>` tags.

## Human-in-the-Loop (HITL) Flow

To prevent unauthorized, incorrect, or unsafe HTML modifications on live codebases, Access Helper requires explicit user approval before final remediation suggestions are displayed. When a remediation request generates HTML code changes, the workflow yields a `RequestInput` interrupt event that pauses execution. The workflow waits for user reply (`yes` or `no`) in the playground and resumes to output the final remediation results only if approved.

## Demo Walkthrough

1. **Standard Scanning (Case 1)**: User inputs HTML code asking to identify violations. The system parses it using MCP tools and produces a checklist of WCAG issues.
2. **Auto-Remediation (Case 2)**: User asks to fix HTML. The system coordinates changes, pauses to present the proposed HTML correction, and outputs the corrected code upon receiving approval.
3. **Prompt Injection Block (Case 3)**: User inputs an injection prompt. The system intercepts the instruction at the security checkpoint, logs a critical violation, and returns an access denied warning.

## Impact & Value Statement

Access Helper simplifies accessibility compliance by transforming manual auditing into an automated, interactive review. Web developers, accessibility auditors, and content creators benefit from immediate WCAG feedback and safe, guided code corrections. By integrating secure scanning and human authorization, Access Helper makes it easy to build accessible web apps without compromising on security.
