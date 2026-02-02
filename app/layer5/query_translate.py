"""
Layer 5 query translation (wraps security_validator)
1. Input sanitization: Prevents prompt injection and cleans user questions.
2. NL-to-SQL translation using Claude 3.5 Sonnet
3. Response cleaning
4. SQL Security Validation: e.g. forbidden keywords (DROP, DELETE).
5. Execution: SQLAlchemy
6. Summarization: Converts raw database rows into a human-readable summary.
"""

import yaml
import logging
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.utils.ai_client import ai_client
from pathlib import Path
from .security_validator import security_validator

logger = logging.getLogger(__name__)

class QueryTranslate:
    def __init__(self, config_path: str = None):
        if config_path is None:
            current_dir = Path(__file__).resolve().parent
            self.config_path = current_dir.parent.parent / "config" / "prompts.yaml"
        else:
            self.config_path = Path(config_path)
            
        self.model = "anthropic/claude-3.5-sonnet"
        self._load_prompts()

    def _load_prompts(self):
        try:
            with open(self.config_path, "r") as f:
                config = yaml.safe_load(f)
                translator_cfg = config.get('translator', {})
                self.sql_system_prompt = translator_cfg.get('sql_generator')
                self.summary_system_prompt = translator_cfg.get('answer_summarizer')
                
                if not self.sql_system_prompt or not self.summary_system_prompt:
                    raise ValueError("Missing translator prompts in YAML.")
        except Exception as e:
            logger.critical(f"Failed to load Layer 5 configuration: {e}")
            raise
    
    def ask_cmdb(self, question: str, db: Session):
        # 1. Sanitize input
        try:
            clean_question = security_validator.sanitize_question(question)
        except ValueError as e:
            logger.warning(f"Question validation failed: {e}")
            raise ValueError(str(e))
        
        # 2. AI Translation: NL -> SQL
        raw_sql = ai_client.call_llm(
            system_prompt=self.sql_system_prompt,
            user_content=f"Question: {clean_question}",
            json_mode=False,
            model=self.model
        )
        
        # 3. Clean the response aggressively
        sql_query = raw_sql.strip()
        
        # Remove markdown code blocks
        sql_query = sql_query.replace("```sql", "").replace("```", "").strip()
        
        # If response has newlines with explanatory text, take only first line
        if '\n\n' in sql_query:
            sql_query = sql_query.split('\n\n')[0].strip()

        sql_query = ' '.join(sql_query.split())
        
        # 4. Check for out-of-scope
        if "ERROR" in sql_query.upper():
            logger.warning(f"Out of scope question detected: {clean_question}")
            raise ValueError("I can only answer questions about devices, users, and apps.")

        # 5. Security validation
        is_safe, error_msg = security_validator.validate_sql_safety(sql_query)
        if not is_safe:
            logger.error(f"🚨 BLOCKED UNSAFE SQL: {sql_query}")
            raise RuntimeError(f"Security validation failed: {error_msg}")

        logger.info(f"✅ Executing: {sql_query}")
        logger.info(f"✅ Full SQL length: {len(sql_query)} chars")

        # 6. Execute
        try:
            logger.info(f"✅ Executing: {sql_query}")
            result = db.execute(text(sql_query))
            data_list = [dict(row) for row in result.mappings().all()]
        except Exception as e:
            logger.error(f"Execution error: {e}")
            raise RuntimeError(f"Database execution failed: {str(e)}")

        # 7. Summarization
        try:
            summary = ai_client.call_llm(
                system_prompt=self.summary_system_prompt,
                user_content=f"Question: {clean_question}\nData: {data_list}",
                json_mode=False,
                model=self.model
            )
            return {"answer": summary, "metadata": {"query": sql_query}}
        except Exception as e:
            logger.error(f"Summarization failed: {e}")
            return {
                "answer": f"Found {len(data_list)} results but couldn't summarize.", 
                "data": data_list
            }

query_translate = QueryTranslate()