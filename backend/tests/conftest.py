import pytest

from app.main import app
from app.routes.auth import require_agent


@pytest.fixture
def authenticated_agent():
    app.dependency_overrides[require_agent] = lambda: {
        "id": "test-agent",
        "full_name": "Avery Patel",
        "email": "avery@example.test",
        "role": "agent",
    }
    yield
    app.dependency_overrides.pop(require_agent, None)
