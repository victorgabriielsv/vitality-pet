"""Testes da área do tutor, perfil do pet e lembretes (banco temporário).
Rodar dentro de backend/:  python -m unittest discover -s tests -t . -v
"""

import io
import sqlite3
import tempfile
import os
import unittest
from datetime import date, datetime

from tests.test_servicos_casa import Base, contar, AQUI, _TMP
from db import init_db, migrar

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")
SEGUNDA = date(2026, 12, 21)
ANTES = datetime(2026, 12, 20, 12, 0)  # "agora" nos testes de horário


# ---------------- Tarefa 1: migração e horários livres ----------------
class TestMigracaoTutor(unittest.TestCase):
    def test_colunas_novas(self):
        fd, db = tempfile.mkstemp(suffix=".sqlite", dir=_TMP)
        os.close(fd)
        init_db(db, AQUI / "fixtures" / "vitality_pet_v1.sql", force=True)
        migrar(db)
        migrar(db)
        conn = sqlite3.connect(db)
        tut = {r[1] for r in conn.execute("PRAGMA table_info(tutores)")}
        ag = {r[1] for r in conn.execute("PRAGMA table_info(agendamentos)")}
        tabs = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
        self.assertTrue({"senha_hash", "endereco"} <= tut)
        self.assertIn("origem", ag)
        self.assertIn("acompanhamentos", tabs)
        self.assertEqual(contar(db, "SELECT COUNT(*) FROM agendamentos WHERE origem='equipe'"), 3)


class TestHorarios(unittest.TestCase):
    def test_loja_dia_vazio(self):
        from regras import horarios_loja
        h = horarios_loja([], SEGUNDA, 60, ANTES)
        self.assertEqual(h[0], "08:00")
        self.assertEqual(h[-1], "17:00")  # termina às 18:00
        self.assertEqual(len(h), 19)

    def test_loja_tira_perto_de_outro(self):
        from regras import horarios_loja
        h = horarios_loja([datetime(2026, 12, 21, 10, 0)], SEGUNDA, 30, ANTES)
        self.assertNotIn("10:00", h)
        self.assertIn("09:30", h)   # 30 min de distância: livre
        self.assertIn("10:30", h)

    def test_domingo_fechado_e_passado(self):
        from regras import horarios_loja
        self.assertEqual(horarios_loja([], date(2026, 12, 20), 30, ANTES), [])
        h = horarios_loja([], SEGUNDA, 30, datetime(2026, 12, 21, 13, 10))
        self.assertEqual(h[0], "13:30")

    def test_casa_escolhe_profissional_livre(self):
        from regras import horarios_casa
        visitas = {1: [{"id": 9, "inicio": datetime(2026, 12, 21, 9), "duracao_min": 60, "pet": "Luna", "status": "Agendado"}],
                   2: []}
        h = dict(horarios_casa(visitas, SEGUNDA, 30, ANTES))
        self.assertEqual(h["09:00"], 2)  # Júlia ocupada, Pedro livre
        self.assertEqual(h["08:00"], 1)
        visitas[2] = list(visitas[1])
        h = dict(horarios_casa(visitas, SEGUNDA, 30, ANTES))
        self.assertNotIn("09:00", h)
        self.assertIn("10:30", h)


# ---------------- Tarefa 2: perfil do pet e fotos ----------------
class TestPerfilPet(Base):
    def test_perfil_mostra_historico(self):
        t = self.texto(self.c.get("/pets/1"))
        self.assertIn("Luna", t)
        self.assertIn("Consulta de rotina", t)
        self.assertIn("Ana Souza", t)

    def test_perfil_inexistente(self):
        self.assertEqual(self.c.get("/pets/999").status_code, 404)

    def test_acompanhamento_com_foto(self):
        r = self.c.post("/pets/1/acompanhamento", data={
            "agendamento_id": "1", "observacao": "Pelagem ótima, sem nós.",
            "foto": (io.BytesIO(PNG), "luna.png")}, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("Pelagem ótima", self.texto(r))
        a = self.um("SELECT * FROM acompanhamentos")
        self.assertTrue(a["foto"].endswith(".png"))
        self.assertEqual(self.c.get("/fotos/" + a["foto"]).status_code, 200)

    def test_recusa_arquivo_que_nao_e_imagem(self):
        self.c.post("/pets/1/acompanhamento", data={
            "agendamento_id": "1", "observacao": "x",
            "foto": (io.BytesIO(b"MZ isto nao e imagem"), "virus.jpg")}, content_type="multipart/form-data")
        self.assertEqual(contar(self.db, "SELECT COUNT(*) FROM acompanhamentos"), 0)

    def test_recusa_agendamento_de_outro_pet(self):
        self.c.post("/pets/1/acompanhamento", data={"agendamento_id": "2", "observacao": "x"})
        self.assertEqual(contar(self.db, "SELECT COUNT(*) FROM acompanhamentos"), 0)

    def test_foto_exige_login(self):
        with self.c.session_transaction() as s:
            s.clear()
        self.assertIn(self.c.get("/fotos/qualquer.png").status_code, (302, 403, 404))


# ---------------- Tarefa 3: área do tutor ----------------
class BaseTutor(Base):
    def setUp(self):
        super().setUp()
        from werkzeug.security import generate_password_hash
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE tutores SET senha_hash=?, endereco='Rua das Flores, 120' WHERE id=1",
                     (generate_password_hash("senha-da-ana"),))
        conn.commit()
        conn.close()
        with self.c.session_transaction() as s:
            s.clear()

    def entrar(self, email="ana@email.com", senha="senha-da-ana"):
        return self.c.post("/tutor/entrar", data={"email": email, "senha": senha}, follow_redirects=True)


class TestEntradaTutor(BaseTutor):
    def test_entra_e_ve_os_proprios_pets(self):
        t = self.texto(self.entrar())
        self.assertIn("Luna", t)
        self.assertNotIn("Mingau", t)

    def test_senha_errada(self):
        t = self.texto(self.entrar(senha="errada"))
        self.assertIn("não conferem", t)

    def test_tutor_nao_entra_na_area_da_equipe(self):
        self.entrar()
        self.assertEqual(self.c.get("/tutores").status_code, 302)

    def test_primeiro_acesso_com_cpf(self):
        from security import decrypt_cpf
        with __import__("app").app.app_context():
            cpf = decrypt_cpf(self.um("SELECT cpf_criptografado FROM tutores WHERE id=2")["cpf_criptografado"])
        r = self.c.post("/tutor/primeiro-acesso", data={"email": "BRUNO@email.com", "cpf": cpf,
                        "senha": "nova-senha-1", "senha2": "nova-senha-1"}, follow_redirects=True)
        self.assertIn("Mingau", self.texto(r))
        self.assertIsNotNone(self.um("SELECT senha_hash FROM tutores WHERE id=2")["senha_hash"])

    def test_primeiro_acesso_cpf_errado(self):
        self.c.post("/tutor/primeiro-acesso", data={"email": "bruno@email.com", "cpf": "11122233344",
                    "senha": "nova-senha-1", "senha2": "nova-senha-1"})
        self.assertIsNone(self.um("SELECT senha_hash FROM tutores WHERE id=2")["senha_hash"])


class TestAgendarTutor(BaseTutor):
    def setUp(self):
        super().setUp()
        self.entrar()

    def agendar(self, **kw):
        d = {"pet_id": "1", "servico_id": "1", "modalidade": "loja", "dia": "2030-01-07", "hora": "09:00", "endereco": ""}
        d.update(kw)
        return self.c.post("/tutor/agendar", data=d, follow_redirects=True)

    def test_api_horarios(self):
        r = self.c.get("/tutor/api/horarios?servico_id=1&modalidade=loja&dia=2030-01-07")
        self.assertIn("09:00", r.get_json()["horarios"])

    def test_agenda_na_loja(self):
        self.agendar()
        a = self.um("SELECT * FROM agendamentos WHERE data_hora='2030-01-07 09:00:00'")
        self.assertEqual((a["modalidade"], a["origem"], a["tutor_id"], a["motivo"]), ("loja", "tutor", 1, "Banho e tosa"))

    def test_mesmo_horario_duas_vezes(self):
        self.agendar()
        t = self.texto(self.agendar())
        self.assertEqual(contar(self.db, "SELECT COUNT(*) FROM agendamentos WHERE data_hora='2030-01-07 09:00:00'"), 1)
        self.assertIn("não está mais livre", t)

    def test_agenda_em_casa_escolhe_profissional(self):
        self.agendar(modalidade="casa", endereco="Rua das Flores, 120")
        a = self.um("SELECT * FROM agendamentos WHERE data_hora='2030-01-07 09:00:00'")
        self.assertEqual(a["modalidade"], "casa")
        self.assertIn(a["profissional_id"], (1, 2))

    def test_nao_agenda_pet_de_outro_tutor(self):
        self.agendar(pet_id="2")
        self.assertEqual(contar(self.db, "SELECT COUNT(*) FROM agendamentos WHERE data_hora='2030-01-07 09:00:00'"), 0)

    def test_servico_so_loja_nao_vai_em_casa(self):
        self.agendar(servico_id="2", modalidade="casa", endereco="Rua A")
        self.assertEqual(contar(self.db, "SELECT COUNT(*) FROM agendamentos WHERE data_hora='2030-01-07 09:00:00'"), 0)

    def test_cancela_o_proprio(self):
        self.agendar()
        aid = self.um("SELECT id FROM agendamentos WHERE data_hora='2030-01-07 09:00:00'")["id"]
        self.c.post(f"/tutor/agendamentos/{aid}/cancelar")
        self.assertEqual(self.um("SELECT status FROM agendamentos WHERE id=?", (aid,))["status"], "Cancelado")

    def test_nao_cancela_de_outro(self):
        self.c.post("/tutor/agendamentos/2/cancelar")  # agendamento do Bruno
        self.assertEqual(self.um("SELECT status FROM agendamentos WHERE id=2")["status"], "Agendado")

    def test_nao_ve_pet_de_outro(self):
        self.assertEqual(self.c.get("/tutor/pets/2").status_code, 404)
        self.assertEqual(self.c.get("/tutor/pets/1").status_code, 200)


# ---------------- Tarefa 4: lembretes ----------------
class TestLembretes(Base):
    def test_link_whatsapp(self):
        from regras import link_whatsapp
        self.assertTrue(link_whatsapp("(81) 99911-2233", "Oi").startswith("https://wa.me/5581999112233?text=Oi"))
        self.assertIsNone(link_whatsapp("99911-2233", "Oi"))
        self.assertIsNone(link_whatsapp("", "Oi"))

    def test_tela_lembretes(self):
        r = self.c.get("/lembretes")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Lembretes", self.texto(r))


if __name__ == "__main__":
    unittest.main()
