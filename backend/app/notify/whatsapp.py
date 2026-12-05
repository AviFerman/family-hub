"""WhatsApp Cloud API client (Meta Graph API). Only ``notify/`` sends messages.

Business-initiated messages must use approved templates:

* ``anomaly_alert`` (UTILITY, he): body ``{{1}}`` + quick-reply buttons "✅ זה אני" / "⚠️ חשוד".
  The button payloads are set per message (``anomaly:<id>:ok`` / ``anomaly:<id>:suspicious``).
* ``sync_needs_upload`` (UTILITY, he): body ``{{1}}`` = card company name.

Free-form text (``send_text``) is used only for replies inside the 24-hour window the owner opens by
tapping a button.
"""

from __future__ import annotations

import contextlib
from typing import Any

import httpx

from app.config import get_settings


class WhatsAppError(RuntimeError):
    pass


class WhatsAppClient:
    def __init__(self, http: httpx.AsyncClient | None = None) -> None:
        s = get_settings()
        if not (s.whatsapp_token and s.whatsapp_phone_number_id):
            raise WhatsAppError("not_configured")
        self._token = s.whatsapp_token.get_secret_value()
        self._url = (
            f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages"
        )
        self._lang = s.whatsapp_template_lang
        self._http = http or httpx.AsyncClient(timeout=20)

    async def _post(self, body: dict[str, Any]) -> str:
        try:
            r = await self._http.post(
                self._url, json=body, headers={"Authorization": f"Bearer {self._token}"}
            )
        except httpx.HTTPError as exc:
            raise WhatsAppError("network") from exc
        if r.status_code >= 400:
            code = ""
            with contextlib.suppress(ValueError):
                code = str(r.json().get("error", {}).get("code", ""))
            raise WhatsAppError(f"http_{r.status_code}{':' + code if code else ''}")
        return r.json()["messages"][0]["id"]

    async def send_template(
        self, to: str, name: str, params: list[str], button_payloads: list[str] | None = None
    ) -> str:
        components: list[dict[str, Any]] = [
            {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}
        ]
        for index, payload in enumerate(button_payloads or []):
            components.append(
                {
                    "type": "button",
                    "sub_type": "quick_reply",
                    "index": str(index),
                    "parameters": [{"type": "payload", "payload": payload}],
                }
            )
        return await self._post(
            {
                "messaging_product": "whatsapp",
                "to": to,
                "type": "template",
                "template": {"name": name, "language": {"code": self._lang}, "components": components},
            }
        )

    async def send_text(self, to: str, text: str) -> str:
        return await self._post(
            {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:4000]}}
        )
