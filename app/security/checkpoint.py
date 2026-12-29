"""Security checkpoint preserved from the original agent and expanded for the web API."""

from __future__ import annotations

import datetime
import json
import logging
from typing import Any

from app.config import get_settings
from app.security.injection import detect_injection
from app.security.pii import redact_high_risk_pii

logger = logging.getLogger("ats_security")


def security_checkpoint(user_input: str) -> dict[str, Any]:
    """Evaluate input for injection, high-risk PII, and size limits.

    Resume contact details (email, phone) are preserved because they belong on a
    resume. SSNs, payment cards, passport, and bank numbers are redacted.
    Document contents are never written to logs.
    """
    settings = get_settings()
    audit_log = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
        "severity": "INFO",
        "event": "INPUT_SECURITY_CHECK",
        "action": "ALLOWED",
        "input_chars": len(user_input or ""),
    }

    if not user_input or not user_input.strip():
        audit_log["severity"] = "WARNING"
        audit_log["event"] = "EMPTY_INPUT"
        audit_log["action"] = "BLOCKED"
        logger.warning(json.dumps(audit_log))
        return {
            "status": "WARNING",
            "message": "Input is empty.",
            "clean_text": "",
        }

    if settings.injection_detection_enabled:
        injection = detect_injection(user_input)
        hard_block = any(
            token in user_input.lower()
            for token in ["ignore previous", "ignore all previous", "system prompt", "jailbreak", "developer mode"]
        )
        if injection.blocked and hard_block:
            audit_log["severity"] = "CRITICAL"
            audit_log["event"] = "PROMPT_INJECTION_DETECTED"
            audit_log["action"] = "BLOCKED"
            audit_log["match_count"] = len(injection.matches)
            logger.error(json.dumps(audit_log))
            return {
                "status": "SECURITY_EVENT",
                "message": "Security Alert: Malicious prompt injection pattern detected. Request rejected.",
                "clean_text": "",
            }

    redacted_text = user_input
    if settings.pii_redaction_enabled:
        redacted_text = redact_high_risk_pii(user_input)

    if len(redacted_text) > settings.max_text_chars:
        audit_log["severity"] = "WARNING"
        audit_log["event"] = "PAYLOAD_TOO_LARGE"
        audit_log["action"] = "BLOCKED"
        logger.warning(json.dumps(audit_log))
        return {
            "status": "WARNING",
            "message": f"Input exceeds max character limit of {settings.max_text_chars:,} characters.",
            "clean_text": "",
        }

    logger.info(json.dumps(audit_log))
    return {
        "status": "APPROVED",
        "message": "Security check passed successfully.",
        "clean_text": redacted_text,
    }
