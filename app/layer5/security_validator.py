"""
Security validator (helper) for layer 5:
1. Input sanitization
2. Prompt injection protection
3. SQL Safety Enforcement:
   - READ-ONLY: must start with 'SELECT'.
   - Keyword blocklist: (DROP, DELETE, TRUNCATE)
   - Statement isolation: blocks multiple statements
   - Table whitelisting
"""

import re
import yaml
from pathlib import Path
from typing import Tuple, Set
from app.utils.logger import get_logger

logger = get_logger("Layer5.SecurityValidator")

class SecurityValidator:
    """
    Deterministic security layer for AI-generated SQL queries.
    Config-driven to allow easy updates without code changes.
    """
    
    def __init__(self, config_path: Path = None):
        if config_path is None:
            config_path = Path(__file__).parent.parent.parent / "config" / "security_rules.yaml"
        
        self._load_config(config_path)
        logger.info(f"🔒 Security validator initialized with {len(self.forbidden_keywords)} rules")
    
    def _load_config(self, config_path: Path):
        """Load security rules from YAML configuration."""
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
                sql_config = config.get('sql_security', {})
                
                self.forbidden_keywords = set(
                    kw.upper() for kw in sql_config.get('forbidden_keywords', [])
                )
                self.allowed_tables = set(
                    table.lower() for table in sql_config.get('allowed_tables', [])
                )
                self.injection_patterns = sql_config.get('injection_patterns', [])
                self.max_question_length = sql_config.get('max_question_length', 500)
                self.prompt_injection_keywords = [
                    kw.lower() for kw in sql_config.get('prompt_injection_keywords', [])
                ]
                
        except FileNotFoundError:
            logger.error(f"Security config not found at {config_path}")
            raise
        except Exception as e:
            logger.critical(f"Failed to load security config: {e}")
            raise
    
    def sanitize_question(self, question: str) -> str:
        """
        Clean user input before AI processing.
        Prevents prompt injection attacks.
        """
        # Remove control characters
        cleaned = re.sub(r'[\x00-\x1F\x7F-\x9F]', '', question)
        cleaned = ' '.join(cleaned.split())
        
        # Length validation
        if len(cleaned) > self.max_question_length:
            raise ValueError(f"Question exceeds maximum length of {self.max_question_length} characters")
        
        # Prompt injection detection
        lower_q = cleaned.lower()
        for keyword in self.prompt_injection_keywords:
            if keyword in lower_q:
                logger.warning(f"🚨 Prompt injection attempt: {question[:50]}...")
                raise ValueError("Question contains suspicious patterns")
        
        return cleaned
    
    def validate_sql_safety(self, sql: str) -> Tuple[bool, str]:
        """
        Multi-layer validation of AI-generated SQL.
        Returns: (is_safe: bool, error_message: str)
        """
        sql_upper = sql.upper()
        
        # Semicolon check (prevent multiple statements)
        if ';' in sql.strip().rstrip(';'):  # Allow trailing semicolon only
            logger.warning(f"🚨 Multiple statements detected (semicolon found)")
            return False, "Multiple SQL statements are not allowed"
        
        # Destructive operations
        for keyword in self.forbidden_keywords:
            if re.search(rf'\b{keyword}\b', sql_upper):
                logger.warning(f"🚨 Blocked forbidden keyword: {keyword}")
                return False, f"Query contains forbidden operation: {keyword}"
        
        # READ-ONLY enforcement
        if not sql_upper.strip().startswith('SELECT'):
            logger.warning(f"🚨 Non-SELECT query blocked")
            return False, "Only SELECT queries are allowed"
        
        # Table whitelist
        found_tables = self._extract_tables(sql_upper)
        invalid_tables = found_tables - self.allowed_tables
        if invalid_tables:
            logger.warning(f"🚨 Unauthorized tables accessed: {invalid_tables}")
            return False, f"Query references unauthorized tables: {invalid_tables}"
        
        # Injection patterns
        for pattern in self.injection_patterns:
            if re.search(pattern, sql_upper, re.IGNORECASE | re.DOTALL):
                logger.warning(f"🚨 Injection pattern detected: {pattern}")
                return False, "Potential SQL injection detected"
        
        return True, ""

    def _extract_tables(self, sql: str) -> Set[str]:
        """Extract table names from SQL query."""
        table_pattern = r'FROM\s+(\w+)|JOIN\s+(\w+)'
        tables = set()
        
        for match in re.finditer(table_pattern, sql):
            table = (match.group(1) or match.group(2)).lower()
            tables.add(table)
        
        return tables

security_validator = SecurityValidator()
