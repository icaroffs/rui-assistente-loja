"""Autenticação simples do perfil colaborador (PIN de turno + token assinado)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from . import config


def _segredo() -> bytes:
    if config.AUTH_SECRET_PATH.exists():
        return config.AUTH_SECRET_PATH.read_bytes()

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    segredo = secrets.token_hex(32).encode("utf-8")
    config.AUTH_SECRET_PATH.write_bytes(segredo)
    return segredo


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode("ascii").rstrip("=")


def _desb64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def criar_token(ttl: int | None = None) -> dict:
    ttl = ttl or config.TOKEN_TTL_SEGUNDOS
    agora = int(time.time())
    payload = {"perfil": "colaborador", "iat": agora, "exp": agora + ttl}
    corpo = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    assinatura = hmac.new(_segredo(), corpo.encode("ascii"), hashlib.sha256).hexdigest()[:40]
    return {"token": f"{corpo}.{assinatura}", "expira_em": payload["exp"], "ttl": ttl}


def validar_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False

    corpo, _, assinatura = token.partition(".")
    esperada = hmac.new(_segredo(), corpo.encode("ascii"), hashlib.sha256).hexdigest()[:40]
    if not hmac.compare_digest(assinatura, esperada):
        return False

    try:
        payload = json.loads(_desb64(corpo))
    except (ValueError, json.JSONDecodeError):
        return False

    if payload.get("perfil") != "colaborador":
        return False
    return int(payload.get("exp", 0)) >= int(time.time())
