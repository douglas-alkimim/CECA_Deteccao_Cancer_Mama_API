from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.WebSessionServiceDTO import WebSessionServiceDTO


def test_preserves_auth_csrf_cookie_value_and_expiry():
    auth = AuthContextDTO("owner", "Demo", None, ["user"])
    dto = WebSessionServiceDTO(auth, "csrf", "opaque-session", "expires")

    assert dto.auth is auth
    assert (dto.csrf_token, dto.session_token, dto.expires_at) == (
        "csrf", "opaque-session", "expires"
    )
