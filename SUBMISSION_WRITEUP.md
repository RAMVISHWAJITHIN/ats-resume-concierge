# Submission Writeup — ats-resume-concierge

## Problem Statement
Job seekers frequently struggle to bypass automated Applicant Tracking Systems (ATS) because generic resumes lack exact keyword density, modern architectural vocabulary, and quantifiable impact metrics. Manual tailoring per job application is incredibly tedious and time-consuming.

## Solution Architecture
`ats-resume-concierge` is a multi-agent AI application built on Google ADK 2.0 that automates resume tailoring and ATS evaluation.

```mermaid
graph TD
    User([User Input]) --> Security[Security Node]
    Security --> Root[Root Orchestrator]
    Root --> Tailor[Resume Tailor Agent]
    Root --> Evaluator[ATS Evaluator Agent]
    Tailor --> MCP[MCP Server Tools]
    Evaluator --> MCP
```

## Key Concepts Used

1. **ADK Multi-Agent Architecture**:
   - `root_agent` (`app/agent.py`): Orchestrates workflow and delegates tasks.
   - `resume_tailor_agent` (`app/agent.py`): Specialized sub-agent for X-Y-Z bullet rewrites.
   - `ats_evaluator_agent` (`app/agent.py`): Specialized sub-agent simulating ATS algorithm scoring.
2. **MCP Server Integration**:
   - Implemented in `app/mcp_server.py` using FastMCP. Exposes domain-specific tools: `extract_jd_keywords`, `verify_xyz_format`, `calculate_ats_metrics`, and `get_action_verb_alternatives`.
3. **Security Checkpoint**:
   - `security_checkpoint` in `app/agent.py` scrubs PII (SSN/Phone) and blocks prompt injections with JSON audit logs.
4. **Agents CLI & Scaffold**:
   - Built using `agents-cli scaffold` targeting `agent_runtime`.

## Security Design
- **PII Scrubbing**: Automatically detects and replaces sensitive phone numbers and social security numbers before LLM processing.
- **Prompt Injection Defense**: Filters adversarial keywords to prevent hijacking orchestrator state.
- **Structured Audit Logging**: Emits machine-readable JSON logs for audit compliance.

## MCP Server Design
The standalone FastMCP server isolates domain logic from agent prompting. Tools evaluate text metric density independently and recommend strong action verb alternatives.

## Human-in-the-Loop (HITL) Flow
Users interactively review tailored markdown resumes and ATS scores in the playground UI prior to exporting finalized documents.

## Impact & Value Statement
Empowers job seekers to elevate application match rates to 90%+ in seconds, bridging the gap between talent and recruitment filters.
