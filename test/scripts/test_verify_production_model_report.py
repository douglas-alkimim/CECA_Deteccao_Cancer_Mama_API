from scripts.verify_production_model_report import verify


def test_canonical_model_report_reconciles_with_retained_metrics():
    result = verify()
    assert result["status"] == "passed"
    assert result["facts"]["route_errors"] == 128
    assert result["missing_fragments"] == []
