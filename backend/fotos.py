"""Fotos pós-atendimento: confere o tipo real do arquivo e salva com nome aleatório."""

import re
import secrets
from pathlib import Path

from flask import current_app

# assinatura dos primeiros bytes -> extensão
_ASSINATURAS = [
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
]
NOME_VALIDO = re.compile(r"^[a-f0-9]{32}\.(jpg|png|webp)$")


def tipo_imagem(cabeca):
    for assinatura, ext in _ASSINATURAS:
        if cabeca.startswith(assinatura):
            return ext
    if cabeca[:4] == b"RIFF" and cabeca[8:12] == b"WEBP":
        return "webp"
    return None


def pasta():
    p = Path(current_app.config["UPLOAD_DIR"])
    p.mkdir(parents=True, exist_ok=True)
    return p


def salvar_foto(arquivo):
    """Recebe o FileStorage do formulário. Devolve o nome salvo, None se veio vazio, ou ValueError."""
    if not arquivo or not arquivo.filename:
        return None
    dados = arquivo.read()
    if not dados:
        return None
    ext = tipo_imagem(dados[:16])
    if not ext:
        raise ValueError("A foto precisa ser JPG, PNG ou WebP.")
    nome = f"{secrets.token_hex(16)}.{ext}"
    (pasta() / nome).write_bytes(dados)
    return nome


def caminho(nome):
    """Caminho seguro de uma foto salva, ou None se o nome não for de uma foto nossa."""
    if not NOME_VALIDO.match(nome or ""):
        return None
    p = pasta() / nome
    return p if p.is_file() else None
