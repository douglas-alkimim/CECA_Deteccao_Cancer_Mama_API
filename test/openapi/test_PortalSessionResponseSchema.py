from src.openapi.PortalSessionResponseSchema import PortalSessionResponseSchema


def test_session_response_is_authenticated_and_contains_no_cookie_token_field():
    response = PortalSessionResponseSchema(
        user={"id": "owner", "name": "Demo"}, csrf_token="csrf", expires_at="expires"
    )

    assert response.model_dump() == {
        "authenticated": True,
        "user": {"id": "owner", "name": "Demo"},
        "csrf_token": "csrf",
        "expires_at": "expires",
    }
    assert "session_token" not in PortalSessionResponseSchema.model_fields
