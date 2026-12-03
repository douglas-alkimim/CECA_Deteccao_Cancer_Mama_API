from src.openapi.OpenApiResponses import CREATE_LAUDO_RESPONSES, GET_LAUDO_RESPONSES, GET_PRE_REPORT_PDF_RESPONSES


def test_response_contract_includes_auth_limits_and_pdf_conflict():
    assert {202, 401, 429, 503} <= CREATE_LAUDO_RESPONSES.keys()
    assert {200, 202, 403, 404} <= GET_LAUDO_RESPONSES.keys()
    assert {200, 403, 409} <= GET_PRE_REPORT_PDF_RESPONSES.keys()
    assert "Retry-After" in CREATE_LAUDO_RESPONSES[429]["headers"]
