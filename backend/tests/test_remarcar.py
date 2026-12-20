"""Remarcar atendimento: um atendimento já concluído não pode mudar de data."""

import sqlite3

from tests.test_servicos_casa import Base


class TestRemarcar(Base):
    def _agendamento(self, status):
        conn = sqlite3.connect(self.db)
        try:
            tutor, pet = conn.execute("SELECT tutor_id, id FROM pets LIMIT 1").fetchone()
            cur = conn.execute(
                "INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,modalidade) VALUES(?,?,?,?,?,'loja')",
                ("2026-12-10 10:00", "Banho", status, tutor, pet),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def test_concluido_nao_remarca(self):
        id = self._agendamento("Concluído")
        r = self.c.post(f"/agendamentos/{id}/atualizar", data={"data_hora": "2026-12-28T15:00"}, follow_redirects=True)
        self.assertEqual(self.um("SELECT data_hora FROM agendamentos WHERE id=?", (id,))["data_hora"], "2026-12-10 10:00")
        self.assertIn("já foi concluído", self.texto(r))

    def test_agendado_remarca(self):
        id = self._agendamento("Agendado")
        self.c.post(f"/agendamentos/{id}/atualizar", data={"data_hora": "2026-12-28T15:00"})
        self.assertTrue(self.um("SELECT data_hora FROM agendamentos WHERE id=?", (id,))["data_hora"].startswith("2026-12-28 15:00"))

    def test_agenda_sem_formulario_para_concluido(self):
        id = self._agendamento("Concluído")
        html = self.texto(self.c.get("/agendamentos"))
        i = html.index(f'data-id="{id}"')
        trecho = html[i:html.index(">", i)]
        self.assertIn('data-remarca="0"', trecho)
