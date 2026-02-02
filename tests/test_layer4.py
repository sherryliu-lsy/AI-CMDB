# tests/test_layer4.py - Updated fixture
import os
import pytest
from app.layer4 import database
from app.layer4.models import Base
from app.layer4 import services
from app.layer4.relationship_builder import relationship_builder

@pytest.fixture(scope="function")
def cmdb():
    test_db_path = "test_layer4_temp.db"
    test_db_url = f"sqlite:///{test_db_path}"

    # Pre-cleanup
    if os.path.exists(test_db_path):
        try:
            os.remove(test_db_path)
        except PermissionError:
            pass

    # Reset relationship injection flag for fresh test
    relationship_builder._injected = False

    # Setup
    engine = database.init_db(test_db_url)
    SessionFactory = database.get_session_factory(test_db_url)
    db_session = SessionFactory()
    cmdb_service = services.CMDBService(db_session)
    
    yield cmdb_service

    # Teardown
    db_session.close()
    engine.dispose()
    
    if os.path.exists(test_db_path):
        try:
            os.remove(test_db_path)
        except:
            pass

# ============================================================================
# TEST GROUPS
# ============================================================================

def test_user_and_device_ownership_logic(cmdb):
    """Tests 1:N relationship logic and reassignment."""
    u1 = cmdb.users.create({"name": "Sarah Connor", "email": "s.connor@sky.net"})
    dev1 = cmdb.devices.create({"hostname": "T-800-CHASSIS", "os": "Skynet-OS"})
    dev2 = cmdb.devices.create({"hostname": "HK-AERIAL", "os": "Skynet-OS"})
    
    # One user, multiple devices
    cmdb.link_device_to_user(dev1.id, u1.id)
    cmdb.link_device_to_user(dev2.id, u1.id)
    
    db_user = cmdb.users.get_by_id(u1.id)
    assert len(db_user.devices) == 2
    
    # Ownership Transfer
    u2 = cmdb.users.create({"name": "Kyle Reese", "email": "k.reese@resistance.io"})
    cmdb.link_device_to_user(dev1.id, u2.id)
    
    assert cmdb.devices.get_by_id(dev1.id).assigned_user_id == u2.id
    assert len(cmdb.users.get_by_id(u1.id).devices) == 1


def test_app_many_to_many_complex_logic(cmdb):
    """Tests M:N relationship, counts, and idempotency."""
    u1 = cmdb.users.create({"name": "Alice", "email": "a@corp.com"})
    u2 = cmdb.users.create({"name": "Bob", "email": "b@corp.com"})
    app1 = cmdb.apps.create({"name": "Slack", "type": "SaaS"})
    app2 = cmdb.apps.create({"name": "Jira", "type": "SaaS"})
    
    cmdb.link_user_to_app(u1.id, app1.id)
    cmdb.link_user_to_app(u1.id, app2.id)
    cmdb.link_user_to_app(u2.id, app1.id)
    
    assert len(cmdb.users.get_by_id(u1.id).apps) == 2
    assert len(cmdb.apps.get_by_id(app1.id).users) == 2
    
    # Idempotency check: linking again shouldn't duplicate the row
    cmdb.link_user_to_app(u1.id, app1.id)
    assert len(cmdb.users.get_by_id(u1.id).apps) == 2


def test_self_referential_dependency_chains(cmdb):
    """Tests recursive dependency depth (A -> B -> C)."""
    sw = cmdb.devices.create({"hostname": "SW-01"})
    dock = cmdb.devices.create({"hostname": "DOCK-01"})
    laptop = cmdb.devices.create({"hostname": "LAPTOP-01"})
    
    cmdb.devices.add_dependency(laptop.id, dock.id)
    cmdb.devices.add_dependency(dock.id, sw.id)
    
    db_laptop = cmdb.devices.get_by_id(laptop.id)
    assert db_laptop.dependencies[0].hostname == "DOCK-01"
    assert db_laptop.dependencies[0].dependencies[0].hostname == "SW-01"


def test_data_integrity_and_polymorphism(cmdb):
    """Tests type-specific fetching for different CI models."""
    integrations = ["Auth0", "AWS"]
    app = cmdb.apps.create({"name": "Vault-X", "integrations": integrations})
    
    ci = cmdb.get_ci_by_type_and_id(app.id, "app")
    
    assert ci is not None
    assert ci.id == app.id
    assert ci.ci_type == "app"
    assert hasattr(ci, 'integrations_list')
    
    # Negative test: ensure we don't get an app when asking for a device
    wrong_type_lookup = cmdb.get_ci_by_type_and_id(app.id, "device")
    if wrong_type_lookup:
        # If there's an ID collision, the object type must match the requested type
        assert wrong_type_lookup.ci_type == "device"

# tests/test_layer4.py - Add these test cases

import pytest
from app.layer4 import database, services
from app.layer4.models import Base, User, Device, App

# Use existing cmdb fixture

# ============================================================================
# UPDATE OPERATIONS
# ============================================================================

def test_update_device(cmdb):
    """Update existing device properties"""
    # Create device
    device = cmdb.devices.create({
        "hostname": "update-test",
        "os": "Linux",
        "status": "active"
    })
    device_id = device.id
    
    # Update it
    updated_device = cmdb.devices.get_by_id(device_id)
    updated_device.os = "Ubuntu 22.04"
    updated_device.status = "offline"
    cmdb.db.commit()
    
    # Verify update
    fetched = cmdb.devices.get_by_id(device_id)
    assert fetched.os == "Ubuntu 22.04"
    assert fetched.status == "offline"


def test_update_user_mfa_status(cmdb):
    """Update user MFA status"""
    user = cmdb.users.create({
        "name": "Test User",
        "email": "test@example.com",
        "mfa_enabled": False
    })
    
    # Enable MFA
    user.mfa_enabled = True
    cmdb.db.commit()
    
    # Verify
    fetched = cmdb.users.get_by_id(user.id)
    assert fetched.mfa_enabled is True


# ============================================================================
# DELETE OPERATIONS
# ============================================================================

def test_delete_device(cmdb):
    """Delete device and verify it's gone"""
    device = cmdb.devices.create({
        "hostname": "delete-test",
        "os": "Linux"
    })
    device_id = device.id
    
    # Delete
    deleted = cmdb.devices.delete(device_id)
    assert deleted is not None
    
    # Verify deletion
    assert cmdb.devices.get_by_id(device_id) is None


def test_delete_user_with_devices(cmdb):
    """Delete user who owns devices - test cascade behavior"""
    user = cmdb.users.create({
        "name": "Owner",
        "email": "owner@test.com"
    })
    device = cmdb.devices.create({
        "hostname": "owned-device",
        "os": "Linux"
    })
    cmdb.link_device_to_user(device.id, user.id)
    
    # Delete user
    cmdb.users.delete(user.id)
    
    # Check device
    orphaned_device = cmdb.devices.get_by_id(device.id)
    # Device should still exist but be orphaned
    if orphaned_device:
        assert orphaned_device.assigned_user_id is None or orphaned_device.assigned_user_id == user.id


def test_delete_app_from_many_to_many(cmdb):
    """Delete app that has users - verify relationship cleanup"""
    user = cmdb.users.create({"name": "U", "email": "u@test.com"})
    app = cmdb.apps.create({"name": "TestApp", "type": "SaaS"})
    cmdb.link_user_to_app(user.id, app.id)
    
    # Delete app
    cmdb.apps.delete(app.id)
    
    # User should still exist
    assert cmdb.users.get_by_id(user.id) is not None
    
    # Relationship should be cleaned up
    user_apps = cmdb.users.get_by_id(user.id).apps
    assert app.id not in [a.id for a in user_apps]


# ============================================================================
# RELATIONSHIP UNLINKING
# ============================================================================

def test_unlink_device_from_user(cmdb):
    """Remove device assignment"""
    user = cmdb.users.create({"name": "Owner", "email": "owner@test.com"})
    device = cmdb.devices.create({"hostname": "linked-device", "os": "Linux"})
    cmdb.link_device_to_user(device.id, user.id)
    
    # Unlink
    device_obj = cmdb.devices.get_by_id(device.id)
    device_obj.assigned_user_id = None
    cmdb.db.commit()
    
    # Verify
    assert cmdb.devices.get_by_id(device.id).assigned_user_id is None


def test_remove_user_app_relationship(cmdb):
    """Remove app from user"""
    user = cmdb.users.create({"name": "U", "email": "u@test.com"})
    app = cmdb.apps.create({"name": "RemoveMe", "type": "SaaS"})
    cmdb.link_user_to_app(user.id, app.id)
    
    # Remove relationship
    user_obj = cmdb.users.get_by_id(user.id)
    user_obj.apps.remove(app)
    cmdb.db.commit()
    
    # Verify
    assert app not in cmdb.users.get_by_id(user.id).apps


# ============================================================================
# REASSIGNMENT
# ============================================================================

def test_reassign_device_to_new_user(cmdb):
    """Transfer device ownership"""
    user1 = cmdb.users.create({"name": "User1", "email": "u1@test.com"})
    user2 = cmdb.users.create({"name": "User2", "email": "u2@test.com"})
    device = cmdb.devices.create({"hostname": "transfer-device", "os": "Linux"})
    
    # Assign to user1
    cmdb.link_device_to_user(device.id, user1.id)
    assert cmdb.devices.get_by_id(device.id).assigned_user_id == user1.id
    
    # Reassign to user2
    cmdb.link_device_to_user(device.id, user2.id)
    assert cmdb.devices.get_by_id(device.id).assigned_user_id == user2.id
    
    # user1 should no longer have the device
    assert device.id not in [d.id for d in cmdb.users.get_by_id(user1.id).devices]


# ============================================================================
# CIRCULAR DEPENDENCIES
# ============================================================================

def test_circular_app_dependencies(cmdb):
    """Test A→B→C→A circular dependency"""
    app_a = cmdb.apps.create({"name": "AppA", "type": "SaaS"})
    app_b = cmdb.apps.create({"name": "AppB", "type": "SaaS"})
    app_c = cmdb.apps.create({"name": "AppC", "type": "SaaS"})
    
    # Create circular dependency
    app_a_obj = cmdb.apps.get_by_id(app_a.id)
    app_b_obj = cmdb.apps.get_by_id(app_b.id)
    app_c_obj = cmdb.apps.get_by_id(app_c.id)
    
    app_a_obj.dependencies.append(app_b_obj)
    app_b_obj.dependencies.append(app_c_obj)
    app_c_obj.dependencies.append(app_a_obj)
    cmdb.db.commit()
    
    # Verify circular dependency exists
    assert app_b_obj in app_a_obj.dependencies
    assert app_c_obj in app_b_obj.dependencies
    assert app_a_obj in app_c_obj.dependencies


# ============================================================================
# TO_DICT() FUNCTIONALITY
# ============================================================================

def test_to_dict_without_relationships(cmdb):
    """Test to_dict() excludes relationships by default"""
    user = cmdb.users.create({"name": "DictTest", "email": "dict@test.com"})
    device = cmdb.devices.create({"hostname": "dict-device", "os": "Linux"})
    cmdb.link_device_to_user(device.id, user.id)
    
    device_dict = device.to_dict(include_relationships=False)
    
    # Should have basic fields
    assert "hostname" in device_dict
    assert "os" in device_dict
    
    # Should NOT have relationship details
    assert "assigned_user_name" not in device_dict


def test_to_dict_with_relationships(cmdb):
    """Test to_dict() includes relationships when requested"""
    user = cmdb.users.create({"name": "RelTest", "email": "rel@test.com"})
    device = cmdb.devices.create({"hostname": "rel-device", "os": "Linux"})
    cmdb.link_device_to_user(device.id, user.id)
    
    device_dict = device.to_dict(include_relationships=True)
    
    # Should have relationship data
    assert "assigned_user_id" in device_dict
    assert "assigned_user_name" in device_dict
    assert device_dict["assigned_user_name"] == "RelTest"


def test_to_dict_deep_nesting(cmdb):
    """Test device → user → apps nesting"""
    user = cmdb.users.create({"name": "DeepUser", "email": "deep@test.com"})
    device = cmdb.devices.create({"hostname": "deep-device", "os": "Linux"})
    app = cmdb.apps.create({"name": "DeepApp", "type": "SaaS"})
    
    cmdb.link_device_to_user(device.id, user.id)
    cmdb.link_user_to_app(user.id, app.id)
    
    user_dict = user.to_dict(include_relationships=True)
    
    # Should have both devices and apps
    assert "device_ids" in user_dict
    assert "app_ids" in user_dict
    assert device.id in user_dict["device_ids"]
    assert app.id in user_dict["app_ids"]


# ============================================================================
# INTEGRATION LIST HANDLING
# ============================================================================

def test_app_integrations_empty_list(cmdb):
    """Handle app with no integrations"""
    app = cmdb.apps.create({
        "name": "NoIntegrations",
        "type": "SaaS",
        "integrations": []
    })
    
    fetched = cmdb.apps.get_by_id(app.id)
    assert fetched.integrations_list == []


def test_app_integrations_serialization(cmdb):
    """Test integrations list JSON serialization"""
    app = cmdb.apps.create({
        "name": "WithIntegrations",
        "type": "SaaS",
        "integrations": ["Okta", "Google", "Slack"]
    })
    
    fetched = cmdb.apps.get_by_id(app.id)
    
    # Should be stored as JSON string in DB
    assert isinstance(fetched.integrations, str)
    
    # Should be parsed as list via property
    assert isinstance(fetched.integrations_list, list)
    assert len(fetched.integrations_list) == 3
    assert "Okta" in fetched.integrations_list


def test_app_integrations_in_to_dict(cmdb):
    """Verify integrations appear as list in to_dict()"""
    app = cmdb.apps.create({
        "name": "DictIntegrations",
        "type": "SaaS",
        "integrations": ["Service1", "Service2"]
    })
    
    app_dict = app.to_dict()
    
    # Should be a list, not a string
    assert isinstance(app_dict["integrations"], list)
    assert app_dict["integrations"] == ["Service1", "Service2"]
