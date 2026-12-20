"""Regras de negócio de Serviços e Vitality em Casa (funções puras, sem Flask)."""

import re
from datetime import datetime, timedelta

MODALIDADES_SERVICO = {"loja": "Na loja", "casa": "Em casa", "ambos": "Loja e casa"}
DESLOCAMENTO_MIN = 30  # tempo de ida até a próxima casa, somado ao fim de cada visita


def brl(valor):
    """80 -> 'R$ 80,00'; 1234.5 -> 'R$ 1.234,50'."""
    texto = f"{float(valor or 0):,.2f}"
    return "R$ " + texto.replace(",", "_").replace(".", ",").replace("_", ".")


def ler_preco(texto):
    """Aceita '80', '80,50', '80.50' e 'R$ 1.234,50'. ValueError se vazio, inválido ou negativo."""
    t = re.sub(r"[R$\s]", "", texto or "")
    if not t:
        raise ValueError("Informe o preço do serviço.")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        valor = float(t)
    except ValueError:
        raise ValueError("O preço precisa ser um número, por exemplo 80,00.") from None
    if valor < 0:
        raise ValueError("O preço não pode ser negativo.")
    return round(valor, 2)


def ler_servico(form):
    """Valida o formulário de serviço e devolve os campos prontos para o banco."""
    nome = (form.get("nome") or "").strip()
    if not nome:
        raise ValueError("Informe o nome do serviço.")
    modalidade = form.get("modalidade") or "ambos"
    if modalidade not in MODALIDADES_SERVICO:
        raise ValueError("Escolha onde o serviço é feito: na loja, em casa ou nos dois.")
    try:
        duracao = int(form.get("duracao_min") or 60)
    except ValueError:
        raise ValueError("A duração precisa ser em minutos, por exemplo 60.") from None
    if not 5 <= duracao <= 600:
        raise ValueError("A duração precisa ficar entre 5 e 600 minutos.")
    return {
        "nome": nome[:100],
        "descricao": (form.get("descricao") or "").strip()[:400],
        "preco": ler_preco(form.get("preco")),
        "duracao_min": duracao,
        "modalidade": modalidade,
    }


def janela(inicio, duracao_min):
    """Período ocupado por uma visita: duração do serviço mais o deslocamento."""
    return inicio, inicio + timedelta(minutes=duracao_min + DESLOCAMENTO_MIN)


def conflito_profissional(visitas, inicio, duracao_min, ignorar_id=None):
    """Devolve a primeira visita do profissional que se sobrepõe à nova, ou None.

    visitas: dicts com id, inicio (datetime), duracao_min, pet e status (canceladas não contam).
    """
    ini, fim = janela(inicio, duracao_min)
    for v in sorted(visitas, key=lambda v: v["inicio"]):
        if v.get("id") == ignorar_id or v.get("status") == "Cancelado":
            continue
        v_ini, v_fim = janela(v["inicio"], v["duracao_min"])
        if ini < v_fim and v_ini < fim:
            return v
    return None


def para_datetime(texto):
    """'2026-12-20 09:00:00' ou '2026-12-20T09:00' -> datetime."""
    t = (texto or "").replace("T", " ").strip()
    return datetime.strptime(t[:16], "%Y-%m-%d %H:%M")


# ---- horários livres (área do tutor) ----
ABERTURA, FECHAMENTO, PASSO_MIN = 8 * 60, 18 * 60, 30  # segunda a sábado, 08:00 às 18:00
DISTANCIA_LOJA_MIN = 30  # mesma regra do aviso da Agenda


def _candidatos(dia, duracao_min, agora):
    """Horários de PASSO_MIN em PASSO_MIN em que o atendimento cabe antes de fechar."""
    if dia.weekday() == 6:  # domingo
        return []
    base = datetime(dia.year, dia.month, dia.day)
    return [
        base + timedelta(minutes=m)
        for m in range(ABERTURA, FECHAMENTO - duracao_min + 1, PASSO_MIN)
        if base + timedelta(minutes=m) > agora
    ]


def horarios_loja(ocupados, dia, duracao_min, agora):
    """ocupados: datetimes dos atendimentos na loja (não cancelados). Devolve ['08:00', ...]."""
    distancia = timedelta(minutes=DISTANCIA_LOJA_MIN)
    return [
        t.strftime("%H:%M")
        for t in _candidatos(dia, duracao_min, agora)
        if all(abs(t - o) >= distancia for o in ocupados)
    ]


def horarios_casa(visitas_por_profissional, dia, duracao_min, agora):
    """visitas_por_profissional: {id: [visitas]}. Devolve [('08:00', id_do_primeiro_livre), ...]."""
    livres = []
    for t in _candidatos(dia, duracao_min, agora):
        for pid, visitas in visitas_por_profissional.items():
            if conflito_profissional(visitas, t, duracao_min) is None:
                livres.append((t.strftime("%H:%M"), pid))
                break
    return livres


# ---- lembretes ----
def link_whatsapp(telefone, mensagem):
    """Link wa.me com a mensagem pronta, ou None se o telefone não tiver DDD."""
    from urllib.parse import quote

    digitos = re.sub(r"\D", "", telefone or "")
    if digitos.startswith("55") and len(digitos) in (12, 13):
        digitos = digitos[2:]
    if len(digitos) not in (10, 11):
        return None
    return f"https://wa.me/55{digitos}?text={quote(mensagem)}"
