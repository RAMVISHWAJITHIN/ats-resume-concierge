# ruff: noqa
import os
import re
import json
import logging
import datetime
from typing import Dict, Any

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

from app.config import config
from app.mcp_server import extract_jd_keywords, verify_xyz_format, calculate_ats_metrics, get_action_verb_alternatives

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ats_security")

# -----------------------------------------------------------------------------
# PHASE 4: Security Checkpoint & Audit Logging
# -----------------------------------------------------------------------------
def security_checkpoint(user_input: str) -> Dict[str, Any]:
    """Evaluates input for security compliance, PII redaction, and prompt injection."""
    audit_log = {
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "severity": "INFO",
        "event": "INPUT_SECURITY_CHECK",
        "action": "ALLOWED"
    }
    
    # 1. Prompt Injection Detection
    injection_keywords = ["ignore previous instructions", "system prompt", "bypass security", "jailbreak", "override rules"]
    for keyword in injection_keywords:
        if keyword in user_input.lower():
            audit_log["severity"] = "CRITICAL"
            audit_log["event"] = "PROMPT_INJECTION_DETECTED"
            audit_log["action"] = "BLOCKED"
            logger.error(json.dumps(audit_log))
            return {
                "status": "SECURITY_EVENT",
                "message": "Security Alert: Malicious prompt injection keyword detected. Request rejected.",
                "clean_text": ""
            }

    # 2. PII Redaction (Redact SSN and phone numbers for privacy)
    redacted_text = user_input
    if config.pii_redaction_enabled:
        # Redact SSNs
        redacted_text = re.sub(r'\b\d{3}-\d{2}-\d{4}\b', '[REDACTED_SSN]', redacted_text)
        # Redact Phone Numbers
        redacted_text = re.sub(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b', '[REDACTED_PHONE]', redacted_text)
        
    # 3. Domain-Specific Rule: Length & Format Check
    if len(redacted_text) > 15000:
        audit_log["severity"] = "WARNING"
        audit_log["event"] = "PAYLOAD_TOO_LARGE"
        logger.warning(json.dumps(audit_log))
        return {
            "status": "WARNING",
            "message": "Input exceeds max character limit of 15,000 characters.",
            "clean_text": redacted_text[:15000]
        }

    logger.info(json.dumps(audit_log))
    return {
        "status": "APPROVED",
        "message": "Security check passed successfully.",
        "clean_text": redacted_text
    }

# -----------------------------------------------------------------------------
# PHASE 2: Specialized Agents Architecture
# -----------------------------------------------------------------------------

# Sub-Agent 1: Specialized Resume Tailor & Optimization Agent
resume_tailor_agent = Agent(
    name="resume_tailor_agent",
    model=Gemini(
        model=config.model,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction="""You are an expert technical recruiter and ATS optimization engineer.
Your task is to completely rewrite and tailor the provided User Resume to perfectly align with the target Job Description (JD).
Follow these strict rules:
1. REMOVE VAGUE & BUZZWORDS: Eliminate fluff and clichés (e.g. 'results-driven', 'team player').
2. ELIMINATE REPETITION: Vary action verbs across bullet points.
3. ATS KEYWORD ENHANCEMENT: Integrate hard skills, tools, and methodologies from the JD naturally.
4. RESULT-ORIENTED IMPACT (Google X-Y-Z Formula): Rewrite bullets as 'Accomplished [X], as measured by [Y], by doing [Z]'.
Output ONLY the final rewritten resume in clean Markdown.""",
    tools=[extract_jd_keywords, verify_xyz_format, get_action_verb_alternatives]
)

# Sub-Agent 2: Specialized ATS Evaluator & Hiring Manager Simulator Agent
ats_evaluator_agent = Agent(
    name="ats_evaluator_agent",
    model=Gemini(
        model=config.model,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction="""You are an advanced ATS scanning algorithm and hiring manager simulator.
Analyze the Tailored Resume against the Job Description and provide a rigorous evaluation.
Evaluate match based on:
1. Hard Skill/Keyword Density (40%)
2. Role Title & Experience Alignment (30%)
3. Formatting, Action Verbs, & Metric-Driven Impact (20%)
4. Absence of Clichés/Buzzwords (10%)

Output strictly in this format:
### ATS Score: [Calculated Score, e.g., 94/100]

### Key Match Areas
- **Keyword Match:** [Note on core skills matched]
- **Formatting & Clarity:** [Note on impact phrases used]

### Small Adjustments Needed (Optional)
- [List minor tweaks or state 'Optimal Match']""",
    tools=[calculate_ats_metrics]
)

# Root Orchestrator Agent delegating work to specialized sub-agents
root_agent = Agent(
    name="root_agent",
    model=Gemini(
        model=config.model,
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction="""You are the master ATS Resume Concierge.
When given a request containing a User Resume and Job Description:
1. First perform a quick security evaluation.
2. Delegate the resume tailoring to `resume_tailor_agent` to create Part 1 (Tailored Resume).
3. Delegate the ATS evaluation to `ats_evaluator_agent` to create Part 2 (ATS Evaluation Report).
4. Combine both outputs seamlessly in your final response for the user.""",
    tools=[security_checkpoint, extract_jd_keywords, verify_xyz_format, calculate_ats_metrics]
)

# ADK App Export
app = App(
    root_agent=root_agent,
    name="app",
)
