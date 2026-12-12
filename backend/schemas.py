"""Modelos Pydantic de entrada da API."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class PedidoChat(BaseModel):
    mensagem: str = Field(min_length=1, max_length=300)
    perfil: Literal["cliente", "colaborador"] = "cliente"
    token: Optional[str] = None

    @field_validator("mensagem")
    @classmethod
    def mensagem_nao_vazia(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("A mensagem não pode estar vazia.")
        return valor


class PedidoLogin(BaseModel):
    pin: str = Field(min_length=1, max_length=20)


class RespostaLogin(BaseModel):
    token: str
    perfil: str = "colaborador"
    expira_em: int
    ttl: int
