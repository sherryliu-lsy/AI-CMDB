"""
General AIClient class to feed with any prompt
"""
import os
import json
import logging
from openai import OpenAI

logger = logging.getLogger(__name__)

class AIClient:
    def __init__(self):
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ValueError("❌ OPENROUTER_API_KEY not found. Try: export OPENROUTER_API_KEY=<your_key>")

        self.client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=self.api_key,
        )
        self.default_model = "google/gemini-2.0-flash-001"

    def call_llm(self, system_prompt: str, user_content: str, json_mode: bool = True, model: str = None) -> any:
        """
        json_mode=True: Returns a Dictionary (Best for Layer 2)
        json_mode=False: Returns a String (Best for Layer 5 SQL)
        model: Optional string to override the default model (e.g., 'anthropic/claude-3.5-sonnet')
        """
        try:
            # 1. Determine which model to use
            target_model = model if model else self.default_model

            # 2. Configure JSON mode if requested
            extra_params = {"response_format": {"type": "json_object"}} if json_mode else {}
            
            # 3. Make the API Call
            response = self.client.chat.completions.create(
                model=target_model,  # Use the dynamic target_model here
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                **extra_params, # Dynamically inject the JSON format requirement
                extra_headers={
                    "HTTP-Referer": "http://localhost:3000",
                    "X-Title": "CMDB Project",
                }
            )

            content = response.choices[0].message.content
            
            # 4. Return formatted response
            if json_mode:
                try:
                    return json.loads(content)
                except json.JSONDecodeError:
                    logger.error(f"❌ Failed to parse JSON response: {content}")
                    return {"error": "Invalid JSON returned by LLM"}
            
            return content

        except Exception as e:
            logger.error(f"❌ LLM Call Error: {e}")
            return {"error": str(e)} if json_mode else f"Error: {e}"
        
ai_client = AIClient()