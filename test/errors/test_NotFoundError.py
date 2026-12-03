from src.errors.NotFoundError import NotFoundError


def test_not_found_error_has_independent_empty_details():
    first, second = NotFoundError("not_found", "Not found"), NotFoundError("not_found", "Not found")
    first.details["synthetic"] = True
    assert second.details == {} and str(second) == "Not found"
