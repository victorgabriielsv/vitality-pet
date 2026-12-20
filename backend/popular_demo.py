"""Prepara o banco para a demonstração: tutores, pets com foto, histórico e o dia de hoje cheio.

Uso (dentro de backend/):  python popular_demo.py
- Faz uma cópia do banco atual em database/ antes de mexer.
- Mantém usuários, serviços e profissionais; refaz tutores, pets, agendamentos e fotos.
- As datas são calculadas a partir de hoje: rode no dia da apresentação.
- As fotos vêm de ../demo/fotos/<nome do pet>.jpg (troque os arquivos para trocar as fotos).
"""

import secrets
import shutil
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from werkzeug.security import generate_password_hash

from app import app
from db import init_db, migrar
from fotos import tipo_imagem
from security import encrypt_cpf

FOTOS = Path(__file__).resolve().parent.parent / "demo" / "fotos"

# tutor: nome, telefone, e-mail, cpf, endereço, tem acesso à área do tutor
TUTORES = [
    ("Ana Souza", "(81) 90000-0001", "ana@email.com", "11122233344", "Rua das Acácias, 45, Boa Viagem", True),
    ("Bruno Lima", "(81) 90000-0002", "bruno@email.com", "22233344455", "Av. Rosa e Silva, 980, Aflitos", True),
    ("Carla Mendes", "(81) 90000-0003", "carla@email.com", "33344455566", "Rua do Futuro, 212, Graças", False),
    ("Diego Ramos", "(81) 90000-0004", "diego@email.com", "44455566677", "Rua Amélia, 77, Espinheiro", True),
    ("Fernanda Alves", "(81) 90000-0005", "fernanda@email.com", "55566677788", "Rua Setúbal, 1300, Boa Viagem", True),
    ("Gustavo Pereira", "(81) 90000-0006", "gustavo@email.com", "66677788899", "Rua da Hora, 410, Espinheiro", False),
    ("Helena Costa", "(81) 90000-0007", "helena@email.com", "77788899900", "Rua Real da Torre, 655, Madalena", True),
    ("Igor Martins", "(81) 90000-0008", "igor@email.com", "88899900011", "Av. Beira Rio, 150, Torre", False),
    ("Juliana Rocha", "(81) 90000-0009", "juliana@email.com", "99900011122", "Rua Capitão Rebelinho, 330, Pina", True),
]

# pet: nome, espécie, raça, nascimento, índice do tutor, arquivo da foto, observação da última visita
PETS = [
    ("Luna", "Cão", "Golden Retriever", "2021-04-12", 0, "luna.jpg", "Ficou calma o banho todo, pelagem sem nós."),
    ("Bento", "Cão", "Pug", "2022-02-03", 0, "bento.jpg", "Limpamos as dobrinhas do rosto. Pele sem irritação."),
    ("Mingau", "Gato", "SRD", "2022-08-20", 1, "mingau.jpg", "Unhas cortadas sem estresse, comeu o petisco no fim."),
    ("Thor", "Cão", "Beagle", "2020-11-03", 2, "thor.jpg", "Orelhas limpas e secas. Muito brincalhão hoje."),
    ("Pipoca", "Cão", "Chihuahua", "2023-01-15", 3, "pipoca.jpg", "Tremeu no começo, depois relaxou no colo."),
    ("Nina", "Cão", "Cocker Spaniel", "2021-09-30", 4, "nina.jpg", "Tosa das orelhas feita, laço rosa como a tutora pediu."),
    ("Frajola", "Gato", "SRD", "2019-06-11", 4, "frajola.jpg", "Vacina aplicada, sem reação. Peso estável."),
    ("Bidu", "Cão", "Border Collie", "2020-03-22", 5, "bidu.jpg", "Energia lá em cima! Banho tranquilo depois de brincar."),
    ("Fred", "Cão", "Bulldog Francês", "2022-07-08", 6, "fred.jpg", "Pele hidratada, atenção à respiração no calor."),
    ("Toby", "Cão", "Jack Russell", "2021-12-01", 7, "toby.jpg", "Consulta tranquila, vermífugo em dia."),
    ("Mel", "Cão", "Nova Scotia Duck Toller", "2020-10-17", 8, "mel.jpg", "Pelagem brilhando, adorou o secador hoje."),
]

BANHO, CONSULTA, VACINA, UNHAS = "Banho e tosa", "Consulta de rotina", "Vacina V10", "Corte de unhas"

# hoje: hora, pet, serviço, onde, profissional (para casa), pedido pelo app
HOJE = [
    ("08:30", "Thor", BANHO, "loja", None, False),
    ("09:00", "Luna", BANHO, "casa", "Júlia Andrade", False),
    ("10:00", "Bento", CONSULTA, "loja", None, False),
    ("10:00", "Pipoca", UNHAS, "casa", "Pedro Rocha", True),
    ("11:00", "Nina", BANHO, "casa", "Júlia Andrade", False),
    ("11:30", "Fred", BANHO, "loja", None, False),
    ("13:30", "Frajola", VACINA, "loja", None, False),
    ("14:00", "Mel", BANHO, "casa", "Pedro Rocha", True),
    ("15:00", "Bidu", BANHO, "casa", "Júlia Andrade", False),
    ("16:00", "Toby", CONSULTA, "loja", None, False),
    ("16:30", "Mingau", UNHAS, "casa", "Pedro Rocha", False),
    ("17:30", "Luna", CONSULTA, "loja", None, False),
]

# próximos dias: dias a partir de hoje, hora, pet, serviço, onde, profissional
PROXIMOS = [
    (1, "09:30", "Bento", BANHO, "loja", None),
    (1, "10:30", "Thor", UNHAS, "casa", "Júlia Andrade"),
    (1, "15:00", "Nina", CONSULTA, "loja", None),
    (2, "09:00", "Mel", VACINA, "loja", None),
    (2, "14:30", "Fred", BANHO, "casa", "Pedro Rocha"),
    (3, "11:00", "Bidu", CONSULTA, "loja", None),
    (5, "10:00", "Frajola", BANHO, "casa", "Júlia Andrade"),
    (7, "16:00", "Pipoca", BANHO, "loja", None),
]


def copiar_foto(arquivo, pasta_upload):
    origem = FOTOS / arquivo
    if not origem.exists():
        return None
    dados = origem.read_bytes()
    ext = tipo_imagem(dados[:16])
    if not ext:
        print(f"  aviso: {arquivo} não é JPG, PNG ou WebP; o pet fica sem foto")
        return None
    nome = f"{secrets.token_hex(16)}.{ext}"
    (pasta_upload / nome).write_bytes(dados)
    return nome


def main(copiar=True):
    db_path = Path(app.config["DATABASE_PATH"])
    pasta_upload = Path(app.config["UPLOAD_DIR"])
    pasta_upload.mkdir(parents=True, exist_ok=True)
    if db_path.exists() and copiar:
        copia = db_path.with_name(f"{db_path.stem}.antes-demo-{datetime.now():%Y%m%d-%H%M}.sqlite")
        shutil.copy(db_path, copia)
        print(f"Cópia do banco atual: {copia.name}")
    else:
        init_db(db_path, app.config["SQL_SCRIPT_PATH"])
    migrar(str(db_path))

    with app.app_context():
        cpfs = [encrypt_cpf(t[3]) for t in TUTORES]
    senha = generate_password_hash("Teste@123")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        for tabela in ("acompanhamentos", "agendamentos", "pets", "tutores"):
            conn.execute(f"DELETE FROM {tabela}")
            conn.execute("DELETE FROM sqlite_sequence WHERE name=?", (tabela,))

        servico = {r["nome"]: r for r in conn.execute("SELECT id,nome,duracao_min FROM servicos")}
        prof = {r["nome"]: r["id"] for r in conn.execute("SELECT id,nome FROM profissionais")}
        faltam = [s for s in (BANHO, CONSULTA, VACINA, UNHAS) if s not in servico]
        if faltam:
            raise SystemExit(f"Serviços não encontrados no banco: {', '.join(faltam)}")

        tutor_ids = []
        for (nome, tel, email, _, end, app_ok), cpf in zip(TUTORES, cpfs):
            cur = conn.execute(
                "INSERT INTO tutores(nome,telefone,email,cpf_criptografado,endereco,senha_hash) VALUES(?,?,?,?,?,?)",
                (nome, tel, email, cpf, end, senha if app_ok else None),
            )
            tutor_ids.append(cur.lastrowid)

        pet = {}
        for nome, esp, raca, nasc, ti, _, _ in PETS:
            cur = conn.execute(
                "INSERT INTO pets(nome,especie,raca,data_nascimento,tutor_id) VALUES(?,?,?,?,?)",
                (nome, esp, raca, nasc, tutor_ids[ti]),
            )
            pet[nome] = (cur.lastrowid, tutor_ids[ti], TUTORES[ti][4])

        def agendar(quando, nome_pet, nome_servico, onde, profissional=None, status="Agendado", app_tutor=False):
            pid, tid, endereco = pet[nome_pet]
            cur = conn.execute(
                """INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,servico_id,modalidade,
                       profissional_id,endereco,origem) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (quando.strftime("%Y-%m-%d %H:%M:%S"), nome_servico, status, tid, pid, servico[nome_servico]["id"],
                 onde, prof.get(profissional) if onde == "casa" else None,
                 endereco if onde == "casa" else None, "tutor" if app_tutor else "equipe"),
            )
            return cur.lastrowid

        hoje = date.today()
        agora = datetime.now()

        # histórico: cada pet tem visitas concluídas nas últimas semanas, a mais recente com foto
        for i, (nome, _, _, _, _, foto, obs) in enumerate(PETS):
            antiga = datetime.combine(hoje - timedelta(days=40 + i * 3), datetime.min.time()).replace(hour=10)
            agendar(antiga, nome, CONSULTA if i % 2 else VACINA, "loja", status="Concluído")
            recente = datetime.combine(hoje - timedelta(days=4 + i * 2), datetime.min.time()).replace(hour=9 + i % 7)
            onde = "casa" if i % 3 == 0 else "loja"
            ag = agendar(recente, nome, BANHO, onde, "Júlia Andrade" if onde == "casa" else None, status="Concluído")
            conn.execute(
                "INSERT INTO acompanhamentos(agendamento_id,observacao,foto,criado_em) VALUES(?,?,?,?)",
                (ag, obs, copiar_foto(foto, pasta_upload), (recente + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")),
            )
        agendar(datetime.combine(hoje - timedelta(days=9), datetime.min.time()).replace(hour=15), "Toby", BANHO, "loja", status="Cancelado")

        # hoje: o que já passou fica concluído, o resto agendado
        for hora, nome, serv, onde, profissional, app_tutor in HOJE:
            h, m = map(int, hora.split(":"))
            quando = datetime.combine(hoje, datetime.min.time()).replace(hour=h, minute=m)
            fim = quando + timedelta(minutes=servico[serv]["duracao_min"])
            agendar(quando, nome, serv, onde, profissional, "Concluído" if fim <= agora else "Agendado", app_tutor)

        for dias, hora, nome, serv, onde, profissional in PROXIMOS:
            h, m = map(int, hora.split(":"))
            quando = datetime.combine(hoje + timedelta(days=dias), datetime.min.time()).replace(hour=h, minute=m)
            agendar(quando, nome, serv, onde, profissional)

        conn.commit()
    finally:
        conn.close()

    print(f"Pronto: {len(TUTORES)} tutores, {len(PETS)} pets e {len(HOJE)} atendimentos hoje ({hoje:%d/%m/%Y}).")
    print("Login da equipe: admin@vitalitypet.com. Área do tutor: ana@email.com, senha Teste@123.")


if __name__ == "__main__":
    main()
