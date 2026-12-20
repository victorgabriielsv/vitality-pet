-- Vitality Pet | Banco de dados SQLite
-- Para recriar manualmente:  sqlite3 vitality_pet.sqlite < vitality_pet.sql
-- (ou execute `python init_db.py` dentro da pasta backend)
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS acompanhamentos;
DROP TABLE IF EXISTS agendamentos;
DROP TABLE IF EXISTS servicos;
DROP TABLE IF EXISTS profissionais;
DROP TABLE IF EXISTS pets;
DROP TABLE IF EXISTS tutores;
DROP TABLE IF EXISTS usuarios;

CREATE TABLE usuarios (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        VARCHAR(120) NOT NULL,
    email       VARCHAR(160) NOT NULL UNIQUE,
    senha_hash  VARCHAR(255) NOT NULL,
    ativo       INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1)),
    criado_em   DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE tutores (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    nome               VARCHAR(140) NOT NULL,
    telefone           VARCHAR(25),
    email              VARCHAR(160),
    cpf_criptografado  VARCHAR(255) NOT NULL,   -- CPF cifrado com Fernet (LGPD)
    senha_hash         VARCHAR(255),            -- área do tutor (vazio = sem primeiro acesso)
    endereco           VARCHAR(240),            -- sugerido nas visitas em casa
    criado_em          DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE pets (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    nome             VARCHAR(100) NOT NULL,
    especie          VARCHAR(40) NOT NULL,
    raca             VARCHAR(80),
    data_nascimento  DATE,
    tutor_id         INTEGER NOT NULL,
    criado_em        DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_pets_tutores FOREIGN KEY (tutor_id) REFERENCES tutores(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE servicos (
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

CREATE TABLE profissionais (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         VARCHAR(120) NOT NULL,
    telefone     VARCHAR(25),
    atende_casa  INTEGER NOT NULL DEFAULT 1 CHECK (atende_casa IN (0,1)),
    ativo        INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1)),
    criado_em    DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE agendamentos (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora  DATETIME NOT NULL,
    motivo     VARCHAR(180),
    status     VARCHAR(20) NOT NULL DEFAULT 'Agendado'
               CHECK (status IN ('Agendado','Concluído','Cancelado')),
    tutor_id   INTEGER NOT NULL,
    pet_id     INTEGER NOT NULL,
    servico_id       INTEGER REFERENCES servicos(id),       -- Serviços
    modalidade       VARCHAR(10) NOT NULL DEFAULT 'loja'
                     CHECK (modalidade IN ('loja','casa')),  -- na loja ou Vitality em Casa
    profissional_id  INTEGER REFERENCES profissionais(id),  -- quem vai até a casa
    endereco         VARCHAR(240),                          -- endereço da visita
    origem           VARCHAR(10) NOT NULL DEFAULT 'equipe'
                     CHECK (origem IN ('equipe','tutor')),  -- quem marcou
    criado_em  DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ag_tutor FOREIGN KEY (tutor_id) REFERENCES tutores(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_ag_pet FOREIGN KEY (pet_id) REFERENCES pets(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE acompanhamentos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    agendamento_id  INTEGER NOT NULL REFERENCES agendamentos(id) ON DELETE CASCADE,
    observacao      VARCHAR(600),                           -- como o pet ficou
    foto            VARCHAR(80),                            -- arquivo em sistema/uploads
    criado_em       DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_acomp_ag ON acompanhamentos(agendamento_id);
CREATE INDEX idx_ag_data_hora ON agendamentos(data_hora);
CREATE INDEX idx_pets_tutor ON pets(tutor_id);
CREATE INDEX idx_ag_profissional ON agendamentos(profissional_id, data_hora);

INSERT INTO usuarios(nome,email,senha_hash) VALUES
('Administrador','admin@vitalitypet.com','pbkdf2:sha256:600000$vetcare-demo-salt$e7c26ff53fdd6321f86f543a48aea410fcf589ccedafe863761270c71aa7e515'),('Marina Costa','marina@vetcare.com','pbkdf2:sha256:600000$vetcare-demo-salt$e7c26ff53fdd6321f86f543a48aea410fcf589ccedafe863761270c71aa7e515'),('Rafael Lima','rafael@vetcare.com','pbkdf2:sha256:600000$vetcare-demo-salt$e7c26ff53fdd6321f86f543a48aea410fcf589ccedafe863761270c71aa7e515');
INSERT INTO tutores(nome,telefone,email,cpf_criptografado) VALUES
('Ana Souza','(81) 99911-2233','ana@email.com','gAAAAABrD0GJtyHiE9LghXaCqaaNJI7E8zbY8qPwrb4wJjhhriXvPPB8RIMJcn5kfQFPZlrsYlzSKSEayJ7Q8XggNQ15_Qya5w=='),('Bruno Lima','(81) 98822-3344','bruno@email.com','gAAAAABrD0GJK-POi4FwiZJPJAwGWpeUHr6S_F9Ik3hDPhv_pxQQkys0Tlys0-OvUBflZml0TjGVs1NJ5sgBUggHHWzRZpLeEw=='),('Carla Mendes','(81) 97733-4455','carla@email.com','gAAAAABrD0GJ5SU448Xwhc9-r17AMPj_WGFQwRrtSXqH0N466r0jL_uxSXRP6iPVUJMsEiS9Fwa6TGdP7Z8WU0VX0uP63TzFVw==');
INSERT INTO pets(nome,especie,raca,data_nascimento,tutor_id) VALUES
('Luna','Cão','Golden Retriever','2021-04-12',1),('Mingau','Gato','SRD','2022-08-20',2),('Thor','Cão','Beagle','2020-11-03',3);
INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id) VALUES
('2026-12-02 09:00:00','Consulta de rotina','Agendado',1,1),('2026-12-02 10:30:00','Vacinação','Agendado',2,2),('2026-12-03 14:00:00','Avaliação clínica','Agendado',3,3);
INSERT INTO servicos(nome,descricao,preco,duracao_min,modalidade) VALUES
('Banho e tosa','Banho com shampoo neutro, secagem, tosa higiênica e perfume.',80,90,'ambos'),('Consulta de rotina','Avaliação clínica geral com o veterinário.',150,30,'loja'),('Vacina V10','Aplicação da vacina múltipla com registro na carteirinha.',120,20,'ambos'),('Corte de unhas','Corte e lixa das unhas com cuidado para não machucar.',35,20,'ambos');
INSERT INTO profissionais(nome,telefone,atende_casa) VALUES
('Júlia Andrade','(81) 99101-2020',1),('Pedro Rocha','(81) 99202-3030',1),('Camila Torres','(81) 99303-4040',0);
