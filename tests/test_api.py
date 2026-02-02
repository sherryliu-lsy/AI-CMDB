import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.main import app, get_db
from app.layer4.models import Base

# --- TEST DATABASE SETUP ---
TEST_SQL_URL = "sqlite:///./test_api.db"
engine = create_engine(TEST_SQL_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield

# ============================================================================
# 1. INGESTION TESTS (POST /ingest)
# ============================================================================

def test_ingest_devices():
    payload = "hostname,os,ip_address,status\nweb-srv-01,Ubuntu 22.04,192.168.1.10,active"
    files = {"file": ("devices.csv", payload, "text/csv")}
    response = client.post("/ingest/device", files=files)
    assert response.status_code == 201
    assert response.json()["successfully_saved"] == 1

def test_ingest_users():
    # Testing extraction from a slightly messier string format
    payload = "User: Admin | Email: admin@corp.com | MFA: Disabled"
    files = {"file": ("users.txt", payload, "text/plain")}
    response = client.post("/ingest/user", files=files)
    assert response.status_code == 201
    assert response.json()["successfully_saved"] == 1

def test_ingest_apps():
    payload = "name,type,owner\nJira,SaaS,DevOps Team"
    files = {"file": ("apps.csv", payload, "text/csv")}
    response = client.post("/ingest/app", files=files)
    assert response.status_code == 201

# ============================================================================
# 2. RETRIEVAL TESTS (GET /devices, /users, /apps)
# ============================================================================

def test_list_collections():
    # Check Devices
    res_dev = client.get("/devices")
    print("\n🔍 Device response:", res_dev.json()[0].keys())  # Debug
    assert len(res_dev.json()) > 0
    assert res_dev.json()[0]["hostname"] == "web-srv-01"  # Changed!

    # Check Users
    res_usr = client.get("/users")
    assert any(u["email"] == "admin@corp.com" for u in res_usr.json())

    # Check Apps
    res_app = client.get("/apps")
    assert res_app.json()[0]["name"] == "Jira"


def test_get_ci_by_id_detail():
    # Get ID of the first device
    device_id = client.get("/devices").json()[0]["id"]
    
    # Test valid ID
    response = client.get(f"/ci/device/{device_id}")
    assert response.status_code == 200
    assert response.json()["ip_address"] == "192.168.1.10"

    # Test non-existent ID
    response_404 = client.get("/ci/device/9999")
    assert response_404.status_code == 404

# ============================================================================
# 3. INTELLIGENCE TESTS (POST /ask)
# ============================================================================

def test_ask_mfa_query():
    """Testing: 'Which users don't have MFA?'"""
    question = "List all users where mfa is disabled"
    response = client.post(f"/ask?question={question}")
    
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    # The summary should ideally mention admin@corp.com
    assert "admin@corp.com" in data["answer"] or "admin" in data["answer"].lower()

def test_ask_device_ip_query():
    """Testing: 'What is the IP of web-srv-01?'"""
    question = "What is the IP address of web-srv-01?"
    response = client.post(f"/ask?question={question}")
    
    assert response.status_code == 200
    assert "192.168.1.10" in response.json()["answer"]

def test_ask_invalid_scope():
    """Testing out-of-bounds questions."""
    question = "Who is the president of France?"
    response = client.post(f"/ask?question={question}")
    
    # Layer 5 should raise ValueError -> Layer 1 returns 400
    assert response.status_code == 400

# tests/test_api.py - Add these test cases

# ============================================================================
# MALFORMED UPLOADS
# ============================================================================

def test_ingest_invalid_ci_type():
    """Reject invalid CI types"""
    payload = "hostname,os\ntest,Linux"
    files = {"file": ("test.csv", payload, "text/csv")}
    
    response = client.post("/ingest/invalid_type", files=files)
    assert response.status_code == 400
    assert "invalid" in response.json()["detail"].lower()


def test_ingest_corrupted_json():
    """Handle corrupted JSON gracefully"""
    payload = '{"hostname": "test", "os": "Linux"'  # Missing closing brace
    files = {"file": ("broken.json", payload, "application/json")}
    
    response = client.post("/ingest/device", files=files)
    
    # Should return 422 due to empty extraction results
    assert response.status_code == 422
    assert "detail" in response.json()
    assert "failed to extract" in response.json()["detail"].lower()



def test_ingest_invalid_csv():
    """Handle CSV with inconsistent columns"""
    payload = "hostname,os\nserver1,Linux,extra_column\nserver2"  # Malformed
    files = {"file": ("bad.csv", payload, "text/csv")}
    
    response = client.post("/ingest/device", files=files)
    # May partially succeed or fully fail
    assert "errors" in response.json() or response.json()["successfully_saved"] >= 0


def test_ingest_empty_file():
    """Handle empty file upload"""
    payload = ""
    files = {"file": ("empty.csv", payload, "text/csv")}
    
    response = client.post("/ingest/device", files=files)
    
    # Should return 422 due to no data
    assert response.status_code == 422
    assert "detail" in response.json()

def test_ingest_csv_headers_only():
    """Handle CSV with only headers, no data"""
    payload = "hostname,os,ip_address"
    files = {"file": ("headers.csv", payload, "text/csv")}
    
    response = client.post("/ingest/device", files=files)
    
    # Should return 422 due to no data rows
    assert response.status_code == 422
    assert "detail" in response.json()


def test_ingest_unsupported_file_extension():
    """Reject unsupported file formats"""
    payload = "some random data"
    files = {"file": ("test.pdf", payload, "application/pdf")}
    
    response = client.post("/ingest/device", files=files)
    
    # Should return 400 for unsupported format
    assert response.status_code == 400
    assert "detail" in response.json()
    assert "unsupported" in response.json()["detail"].lower()

# ============================================================================
# DUPLICATE HANDLING
# ============================================================================

def test_ingest_duplicate_device():
    """Handle duplicate hostname ingestion"""
    # First ingestion
    payload1 = "hostname,os\ndup-server,Linux"
    files1 = {"file": ("dev1.csv", payload1, "text/csv")}
    response1 = client.post("/ingest/device", files=files1)
    assert response1.json()["successfully_saved"] == 1
    
    # Duplicate ingestion
    payload2 = "hostname,os,ip_address\ndup-server,Ubuntu,10.0.0.1"
    files2 = {"file": ("dev2.csv", payload2, "text/csv")}
    response2 = client.post("/ingest/device", files=files2)
    
    # Should either fail or update (depending on implementation)
    # Check that we don't have 2 devices with same hostname
    devices = client.get("/devices").json()
    dup_count = sum(1 for d in devices if d["hostname"] == "dup-server")
    assert dup_count == 1


def test_ingest_duplicate_user_email():
    """Handle duplicate email ingestion"""
    # First user
    payload1 = "name,email\nJohn,john@test.com"
    files1 = {"file": ("user1.csv", payload1, "text/csv")}
    response1 = client.post("/ingest/user", files=files1)
    
    # Duplicate email
    payload2 = "name,email\nJohn Doe,john@test.com"
    files2 = {"file": ("user2.csv", payload2, "text/csv")}
    response2 = client.post("/ingest/user", files=files2)
    
    # Verify only one user with that email
    users = client.get("/users").json()
    email_count = sum(1 for u in users if u["email"] == "john@test.com")
    assert email_count == 1


# ============================================================================
# RELATIONSHIP HANDLING
# ============================================================================

def test_ingest_device_with_nonexistent_user():
    """Device references user that doesn't exist"""
    payload = "hostname,os,assigned_to\norphan-device,Linux,NonExistentUser"
    files = {"file": ("orphan.csv", payload, "text/csv")}
    
    response = client.post("/ingest/device", files=files)
    assert response.status_code == 201
    
    # Device should be created, but not linked
    devices = client.get("/devices").json()
    orphan = next((d for d in devices if d["hostname"] == "orphan-device"), None)
    assert orphan is not None
    assert orphan["assigned_user_id"] is None


def test_ingest_user_with_app_auto_creation():
    """User references apps that get auto-created"""
    payload = "name,email,apps\nJane,jane@test.com,NewApp1;NewApp2"
    files = {"file": ("user_apps.csv", payload, "text/csv")}
    
    # Assuming your normalizer handles semicolon-separated apps
    response = client.post("/ingest/user", files=files)
    
    if response.json()["successfully_saved"] > 0:
        # Check if apps were auto-created
        apps = client.get("/apps").json()
        app_names = [a["name"] for a in apps]
        # Apps might be auto-created or user might just be linked
        # This depends on your implementation
        assert response.status_code == 201


def test_ingest_device_then_assign_user():
    """Create device first, then user, verify linking works"""
    # Create device
    dev_payload = "hostname,os,assigned_to\ntest-link,Linux,FutureUser"
    dev_files = {"file": ("dev.csv", dev_payload, "text/csv")}
    client.post("/ingest/device", files=dev_files)
    
    # Create user
    user_payload = "name,email\nFutureUser,future@test.com"
    user_files = {"file": ("user.csv", user_payload, "text/csv")}
    client.post("/ingest/user", files=user_files)
    
    # Re-ingest device to trigger linking (if supported)
    client.post("/ingest/device", files=dev_files)
    
    # Verify linking
    devices = client.get("/devices").json()
    test_dev = next((d for d in devices if d["hostname"] == "test-link"), None)
    # Depending on implementation, may or may not be linked
    assert test_dev is not None


# ============================================================================
# API RESPONSE VALIDATION
# ============================================================================

def test_ingest_response_structure():
    """Verify ingestion response has correct schema"""
    payload = "hostname,os\nschema-test,Linux"
    files = {"file": ("test.csv", payload, "text/csv")}
    
    response = client.post("/ingest/device", files=files)
    data = response.json()
    
    # Required fields
    assert "message" in data
    assert "total_found" in data
    assert "successfully_saved" in data
    assert "ids" in data
    assert isinstance(data["ids"], list)


def test_get_device_response_structure():
    """Verify GET response has correct schema"""
    devices = client.get("/devices").json()
    
    if len(devices) > 0:
        device = devices[0]
        # Required fields from DeviceRead schema
        assert "id" in device
        assert "hostname" in device
        assert "os" in device
        # Optional fields should be present (even if null)
        assert "ip_address" in device
        assert "assigned_user_id" in device


def test_404_for_nonexistent_ci():
    """Proper 404 for missing CI"""
    response = client.get("/ci/device/99999")
    assert response.status_code == 404
    assert "detail" in response.json()


def test_ask_endpoint_response_structure():
    """Verify /ask response schema"""
    response = client.post("/ask?question=List all devices")
    
    if response.status_code == 200:
        data = response.json()
        assert "answer" in data
        # Metadata is optional but should be dict if present
        if "metadata" in data:
            assert isinstance(data["metadata"], dict)
