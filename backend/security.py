from cryptography.fernet import Fernet, InvalidToken
from flask import current_app
import re


def cipher():
    return Fernet(current_app.config["FERNET_KEY"].encode())


def encrypt_cpf(cpf):
    digits = re.sub(r"\D", "", cpf or "")
    if len(digits) != 11:
        raise ValueError("CPF deve conter 11 dígitos.")
    return cipher().encrypt(digits.encode()).decode()


def decrypt_cpf(value):
    try:
        return cipher().decrypt(value.encode()).decode()
    except (InvalidToken, ValueError, TypeError):
        return "Não disponível"


def mask_cpf(value):
    digits = re.sub(r"\D", "", value or "")
    return f"***.***.{digits[6:9]}-**" if len(digits) == 11 else "CPF inválido"
