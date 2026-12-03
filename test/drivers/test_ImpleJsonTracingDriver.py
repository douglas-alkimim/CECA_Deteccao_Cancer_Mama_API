from io import StringIO
import pytest
from src.drivers.ImpleJsonTracingDriver import ImpleJsonTracingDriver
from src.dto.SpanRecordDTO import SpanRecordDTO


def test_rejects_untrusted_names_and_identifiers():
    driver = ImpleJsonTracingDriver(StringIO())
    with pytest.raises(ValueError):
        driver.recordSpan(SpanRecordDTO("secret", "a" * 32, "b" * 16, None, "start", "now"))
    with pytest.raises(ValueError):
        driver.recordSpan(SpanRecordDTO("http.request", "secret", "b" * 16, None, "start", "now"))
