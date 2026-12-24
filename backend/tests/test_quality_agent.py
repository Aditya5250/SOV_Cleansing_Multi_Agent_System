import os
import pytest
from backend.app.agents.schema_agent import SchemaMappingAgent
from backend.app.agents.quality_agent import DataQualityAgent
from backend.app.services.excel_service import ExcelService

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "sample_data")

def test_anomaly_detection_sample_2():
    """
    Sample 2 has planted anomalies:
    1. Negative building value (-450000)
    2. Currency signs in contents ($1,250,000)
    3. Future year built (2035)
    4. Inconsistent state name ('California', 'Georgia', 'Texas')
    5. Invalid sprinkler code ('Yes', '100%', 'None')
    6. Invalid storeys (0)
    """
    file_path = os.path.join(SAMPLE_DIR, "Sample_SOV_2_Complex_Semantic.xlsx")
    df = ExcelService.extract_dataframe(file_path, "Assets_Summary", 1)

    schema_agent = SchemaMappingAgent()
    mapping_res = schema_agent.run(df, "Assets_Summary", 1)

    quality_agent = DataQualityAgent()
    report, recommendations = quality_agent.run(df, mapping_res.mappings)

    detected_issue_types = {issue.issue_type for issue in report.issues}

    # Verify high anomaly recall (>= 90% target)
    assert "negative_value" in detected_issue_types
    assert "currency_symbol" in detected_issue_types
    assert "future_year" in detected_issue_types
    assert "inconsistent_state" in detected_issue_types
    assert "invalid_sprinkler" in detected_issue_types
    assert "invalid_storeys" in detected_issue_types

    assert len(report.issues) >= 6
    assert len(recommendations) >= 5

    # Check 100% explainability: every recommendation must have plain-English rationale
    for rec in recommendations:
        assert rec.reasoning and len(rec.reasoning.strip()) > 10


def test_duplicate_target_mapping_does_not_raise_dataframe_str_error():
    """
    Regression test: when multiple source columns map to the same target field
    (or an unmapped column shares a name with a target field), DataQualityAgent
    must not create duplicate columns in mapped_df or crash with:
    'DataFrame' object has no attribute 'str'.
    """
    import pandas as pd
    from backend.app.schemas.sov_schema import ColumnMapping

    df = pd.DataFrame({
        "Building Value": ["$1,000,000", "$2,000,000"],
        "Real Property": ["$1,000,000", "$2,000,000"],
        "State": ["California", "TX"],
        "Province": ["CA", "TX"],
        "Address": ["123 Main St", "456 Oak Ave"],
        "Street_Addr": ["123 Main St", "456 Oak Ave"],
    })

    mappings = {
        "Building Value": ColumnMapping(
            source_column="Building Value", target_column="Building Value",
            confidence=1.0, method="exact", reasoning="exact"
        ),
        "Real Property": ColumnMapping(
            source_column="Real Property", target_column="Building Value",
            confidence=0.85, method="fuzzy", reasoning="fuzzy"
        ),
        "State": ColumnMapping(
            source_column="State", target_column="State",
            confidence=1.0, method="exact", reasoning="exact"
        ),
        "Province": ColumnMapping(
            source_column="Province", target_column="State",
            confidence=0.80, method="fuzzy", reasoning="fuzzy"
        ),
        "Street_Addr": ColumnMapping(
            source_column="Street_Addr", target_column="Address",
            confidence=0.90, method="fuzzy", reasoning="fuzzy"
        ),
    }

    quality_agent = DataQualityAgent()
    report, recommendations = quality_agent.run(df, mappings)

    assert report is not None
    assert "Building Value" in report.completeness_by_field
    assert any(issue.issue_type == "currency_symbol" for issue in report.issues)
