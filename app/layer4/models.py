""" 
CI types:
- Base CI class
- Device, App, User
"""
import json
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, object_mapper
from datetime import datetime

Base = declarative_base()

# ============================================================================
# BASE CLASS FOR ALL CONFIGURATION ITEMS
# ============================================================================

class ConfigurationItem(Base):
    """
    Abstract base class for all Configuration Items.
    Provides common functionality like to_dict() and __repr__().
    """
    __abstract__ = True 

    # Common columns all CIs have
    id = Column(Integer, primary_key=True)
    
    def __repr__(self):
        """Generic repr for all CI types."""
        # Get the first non-id field to display
        display_field = None
        for col in self.__table__.columns:
            if col.name not in ['id', 'created_at', 'updated_at']:
                display_field = col.name
                break
        
        if display_field:
            value = getattr(self, display_field)
            return f"<{self.__class__.__name__}({display_field}='{value}')>"
        return f"<{self.__class__.__name__}(id={self.id})>"
    
    def to_dict(self, include_relationships=False):
        """
        Convert CI to dictionary.
        Uses the Python attribute names, not DB column names.
        """
        data = {}
        mapper = object_mapper(self)
        
        # Iterate through columns using the mapper
        for column in mapper.columns:
            value = getattr(self, column.key, None)
            output_key = column.name
            
            if isinstance(value, datetime):
                data[output_key] = value.isoformat()
            else:
                data[output_key] = value
        
        return data
    
    @property
    def ci_type(self):
        """Return the CI type as a string."""
        return self.__class__.__name__.lower()


# ============================================================================
# CI MODELS (NO HARDCODED RELATIONSHIPS)
# ============================================================================

class Device(ConfigurationItem):
    __tablename__ = "devices"
    
    hostname = Column("name", String, unique=True, nullable=False)
    ip_address = Column(String)
    os = Column(String)
    assigned_user_id = Column(Integer, ForeignKey("users.id"))
    location = Column(String)
    status = Column(String, default="active")
    encryption = Column(Boolean, default=False)
    
    # Relationships:
    # - assigned_user
    # - dependencies
    
    def to_dict(self, include_relationships=False):
        data = super().to_dict(include_relationships)
        
        data["hostname"] = data.get("name")
        
        if include_relationships:
            data["assigned_user_id"] = self.assigned_user_id
            
            # Safe access to dynamically injected relationships
            if hasattr(self, 'assigned_user') and self.assigned_user:
                data["assigned_user_name"] = self.assigned_user.name
            
            if hasattr(self, 'dependencies'):
                data["dependency_ids"] = [d.id for d in self.dependencies]
        
        return data


class User(ConfigurationItem):
    __tablename__ = "users"
    
    name = Column(String, nullable=False)
    team = Column(String)
    email = Column(String, unique=True)
    mfa_enabled = Column(Boolean, default=False)
    last_login = Column(DateTime)

    # Relationships:
    # - devices
    # - apps
    
    def to_dict(self, include_relationships=False):
        data = super().to_dict(include_relationships)
        
        if include_relationships:
            # Safe access to dynamically injected relationships
            if hasattr(self, 'devices'):
                data["device_ids"] = [device.id for device in self.devices]
            
            if hasattr(self, 'apps'):
                data["app_ids"] = [app.id for app in self.apps]
        
        return data


class App(ConfigurationItem):
    __tablename__ = "apps"
    
    name = Column(String, unique=True, nullable=False)
    owner = Column(String)
    type = Column(String)
    integrations = Column(String)  # Stored as JSON string
    
    # Relationships:
    # - users
    # - dependencies
    
    @property
    def usage_count(self):
        """Computed property: number of users using this app"""
        if hasattr(self, 'users'):
            return len(self.users)
        return 0
    
    @property
    def integrations_list(self):
        """Parse JSON string to list"""
        if not self.integrations:
            return []
        try:
            return json.loads(self.integrations)
        except (json.JSONDecodeError, TypeError):
            return []
    
    @integrations_list.setter
    def integrations_list(self, value: list):
        """Convert list to JSON string for storage"""
        self.integrations = json.dumps(value) if value else None
    
    def to_dict(self, include_relationships=False):
        data = super().to_dict(include_relationships)
        
        data["integrations"] = self.integrations_list
        data["usage_count"] = self.usage_count
        
        if include_relationships:
            if hasattr(self, 'users'):
                data["user_ids"] = [user.id for user in self.users]
            
            if hasattr(self, 'dependencies'):
                data["dependency_ids"] = [dep.id for dep in self.dependencies]
        
        return data
