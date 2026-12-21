from pipelines.statsbomb_open_data.persistence import _sanitize_error


def test_sanitize_error_redacts_database_credentials_and_secret_assignments() -> None:
    error = RuntimeError(
        "failed postgresql+psycopg://db-user:db-password@localhost/entrelinhas_test "
        "password='another-password' token=sample-token "
        "access_token='another-token' "
        "https://web-user:web-password@example.test/path"
    )

    message = _sanitize_error(error)

    assert "db-user" not in message
    assert "db-password" not in message
    assert "another-password" not in message
    assert "sample-token" not in message
    assert "another-token" not in message
    assert "web-user" not in message
    assert "web-password" not in message
    assert message.count("[REDACTED]") == 5
