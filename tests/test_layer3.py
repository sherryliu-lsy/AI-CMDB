import pytest, sys, os
from pydantic import ValidationError
from app.layer3.schemas import DeviceCreate, UserCreate, AppCreate

# ============================================================================
# GROUP 1: DEVICE "HARD CUTOFF" TESTS
# ============================================================================
def test_device_validation_logic():
    # TEST: Valid Input (Standard)
    assert DeviceCreate(hostname="prod-web-01", os="Linux", ip_address="127.0.0.1")

    # FAILURE: Missing Required Field (hostname)
    with pytest.raises(ValidationError):
        DeviceCreate(os="Linux")

    # FAILURE: Missing Required Field (os)
    with pytest.raises(ValidationError):
        DeviceCreate(hostname="laptop-01")

    # FAILURE: Invalid IP Pattern (Regex check)
    bad_ips = ["999.999.999.999", "10.0.1", "string-ip", "1.2.3.4.5"]
    for ip in bad_ips:
        with pytest.raises(ValidationError):
            DeviceCreate(hostname="t", os="l", ip_address=ip)

    # NEW: Invalid status gets normalized to "active" (no error raised)
    device = DeviceCreate(hostname="t", os="l", status="not-a-valid-status")
    assert device.status == "active"  # Normalized to default


# ============================================================================
# GROUP 2: USER "HARD CUTOFF" TESTS
# ============================================================================
def test_user_validation_logic():
    # TEST: Valid Input with Alias (mfa_status -> mfa_enabled)
    user = UserCreate(name="John", email="j@me.com", mfa_status=True)
    assert user.mfa_enabled is True

    # FAILURE: Invalid Email Format
    with pytest.raises(ValidationError):
        UserCreate(name="John", email="not-an-email")

    # FAILURE: Wrong Type for Boolean (MFA)
    with pytest.raises(ValidationError):
        UserCreate(name="John", email="j@e.com", mfa_status="Yes") # Must be bool


# ============================================================================
# GROUP 3: APP "HARD CUTOFF" TESTS
# ============================================================================
def test_app_validation_logic():
    # TEST: Valid Input
    assert AppCreate(name="GitHub", type="SaaS", integrations=["Okta"])

    # FAILURE: Negative Usage Count (Constraints)
    with pytest.raises(ValidationError):
        AppCreate(name="App", usage_count=-10)

    # FAILURE: Integrations must be a List
    with pytest.raises(ValidationError):
        AppCreate(name="App", integrations="Okta") # Should be ["Okta"]

    # FAILURE: Invalid App Type Enum
    with pytest.raises(ValidationError):
        AppCreate(name="App", type="Legacy-Software")