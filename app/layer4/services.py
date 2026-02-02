"""
Database services
- BaseRepository
- Repository for each CI type
- CMDBService
"""

from sqlalchemy.orm import Session
from . import models
from app.utils.logger import get_logger
from typing import Any

# Setup Logger for Layer 4
logger = get_logger("Layer4.Service")

# ============================================================================
# 1. BASE REPOSITORY
# ============================================================================

class BaseRepository:
    """Handles common operations shared by all Configuration Items."""
    def __init__(self, db: Session, model):
        self.db = db
        self.model = model

    def get_by_id(self, id: int):
        logger.debug(f"Fetching {self.model.__name__} with ID: {id}")
        return self.db.query(self.model).filter(self.model.id == id).first()

    def get_all(self, skip: int = 0, limit: int = 100):
        return self.db.query(self.model).offset(skip).limit(limit).all()

    def delete(self, id: int):
        obj = self.get_by_id(id)
        if obj:
            logger.info(f"🗑️ Deleting {self.model.__name__} ID: {id}")
            self.db.delete(obj)
            self.db.commit()
            return obj
        logger.warning(f"⚠️ Delete failed: {self.model.__name__} ID {id} not found.")
        return None

# ============================================================================
# 2. CHILDREN REPOSITORIES
# ============================================================================

class DeviceRepository(BaseRepository):
    def __init__(self, db: Session):
        super().__init__(db, models.Device)

    def create(self, data: dict):
        try:
            device = models.Device(**data)
            self.db.add(device)
            self.db.commit()
            self.db.refresh(device)
            logger.info(f"💾 Created Device: {device.hostname} (ID: {device.id})")
            return device
        except Exception as e:
            logger.error(f"❌ Failed to create Device: {e}")
            self.db.rollback()
            raise

    def add_dependency(self, device_id: int, dep_id: int):
        """Links one device to another (Self-referential)."""
        device = self.get_by_id(device_id)
        dep = self.get_by_id(dep_id)
        if device and dep:
            device.dependencies.append(dep)
            self.db.commit()
            logger.info(f"🔗 Linked Device {device_id} dependency to Device {dep_id}")
        return device

class UserRepository(BaseRepository):
    def __init__(self, db: Session):
        super().__init__(db, models.User)

    def find_by_name(self, name: str):
        """Find user by exact name match only. No fuzzy matching (avoids linking to wrong user when names collide)."""
        if not name or not name.strip():
            return None
        return self.db.query(models.User).filter(models.User.name == name.strip()).first()

    def create(self, data: dict):
        try:
            user = models.User(**data)
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
            logger.info(f"💾 Created User: {user.name} (ID: {user.id})")
            return user
        except Exception as e:
            logger.error(f"❌ Failed to create User: {e}")
            self.db.rollback()
            raise

class AppRepository(BaseRepository):
    def __init__(self, db: Session):
        super().__init__(db, models.App)

    def get_by_name(self, name: str):
        """Find app by exact name."""
        return self.db.query(models.App).filter(models.App.name == name).first()

    def get_or_create(self, name: str, defaults: dict = None) -> models.App:
        """Return existing app or create a minimal one. Used when linking users from Okta."""
        app = self.get_by_name(name)
        if app:
            return app
        data = {"name": name, "type": "SaaS", **(defaults or {})}
        return self.create(data)

    def create(self, data: dict):
        try:
            # 1. usage_count: Remove from input (it's calculated live)
            data.pop("usage_count", None) 
            
            # 2. integrations: Extract it so we can handle it separately
            integrations = data.pop("integrations", [])
            
            # 3. Create the App object with the remaining standard fields
            app = models.App(**data)
            
            # 4. Add the integrations back to the specific model attribute
            app.integrations_list = integrations 
            
            self.db.add(app)
            self.db.commit()
            self.db.refresh(app)
            logger.info(f"💾 Created App: {app.name}")
            return app
        except Exception as e:
            logger.error(f"❌ Failed to create App: {e}")
            self.db.rollback()
            raise

# ============================================================================
# 3. CMDBService
# ============================================================================

class CMDBService:
    """
    The orchestrator. This is the only object Layer 1 (API) talks to.
    It manages all repositories and cross-model relationships.
    """
    def __init__(self, db: Session):
        self.db = db
        self.devices = DeviceRepository(db)
        self.users = UserRepository(db)
        self.apps = AppRepository(db)
        self.type_map = {
            "device": models.Device,
            "user": models.User,
            "app": models.App
        }
        logger.info("✅ CMDB Master Service initialized.")

    def create_ci(self, ci_type: str, validated_data: Any) -> Any:
        """
        Routes validated Pydantic data from Layer 2 to the correct 
        repository for database insertion. Creates relationships (device->user, user->apps) when hints are present.
        """
        data_dict = validated_data.model_dump()
        
        logger.info(f"🚀 Master Service routing {ci_type} ingestion...")

        if ci_type == "device":
            assigned_to = data_dict.pop("assigned_to", None)
            record = self.devices.create(data_dict)
            if assigned_to:
                user = self.users.find_by_name(assigned_to)
                if user:
                    self.link_device_to_user(record.id, user.id)
                else:
                    logger.warning(f"⚠️ Could not link device to user '{assigned_to}' (user not found)")
            return record
        elif ci_type == "user":
            app_names = data_dict.pop("apps", None) or []
            record = self.users.create(data_dict)
            for app_name in app_names:
                if app_name and str(app_name).strip():
                    app = self.apps.get_or_create(str(app_name).strip())
                    self.link_user_to_app(record.id, app.id)
            return record
        elif ci_type == "app":
            return self.apps.create(data_dict)
        else:
            logger.error(f"❌ Unknown CI type: {ci_type}")
            raise ValueError(f"Unsupported CI type: {ci_type}")
    
    def get_ci_by_type_and_id(self, ci_id: int, ci_type: str):
        """Fetches a specific CI by its ID and Type."""
        model = self.type_map.get(ci_type.lower())
        if not model:
            logger.error(f"❌ Invalid CI type requested: {ci_type}")
            return None
            
        return self.db.query(model).filter(model.id == ci_id).first()
    
    def link_user_to_app(self, user_id: int, app_id: int):
        """Manages the many-to-many link between Users and Apps."""
        user = self.users.get_by_id(user_id)
        app = self.apps.get_by_id(app_id)
        if user and app:
            if app not in user.apps:
                user.apps.append(app)
                self.db.commit()
                logger.info(f"🔗 Linked User {user_id} to App {app_id}")
            return user
        logger.warning(f"⚠️ Linking failed: User {user_id} or App {app_id} missing.")
        return None

    def link_device_to_user(self, device_id: int, user_id: int):
        """Assigns a device to a specific user."""
        device = self.devices.get_by_id(device_id)
        if device:
            device.assigned_user_id = user_id
            self.db.commit()
            logger.info(f"👤 Assigned Device {device_id} to User {user_id}")
            return device
        logger.warning(f"⚠️ Assignment failed: Device {device_id} not found.")
        return None