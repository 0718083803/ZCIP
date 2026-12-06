import json
import os
import re
from typing import Any

import httpx

from ..schemas import AIAnalysisSchema


class CaimexError(Exception):
    pass


class CaimexMissingKeyError(CaimexError):
    pass


class CaimexServiceError(CaimexError):
    pass


def parse_ai_response(payload: Any) -> AIAnalysisSchema:
    if isinstance(payload, str):
        text = payload.strip()
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise CaimexServiceError("CAIMEX returned invalid JSON") from exc

    if isinstance(payload, dict) and "choices" in payload:
        choices = payload.get("choices") or []
        if not choices:
            raise CaimexServiceError("CAIMEX returned no choices")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not content:
            raise CaimexServiceError("CAIMEX returned empty content")
        return parse_ai_response(content)

    if not isinstance(payload, dict):
        raise CaimexServiceError("CAIMEX response must be a JSON object")

    try:
        return AIAnalysisSchema.model_validate(payload)
    except Exception as exc:
        raise CaimexServiceError("CAIMEX JSON did not match the analysis schema") from exc


class CaimexClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None):
        self.api_key = api_key or os.getenv("CAIMEX_API_KEY")
        self.base_url = (base_url or os.getenv("CAIMEX_BASE_URL", "https://api.caimex.ai/v1")).rstrip("/")
        self.model = model or os.getenv("CAIMEX_MODEL", "caimex/auto")

    def analyze(self, problem: dict) -> AIAnalysisSchema:
        if not self.api_key:
            raise CaimexMissingKeyError("CAIMEX_API_KEY is not configured")

        prompt = {
            "role": "system",
            "content": (
                "You are a Zimbabwe community innovation analyst preparing a preliminary challenge brief. "
                "Return only valid JSON matching this schema: "
                '{"classification":"string","summary":"string","known_information":["string"],'
                '"hypotheses":["string"],"potential_impacts":["string"],"missing_information":["string"],'
                '"further_investigation":["string"],"opportunities":[{"title":"string","description":"string",'
                '"approaches":["string"],"skills":["string"],"beneficiaries":["string"],'
                '"considerations":["string"],"limitations":["string"],"risks":["string"]}],'
                '"solution_brief":"string","related_theme":["string"]}. '
                "Use the supplied Zimbabwe geography only as context. Separate community-provided facts from hypotheses. "
                "Do not invent statistics, affected populations, causes, or administrative locations. "
                "Label contributing factors as possible hypotheses, not confirmed causes. "
                "Base opportunities on the actual submitted description and relevant sector/geography context. "
                "Suggest realistic innovation directions without claiming that a proposal will work. "
                "Use known_information for submitted facts, hypotheses for possibilities, and missing_information "
                "for information needed to investigate fairly. Do not claim a community-wide trend from one submission."
            ),
        }
        user = {"role": "user", "content": json.dumps(problem, ensure_ascii=False)}

        try:
            with httpx.Client(timeout=httpx.Timeout(45.0, connect=5.0)) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                    json={
                        "model": self.model,
                        "messages": [prompt, user],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.2,
                    },
                )
        except httpx.TimeoutException as exc:
            raise CaimexServiceError("CAIMEX request timed out") from exc
        except httpx.RequestError as exc:
            raise CaimexServiceError("CAIMEX service is unreachable") from exc

        if response.status_code in {401, 403}:
            raise CaimexServiceError("CAIMEX rejected the API credentials")
        if response.status_code == 429:
            raise CaimexServiceError("CAIMEX request rate limit was reached")
        if response.status_code >= 400:
            raise CaimexServiceError(f"CAIMEX returned HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise CaimexServiceError("CAIMEX returned invalid JSON") from exc
        return parse_ai_response(payload)


def analyze_problem(problem: dict) -> AIAnalysisSchema:
    return CaimexClient().analyze(problem)
