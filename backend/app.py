from dotenv import load_dotenv

load_dotenv()
from flask import (
    Flask,
    abort,
    send_file,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
)
from werkzeug.security import check_password_hash
import os
import sqlite3
from functools import wraps
from config import Config
from db import query, init_db, migrar
from consultas import pet_com_tutor, historico_pet, resumo_historico, idade
from fotos import salvar_foto, caminho as caminho_foto
from security import encrypt_cpf, decrypt_cpf, mask_cpf
from datetime import date, datetime, timedelta
from regras import (
    MODALIDADES_SERVICO,
    brl,
    ler_servico,
    conflito_profissional,
    para_datetime,
    link_whatsapp,
    DESLOCAMENTO_MIN,
)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config.from_object(Config)
BANCO_NOVO = init_db(app.config["DATABASE_PATH"], app.config["SQL_SCRIPT_PATH"])
migrar(app.config["DATABASE_PATH"])
app.jinja_env.filters["brl"] = brl
# Cor fixa da plaquinha de cada pet (1 a 6), igual em todas as telas
app.jinja_env.filters["cor"] = lambda nome: sum(map(ord, nome or "")) % 6 + 1
from portal import bp as portal_bp  # noqa: E402  (área do tutor)

app.register_blueprint(portal_bp)
app.jinja_env.globals["MODALIDADES_SERVICO"] = MODALIDADES_SERVICO


def norm_dt(v):
    v = v.replace("T", " ").strip()
    return v + ":00" if len(v) == 16 else v


def login_required(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if "user_id" not in session:
            flash("Faça login para continuar.", "warning")
            return redirect(url_for("login"))
        session.permanent = True
        return fn(*a, **kw)

    return wrapped


@app.route("/")
def index():
    return redirect(url_for("dashboard") if "user_id" in session else url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        u = query(
            "SELECT id,nome,email,senha_hash FROM usuarios WHERE email=? AND ativo=1",
            (email,),
            True,
        )
        if u and check_password_hash(u["senha_hash"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = u["id"]
            session["user_name"] = u["nome"]
            return redirect(url_for("dashboard"))
        flash(
            "E-mail ou senha inválidos. Confira os dados e tente novamente.", "danger"
        )
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Você saiu do sistema.", "success")
    return redirect(url_for("login"))


H_INI, H_FIM = 8, 19  # janela da rota do dia na tela Hoje


def _faixa_pos(dh, dur_min):
    """Posição (left, width em %) de um atendimento na linha do tempo de 8h às 18h."""
    ini = dh.hour + dh.minute / 60
    a = min(max(ini, H_INI), H_FIM - 0.25)
    b = min(max(ini + dur_min / 60, a), H_FIM)
    total = H_FIM - H_INI
    return round((a - H_INI) / total * 100, 2), round(max(b - a, 0.25) / total * 100, 2)


@app.route("/dashboard")
@login_required
def dashboard():
    agora = datetime.now()
    hoje = agora.date()
    dia = query(
        """SELECT a.id,a.data_hora,a.status,a.modalidade,a.motivo,a.endereco,a.profissional_id,
                  s.nome servico,s.preco,COALESCE(s.duracao_min,30) dur,pr.nome profissional,
                  t.nome tutor,t.telefone,p.id pet_id,p.nome pet,p.especie,p.raca,
                  (SELECT c.foto FROM acompanhamentos c JOIN agendamentos a2 ON a2.id=c.agendamento_id
                    WHERE a2.pet_id=p.id AND c.foto IS NOT NULL ORDER BY c.criado_em DESC LIMIT 1) foto
             FROM agendamentos a JOIN tutores t ON t.id=a.tutor_id JOIN pets p ON p.id=a.pet_id
             LEFT JOIN servicos s ON s.id=a.servico_id LEFT JOIN profissionais pr ON pr.id=a.profissional_id
            WHERE a.data_hora>=? AND a.data_hora<? AND a.status!='Cancelado'
            ORDER BY a.data_hora""",
        (hoje.strftime("%Y-%m-%d 00:00:00"), (hoje + timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")),
    )
    for a in dia:
        a["dh"] = para_datetime(a["data_hora"])
        a["left"], a["width"] = _faixa_pos(a["dh"], a["dur"])
        a["curto"] = a["width"] < 7

    # Uma faixa para a loja e uma para cada profissional que vai às casas
    faixas = [{"nome": "Na loja", "sub": "Atendimentos na unidade", "tipo": "loja",
               "itens": [a for a in dia if a["modalidade"] != "casa"]}]
    profs = query("SELECT id,nome FROM profissionais WHERE ativo=1 AND atende_casa=1 ORDER BY nome")
    for pr in profs:
        faixas.append({"nome": pr["nome"].split(" ")[0], "tipo": "casa",
                       "itens": [a for a in dia if a["modalidade"] == "casa" and a["profissional_id"] == pr["id"]]})
    sem_prof = [a for a in dia if a["modalidade"] == "casa" and a["profissional_id"] not in {p["id"] for p in profs}]
    if sem_prof:
        faixas.append({"nome": "Sem profissional", "tipo": "casa", "itens": sem_prof})
    for f in faixas:
        if f["tipo"] == "casa":
            n = len(f["itens"])
            f["sub"] = "Livre hoje" if not n else f"{n} {'visita' if n == 1 else 'visitas'}"
            # trecho tracejado: os 30 min reservados para ir até a próxima casa
            for ant, prox in zip(f["itens"], f["itens"][1:]):
                fim_ant = ant["dh"] + timedelta(minutes=ant["dur"])
                livre = (prox["dh"] - fim_ant).total_seconds() / 60
                if livre > 0:
                    prox["trajeto"] = _faixa_pos(fim_ant, min(livre, DESLOCAMENTO_MIN))

    # Rotas das visitas em casa: paradas em ordem e o tempo livre entre uma e outra
    rotas = []
    for f in faixas:
        if f["tipo"] != "casa" or not f["itens"]:
            continue
        minutos, trechos = [None], []
        for ant, prox in zip(f["itens"], f["itens"][1:]):
            fim_ant = ant["dh"] + timedelta(minutes=ant["dur"])
            m = max(0, int((prox["dh"] - fim_ant).total_seconds() // 60))
            txt = f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")
            minutos.append(txt)
            if m:
                trechos.append({"pos": _faixa_pos(fim_ant, m), "txt": txt + " livre"})
        rotas.append({"nome": f["nome"], "itens": f["itens"], "minutos": minutos, "trechos": trechos})
    for n, a in enumerate(dia, 1):
        a["ordem"] = n
    # Destaque: o próximo atendimento ainda por fazer hoje, senão o primeiro do dia
    sel = next((a for a in dia if a["status"] == "Agendado" and a["dh"] >= agora - timedelta(minutes=a["dur"])), None) \
        or (dia[0] if dia else None)

    proximo = query(
        """SELECT a.id,a.data_hora,a.modalidade,a.motivo,a.endereco,s.nome servico,pr.nome profissional,
                  t.nome tutor,p.id pet_id,p.nome pet,p.especie,p.raca
             FROM agendamentos a JOIN tutores t ON t.id=a.tutor_id JOIN pets p ON p.id=a.pet_id
             LEFT JOIN servicos s ON s.id=a.servico_id LEFT JOIN profissionais pr ON pr.id=a.profissional_id
            WHERE a.status='Agendado' AND a.data_hora>=? ORDER BY a.data_hora LIMIT 1""",
        (agora.strftime("%Y-%m-%d %H:%M:00"),),
        True,
    )
    if proximo:
        dh = para_datetime(proximo["data_hora"])
        minutos = int((dh - agora).total_seconds() // 60)
        proximo["quando"] = (
            "Agora" if minutos <= 0
            else f"Próximo, em {minutos} {'minuto' if minutos == 1 else 'minutos'}" if minutos < 60
            else f"Próximo, daqui a {minutos // 60} h{(' ' + str(minutos % 60).zfill(2)) if minutos % 60 else ''}" if dh.date() == hoje
            else "Próximo, amanhã" if dh.date() == hoje + timedelta(days=1)
            else f"Próximo, no dia {dh.strftime('%d/%m')}"
        )
        proximo["foto"] = query(
            """SELECT c.foto FROM acompanhamentos c JOIN agendamentos a ON a.id=c.agendamento_id
                WHERE a.pet_id=? AND c.foto IS NOT NULL ORDER BY c.criado_em DESC LIMIT 1""",
            (proximo["pet_id"],), True,
        )
        proximo["ultimo"] = query(
            """SELECT a.data_hora,a.modalidade,COALESCE(s.nome,a.motivo) servico FROM agendamentos a
                 LEFT JOIN servicos s ON s.id=a.servico_id
                WHERE a.pet_id=? AND a.status='Concluído' ORDER BY a.data_hora DESC LIMIT 1""",
            (proximo["pet_id"],), True,
        )

    ultima_foto = query(
        """SELECT c.foto,c.observacao,c.criado_em,a.modalidade,COALESCE(s.nome,a.motivo) servico,p.nome pet,p.id pet_id
             FROM acompanhamentos c JOIN agendamentos a ON a.id=c.agendamento_id JOIN pets p ON p.id=a.pet_id
             LEFT JOIN servicos s ON s.id=a.servico_id
            WHERE c.foto IS NOT NULL ORDER BY c.criado_em DESC LIMIT 1""",
        fetchone=True,
    )
    atencao = {
        "proximos": query(
            "SELECT COUNT(*) n FROM agendamentos WHERE status='Agendado' AND data_hora>=? AND data_hora<?",
            (agora.strftime("%Y-%m-%d %H:%M:00"), (agora + timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:00")),
            True,
        )["n"],
        "retorno": _pets_para_retorno(agora),
        "sem_app": query("SELECT COUNT(*) n FROM tutores WHERE senha_hash IS NULL", fetchone=True)["n"],
    }
    resumo = {
        "total": len(dia),
        "feitos": sum(1 for a in dia if a["status"] == "Concluído"),
        "casa": sum(1 for a in dia if a["modalidade"] == "casa"),
        "previsto": sum(a["preco"] or 0 for a in dia),
    }
    agora_pos = None
    if H_INI <= agora.hour < H_FIM:
        agora_pos = _faixa_pos(agora, 0)[0]
    return render_template(
        "dashboard.html", faixas=faixas, rotas=rotas, eixo=[(h, round((h - H_INI) / (H_FIM - H_INI) * 100, 2)) for h in range(H_INI, H_FIM + 1)], dia=dia, sel=sel, resumo=resumo, proximo=proximo, ultima_foto=ultima_foto,
        atencao=atencao, agora_pos=agora_pos, agora_txt=agora.strftime("%H:%M"),
        horas=[(h, round((h - H_INI) / (H_FIM - H_INI) * 100, 2)) for h in range(H_INI, H_FIM + 1, 2)],
    )


@app.route("/tutores", methods=["GET", "POST"])
@login_required
def tutores():
    if request.method == "POST":
        try:
            query(
                "INSERT INTO tutores(nome,telefone,email,cpf_criptografado,endereco) VALUES(?,?,?,?,?)",
                (
                    request.form["nome"].strip(),
                    request.form.get("telefone", ""),
                    request.form.get("email", "").strip().lower(),
                    encrypt_cpf(request.form.get("cpf", "")),
                    request.form.get("endereco", "").strip()[:240] or None,
                ),
                commit=True,
            )
            flash("Tutor cadastrado.", "success")
        except Exception as e:
            flash(f"Não foi possível cadastrar: {e}", "danger")
        return redirect(url_for("tutores"))
    termo = request.args.get("q", "").strip()
    # A busca acha o tutor pelo nome, pelo telefone (só os números) ou pelo nome de um pet dele
    like = f"%{termo}%"
    digitos = "".join(c for c in termo if c.isdigit())
    tel = f"%{digitos}%" if len(digitos) >= 3 else None
    so_numeros = "replace(replace(replace(replace(replace(COALESCE(telefone,''),'(',''),')',''),' ',''),'-',''),'+','')"
    rows = query(
        f"""SELECT id,nome,telefone,email,cpf_criptografado,endereco,senha_hash IS NOT NULL usa_app FROM tutores
             WHERE nome LIKE ? COLLATE NOCASE
                OR (? IS NOT NULL AND {so_numeros} LIKE ?)
                OR id IN (SELECT tutor_id FROM pets WHERE nome LIKE ? COLLATE NOCASE)
             ORDER BY nome""",
        (like, tel, tel, like),
    )
    for r in rows:
        r["cpf_exibicao"] = mask_cpf(decrypt_cpf(r["cpf_criptografado"]))
    pets_achados = (
        query(
            """SELECT p.id,p.nome,p.especie,p.raca,t.nome tutor FROM pets p JOIN tutores t ON t.id=p.tutor_id
                WHERE p.nome LIKE ? COLLATE NOCASE ORDER BY p.nome""",
            (like,),
        )
        if termo
        else []
    )
    return render_template("tutores.html", tutores=rows, termo=termo, pets_achados=pets_achados)


@app.route("/tutores/<int:id>/editar", methods=["POST"])
@login_required
def editar_tutor(id):
    query(
        "UPDATE tutores SET nome=?,telefone=?,email=?,endereco=? WHERE id=?",
        (
            request.form["nome"].strip(),
            request.form.get("telefone", ""),
            request.form.get("email", "").strip().lower(),
            request.form.get("endereco", "").strip()[:240] or None,
            id,
        ),
        commit=True,
    )
    flash("Tutor atualizado.", "success")
    return redirect(url_for("tutores"))


@app.route("/tutores/<int:id>/liberar-acesso", methods=["POST"])
@login_required
def liberar_acesso(id):
    query("UPDATE tutores SET senha_hash=NULL WHERE id=?", (id,), commit=True)
    flash("Acesso liberado. O tutor cria uma senha nova no primeiro acesso, com e-mail e CPF.", "success")
    return redirect(url_for("tutores"))


@app.route("/tutores/<int:id>/excluir", methods=["POST"])
@login_required
def excluir_tutor(id):
    try:
        query("DELETE FROM tutores WHERE id=?", (id,), commit=True)
        flash("Tutor excluído.", "success")
    except sqlite3.IntegrityError:
        flash(
            "Não é possível excluir: este tutor possui pets ou agendamentos vinculados.",
            "danger",
        )
    return redirect(url_for("tutores"))


@app.route("/pets", methods=["GET", "POST"])
@login_required
def pets():
    if request.method == "POST":
        query(
            "INSERT INTO pets(nome,especie,raca,data_nascimento,tutor_id) VALUES(?,?,?,?,?)",
            (
                request.form["nome"].strip(),
                request.form["especie"],
                request.form.get("raca", ""),
                request.form.get("data_nascimento") or None,
                int(request.form["tutor_id"]),
            ),
            commit=True,
        )
        flash("Pet cadastrado e associado ao tutor.", "success")
        return redirect(url_for("pets"))
    return render_template(
        "pets.html",
        pets=query(
            """SELECT p.*,t.nome tutor,
                (SELECT c.foto FROM acompanhamentos c JOIN agendamentos a2 ON a2.id=c.agendamento_id
                 WHERE a2.pet_id=p.id AND c.foto IS NOT NULL ORDER BY c.criado_em DESC LIMIT 1) foto
               FROM pets p JOIN tutores t ON t.id=p.tutor_id ORDER BY p.nome"""
        ),
        tutores=query("SELECT id,nome FROM tutores ORDER BY nome"),
    )


@app.route("/pets/<int:id>")
@login_required
def perfil_pet(id):
    pet = pet_com_tutor(id)
    if not pet:
        abort(404)
    atend = historico_pet(id)
    return render_template(
        "pet_perfil.html",
        pet=pet,
        idade=idade(pet["data_nascimento"]),
        atendimentos=atend,
        resumo=resumo_historico(atend),
    )


@app.route("/pets/<int:id>/acompanhamento", methods=["POST"])
@login_required
def novo_acompanhamento(id):
    destino = redirect(url_for("perfil_pet", id=id) + "#historico")
    try:
        ag_id = int(request.form.get("agendamento_id") or 0)
    except ValueError:
        ag_id = 0
    if not query("SELECT id FROM agendamentos WHERE id=? AND pet_id=?", (ag_id, id), True):
        flash("Escolha um atendimento deste pet.", "danger")
        return destino
    observacao = (request.form.get("observacao") or "").strip()[:600]
    try:
        foto = salvar_foto(request.files.get("foto"))
    except ValueError as e:
        flash(str(e), "danger")
        return destino
    if not observacao and not foto:
        flash("Escreva uma observação ou envie uma foto.", "danger")
        return destino
    query(
        "INSERT INTO acompanhamentos(agendamento_id,observacao,foto) VALUES(?,?,?)",
        (ag_id, observacao, foto),
        commit=True,
    )
    flash("Acompanhamento registrado. O tutor já vê na área dele.", "success")
    return destino


@app.route("/fotos/<nome>")
def foto(nome):
    """Foto pós-atendimento: a equipe vê todas; o tutor, só as dos próprios pets."""
    if "user_id" not in session and "tutor_id" not in session:
        abort(403)
    if "user_id" not in session:
        dono = query(
            """SELECT 1 FROM acompanhamentos c JOIN agendamentos a ON a.id=c.agendamento_id
                 JOIN pets p ON p.id=a.pet_id WHERE c.foto=? AND p.tutor_id=?""",
            (nome, session["tutor_id"]),
            True,
        )
        if not dono:
            abort(404)
    p = caminho_foto(nome)
    if not p:
        abort(404)
    return send_file(p, max_age=3600)


@app.errorhandler(413)
def arquivo_grande(e):
    flash("A foto passou de 6 MB. Envie uma menor.", "danger")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/agendamentos", methods=["GET", "POST"])
@login_required
def agendamentos():
    if request.method == "POST":
        servico = None
        if request.form.get("servico_id"):
            servico = query(
                "SELECT id,nome FROM servicos WHERE id=? AND ativo=1 AND modalidade IN ('loja','ambos')",
                (int(request.form["servico_id"]),),
                True,
            )
        motivo = request.form.get("motivo", "").strip() or (servico["nome"] if servico else "")
        query(
            "INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,servico_id,modalidade) VALUES(?,?,'Agendado',?,?,?,'loja')",
            (
                norm_dt(request.form["data_hora"]),
                motivo,
                int(request.form["tutor_id"]),
                int(request.form["pet_id"]),
                servico["id"] if servico else None,
            ),
            commit=True,
        )
        flash("Agendamento criado.", "success")
        return redirect(url_for("agendamentos"))
    return render_template(
        "agendamentos.html",
        agendamentos=query(
            """SELECT a.*,t.nome tutor,p.nome pet,p.especie,s.nome servico,s.preco,pr.nome profissional
                 FROM agendamentos a JOIN tutores t ON t.id=a.tutor_id JOIN pets p ON p.id=a.pet_id
                 LEFT JOIN servicos s ON s.id=a.servico_id LEFT JOIN profissionais pr ON pr.id=a.profissional_id
                ORDER BY a.data_hora"""
        ),
        servicos=query(
            "SELECT id,nome,preco FROM servicos WHERE ativo=1 AND modalidade IN ('loja','ambos') ORDER BY nome"
        ),
        tutores=query("SELECT id,nome FROM tutores ORDER BY nome"),
        pets=query("SELECT id,nome,tutor_id FROM pets ORDER BY nome"),
    )


@app.route("/agendamentos/<int:id>/atualizar", methods=["POST"])
@login_required
def atualizar_agendamento(id):
    a = query("SELECT status FROM agendamentos WHERE id=?", (id,), fetchone=True)
    if a and a["status"] == "Concluído":
        flash("Esse atendimento já foi concluído e não pode ser remarcado.", "danger")
        return redirect(url_for("agendamentos", abrir=id))
    query(
        "UPDATE agendamentos SET data_hora=? WHERE id=?",
        (norm_dt(request.form["data_hora"]), id),
        commit=True,
    )
    flash("Data atualizada.", "success")
    return redirect(url_for("agendamentos"))


@app.route("/servicos", methods=["GET", "POST"])
@login_required
def servicos():
    if request.method == "POST":
        try:
            d = ler_servico(request.form)
            query(
                "INSERT INTO servicos(nome,descricao,preco,duracao_min,modalidade) VALUES(?,?,?,?,?)",
                (d["nome"], d["descricao"], d["preco"], d["duracao_min"], d["modalidade"]),
                commit=True,
            )
            flash(f"Serviço {d['nome']} cadastrado.", "success")
        except ValueError as e:
            flash(str(e), "danger")
        return redirect(url_for("servicos"))
    lista = query(
        """SELECT s.*, (SELECT COUNT(*) FROM agendamentos a WHERE a.servico_id=s.id) usos
           FROM servicos s ORDER BY s.ativo DESC, s.nome COLLATE NOCASE"""
    )
    return render_template("servicos.html", servicos=lista)


@app.route("/servicos/<int:id>/editar", methods=["POST"])
@login_required
def editar_servico(id):
    try:
        d = ler_servico(request.form)
        query(
            "UPDATE servicos SET nome=?,descricao=?,preco=?,duracao_min=?,modalidade=? WHERE id=?",
            (d["nome"], d["descricao"], d["preco"], d["duracao_min"], d["modalidade"], id),
            commit=True,
        )
        flash(f"Serviço {d['nome']} atualizado.", "success")
    except ValueError as e:
        flash(str(e), "danger")
    return redirect(url_for("servicos", abrir=id))


@app.route("/servicos/<int:id>/ativo", methods=["POST"])
@login_required
def alternar_servico(id):
    s = query("SELECT nome,ativo FROM servicos WHERE id=?", (id,), True)
    if s:
        query("UPDATE servicos SET ativo=? WHERE id=?", (0 if s["ativo"] else 1, id), commit=True)
        flash(
            f"{s['nome']} voltou para a lista de serviços."
            if not s["ativo"]
            else f"{s['nome']} foi desativado e não aparece mais para agendar. O histórico continua.",
            "success",
        )
    return redirect(url_for("servicos"))


# ---------------- Vitality em Casa ----------------
SQL_VISITAS = """SELECT a.id,a.data_hora,a.status,a.endereco,a.profissional_id,a.motivo,
       t.nome tutor,t.telefone,p.id pet_id,p.nome pet,p.especie,a.origem,
       s.nome servico,s.preco,COALESCE(s.duracao_min,60) duracao_min,pr.nome profissional,
       (SELECT c.foto FROM acompanhamentos c JOIN agendamentos a2 ON a2.id=c.agendamento_id
         WHERE a2.pet_id=p.id AND c.foto IS NOT NULL ORDER BY c.criado_em DESC LIMIT 1) foto
  FROM agendamentos a
  JOIN tutores t ON t.id=a.tutor_id JOIN pets p ON p.id=a.pet_id
  LEFT JOIN servicos s ON s.id=a.servico_id
  LEFT JOIN profissionais pr ON pr.id=a.profissional_id
 WHERE a.modalidade='casa'"""


def visitas_do_profissional(profissional_id, dia):
    rows = query(
        SQL_VISITAS + " AND a.profissional_id=? AND substr(a.data_hora,1,10)=?",
        (profissional_id, dia),
    )
    for r in rows:
        r["inicio"] = para_datetime(r["data_hora"])
    return rows


def ler_visita(form):
    """Valida o pedido de visita e devolve (campos, servico). Levanta ValueError com a explicação."""
    try:
        tutor_id = int(form.get("tutor_id") or 0)
        pet_id = int(form.get("pet_id") or 0)
        servico_id = int(form.get("servico_id") or 0)
        profissional_id = int(form.get("profissional_id") or 0)
    except ValueError:
        raise ValueError("Escolha tutor, pet, serviço e profissional.") from None
    endereco = (form.get("endereco") or "").strip()
    if not endereco:
        raise ValueError("Informe o endereço da visita: rua, número e bairro.")
    try:
        inicio = para_datetime(form.get("data_hora"))
    except ValueError:
        raise ValueError("Escolha o dia e o horário da visita.") from None
    pet = query("SELECT nome FROM pets WHERE id=? AND tutor_id=?", (pet_id, tutor_id), True)
    if not pet:
        raise ValueError("Escolha um pet deste tutor.")
    servico = query(
        "SELECT * FROM servicos WHERE id=? AND ativo=1 AND modalidade IN ('casa','ambos')",
        (servico_id,),
        True,
    )
    if not servico:
        raise ValueError("Esse serviço não é feito em casa. Escolha outro da lista.")
    prof = query(
        "SELECT nome FROM profissionais WHERE id=? AND ativo=1 AND atende_casa=1",
        (profissional_id,),
        True,
    )
    if not prof:
        raise ValueError("Esse profissional não faz atendimento em casa.")
    choque = conflito_profissional(
        visitas_do_profissional(profissional_id, inicio.strftime("%Y-%m-%d")),
        inicio,
        servico["duracao_min"],
    )
    if choque:
        raise ValueError(
            f"{prof['nome']} já tem visita com {choque['pet']} às {choque['data_hora'][11:16]}. "
            f"Contando o serviço e o deslocamento, não dá tempo. Escolha outro horário ou outro profissional."
        )
    campos = (
        inicio.strftime("%Y-%m-%d %H:%M:00"),
        servico["nome"],
        tutor_id,
        pet_id,
        servico_id,
        profissional_id,
        endereco[:240],
    )
    return campos, inicio


@app.route("/casa", methods=["GET", "POST"])
@login_required
def casa():
    if request.method == "POST":
        try:
            campos, inicio = ler_visita(request.form)
            query(
                """INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,servico_id,
                   modalidade,profissional_id,endereco) VALUES(?,?,'Agendado',?,?,?,'casa',?,?)""",
                campos,
                commit=True,
            )
            flash("Visita marcada. Ela já aparece na agenda do profissional.", "success")
            return redirect(url_for("casa", dia=inicio.strftime("%Y-%m-%d")))
        except ValueError as e:
            flash(str(e), "danger")
            return redirect(url_for("casa", dia=(request.form.get("data_hora") or "")[:10] or None))
    try:
        dia = date.fromisoformat(request.args.get("dia", ""))
    except ValueError:
        dia = date.today()
    dia_s = dia.isoformat()
    profissionais = query(
        "SELECT id,nome,telefone FROM profissionais WHERE ativo=1 AND atende_casa=1 ORDER BY nome"
    )
    visitas = query(SQL_VISITAS + " AND substr(a.data_hora,1,10)=? ORDER BY a.data_hora", (dia_s,))
    # todas as visitas futuras, para o aviso de conflito no navegador antes de enviar
    agenda = query(
        SQL_VISITAS + " AND a.status<>'Cancelado' AND substr(a.data_hora,1,10)>=? ORDER BY a.data_hora",
        ((date.today() - timedelta(days=1)).isoformat(),),
    )
    return render_template(
        "casa.html",
        dia=dia_s,
        ontem=(dia - timedelta(days=1)).isoformat(),
        amanha=(dia + timedelta(days=1)).isoformat(),
        hoje=date.today().isoformat(),
        profissionais=profissionais,
        visitas=visitas,
        agenda=[
            {k: v[k] for k in ("id", "data_hora", "profissional_id", "pet", "duracao_min")}
            for v in agenda
        ],
        servicos=query(
            "SELECT id,nome,preco,duracao_min FROM servicos WHERE ativo=1 AND modalidade IN ('casa','ambos') ORDER BY nome"
        ),
        tutores=query("SELECT id,nome FROM tutores ORDER BY nome"),
        pets=query("SELECT id,nome,tutor_id FROM pets ORDER BY nome"),
        equipe=query("SELECT * FROM profissionais WHERE ativo=1 ORDER BY nome"),
    )


@app.route("/casa/<int:id>/status", methods=["POST"])
@login_required
def status_visita(id):
    novo = request.form.get("status")
    if novo in ("Agendado", "Concluído", "Cancelado"):
        query(
            "UPDATE agendamentos SET status=? WHERE id=? AND modalidade='casa'",
            (novo, id),
            commit=True,
        )
        flash({"Concluído": "Visita concluída.", "Cancelado": "Visita cancelada. O horário ficou livre.",
               "Agendado": "Visita reaberta."}[novo], "success")
    else:
        flash("Situação inválida.", "danger")
    a = query("SELECT data_hora FROM agendamentos WHERE id=?", (id,), True)
    return redirect(url_for("casa", dia=a["data_hora"][:10] if a else None))


@app.route("/profissionais", methods=["POST"])
@login_required
def profissionais():
    nome = (request.form.get("nome") or "").strip()
    if not nome:
        flash("Informe o nome do profissional.", "danger")
    else:
        query(
            "INSERT INTO profissionais(nome,telefone,atende_casa) VALUES(?,?,1)",
            (nome[:120], (request.form.get("telefone") or "").strip()[:25]),
            commit=True,
        )
        flash(f"{nome} entrou na equipe do Vitality em Casa.", "success")
    return redirect(url_for("casa"))


# ---------------- Lembretes ----------------
DIAS_RETORNO = 30


def _quando(dh):
    d = dh.date()
    hoje = date.today()
    if d == hoje:
        return "hoje"
    if d == hoje + timedelta(days=1):
        return "amanhã"
    return f"no dia {d.strftime('%d/%m')}"


def _pets_para_retorno(agora):
    """Pets atendidos que não voltam há mais de DIAS_RETORNO dias e não têm nada marcado."""
    limite = (agora - timedelta(days=DIAS_RETORNO)).strftime("%Y-%m-%d %H:%M:00")
    return query(
        """SELECT p.id pet_id,p.nome pet,t.nome tutor,t.telefone,
                  MAX(a.data_hora) ultimo,
                  (SELECT COALESCE(s.nome,a2.motivo) FROM agendamentos a2 LEFT JOIN servicos s ON s.id=a2.servico_id
                    WHERE a2.pet_id=p.id AND a2.status='Concluído' ORDER BY a2.data_hora DESC LIMIT 1) servico
             FROM pets p JOIN tutores t ON t.id=p.tutor_id
             JOIN agendamentos a ON a.pet_id=p.id AND a.status='Concluído'
            WHERE NOT EXISTS (SELECT 1 FROM agendamentos f WHERE f.pet_id=p.id AND f.status='Agendado' AND f.data_hora>=?)
            GROUP BY p.id HAVING MAX(a.data_hora) < ?
            ORDER BY ultimo""",
        (agora.strftime("%Y-%m-%d %H:%M:00"), limite),
    )


@app.route("/lembretes")
@login_required
def lembretes():
    agora = datetime.now()
    proximos = query(
        """SELECT a.id,a.data_hora,a.modalidade,a.endereco,a.motivo,s.nome servico,
                  t.nome tutor,t.telefone,p.nome pet,p.id pet_id
             FROM agendamentos a JOIN tutores t ON t.id=a.tutor_id JOIN pets p ON p.id=a.pet_id
             LEFT JOIN servicos s ON s.id=a.servico_id
            WHERE a.status='Agendado' AND a.data_hora>=? AND a.data_hora<?
            ORDER BY a.data_hora""",
        (agora.strftime("%Y-%m-%d %H:%M:00"), (agora + timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:00")),
    )
    for a in proximos:
        dh = para_datetime(a["data_hora"])
        onde = (
            f"em casa, no endereço {a['endereco']}" if a["modalidade"] == "casa" and a["endereco"]
            else "em casa" if a["modalidade"] == "casa" else "aqui na loja"
        )
        a["quando"] = _quando(dh)
        a["mensagem"] = (
            f"Olá, {a['tutor'].split()[0]}! Aqui é da Vitality Pet. Passando para lembrar: "
            f"{a['pet']} tem {(a['servico'] or a['motivo'] or 'atendimento').lower()} {a['quando']}, às {dh.strftime('%H:%M')}, {onde}. "
            f"Se precisar remarcar, é só responder esta mensagem."
        )
        a["link"] = link_whatsapp(a["telefone"], a["mensagem"])

    retorno = _pets_para_retorno(agora)
    for r in retorno:
        r["dias"] = (agora - para_datetime(r["ultimo"])).days
        r["mensagem"] = (
            f"Olá, {r['tutor'].split()[0]}! Já faz {r['dias']} dias desde o último atendimento de {r['pet']} na Vitality Pet"
            f"{(' (' + r['servico'].lower() + ')') if r['servico'] else ''}. Que tal marcar o próximo? Dá para agendar pelo app, na loja ou em casa."
        )
        r["link"] = link_whatsapp(r["telefone"], r["mensagem"])

    convite_url = url_for("tutor.primeiro_acesso", _external=True)
    sem_app = query("SELECT id,nome tutor,telefone,email FROM tutores WHERE senha_hash IS NULL ORDER BY nome")
    for t in sem_app:
        t["mensagem"] = (
            f"Olá, {t['tutor'].split()[0]}! Agora você pode agendar banho, vacina e visitas em casa pelo celular, "
            f"e ver as fotos do seu pet depois de cada atendimento. Faça seu primeiro acesso com seu e-mail e CPF: {convite_url}"
        )
        t["link"] = link_whatsapp(t["telefone"], t["mensagem"])
    return render_template(
        "lembretes.html", proximos=proximos, retorno=retorno, sem_app=sem_app, dias_retorno=DIAS_RETORNO
    )


@app.route("/api/pets/<int:tutor_id>")
@login_required
def api_pets(tutor_id):
    return jsonify(
        query("SELECT id,nome FROM pets WHERE tutor_id=? ORDER BY nome", (tutor_id,))
    )


if __name__ == "__main__":
    # Na primeira vez que o sistema abre, o banco já vem com a demonstração (tutores, pets com foto e o dia cheio).
    # Para começar vazio, defina DEMO=0 no .env.
    if BANCO_NOVO and os.getenv("DEMO", "1") != "0":
        import popular_demo
        popular_demo.main(copiar=False)
    app.run(debug=True)
