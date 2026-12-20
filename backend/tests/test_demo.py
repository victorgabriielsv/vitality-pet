"""O script da demonstração enche o banco e as telas principais abrem sem erro."""

import io
from contextlib import redirect_stdout

import popular_demo
from tests.test_servicos_casa import Base


class TestDemo(Base):
    def test_popula_e_abre_as_telas(self):
        with redirect_stdout(io.StringIO()):
            popular_demo.main()
        self.assertEqual(self.um("SELECT COUNT(*) n FROM pets")["n"], len(popular_demo.PETS))
        self.assertEqual(self.um("SELECT COUNT(*) n FROM acompanhamentos WHERE foto IS NOT NULL")["n"], len(popular_demo.PETS))
        hoje = self.um("SELECT COUNT(*) n FROM agendamentos WHERE date(data_hora)=date('now','localtime')")["n"]
        self.assertEqual(hoje, len(popular_demo.HOJE))
        for rota in ("/dashboard", "/agendamentos", "/casa", "/pets", "/pets/1", "/tutores", "/servicos", "/lembretes"):
            self.assertEqual(self.c.get(rota).status_code, 200, rota)
        self.assertIn("/fotos/", self.texto(self.c.get("/dashboard")))
