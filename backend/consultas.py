"""Consultas usadas tanto pela equipe quanto pela área do tutor."""

from datetime import date

from db import query


def pet_com_tutor(pet_id, tutor_id=None):
    sql = """SELECT p.*, t.nome tutor, t.telefone, t.email, t.endereco tutor_endereco
               FROM pets p JOIN tutores t ON t.id=p.tutor_id WHERE p.id=?"""
    params = [pet_id]
    if tutor_id is not None:
        sql += " AND p.tutor_id=?"
        params.append(tutor_id)
    return query(sql, tuple(params), True)


def idade(nascimento):
    """'2021-04-12' -> '5 anos' (ou meses para filhotes)."""
    if not nascimento:
        return None
    try:
        n = date.fromisoformat(nascimento[:10])
    except ValueError:
        return None
    hoje = date.today()
    meses = (hoje.year - n.year) * 12 + hoje.month - n.month - (hoje.day < n.day)
    if meses < 12:
        return f"{max(meses, 0)} {'mês' if meses == 1 else 'meses'}"
    anos = meses // 12
    return f"{anos} {'ano' if anos == 1 else 'anos'}"


def historico_pet(pet_id):
    """Atendimentos do pet, do mais recente ao mais antigo, cada um com seus acompanhamentos."""
    atend = query(
        """SELECT a.*, s.nome servico, s.preco, pr.nome profissional
             FROM agendamentos a
             LEFT JOIN servicos s ON s.id=a.servico_id
             LEFT JOIN profissionais pr ON pr.id=a.profissional_id
            WHERE a.pet_id=? ORDER BY a.data_hora DESC""",
        (pet_id,),
    )
    acomps = query(
        """SELECT c.* FROM acompanhamentos c JOIN agendamentos a ON a.id=c.agendamento_id
            WHERE a.pet_id=? ORDER BY c.criado_em""",
        (pet_id,),
    )
    por_ag = {}
    for c in acomps:
        por_ag.setdefault(c["agendamento_id"], []).append(c)
    for a in atend:
        a["acomps"] = por_ag.get(a["id"], [])
    return atend


def resumo_historico(atend):
    feitos = [a for a in atend if a["status"] == "Concluído"]
    return {
        "feitos": len(feitos),
        "ultimo": feitos[0]["data_hora"] if feitos else None,
        "fotos": sum(1 for a in atend for c in a["acomps"] if c["foto"]),
        "em_casa": sum(1 for a in feitos if a["modalidade"] == "casa"),
    }
