"""
Strategy pattern-based file parser
- recursive flattening
- AI fallback for unstructured data
"""

import json, csv, yaml
from io import StringIO
from pathlib import Path
from typing import List, Dict, Any
from app.utils.logger import get_logger
from ..utils.ai_client import ai_client
from .normalizer import normalizer

logger = get_logger("Layer2.Extractor")
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

class DataExtractor:
    def __init__(self, prompt_path: Path = PROJECT_ROOT / "config" / "prompts.yaml"):
        logger.info("🚀 Initializing DataExtractor with Strategy Map pattern.")
        
        # Strategy Map: Maps file extensions/types to specific handler methods
        self._strategies = {
            "json": self._parse_json,
            "csv":  self._parse_csv,
            "yaml": self._parse_yaml,
            "yml":  self._parse_yaml,
            "txt":  self._parse_unstructured_text,
            "log":  self._parse_unstructured_text
        }

        try:
            with open(prompt_path, 'r') as f:
                self.prompts = yaml.safe_load(f)
        except FileNotFoundError:
            logger.error(f"❌ Extraction prompts missing at {prompt_path}")
            self.prompts = {}

    def ingest_raw_data(self, content: str, format_type: str, ci_type: str) -> List[Dict[str, Any]]:
        """
        Orchestrates ingestion. Handles 1:1 and 1:N normalization results.
        """
        format_key = format_type.lower().lstrip('.')
        handler = self._strategies.get(format_key)

        if not handler:
            logger.error(f"Unsupported format: {format_key}") 
            return [{"success": False, "error": f"Format '{format_key}' is not supported."}]

        try:
            # 1. Extract
            raw_records = handler(content, ci_type)
            
            if not raw_records:
                logger.warning(f"Empty source: {format_key}/{ci_type}")
                return []

            # 2. Normalize and Flatten
            # Since AI fallback now returns a LIST, we must flatten the results
            final_results = []
            
            for rec in raw_records:
                norm_output = normalizer.normalize(rec, ci_type)
                if isinstance(norm_output, list):
                    final_results.extend(norm_output)
                else:
                    final_results.append(norm_output)
            
            # Step 3: Summary Reporting
            success_count = sum(1 for r in final_results if r.get('success'))
            logger.info(f"✅ Ingestion Complete: {success_count}/{len(final_results)} records successfully normalized.")
            
            return final_results

        except Exception as e:
            logger.exception(f"Ingestion crash | Type: {ci_type} | Format: {format_key}")
            return [{"success": False, "error": str(e)}]
    
    # --- RECURSIVE FLATTENER ---

    def _flatten_data(self, data: Any) -> List[dict]:
        """
        Recursively drills down into nested structures to find the actual records.
        Ensures we don't pass 'wrapper' objects to the Normalizer.
        """
        # Base Case: It's already a list of records
        if isinstance(data, list):
            logger.info(f"📊 Found list of {len(data)} records.")
            return data

        # Recursive Case: It's a dictionary wrapper
        if isinstance(data, dict):
            # If it's a single-key wrapper (e.g., {'inventory': [...]}), dive deeper
            if len(data) == 1:
                key = list(data.keys())[0]
                inner_val = data[key]
                
                # Only dive deeper if the inside is more structure (list/dict)
                if isinstance(inner_val, (list, dict)):
                    logger.info(f"📂 Diving into wrapper key: '{key}'")
                    return self._flatten_data(inner_val)
            
            # If it's a multi-key dict, it's likely a single record
            return [data]

        return []

    # --- STRATEGY HANDLERS ---

    def _parse_json(self, content: str, *args) -> List[dict]:
        try:
            data = json.loads(content)
            return self._flatten_data(data)
        except Exception as e:
            logger.error(f"Failed to parse JSON: {e}")
            return []

    def _parse_csv(self, content: str, *args) -> List[dict]:
        return list(csv.DictReader(StringIO(content)))

    def _parse_yaml(self, content: str, *args) -> List[dict]:
        try:
            data = yaml.safe_load(content)
            return self._flatten_data(data)
        except Exception as e:
            logger.error(f"Failed to parse YAML: {e}")
            return []

    def _parse_unstructured_text(self, content: str, ci_type: str) -> List[dict]: # AI
        logger.info(f"🤖 Invoking AI Strategy for unstructured {ci_type} data.")
        
        base_prompt = self.prompts.get('extraction', {}).get('system_message', "")
        if not base_prompt:
            logger.error("Extraction prompt missing from configuration.")
            return []

        system_prompt = base_prompt.format(ci_type=ci_type)
        response = ai_client.call_llm(system_prompt, content)
        
        logger.info(f"🔍 Raw AI Extraction Response for {ci_type}: {response}")
        
        extracted_data = response.get("data", [])
        
        if not extracted_data:
            logger.warning(f"⚠️ AI extraction returned no data for {ci_type}.")
        else:
            logger.info(f"✅ AI successfully extracted {len(extracted_data)} {ci_type} records.")

        return extracted_data

extractor = DataExtractor()