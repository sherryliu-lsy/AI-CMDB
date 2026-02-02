"""
Normalizer:
- Deterministic: field mapping from config files
- AI enrichment fallback for edge cases

"""

import yaml
from pathlib import Path
from pydantic import ValidationError
from typing import Any, List, Dict

# Internal imports
from app.utils.logger import get_logger
from app.utils.ai_client import ai_client
from app.layer3.schemas import DeviceCreate, UserCreate, AppCreate

# --- PATH & LOGGER SETUP ---
# Resolves the project root (up two levels from app/layer2)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
logger = get_logger("Layer2.Normalizer")

class DataNormalizer:
    def __init__(self, 
                 map_path=PROJECT_ROOT / "config" / "field_maps.yaml", 
                 prompt_path=PROJECT_ROOT / "config" / "prompts.yaml",
                 os_map_path=PROJECT_ROOT / "config" / "os_mappings.yaml",
                 status_map_path=PROJECT_ROOT / "config" / "status_mappings.yaml"):
        """
        Loads configurations and schemas into memory.
        """
        logger.info(f"Initializing DataNormalizer with configs from {PROJECT_ROOT}/config/")
        
        try:
            with open(map_path, 'r') as f:
                self.field_config = yaml.safe_load(f)
            with open(prompt_path, 'r') as f:
                self.prompts = yaml.safe_load(f)
        except FileNotFoundError as e:
            logger.critical(f"Required configuration file missing: {e}")
            raise

        # Pre-process lookup maps
        self.lookup_maps = self._build_lookup_maps()
        
        # OS normalization map
        self._os_canonical = self._build_os_map(os_map_path)
        
        # Status normalization map
        self._status_canonical = self._build_status_map(status_map_path)
        
        # Schema mapping
        self.schema_map = {
            "device": DeviceCreate,
            "user": UserCreate,
            "app": AppCreate
        }

    def _build_status_map(self, status_map_path: Path) -> Dict[str, str]:
        """Load status_mappings.yaml: variant (lowercase) -> canonical form."""
        if not status_map_path.exists():
            logger.warning(f"Status mappings file not found at {status_map_path}, using empty map.")
            return {}
        try:
            with open(status_map_path, 'r') as f:
                raw = yaml.safe_load(f) or {}
            
            # Use 'status_mappings' key for devices
            status_config = raw.get('status_mappings', {})
            result = {}
            
            for canonical, variants in status_config.items():
                for v in variants if isinstance(variants, list) else [variants]:
                    result[str(v).strip().lower()] = canonical
            
            logger.info(f"Loaded {len(result)} status variants from {status_map_path.name}")
            return result
        except Exception as e:
            logger.error(f"Failed to load status mappings: {e}")
            return {}

    def _enrich_status(self, clean_data: dict, ci_type: str) -> dict:
        """
        Normalize status field for devices (can extend to users/apps).
        Deterministic lookup from status_mappings.yaml.
        """
        if ci_type != "device" or "status" not in clean_data or not clean_data.get("status"):
            return clean_data
        
        status_val = str(clean_data["status"]).strip()
        key = status_val.lower()
        
        if key in self._status_canonical:
            clean_data["status"] = self._status_canonical[key]
            logger.debug(f"Normalized status '{status_val}' -> '{clean_data['status']}'")
        
        return clean_data

    def _build_lookup_maps(self):
        """Flattens YAML alias lists into a fast-lookup dictionary."""
        processed_maps = {}
        for ci_type, fields in self.field_config.items():
            processed_maps[ci_type] = {
                alias.lower(): official 
                for official, aliases in fields.items() 
                for alias in aliases
            }
        return processed_maps

    def _build_os_map(self, os_map_path: Path) -> Dict[str, str]:
        """Load os_mappings.yaml: variant (lowercase) -> canonical form."""
        if not os_map_path.exists():
            logger.warning(f"OS mappings file not found at {os_map_path}, using empty map.")
            return {}
        try:
            with open(os_map_path, 'r') as f:
                raw = yaml.safe_load(f) or {}
            result = {}
            for canonical, variants in raw.items():
                for v in variants if isinstance(variants, list) else [variants]:
                    result[str(v).strip().lower()] = canonical
            logger.info(f"Loaded {len(result)} OS variants from {os_map_path.name}")
            return result
        except Exception as e:
            logger.error(f"Failed to load OS mappings: {e}")
            return {}

    def _enrich_os(self, clean_data: dict, ci_type: str) -> dict:
        """
        Normalize OS field for devices.
        1) Deterministic lookup from os_mappings.yaml (variant -> canonical).
        2) AI fallback for variants not in the config.
        """
        if ci_type != "device" or "os" not in clean_data or not clean_data.get("os"):
            return clean_data
        os_val = str(clean_data["os"]).strip()
        key = os_val.lower()
        if key in self._os_canonical:
            clean_data["os"] = self._os_canonical[key]
            logger.debug(f"Normalized OS '{os_val}' -> '{clean_data['os']}'")
            return clean_data
        # AI fallback for unknown variants (not in config)
        try:
            prompt = self.prompts.get("os_normalize", {}).get("system_message", "")
            if prompt:
                resp = ai_client.call_llm(prompt, os_val)
                if isinstance(resp, dict) and resp.get("os"):
                    clean_data["os"] = str(resp["os"]).strip()
                    logger.info(f"AI normalized OS '{os_val}' -> '{clean_data['os']}'")
        except Exception as e:
            logger.debug(f"AI OS normalization skipped for '{os_val}': {e}")
        return clean_data

    def normalize(self, raw_data: dict, ci_type: str):
        """
        The main processing pipeline for a single record.
        """
        logger.info(f"Normalizing {ci_type} record...")
        
        # 1. Deterministic Mapping
        lookup = self.lookup_maps.get(ci_type, {})
        clean_data = {lookup.get(k.lower(), k): v for k, v in raw_data.items()}

        # 2. OS enrichment for devices
        clean_data = self._enrich_os(clean_data, ci_type)
        
        # 3. Status enrichment for devices
        clean_data = self._enrich_status(clean_data, ci_type)

        Schema = self.schema_map.get(ci_type)
        if not Schema:
            logger.error(f"Unsupported CI type: {ci_type}")
            return {"success": False, "data": raw_data, "error": f"Unknown CI type: {ci_type}"}

        try:
            validated = Schema(**clean_data)
            logger.info(f"✅ Deterministic success for {ci_type}")
            return {"success": True, "data": validated, "error": None}
            
        except ValidationError as e:
            logger.warning(f"⚠️ Deterministic failed for {ci_type}. Triggering AI Fallback.")
            return self._ai_fallback(raw_data, ci_type, Schema, e)

    def _ai_fallback(self, raw_data: Any, ci_type: str, Schema: Any, original_error: Exception) -> List[Dict[str, Any]]:
        """
        AI attempts to fix records. 
        Returns a list of validated Pydantic models.
        """
        logger.info(f"🤖 AI Fallback active for {ci_type}...")
        
        base_prompt = self.prompts.get('normalization', {}).get('system_message', "")
        expected_fields = list(Schema.model_fields.keys())
        
        # Inject context into the prompt
        system_prompt = base_prompt.replace("{ci_type}", ci_type).replace("{schema_fields}", str(expected_fields))
        
        try:
            ai_response = ai_client.call_llm(system_prompt, str(raw_data), model="google/gemini-2.0-flash-001")
            
            # 1. Standardize to list
            if isinstance(ai_response, list):
                raw_entities = ai_response
            elif isinstance(ai_response, dict):
                raw_entities = ai_response.get("data", [ai_response])
                if not isinstance(raw_entities, list): raw_entities = [raw_entities]
            else:
                return [{"success": False, "error": "AI returned invalid format"}]

            results = []
            for item in raw_entities:
                try:
                    # Validate against Pydantic Schema
                    validated = Schema(**item)
                    
                    # SUCCESS: Return the actual Pydantic object (fixes the test error)
                    results.append({
                        "success": True, 
                        "data": validated, 
                        "method": "ai_fallback"
                    })
                except Exception as ve:
                    logger.warning(f"⚠️ AI Mapping failed validation: {ve}")
                    results.append({
                        "success": False, 
                        "error": str(ve), 
                        "raw": item
                    })
            
            return results

        except Exception as e:
            logger.error(f"❌ AI Fallback execution failed: {str(e)}")
            return [{"success": False, "error": str(e)}]
    
# Singleton instance: Load configs once, use everywhere.
normalizer = DataNormalizer()