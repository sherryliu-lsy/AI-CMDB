"""
Layer 3 schema validation using pydantic

Base, Create, Read classes for each CI type (Device, App, User)
"""

from pydantic import BaseModel, Field, EmailStr, ConfigDict, field_validator
from typing import List, Optional, Union
from enum import Enum
from typing import Optional
import yaml
from pathlib import Path
from app.utils.logger import get_logger

logger = get_logger("Layer3.Schemas")

# Load status mappings at module level (once)
CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "status_mappings.yaml"

def _load_status_map():
    """Load status normalization rules from config."""
    try:
        with open(CONFIG_PATH, 'r') as f:
            config = yaml.safe_load(f)
            status_config = config.get('status_mappings', {})
            
            # Flatten: {"active": ["online", "running"]} -> {"online": "active", "running": "active"}
            mapping = {}
            for canonical, variants in status_config.items():
                for variant in variants:
                    mapping[variant.lower()] = canonical
            return mapping
    except FileNotFoundError:
        logger.warning(f"Status mappings not found at {CONFIG_PATH}, using defaults")
        return {}

STATUS_MAP = _load_status_map()

# ============================================================================
# 1. ENUMS (Enforcing Strict Standards)
# ============================================================================

class CIStatus(str, Enum):
    ACTIVE = "active"
    OFFLINE = "offline"
    RETIRED = "retired"
    PENDING = "pending"

class AppType(str, Enum):
    SAAS = "SaaS"
    ON_PREM = "on-prem"

# ============================================================================
# 2. DEVICE SCHEMAS (Physical Infrastructure)
# ============================================================================

class DeviceBase(BaseModel):
    hostname: str = Field(..., min_length=1, examples=["laptop-jdoe"])
    ip_address: Optional[str] = Field("0.0.0.0", pattern=r"^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$")
    os: str = Field(..., examples=["macOS", "Ubuntu 22.04"])
    location: str = Field("Remote", examples=["New York HQ"])
    status: CIStatus = CIStatus.ACTIVE
    
    # Advanced logic for AI enrichment
    encryption: bool = True

class DeviceCreate(BaseModel):
    hostname: str = Field(..., min_length=1)
    os: str = Field(..., min_length=1)
    
    ip_address: Optional[str] = Field(
        None,
        pattern=r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"
    )
    
    assigned_to: Optional[str] = None
    
    status: Optional[str] = "active"
    
    @field_validator('status')
    @classmethod
    def normalize_status(cls, v: Optional[str]) -> str:
        """
        Normalize status using config-driven mappings.
        Falls back to 'active' for unrecognized values.
        """
        if v is None:
            return "active"
        
        key = v.lower().strip()
        
        # Direct match (already canonical)
        if key in {"active", "offline", "retired", "pending"}:
            return key
        
        # Lookup in config mappings
        normalized = STATUS_MAP.get(key)
        if normalized:
            return normalized
        
        # Fallback: Log warning and default to active
        logger.warning(f"Unknown status '{v}', defaulting to 'active'")
        return "active"

    @field_validator('ip_address')
    @classmethod
    def check_ip_range(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not all(0 <= int(octet) <= 255 for octet in v.split('.')):
            raise ValueError("IP octets must be between 0 and 255")
        return v

    model_config = ConfigDict(strict=True)

class DeviceRead(DeviceBase):
    id: int
    assigned_user_id: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)

# ============================================================================
# 3. USER SCHEMAS (SaaS/Identity Management)
# ============================================================================

class UserBase(BaseModel):
    name: str = Field(..., examples=["Jane Doe"])
    email: EmailStr
    team: str = "General"
    mfa_enabled: bool = Field(default=False, alias="mfa_status") # Handles varied AI input names
    status: str = "active"
    last_login: Optional[str] = Field(None, examples=["2024-07-15T10:03:00Z"])

class UserCreate(BaseModel):
    name: str = Field(..., min_length=1)
    
    email: str = Field(..., pattern=r"^\S+@\S+\.\S+$")
    
    mfa_enabled: bool = Field(False, alias="mfa_status")

    # Relationship hint: app names for linking after creation (from Okta, etc.)
    apps: Optional[List[str]] = None

    model_config = ConfigDict(
        populate_by_name=True,
        strict=True
    )

class UserRead(UserBase):
    id: int
    devices: List[DeviceRead] = []
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

# ============================================================================
# 4. APP SCHEMAS (Application Inventory)
# ============================================================================

class AppBase(BaseModel):
    name: str = Field(..., examples=["Slack", "GitHub"])
    owner: Optional[str] = None
    type: AppType = AppType.SAAS
    usage_count: int = Field(0, ge=0)
    integrations: List[str] = Field(default_factory=list)

class AppCreate(AppBase):
    pass

class AppRead(AppBase):
    id: int
    model_config = ConfigDict(from_attributes=True)

# ============================================================================
# 5. RESPONSE WRAPPERS (For the API Endpoints)
# ============================================================================

class IngestResponse(BaseModel):
    message: str
    ci_type: str
    id: int
    status: str = "success"

class AskResponse(BaseModel):
    answer: str
    source_data: List[Union[DeviceRead, UserRead, AppRead]]