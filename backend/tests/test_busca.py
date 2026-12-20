"""Busca de tutores: nome, telefone e nome do pet (banco temporário)."""

import unittest

from tests.test_servicos_casa import Base


class TestBusca(Base):
    def buscar(self, termo):
        r = self.c.get("/tutores", query_string={"q": termo})
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def test_acha_pelo_nome_do_tutor(self):
        html = self.buscar("bruno")
        self.assertIn("Bruno Lima", html)
        self.assertNotIn("Carla Mendes", html)

    def test_acha_pelo_telefone_com_ou_sem_pontuacao(self):
        for termo in ("90000-0001", "900000001", "(81) 90000-0001"):
            html = self.buscar(termo)
            self.assertIn("Ana Souza", html, termo)
            self.assertNotIn("Bruno Lima", html, termo)

    def test_acha_pelo_nome_do_pet_e_mostra_a_ficha(self):
        html = self.buscar("mingau")
        self.assertIn("Bruno Lima", html)
        self.assertNotIn("Ana Souza", html)
        self.assertIn("Abrir ficha", html)

    def test_poucos_numeros_nao_puxam_todo_mundo(self):
        html = self.buscar("8")
        self.assertIn("Nenhum tutor", html)

    def test_sem_termo_lista_todos(self):
        html = self.buscar("")
        for nome in ("Ana Souza", "Bruno Lima", "Carla Mendes"):
            self.assertIn(nome, html)
        self.assertNotIn("Abrir ficha", html)


if __name__ == "__main__":
    unittest.main()
