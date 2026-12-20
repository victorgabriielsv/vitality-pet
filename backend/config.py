import os
import secrets
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR.parent / "database"


class Config:
    # Sem SECRET_KEY no .env, cada vez que o servidor sobe gera uma nova (as sessões caem ao reiniciar)
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=int(os.getenv("SESSION_MINUTES", "30"))
    )
    # Banco SQLite (arquivo unico) - nao precisa instalar servidor de banco
    DATABASE_PATH = os.getenv("DATABASE_PATH", str(DATABASE_DIR / "vitality_pet.sqlite"))
    SQL_SCRIPT_PATH = str(DATABASE_DIR / "vitality_pet.sql")
    # A chave que protege os CPFs fica só no .env (nunca no código). Sem ela, usa uma chave
    # temporária: serve para testes, mas os CPFs gravados não abrem depois de reiniciar.
    FERNET_KEY = os.getenv("FERNET_KEY") or __import__("cryptography.fernet", fromlist=["Fernet"]).Fernet.generate_key().decode()
    # Fotos pós-atendimento: fora da pasta pública, servidas só para quem pode ver
    UPLOAD_DIR = os.getenv("UPLOAD_DIR", str(BASE_DIR.parent / "uploads"))
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024  # 6 MB por envio
