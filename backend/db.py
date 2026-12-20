import sqlite3
from pathlib import Path
from flask import current_app


def get_connection():
    """Abre uma conexao SQLite com chaves estrangeiras ativas e linhas como dicionario."""
    conn = sqlite3.connect(current_app.config["DATABASE_PATH"])
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path, sql_path, force=False):
    """Cria o banco a partir de database/vitality_pet.sql (se ainda nao existir)."""
    db_path = Path(db_path)
    if db_path.exists() and not force:
        return False
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(Path(sql_path).read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()
    return True


def query(sql, params=(), fetchone=False, commit=False):
    conn = get_connection()
    try:
        cur = conn.execute(sql, params)
        rows = cur.fetchone() if fetchone else cur.fetchall()
        if commit:
            conn.commit()
        if fetchone:
            return dict(rows) if rows else None
        return [dict(r) for r in rows]
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---- Serviços e Vitality em Casa: atualiza um banco antigo sem perder dados ----
_TABELAS_NOVAS = """
CREATE TABLE IF NOT EXISTS servicos (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         VARCHAR(100) NOT NULL,
    descricao    VARCHAR(400),
    preco        REAL NOT NULL CHECK (preco >= 0),
    duracao_min  INTEGER NOT NULL DEFAULT 60 CHECK (duracao_min > 0),
    modalidade   VARCHAR(10) NOT NULL DEFAULT 'ambos'
                 CHECK (modalidade IN ('loja','casa','ambos')),
    ativo        INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1)),
    criado_em    DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS profissionais (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         VARCHAR(120) NOT NULL,
    telefone     VARCHAR(25),
    atende_casa  INTEGER NOT NULL DEFAULT 1 CHECK (atende_casa IN (0,1)),
    ativo        INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1)),
    criado_em    DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS acompanhamentos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    agendamento_id  INTEGER NOT NULL REFERENCES agendamentos(id) ON DELETE CASCADE,
    observacao      VARCHAR(600),
    foto            VARCHAR(80),
    criado_em       DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

_COLUNAS_AGENDAMENTO = [
    ("servico_id", "INTEGER REFERENCES servicos(id)"),
    ("modalidade", "VARCHAR(10) NOT NULL DEFAULT 'loja' CHECK (modalidade IN ('loja','casa'))"),
    ("profissional_id", "INTEGER REFERENCES profissionais(id)"),
    ("endereco", "VARCHAR(240)"),
    ("origem", "VARCHAR(10) NOT NULL DEFAULT 'equipe' CHECK (origem IN ('equipe','tutor'))"),
]

_COLUNAS_TUTOR = [
    ("senha_hash", "VARCHAR(255)"),  # área do tutor (vazio = ainda não fez o primeiro acesso)
    ("endereco", "VARCHAR(240)"),    # sugerido no pedido de visita em casa
]

_SERVICOS_EXEMPLO = [
    ("Banho e tosa", "Banho com shampoo neutro, secagem, tosa higiênica e perfume.", 80, 90, "ambos"),
    ("Consulta de rotina", "Avaliação clínica geral com o veterinário.", 150, 30, "loja"),
    ("Vacina V10", "Aplicação da vacina múltipla com registro na carteirinha.", 120, 20, "ambos"),
    ("Corte de unhas", "Corte e lixa das unhas com cuidado para não machucar.", 35, 20, "ambos"),
]

_PROFISSIONAIS_EXEMPLO = [
    ("Júlia Andrade", "(81) 90000-0011", 1),
    ("Pedro Rocha", "(81) 90000-0012", 1),
    ("Camila Torres", "(81) 90000-0013", 0),
]


def migrar(db_path):
    """Cria o que faltar para Serviços e Vitality em Casa. Pode rodar quantas vezes quiser."""
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(_TABELAS_NOVAS)
        existentes = {r[1] for r in conn.execute("PRAGMA table_info(agendamentos)")}
        for nome, definicao in _COLUNAS_AGENDAMENTO:
            if nome not in existentes:
                conn.execute(f"ALTER TABLE agendamentos ADD COLUMN {nome} {definicao}")
        existentes = {r[1] for r in conn.execute("PRAGMA table_info(tutores)")}
        for nome, definicao in _COLUNAS_TUTOR:
            if nome not in existentes:
                conn.execute(f"ALTER TABLE tutores ADD COLUMN {nome} {definicao}")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_acomp_ag ON acompanhamentos(agendamento_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ag_profissional ON agendamentos(profissional_id, data_hora)"
        )
        if conn.execute("SELECT COUNT(*) FROM servicos").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO servicos(nome,descricao,preco,duracao_min,modalidade) VALUES(?,?,?,?,?)",
                _SERVICOS_EXEMPLO,
            )
        if conn.execute("SELECT COUNT(*) FROM profissionais").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO profissionais(nome,telefone,atende_casa) VALUES(?,?,?)",
                _PROFISSIONAIS_EXEMPLO,
            )
        conn.commit()
    finally:
        conn.close()
