"""Recria o banco SQLite (apaga os dados atuais) a partir de database/vitality_pet.sql."""

from config import Config
from db import init_db

if __name__ == "__main__":
    init_db(Config.DATABASE_PATH, Config.SQL_SCRIPT_PATH, force=True)
    print("Banco recriado em:", Config.DATABASE_PATH)
