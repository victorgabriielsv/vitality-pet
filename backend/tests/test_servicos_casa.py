"""Testes de Serviços e Vitality em Casa.

Cada teste usa um banco temporário: o banco real (database/vitality_pet.sqlite) nunca é tocado.
Rodar dentro de backend/:  python -m unittest tests.test_servicos_casa -v
"""

import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
_TMP = tempfile.mkdtemp(prefix="vitality-teste-")
os.environ["DATABASE_PATH"] = os.path.join(_TMP, "import.sqlite")

from app import app  # noqa: E402
from db import init_db, migrar  # noqa: E402


def contar(db, sql, params=()):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


class Base(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".sqlite", dir=_TMP)
        os.close(fd)
        init_db(self.db, app.config["SQL_SCRIPT_PATH"], force=True)
        migrar(self.db)
        app.config.update(DATABASE_PATH=self.db, TESTING=True, UPLOAD_DIR=os.path.join(_TMP, "uploads"))
        self.c = app.test_client()
        with self.c.session_transaction() as s:
            s["user_id"] = 1
            s["user_name"] = "Administrador"

    def tearDown(self):
        try:
            os.remove(self.db)
        except OSError:
            pass

    def um(self, sql, params=()):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        try:
            r = conn.execute(sql, params).fetchone()
            return dict(r) if r else None
        finally:
            conn.close()

    def texto(self, resp):
        return resp.get_data(as_text=True)


# ---------------- Tarefa 1: banco e migração ----------------
class TestMigracao(unittest.TestCase):
    def test_migra_banco_antigo(self):
        fd, db = tempfile.mkstemp(suffix=".sqlite", dir=_TMP)
        os.close(fd)
        init_db(db, AQUI / "fixtures" / "vitality_pet_v1.sql", force=True)
        migrar(db)
        migrar(db)  # idempotente
        conn = sqlite3.connect(db)
        tabelas = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        cols = {r[1] for r in conn.execute("PRAGMA table_info(agendamentos)")}
        conn.close()
        self.assertIn("servicos", tabelas)
        self.assertIn("profissionais", tabelas)
        self.assertTrue({"servico_id", "modalidade", "profissional_id", "endereco"} <= cols)
        self.assertEqual(contar(db, "SELECT COUNT(*) FROM agendamentos"), 3)
        self.assertEqual(contar(db, "SELECT COUNT(*) FROM agendamentos WHERE modalidade='loja'"), 3)
        self.assertEqual(contar(db, "SELECT COUNT(*) FROM tutores"), 3)
        self.assertGreaterEqual(contar(db, "SELECT COUNT(*) FROM servicos"), 3)
        self.assertGreaterEqual(contar(db, "SELECT COUNT(*) FROM profissionais"), 3)

    def test_banco_novo_ja_tem_tudo(self):
        fd, db = tempfile.mkstemp(suffix=".sqlite", dir=_TMP)
        os.close(fd)
        init_db(db, app.config["SQL_SCRIPT_PATH"], force=True)
        migrar(db)
        self.assertGreaterEqual(contar(db, "SELECT COUNT(*) FROM servicos"), 3)
        self.assertEqual(contar(db, "SELECT COUNT(*) FROM servicos"),
                         contar(db, "SELECT COUNT(DISTINCT nome) FROM servicos"))


# ---------------- Tarefa 2: Serviços ----------------
class TestRegrasPreco(unittest.TestCase):
    def test_brl(self):
        from regras import brl
        self.assertEqual(brl(80), "R$ 80,00")
        self.assertEqual(brl(1234.5), "R$ 1.234,50")
        self.assertEqual(brl(0), "R$ 0,00")

    def test_ler_preco(self):
        from regras import ler_preco
        self.assertEqual(ler_preco("80"), 80.0)
        self.assertEqual(ler_preco("80,50"), 80.5)
        self.assertEqual(ler_preco("80.50"), 80.5)
        self.assertEqual(ler_preco(" R$ 1.234,50 "), 1234.5)
        for ruim in ("", "-1", "abc", None):
            with self.assertRaises(ValueError):
                ler_preco(ruim)


class TestServicos(Base):
    def novo(self, **kw):
        dados = {"nome": "Hidratação", "descricao": "Máscara de hidratação nos pelos.",
                 "preco": "80", "duracao_min": "45", "modalidade": "ambos"}
        dados.update(kw)
        return self.c.post("/servicos", data=dados, follow_redirects=True)

    def test_tela_lista_servicos(self):
        r = self.c.get("/servicos")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Banho e tosa", self.texto(r))
        self.assertIn("R$ 80,00", self.texto(r))

    def test_cria_servico(self):
        r = self.novo(preco="99,90")
        self.assertIn("Hidratação", self.texto(r))
        self.assertIn("R$ 99,90", self.texto(r))
        s = self.um("SELECT * FROM servicos WHERE nome='Hidratação'")
        self.assertEqual(s["preco"], 99.9)
        self.assertEqual(s["duracao_min"], 45)

    def test_servico_preco_invalido(self):
        antes = contar(self.db, "SELECT COUNT(*) FROM servicos")
        r = self.novo(preco="")
        self.assertIn("preço", self.texto(r).lower())
        self.assertEqual(contar(self.db, "SELECT COUNT(*) FROM servicos"), antes)

    def test_servico_modalidade_invalida(self):
        antes = contar(self.db, "SELECT COUNT(*) FROM servicos")
        self.novo(modalidade="marte")
        self.assertEqual(contar(self.db, "SELECT COUNT(*) FROM servicos"), antes)

    def test_edita_servico(self):
        self.c.post("/servicos/1/editar", data={"nome": "Banho completo", "descricao": "x",
                    "preco": "95", "duracao_min": "100", "modalidade": "loja"})
        s = self.um("SELECT * FROM servicos WHERE id=1")
        self.assertEqual((s["nome"], s["preco"], s["modalidade"]), ("Banho completo", 95.0, "loja"))

    def test_desativa_e_reativa_servico(self):
        self.c.post("/servicos/1/ativo")
        self.assertEqual(self.um("SELECT ativo FROM servicos WHERE id=1")["ativo"], 0)
        self.c.post("/servicos/1/ativo")
        self.assertEqual(self.um("SELECT ativo FROM servicos WHERE id=1")["ativo"], 1)

    def test_servicos_exige_login(self):
        with self.c.session_transaction() as s:
            s.clear()
        r = self.c.get("/servicos")
        self.assertEqual(r.status_code, 302)


# ---------------- Tarefa 3: Vitality em Casa ----------------
def dt(h, m=0):
    return datetime(2026, 12, 20, h, m)


class TestConflito(unittest.TestCase):
    def setUp(self):
        from regras import conflito_profissional
        self.f = conflito_profissional
        self.visitas = [{"id": 1, "inicio": dt(9), "duracao_min": 60, "pet": "Luna", "status": "Agendado"}]

    def test_conflito_sobreposto(self):
        self.assertEqual(self.f(self.visitas, dt(10), 30)["pet"], "Luna")   # 9h + 60 + 30 = 10h30
        self.assertEqual(self.f(self.visitas, dt(10, 29), 30)["pet"], "Luna")
        self.assertIsNone(self.f(self.visitas, dt(10, 30), 30))            # exatamente no fim: aceita

    def test_conflito_antes(self):
        # nova às 8h com 30 min ocupa até 9h (30 + 30 de deslocamento): encosta, não conflita
        self.assertIsNone(self.f(self.visitas, dt(8), 30))
        self.assertIsNotNone(self.f(self.visitas, dt(8, 1), 30))

    def test_conflito_ignora_cancelado_e_a_propria(self):
        self.visitas[0]["status"] = "Cancelado"
        self.assertIsNone(self.f(self.visitas, dt(9), 60))
        self.visitas[0]["status"] = "Agendado"
        self.assertIsNone(self.f(self.visitas, dt(9), 60, ignorar_id=1))


class TestCasa(Base):
    def pedido(self, **kw):
        dados = {"tutor_id": "1", "pet_id": "1", "servico_id": "1", "profissional_id": "1",
                 "data_hora": "2026-12-20T09:00", "endereco": "Rua das Flores, 120, Boa Viagem"}
        dados.update(kw)
        return self.c.post("/casa", data=dados, follow_redirects=True)

    def visitas(self):
        return contar(self.db, "SELECT COUNT(*) FROM agendamentos WHERE modalidade='casa'")

    def test_tela_casa(self):
        r = self.c.get("/casa?dia=2026-12-20")
        self.assertEqual(r.status_code, 200)
        t = self.texto(r)
        self.assertIn("Júlia Andrade", t)
        self.assertNotIn("Camila Torres", t.split('id="painel"')[0])  # não atende em casa
        self.assertNotIn(">Consulta de rotina", t)                    # serviço só de loja

    def test_pede_visita(self):
        self.pedido()
        a = self.um("SELECT * FROM agendamentos WHERE modalidade='casa'")
        self.assertEqual(a["data_hora"], "2026-12-20 09:00:00")
        self.assertEqual((a["servico_id"], a["profissional_id"]), (1, 1))
        self.assertEqual(a["endereco"], "Rua das Flores, 120, Boa Viagem")
        self.assertEqual(a["motivo"], "Banho e tosa")
        r = self.c.get("/casa?dia=2026-12-20")
        self.assertIn("Rua das Flores", self.texto(r))

    def test_recusa_sem_endereco(self):
        r = self.pedido(endereco="  ")
        self.assertIn("endereço", self.texto(r).lower())
        self.assertEqual(self.visitas(), 0)

    def test_recusa_servico_so_loja(self):
        self.pedido(servico_id="2")
        self.assertEqual(self.visitas(), 0)

    def test_recusa_profissional_que_nao_atende_casa(self):
        self.pedido(profissional_id="3")
        self.assertEqual(self.visitas(), 0)

    def test_recusa_pet_de_outro_tutor(self):
        self.pedido(pet_id="2")
        self.assertEqual(self.visitas(), 0)

    def test_recusa_conflito(self):
        self.pedido()
        r = self.pedido(pet_id="1", servico_id="4", data_hora="2026-12-20T10:00")
        t = self.texto(r)
        self.assertEqual(self.visitas(), 1)
        self.assertIn("Luna", t)
        self.assertIn("09:00", t)

    def test_outro_profissional_no_mesmo_horario(self):
        self.pedido()
        self.pedido(profissional_id="2", tutor_id="2", pet_id="2")
        self.assertEqual(self.visitas(), 2)

    def test_conclui_e_cancela_visita(self):
        self.pedido()
        vid = self.um("SELECT id FROM agendamentos WHERE modalidade='casa'")["id"]
        self.c.post(f"/casa/{vid}/status", data={"status": "Concluído"})
        self.assertEqual(self.um("SELECT status FROM agendamentos WHERE id=?", (vid,))["status"], "Concluído")
        self.c.post(f"/casa/{vid}/status", data={"status": "Qualquer"})
        self.assertEqual(self.um("SELECT status FROM agendamentos WHERE id=?", (vid,))["status"], "Concluído")

    def test_cadastra_profissional(self):
        self.c.post("/profissionais", data={"nome": "Rita Melo", "telefone": "(81) 90000-0000"})
        self.assertEqual(self.um("SELECT atende_casa FROM profissionais WHERE nome='Rita Melo'")["atende_casa"], 1)


# ---------------- Tarefa 4: Agenda e Hoje ----------------
class TestAgendaIntegrada(Base):
    def test_agenda_mostra_modalidade(self):
        self.c.post("/casa", data={"tutor_id": "1", "pet_id": "1", "servico_id": "1", "profissional_id": "1",
                                   "data_hora": "2026-12-20T09:00", "endereco": "Rua A, 1"})
        t = self.texto(self.c.get("/agendamentos"))
        self.assertIn("Em casa", t)
        self.assertIn("Banho e tosa", t)

    def test_agenda_antiga_sem_servico(self):
        t = self.texto(self.c.get("/agendamentos"))
        self.assertIn("Consulta de rotina", t)  # motivo livre dos agendamentos antigos

    def test_novo_agendamento_loja_com_servico(self):
        self.c.post("/agendamentos", data={"tutor_id": "1", "pet_id": "1", "servico_id": "2",
                                           "data_hora": "2026-12-21T10:00", "motivo": ""})
        a = self.um("SELECT * FROM agendamentos WHERE data_hora='2026-12-21 10:00:00'")
        self.assertEqual((a["servico_id"], a["modalidade"], a["motivo"]), (2, "loja", "Consulta de rotina"))

    def test_hoje_conta_visitas(self):
        r = self.c.get("/dashboard")
        self.assertIn("em casa", self.texto(r))
        self.assertIn('href="/casa"', self.texto(r))


if __name__ == "__main__":
    unittest.main()
