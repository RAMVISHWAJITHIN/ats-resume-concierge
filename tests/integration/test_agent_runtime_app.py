import os

import pytest

pytestmark = pytest.mark.live


@pytest.mark.skipif(
    not os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("INTEGRATION_TEST") != "TRUE",
    reason="Agent Runtime integration requires GCP project configuration",
)
def test_agent_runtime_placeholder() -> None:
    from app.agent_runtime_app import AgentEngineApp

    assert AgentEngineApp is not None
