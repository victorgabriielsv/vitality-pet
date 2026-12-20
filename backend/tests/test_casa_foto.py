"""Vitality em Casa mostra a última foto do pet quando ela existe."""

import sqlite3

from tests.test_servicos_casa import Base


class TestCasaFoto(Base):
    def _visita(self):
        conn = sqlite3.connect(self.db)
        try:
            tutor, pet = conn.execute("SELECT tutor_id, id FROM pets LIMIT 1").fetchone()
            cur = conn.execute(
                "INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,modalidade,endereco,profissional_id) "
                "VALUES('2026-12-15 10:00','Banho','Concluído',?,?,'casa','Rua A, 1',1)", (tutor, pet))
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def test_mostra_foto_do_pet(self):
        ag = self._visita()
        conn = sqlite3.connect(self.db)
        conn.execute("INSERT INTO acompanhamentos(agendamento_id,observacao,foto) VALUES(?,?,?)", (ag, "ok", "pet-teste.png"))
        conn.commit(); conn.close()
        html = self.texto(self.c.get("/casa?dia=2026-12-15"))
        self.assertIn("/fotos/pet-teste.png", html)

    def test_sem_foto_mostra_inicial(self):
        self._visita()
        html = self.texto(self.c.get("/casa?dia=2026-12-15"))
        self.assertNotIn("/fotos/", html)
        self.assertIn('class="plaq c', html)
