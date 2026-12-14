"""LLMプロバイダ切り替え層。SDKを使わず httpx で直接APIを呼ぶ。"""
from __future__ import annotations

import json
import os
import re
import time

import httpx

TIMEOUT = 180
DEFAULT_MODELS = {
    "gemini": "gemini-flash-latest",
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-sonnet-4-5",
}
KEY_ENVS = {
    "gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


class LLMError(RuntimeError):
    pass


def detect_provider() -> str:
    explicit = os.getenv("LLM_PROVIDER", "").strip().lower()
    if explicit:
        return explicit
    for provider, env in KEY_ENVS.items():
        if os.getenv(env):
            return provider
    return "mock"


class LLM:
    def __init__(self, provider: str | None = None, model: str | None = None):
        self.provider = provider or detect_provider()
        if self.provider not in (*DEFAULT_MODELS, "mock"):
            raise LLMError(f"未対応のLLM_PROVIDER: {self.provider}")
        self.model = model or os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(self.provider, "mock")
        self.api_key = os.getenv(KEY_ENVS.get(self.provider, ""), "")
        if self.provider != "mock" and not self.api_key:
            raise LLMError(f"{KEY_ENVS[self.provider]} が設定されていません")

    @property
    def is_mock(self) -> bool:
        return self.provider == "mock"

    def generate_json(self, system: str, user: str, retries: int = 3) -> dict:
        last: Exception | None = None
        for attempt in range(retries):
            try:
                return parse_json(getattr(self, f"_{self.provider}")(system, user))
            except (httpx.HTTPError, ValueError) as e:
                last = e
                status = getattr(getattr(e, "response", None), "status_code", None)
                if status is not None and status < 500 and status != 429:
                    break
                time.sleep(5 * (attempt + 1) ** 2)
        raise LLMError(f"{self.provider} 呼び出し失敗: {last}") from last

    def _gemini(self, system: str, user: str) -> str:
        resp = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self.api_key},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
            },
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        parts = resp.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)

    def _openai(self, system: str, user: str) -> str:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_object"},
                "temperature": 0.6,
            },
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def _anthropic(self, system: str, user: str) -> str:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            json={
                "model": self.model,
                "max_tokens": 8000,
                "system": system + "\n出力はJSONオブジェクトのみ。前後に説明文やコードフェンスを付けないこと。",
                "messages": [{"role": "user", "content": user}],
            },
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        return "".join(b.get("text", "") for b in resp.json()["content"])


def parse_json(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("JSONが見つかりません")
        data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("JSONオブジェクトではありません")
    return data
