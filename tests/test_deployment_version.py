from src.deployment_version import COMMIT_ENV_KEYS, public_deployment_version


def test_public_deployment_version_reads_only_whitelisted_values(monkeypatch):
    for key in COMMIT_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("UNRELATED_SECRET", "must-not-leak")
    assert public_deployment_version()["deployed_commit_sha"] == "unknown"
    monkeypatch.setenv("COMMIT_SHA", "abc123")
    result = public_deployment_version()
    assert result["deployed_commit_sha"] == "abc123"
    assert "must-not-leak" not in str(result)
