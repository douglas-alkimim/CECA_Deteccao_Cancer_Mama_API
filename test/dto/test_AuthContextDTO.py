from src.dto.AuthContextDTO import AuthContextDTO


def test_auth_context_serializes_only_identity_and_roles():
    dto = AuthContextDTO("owner-id", "Synthetic owner", "token-id", ["user"], "session-id")

    assert dto.toDict() == {
        "owner_id": "owner-id", "user_name": "Synthetic owner",
        "token_id": "token-id", "roles": ["user"],
    }
    assert "patient_context" not in dto.toDict()
    assert "token" not in dto.toDict()
    assert "web_session_id" not in dto.toDict()
