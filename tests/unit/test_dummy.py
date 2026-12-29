"""Replaced by real unit tests in this directory."""

from app.security.checkpoint import security_checkpoint


def test_security_checkpoint_allows_normal_resume() -> None:
    result = security_checkpoint("Jane Doe\nSoftware engineer with Python experience.")
    assert result["status"] == "APPROVED"
