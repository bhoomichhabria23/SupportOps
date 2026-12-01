from app.config import Settings


def test_empty_environment_value_does_not_override_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("AGENT_INVITE_CODE=file-invite-code\n", encoding="utf-8")
    monkeypatch.setenv("AGENT_INVITE_CODE", "")

    settings = Settings(_env_file=env_file)

    assert settings.agent_invite_code == "file-invite-code"
