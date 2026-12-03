import pytest
from pydantic import ValidationError

from src.openapi.PortalLoginRequestSchema import PortalLoginRequestSchema


def test_login_request_has_bounded_fields_and_forbids_extra_data():
    assert PortalLoginRequestSchema(login="demo", password="password").login == "demo"
    with pytest.raises(ValidationError):
        PortalLoginRequestSchema(login="ab", password="password")
    with pytest.raises(ValidationError):
        PortalLoginRequestSchema(login="demo", password="password", token="leak")
