from openai import OpenAI
import json
from src.config import LM_STUDIO_API_BASE, LM_STUDIO_API_KEY

class LLMClient:
    def __init__(self, base_url=LM_STUDIO_API_BASE, api_key=LM_STUDIO_API_KEY):
        if base_url and "localhost" in base_url:
            # Prefer IPv4 loopback for better compatibility with local servers.
            base_url = base_url.replace("localhost", "127.0.0.1")
        self.client = OpenAI(base_url=base_url, api_key=api_key)

    def generate(self, system_prompt: str, user_prompt: str, model="local-model", temperature=0.7):
        """
        Generate text response from the LLM.
        """
        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=temperature,
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"Error generating response: {e}")
            return None

    def generate_json(self, system_prompt: str, user_prompt: str, model="local-model"):
        """
        Generate JSON response from the LLM.
        """
        base_messages = [
            {"role": "system", "content": system_prompt + "\nRespond with valid JSON only."},
            {"role": "user", "content": user_prompt}
        ]

        # LM Studio compatibility: prefer json_schema over deprecated json_object.
        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=base_messages,
                temperature=0.1,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "response",
                        "schema": {
                            "type": "object",
                            "additionalProperties": True
                        }
                    }
                }
            )
            content = response.choices[0].message.content or ""
            parsed = self._parse_json_content(content)
            if parsed is not None:
                return parsed
        except Exception as e:
            print(f"Error generating JSON response (json_schema mode): {e}")

        # Fallback mode: no response_format constraint.
        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=base_messages,
                temperature=0.1,
            )
            content = response.choices[0].message.content or ""
            return self._parse_json_content(content)
        except Exception as e:
            print(f"Error generating JSON response (fallback mode): {e}")
            return None

    def _parse_json_content(self, content: str):
        if not content:
            return None

        text = content.strip()
        if text.startswith("```"):
            text = text.replace("```json", "").replace("```", "").strip()

        try:
            return json.loads(text)
        except Exception:
            # Try extracting first JSON object from surrounding text.
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start:end + 1])
                except Exception:
                    return None
            return None

# Singleton instance
llm_client = LLMClient()
