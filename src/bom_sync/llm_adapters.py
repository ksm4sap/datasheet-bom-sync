import os
from bom_sync.schemas import LLMComponentNotes


class GeminiLLMClient:
    """Live Google Gemini adapter using the official google-genai SDK."""

    def __init__(self, api_key: str | None = None, model: str = "gemini-2.5-flash"):
        from google import genai
        from google.genai import types

        self.client = genai.Client(api_key=api_key or os.environ["GEMINI_API_KEY"])
        self.model = model
        self._types = types

    def extract_structured(self, system_prompt: str, user_prompt: str) -> dict:
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=self._types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=LLMComponentNotes,
                temperature=0.0,
            ),
        )
        # Validate via Pydantic and return dict to satisfy LLMClientProtocol
        parsed = LLMComponentNotes.model_validate_json(response.text)
        return parsed.model_dump()


class OpenAILLMClient:
    """Live OpenAI adapter using native Pydantic structured outputs (.parse)."""

    def __init__(self, api_key: str | None = None, model: str = "gpt-4o-mini"):
        from openai import OpenAI

        self.client = OpenAI(api_key=api_key or os.environ["OPENAI_API_KEY"])
        self.model = model

    def extract_structured(self, system_prompt: str, user_prompt: str) -> dict:
        completion = self.client.beta.chat.completions.parse(
            model=self.model,
            temperature=0.0,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format=LLMComponentNotes,
        )
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            raise ValueError("OpenAI refused or returned an empty structured response.")
        return parsed.model_dump()
