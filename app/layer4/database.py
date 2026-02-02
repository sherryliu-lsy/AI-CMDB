""" Create database """

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .models import Base, Device, User, App
from .relationship_builder import relationship_builder

DEFAULT_DB_URL = "sqlite:///./app/layer4/cmdb.db"

def get_engine(url=DEFAULT_DB_URL):
    return create_engine(url, connect_args={"check_same_thread": False})

def init_db(url=DEFAULT_DB_URL):
    """Creates tables AND injects relationships dynamically."""
    
    # Build association tables (checks for existing)
    assoc_tables = relationship_builder.build_association_tables(Base.metadata)
    
    # Inject relationships
    models = {'User': User, 'Device': Device, 'App': App}
    relationship_builder.inject_all_relationships(models, assoc_tables)
    
    # Create all tables
    engine = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    
    return engine

def get_session_factory(url=DEFAULT_DB_URL):
    engine = get_engine(url)
    
    # Ensure relationships exist (idempotent)
    assoc_tables = relationship_builder.build_association_tables(Base.metadata)
    models = {'User': User, 'Device': Device, 'App': App}
    relationship_builder.inject_all_relationships(models, assoc_tables)
    
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)
