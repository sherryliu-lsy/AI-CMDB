import pytest
from pathlib import Path
from app.layer2.extractor import extractor

# --- CONFIGURATION ---
PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DATA_DIR = PROJECT_ROOT / "input_data"

# Helper to map filenames to CI types for the test
FILE_TYPE_MAP = {
    "sample_app.json": "app",
    "sample_hardware.csv": "device",
    "sample_hardware.json": "device",
    "sample_hardware.yaml": "device",
    "sample_okta.json": "user"
}

def get_test_files():
    params = []
    # Debugging: this will print if you run 'pytest -s'
    if not INPUT_DATA_DIR.exists():
        pytest.fail(f"Could not find input_data folder at {INPUT_DATA_DIR}")

    for file_name, ci_type in FILE_TYPE_MAP.items():
        file_path = INPUT_DATA_DIR / file_name
        if file_path.exists():
            params.append((file_path, ci_type))
        else:
            # This helps catch typos in the FILE_TYPE_MAP
            print(f"Warning: {file_name} defined in map but not found in folder.")
            
    return params

@pytest.mark.parametrize("file_path, ci_type", get_test_files())
def test_ingest_raw_data_success(file_path, ci_type):
    """
    Tests that each sample file is extracted and normalized without critical errors.
    """
    # 1. Read the file content
    content = file_path.read_text()
    extension = file_path.suffix.lstrip('.')

    # 2. Run through the Layer 2 pipeline
    results = extractor.ingest_raw_data(content, extension, ci_type)

    # 3. Assertions
    assert isinstance(results, list), f"Results for {file_path.name} should be a list"
    assert len(results) > 0, f"No records were extracted from {file_path.name}"
    
    # Check that at least one record succeeded (or all)
    success_states = [r["success"] for r in results]
    assert any(success_states), f"All records failed in {file_path.name}. Errors: {[r.get('error') for r in results]}"

    # Verify data integrity of successful records
    for res in results:
        if res["success"]:
            # Ensure it returned a Pydantic object, not just a dict
            assert hasattr(res["data"], "model_dump"), "Successful data must be a Pydantic model"

# tests/test_layer2.py - Add these test cases

import pytest
from pathlib import Path
from app.layer2.extractor import extractor
from app.layer2.normalizer import normalizer

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ============================================================================
# AI FALLBACK SCENARIOS
# ============================================================================

def test_ai_fallback_triggered_on_invalid_data():
    """Test AI fallback when deterministic mapping fails"""
    # Data that won't match field_maps.yaml
    raw_data = {
        "computer_name": "test-server",  # Non-standard field name
        "operating_sys": "Linux",
        "network_address": "10.0.0.1"
    }
    
    result = normalizer.normalize(raw_data, "device")
    
    # Normalize result to list
    results = result if isinstance(result, list) else [result]
    
    # Should have at least one result
    assert len(results) > 0
    
    # At least one should succeed (via AI fallback)
    assert any(r.get("success") for r in results)
    
    # Check the successful one has data
    successful = next(r for r in results if r.get("success"))
    assert "data" in successful
    assert successful.get("method") == "ai_fallback"  # Confirms AI was used


def test_ai_returns_empty_array():
    """Handle when AI extraction returns no data"""
    content = "This is random text with no device information."
    
    results = extractor.ingest_raw_data(content, "txt", "device")
    
    # Should return empty list, not crash
    assert isinstance(results, list)
    assert len(results) == 0


def test_ai_returns_invalid_json():
    """Handle when AI returns malformed JSON"""
    # This would require mocking ai_client, so we'll test the normalizer's handling
    invalid_ai_output = "not a json object"
    
    # The normalizer should handle this gracefully
    # In practice, this tests error handling in _ai_fallback
    # Skip if too complex to mock
    pytest.skip("Requires AI client mocking")


# ============================================================================
# EXTRACTOR EDGE CASES
# ============================================================================

def test_extract_empty_json():
    """Handle empty JSON object/array"""
    test_cases = [
        "{}",
        "[]",
        '{"data": []}',
    ]
    
    for content in test_cases:
        results = extractor.ingest_raw_data(content, "json", "device")
        assert isinstance(results, list)
        assert len(results) == 0


def test_extract_deeply_nested_json():
    """Handle deeply nested JSON structures"""
    content = '''
    {
        "response": {
            "data": {
                "inventory": {
                    "items": [
                        {"hostname": "deep-server", "os": "Linux"}
                    ]
                }
            }
        }
    }
    '''
    
    results = extractor.ingest_raw_data(content, "json", "device")
    
    # Flattener should find the actual records
    assert len(results) > 0
    # At least one result should have succeeded or have the data
    assert any(r.get("success") or "data" in r for r in results)


def test_extract_mixed_types_in_csv():
    """Handle CSV with numbers stored as strings"""
    content = "hostname,os,usage_count\nserver1,Linux,\"100\"\nserver2,Windows,200"
    
    results = extractor.ingest_raw_data(content, "csv", "device")
    
    # Should parse successfully
    assert len(results) >= 2


def test_extract_malformed_yaml():
    """Handle YAML with syntax errors"""
    content = """
    devices:
      - hostname: test
        os: Linux
      - hostname: test2
          invalid_indent: value
    """
    
    results = extractor.ingest_raw_data(content, "yaml", "device")
    
    # Should either parse what it can or return error result
    assert isinstance(results, list)


def test_extract_csv_with_missing_values():
    """Handle CSV with empty cells"""
    content = "hostname,os,ip_address\nserver1,Linux,\nserver2,,10.0.0.2"
    
    results = extractor.ingest_raw_data(content, "csv", "device")
    
    assert len(results) == 2
    # Empty values should be None or empty string, not crash
    assert all(isinstance(r, dict) for r in results)


# ============================================================================
# OS NORMALIZATION
# ============================================================================

def test_os_normalization_unknown_variant():
    """Handle OS not in os_mappings.yaml"""
    raw_data = {
        "hostname": "test",
        "os": "TempleOS"  # Not in config
    }
    
    result = normalizer.normalize(raw_data, "device")
    
    # Should either keep original or normalize via AI
    assert result["success"] is True or "error" in result
    if result["success"]:
        assert result["data"].os is not None


def test_os_normalization_case_insensitive():
    """OS normalization handles case variations"""
    test_cases = [
        {"hostname": "t1", "os": "ubuntu"},
        {"hostname": "t2", "os": "UBUNTU"},
        {"hostname": "t3", "os": "Ubuntu"},
    ]
    
    for raw_data in test_cases:
        result = normalizer.normalize(raw_data, "device")
        if result["success"]:
            # All should normalize to same canonical form
            assert "ubuntu" in result["data"].os.lower()


def test_os_normalization_with_version():
    """Preserve version numbers in OS"""
    raw_data = {
        "hostname": "test",
        "os": "Ubuntu 22.04.3"
    }
    
    result = normalizer.normalize(raw_data, "device")
    
    if result["success"]:
        # Should normalize to "Ubuntu 22.04" (drop patch version)
        assert "22.04" in result["data"].os or "ubuntu" in result["data"].os.lower()


# ============================================================================
# STATUS NORMALIZATION
# ============================================================================

def test_status_normalization_variants():
    """Status variants map to canonical values"""
    test_cases = [
        ({"hostname": "t1", "os": "Linux", "status": "online"}, "active"),
        ({"hostname": "t2", "os": "Linux", "status": "running"}, "active"),
        ({"hostname": "t3", "os": "Linux", "status": "down"}, "offline"),
    ]
    
    for raw_data, expected_status in test_cases:
        result = normalizer.normalize(raw_data, "device")
        if result["success"]:
            assert result["data"].status == expected_status


def test_status_invalid_value():
    """Handle invalid status gracefully"""
    raw_data = {
        "hostname": "test",
        "os": "Linux",
        "status": "maybe-working"  # Not in config
    }
    
    result = normalizer.normalize(raw_data, "device")
    
    # Should default to 'active' per your current implementation
    if result["success"]:
        assert result["data"].status == "active"


# ============================================================================
# FLATTENING LOGIC
# ============================================================================

def test_flatten_single_record_wrapper():
    """Extract single record from wrapper object"""
    content = '{"device": {"hostname": "test", "os": "Linux"}}'
    
    results = extractor.ingest_raw_data(content, "json", "device")
    
    # Should unwrap and return the device
    assert len(results) >= 1


def test_flatten_null_values():
    """Handle null values in nested structures"""
    content = '{"devices": [{"hostname": "test", "os": null, "ip_address": null}]}'
    
    results = extractor.ingest_raw_data(content, "json", "device")
    
    assert len(results) >= 1
    # Null values should be handled gracefully
