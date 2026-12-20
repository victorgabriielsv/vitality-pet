"""Área do tutor: o tutor entra pelo celular, vê os pets e agenda sozinho."""

import re
from datetime import date, datetime
from functools import wraps

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from consultas import historico_pet, idade, pet_com_tutor, resumo_historico
from db import query
from regras import horarios_casa, horarios_loja, para_datetime
from security import decrypt_cpf

bp = Blueprint("tutor", __name__, url_prefix="/tutor")
SENHA_MIN = 8


def tutor_required(fn):
    @wraps(fn)
    def wrapped(*a, **kw):
        if "tutor_id" not in session:
            return redirect(url_for("tutor.entrar"))
        session.permanent = True
        return fn(*a, **kw)

    return wrapped


def _entrar_como(t):
    session.clear()
    session.permanent = True
    session["tutor_id"] = t["id"]
    session["tutor_nome"] = t["nome"]


@bp.route("/entrar", methods=["GET", "POST"])
def entrar():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        for t in query(
            "SELECT id,nome,senha_hash FROM tutores WHERE lower(email)=? AND senha_hash IS NOT NULL", (email,)
        ):
            if check_password_hash(t["senha_hash"], senha):
                _entrar_como(t)
                return redirect(url_for("tutor.inicio"))
        flash("E-mail e senha não conferem. Primeira vez aqui? Use o primeiro acesso.", "danger")
    return render_template("tutor/entrar.html")


@bp.route("/primeiro-acesso", methods=["GET", "POST"])
def primeiro_acesso():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        cpf = re.sub(r"\D", "", request.form.get("cpf", ""))
        senha = request.form.get("senha", "")
        if len(senha) < SENHA_MIN:
            flash(f"A senha precisa ter pelo menos {SENHA_MIN} caracteres.", "danger")
        elif senha != request.form.get("senha2", ""):
            flash("As duas senhas estão diferentes.", "danger")
        else:
            achado = next(
                (
                    t
                    for t in query(
                        "SELECT id,nome,senha_hash,cpf_criptografado FROM tutores WHERE lower(email)=?", (email,)
                    )
                    if decrypt_cpf(t["cpf_criptografado"]) == cpf
                ),
                None,
            )
            if not achado:
                flash("Não achamos um cadastro com esse e-mail e CPF. Confira os dados ou fale com a loja.", "danger")
            elif achado["senha_hash"]:
                flash("Esse acesso já foi criado. Entre com sua senha ou peça à loja para liberar de novo.", "warning")
                return redirect(url_for("tutor.entrar"))
            else:
                query(
                    "UPDATE tutores SET senha_hash=? WHERE id=?",
                    (generate_password_hash(senha), achado["id"]),
                    commit=True,
                )
                _entrar_como(achado)
                flash("Pronto! Seu acesso foi criado.", "success")
                return redirect(url_for("tutor.inicio"))
    return render_template("tutor/primeiro_acesso.html", senha_min=SENHA_MIN)


@bp.route("/sair")
def sair():
    session.clear()
    flash("Você saiu. Até a próxima!", "success")
    return redirect(url_for("tutor.entrar"))


def _meus_pets():
    return query("SELECT * FROM pets WHERE tutor_id=? ORDER BY nome", (session["tutor_id"],))


@bp.route("/")
@tutor_required
def inicio():
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:00")
    proximos = query(
        """SELECT a.*, p.nome pet, s.nome servico, s.preco, pr.nome profissional
             FROM agendamentos a JOIN pets p ON p.id=a.pet_id
             LEFT JOIN servicos s ON s.id=a.servico_id LEFT JOIN profissionais pr ON pr.id=a.profissional_id
            WHERE a.tutor_id=? AND a.status='Agendado' AND a.data_hora>=? ORDER BY a.data_hora""",
        (session["tutor_id"], agora),
    )
    pets = _meus_pets()
    for p in pets:
        p["idade"] = idade(p["data_nascimento"])
    fotos = query(
        """SELECT c.foto, c.observacao, a.data_hora, a.modalidade, COALESCE(s.nome, a.motivo) servico,
                  p.nome pet, p.id pet_id FROM acompanhamentos c
             JOIN agendamentos a ON a.id=c.agendamento_id JOIN pets p ON p.id=a.pet_id
             LEFT JOIN servicos s ON s.id=a.servico_id
            WHERE p.tutor_id=? AND c.foto IS NOT NULL ORDER BY c.criado_em DESC LIMIT 6""",
        (session["tutor_id"],),
    )
    return render_template("tutor/inicio.html", proximos=proximos, pets=pets, fotos=fotos)


@bp.route("/pets/<int:id>")
@tutor_required
def pet(id):
    p = pet_com_tutor(id, session["tutor_id"])
    if not p:
        abort(404)
    atend = historico_pet(id)
    return render_template(
        "tutor/pet.html", pet=p, idade=idade(p["data_nascimento"]), atendimentos=atend, resumo=resumo_historico(atend)
    )


# ---------- agendar ----------
def _servicos():
    return query("SELECT * FROM servicos WHERE ativo=1 ORDER BY nome")


def horarios_livres(servico, modalidade, dia):
    """[(hora, profissional_id ou None)] livres para o serviço, na loja ou em casa."""
    agora = datetime.now()
    d = dia.isoformat()
    if modalidade == "loja":
        ocupados = [
            para_datetime(r["data_hora"])
            for r in query(
                "SELECT data_hora FROM agendamentos WHERE modalidade='loja' AND status<>'Cancelado' AND substr(data_hora,1,10)=?",
                (d,),
            )
        ]
        return [(h, None) for h in horarios_loja(ocupados, dia, servico["duracao_min"], agora)]
    profs = query("SELECT id FROM profissionais WHERE ativo=1 AND atende_casa=1 ORDER BY id")
    visitas = {p["id"]: [] for p in profs}
    for v in query(
        """SELECT a.id,a.data_hora,a.status,a.profissional_id,COALESCE(s.duracao_min,60) duracao_min,p.nome pet
             FROM agendamentos a JOIN pets p ON p.id=a.pet_id LEFT JOIN servicos s ON s.id=a.servico_id
            WHERE a.modalidade='casa' AND a.status<>'Cancelado' AND substr(a.data_hora,1,10)=?""",
        (d,),
    ):
        if v["profissional_id"] in visitas:
            v["inicio"] = para_datetime(v["data_hora"])
            visitas[v["profissional_id"]].append(v)
    return horarios_casa(visitas, dia, servico["duracao_min"], agora)


def _servico_para(servico_id, modalidade):
    if modalidade not in ("loja", "casa"):
        return None
    return query(
        "SELECT * FROM servicos WHERE id=? AND ativo=1 AND modalidade IN (?, 'ambos')",
        (servico_id, modalidade),
        True,
    )


@bp.route("/api/horarios")
@tutor_required
def api_horarios():
    try:
        servico = _servico_para(int(request.args.get("servico_id", 0)), request.args.get("modalidade"))
        dia = date.fromisoformat(request.args.get("dia", ""))
    except ValueError:
        servico = None
    if not servico:
        return jsonify(horarios=[], motivo="Escolha o serviço, onde e o dia.")
    livres = [h for h, _ in horarios_livres(servico, request.args["modalidade"], dia)]
    motivo = None
    if not livres:
        motivo = "Não abrimos aos domingos." if dia.weekday() == 6 else "Esse dia já está cheio. Tente outro."
    return jsonify(horarios=livres, motivo=motivo)


@bp.route("/agendar", methods=["GET", "POST"])
@tutor_required
def agendar():
    tutor = query("SELECT nome,endereco FROM tutores WHERE id=?", (session["tutor_id"],), True)
    if request.method == "POST":
        f = request.form
        try:
            pet_id, servico_id = int(f.get("pet_id") or 0), int(f.get("servico_id") or 0)
            dia = date.fromisoformat(f.get("dia", ""))
        except ValueError:
            flash("Escolha o pet, o serviço e o dia.", "danger")
            return redirect(url_for("tutor.agendar"))
        modalidade = f.get("modalidade")
        hora = f.get("hora", "")
        endereco = (f.get("endereco") or "").strip()[:240]
        pet = query("SELECT id FROM pets WHERE id=? AND tutor_id=?", (pet_id, session["tutor_id"]), True)
        servico = _servico_para(servico_id, modalidade)
        if not pet:
            flash("Escolha um dos seus pets.", "danger")
        elif not servico:
            flash("Esse serviço não é feito nesse local. Escolha outro.", "danger")
        elif modalidade == "casa" and not endereco:
            flash("Informe o endereço para a visita: rua, número e bairro.", "danger")
        else:
            livres = dict(horarios_livres(servico, modalidade, dia))
            if hora not in livres:
                flash("Esse horário não está mais livre. Escolha outro, por favor.", "danger")
            else:
                query(
                    """INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,servico_id,modalidade,
                       profissional_id,endereco,origem) VALUES(?,?,'Agendado',?,?,?,?,?,?,'tutor')""",
                    (
                        f"{dia.isoformat()} {hora}:00",
                        servico["nome"],
                        session["tutor_id"],
                        pet_id,
                        servico_id,
                        modalidade,
                        livres[hora],
                        endereco if modalidade == "casa" else None,
                    ),
                    commit=True,
                )
                if modalidade == "casa" and endereco != (tutor["endereco"] or ""):
                    query("UPDATE tutores SET endereco=? WHERE id=?", (endereco, session["tutor_id"]), commit=True)
                flash("Agendado! Você recebe a confirmação da loja e pode cancelar por aqui se precisar.", "success")
                return redirect(url_for("tutor.inicio"))
        return redirect(url_for("tutor.agendar"))
    return render_template(
        "tutor/agendar.html",
        pets=_meus_pets(),
        servicos=_servicos(),
        endereco=tutor["endereco"] or "",
        hoje=date.today().isoformat(),
        pet_escolhido=request.args.get("pet", type=int),
    )


@bp.route("/agendamentos/<int:id>/cancelar", methods=["POST"])
@tutor_required
def cancelar(id):
    a = query(
        "SELECT id,data_hora FROM agendamentos WHERE id=? AND tutor_id=? AND status='Agendado'",
        (id, session["tutor_id"]),
        True,
    )
    if a and para_datetime(a["data_hora"]) > datetime.now():
        query("UPDATE agendamentos SET status='Cancelado' WHERE id=?", (id,), commit=True)
        flash("Agendamento cancelado. O horário ficou livre.", "success")
    else:
        flash("Não foi possível cancelar esse agendamento.", "danger")
    return redirect(url_for("tutor.inicio"))
