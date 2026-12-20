"""Tela Hoje: lista do dia ligada às rotas das visitas em casa."""

import sqlite3
import unittest
from datetime import date

from tests.test_servicos_casa import Base


class TestHojeRota(Base):
    def marcar(self, hora, pet_id, prof_id, modalidade="casa", endereco="Rua das Graças, 120"):
        conn = sqlite3.connect(self.db)
        conn.execute(
            "INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,servico_id,modalidade,profissional_id,endereco)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (f"{date.today():%Y-%m-%d} {hora}:00", "Banho", "Agendado", pet_id, pet_id, 1, modalidade, prof_id, endereco),
        )
        conn.commit()
        conn.close()

    def hoje(self):
        r = self.c.get("/dashboard")
        self.assertEqual(r.status_code, 200)
        return self.texto(r)

    def trecho(self, html, rota):
        ini = html.index(f'data-tipo="casa" data-rota="{rota}"')
        fim = html.find("class=\"rota-linha", ini + 10)
        return html[ini:fim if fim != -1 else len(html)]

    def test_rota_em_ordem(self):
        self.marcar("15:00", 2, 1)
        self.marcar("09:00", 1, 1)
        t = self.trecho(self.hoje(), "Júlia")
        self.assertLess(t.index("Luna"), t.index("Mingau"))

    def test_sem_profissional(self):
        self.marcar("10:00", 3, None)
        self.assertIn("Thor", self.trecho(self.hoje(), "Sem profissional"))

    def test_endereco_vazio(self):
        self.marcar("11:00", 1, 2, endereco="")
        self.assertIn("Endereço não informado", self.hoje())

    def test_dia_vazio(self):
        self.assertIn("Nenhum atendimento hoje", self.hoje())


if __name__ == "__main__":
    unittest.main()
