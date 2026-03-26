"""
AI assistant service for Energy Intelligence Platform.
Integrates with OpenAI and Anthropic APIs.
"""

from openai import AsyncOpenAI
from anthropic import Anthropic
from app.config import settings


class AIAssistant:
    def __init__(self):
        self.openai_client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.anthropic_client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    async def chat_openai(self, message: str, system_prompt: str) -> str:
        """Chat using OpenAI GPT-4."""
        response = await self.openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message},
            ],
            max_tokens=1500,
            temperature=0.7,
        )
        return response.choices[0].message.content

    async def stream_openai(self, message: str, system_prompt: str):
        """Stream chat response from OpenAI."""
        stream = await self.openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message},
            ],
            stream=True,
            max_tokens=1500,
            temperature=0.7,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content:
                yield delta.content

    def chat_anthropic(self, message: str, system_prompt: str) -> str:
        """Chat using Anthropic Claude."""
        response = self.anthropic_client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=1500,
            system=system_prompt,
            messages=[
                {"role": "user", "content": message},
            ],
        )
        return response.content[0].text


ai_assistant = AIAssistant()
