"""
OOP SQLAlchemy relationship injection from YAML configs
"""
import yaml
from pathlib import Path
from sqlalchemy import Table, Column, Integer, ForeignKey
from sqlalchemy.orm import relationship
from abc import ABC, abstractmethod
from typing import Dict, Any
from app.utils.logger import get_logger

logger = get_logger("Layer4.RelationshipBuilder")

class RelationshipStrategy(ABC):
    @abstractmethod
    def build_association_table(self, metadata, config: Dict[str, Any]) -> Table:
        pass
    
    @abstractmethod
    def inject_relationships(self, models: Dict[str, Any], config: Dict[str, Any], assoc_tables: Dict):
        """Dynamically add relationships to model classes"""
        pass

class OneToManyStrategy(RelationshipStrategy):
    def build_association_table(self, metadata, config):
        return None
    
    def inject_relationships(self, models, config, assoc_tables):
        parent_model = models.get(config['parent'])
        child_model = models.get(config['child'])
        
        if parent_model and child_model:
            parent_attr = config['back_populates']['parent']
            child_attr = config['back_populates']['child']
            
            # Only inject if attribute doesn't exist
            if not hasattr(parent_model, parent_attr):
                setattr(
                    parent_model,
                    parent_attr,
                    relationship(config['child'], back_populates=child_attr)
                )
            
            if not hasattr(child_model, child_attr):
                setattr(
                    child_model,
                    child_attr,
                    relationship(config['parent'], back_populates=parent_attr)
                )
            
            logger.info(f"✅ Injected 1:N relationship: {config['parent']} -> {config['child']}")


class ManyToManyStrategy(RelationshipStrategy):
    def build_association_table(self, metadata, config):
        table_name = config['association_table']
        left_model = config['left'].lower()
        right_model = config['right'].lower()
        
        return Table(
            table_name,
            metadata,
            Column(f"{left_model}_id", Integer, ForeignKey(f"{left_model}s.id"), primary_key=True),
            Column(f"{right_model}_id", Integer, ForeignKey(f"{right_model}s.id"), primary_key=True)
        )
    
    def inject_relationships(self, models, config, assoc_tables):
        left_model = models.get(config['left'])
        right_model = models.get(config['right'])
        assoc_table = assoc_tables.get(config['association_table'])
        
        if left_model and right_model and assoc_table is not None:
            left_attr = config['back_populates']['left']
            right_attr = config['back_populates']['right']
            
            if not hasattr(left_model, left_attr):
                setattr(
                    left_model,
                    left_attr,
                    relationship(
                        config['right'],
                        secondary=assoc_table,
                        back_populates=right_attr
                    )
                )
            
            if not hasattr(right_model, right_attr):
                setattr(
                    right_model,
                    right_attr,
                    relationship(
                        config['left'],
                        secondary=assoc_table,
                        back_populates=left_attr
                    )
                )
            
            logger.info(f"✅ Injected M:N relationship: {config['left']} <-> {config['right']}")


class SelfReferentialStrategy(RelationshipStrategy):
    def build_association_table(self, metadata, config):
        table_name = config['association_table']
        model_name = config['model'].lower()
        
        return Table(
            table_name,
            metadata,
            Column(
                config.get('foreign_key_left', f"{model_name}_id"),
                Integer,
                ForeignKey(f"{model_name}s.id"),
                primary_key=True
            ),
            Column(
                config.get('foreign_key_right', 'depends_on_id'),
                Integer,
                ForeignKey(f"{model_name}s.id"),
                primary_key=True
            )
        )
    
    def inject_relationships(self, models, config, assoc_tables):
        model = models.get(config['model'])
        assoc_table = assoc_tables.get(config['association_table'])
        
        if model and assoc_table is not None:
            model_name = config['model']
            table_name = config['association_table']
            attr_name = config['back_populates']
            
            if not hasattr(model, attr_name):
                setattr(
                    model,
                    attr_name,
                    relationship(
                        model_name,
                        secondary=assoc_table,
                        primaryjoin=f"{model_name}.id == {table_name}.c.{config.get('foreign_key_left', f'{model_name.lower()}_id')}",
                        secondaryjoin=f"{model_name}.id == {table_name}.c.{config.get('foreign_key_right', 'depends_on_id')}",
                        backref=config.get('backref', 'dependents')
                    )
                )
            
            logger.info(f"✅ Injected self-referential relationship on {model_name}")

class RelationshipBuilder:
    def __init__(self, config_path: Path = None):
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent / "config" / "relationships.yaml"
        
        self.config_path = config_path
        self.strategies = {
            'one_to_many': OneToManyStrategy(),
            'many_to_many': ManyToManyStrategy(),
            'self_referential': SelfReferentialStrategy()
        }
        
        self._load_config()
        self._injected = False  # Track if relationships have been injected
    
    def _load_config(self):
        try:
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)
                self.relationships = config.get('relationships', {})
            logger.info(f"📚 Loaded {len(self.relationships)} relationship definitions")
        except FileNotFoundError:
            logger.error(f"Relationships config not found at {self.config_path}")
            self.relationships = {}
    
    def build_association_tables(self, metadata) -> Dict[str, Table]:
        """Build all association tables before models are defined"""
        tables = {}
        
        for name, config in self.relationships.items():
            rel_type = config.get('type')
            strategy = self.strategies.get(rel_type)
            
            if strategy:
                table_name = config.get('association_table')
                
                if table_name and table_name in metadata.tables:
                    tables[table_name] = metadata.tables[table_name]
                    logger.debug(f"♻️  Reusing existing table: {table_name}")
                else:
                    table = strategy.build_association_table(metadata, config)
                    if table is not None:
                        tables[table_name] = table
                        logger.info(f"✅ Built association table: {table_name}")
        
        return tables
    
    def inject_all_relationships(self, models: Dict[str, Any], assoc_tables: Dict):
        """
        Dynamically inject relationships into model classes at runtime.
        Called AFTER models are defined but BEFORE database init.
        IDEMPOTENT: Only injects once per process.
        """
        if self._injected:
            logger.debug("⏭️  Relationships already injected, skipping")
            return
        
        for name, config in self.relationships.items():
            rel_type = config.get('type')
            strategy = self.strategies.get(rel_type)
            
            if strategy:
                strategy.inject_relationships(models, config, assoc_tables)
        
        self._injected = True

# Singleton
relationship_builder = RelationshipBuilder()
