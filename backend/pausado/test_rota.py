"""Testes da rota inteligente do Vitality em Casa (sem serviço externo)."""

import sqlite3
import unittest
from datetime import datetime

from tests.test_servicos_casa import Base, contar

# pontos de teste em Recife (aproximados)
LOJA = (-8.0476, -34.8770)        # centro
PERTO = (-8.0500, -34.8800)       # ~0,5 km da loja
MEIO = (-8.0900, -34.8900)        # ~5 km
LONGE = (-8.1300, -34.9000)       # ~10 km


class TestCoordenadas(unittest.TestCase):
    def test_formatos(self):
        from rota import ler_coordenadas
        self.assertEqual(ler_coordenadas("-8.05, -34.88"), (-8.05, -34.88))
        self.assertEqual(ler_coordenadas("https://www.google.com/maps/place/X/@-8.0476,-34.877,17z"), (-8.0476, -34.877))
        self.assertEqual(ler_coordenadas("https://maps.google.com/?q=-8.1,-34.9"), (-8.1, -34.9))
        self.assertEqual(ler_coordenadas("https://www.google.com/maps/place/X/data=!3d-8.0123!4d-34.9876"), (-8.0123, -34.9876))
        self.assertEqual(ler_coordenadas("https://www.openstreetmap.org/#map=17/-8.0476/-34.8770"), (-8.0476, -34.877))

    def test_invalidos(self):
        from rota import ler_coordenadas
        for t in ("", None, "Rua das Flores, 120", "200, 10", "-8.05"):
            self.assertIsNone(ler_coordenadas(t))


class TestDistancia(unittest.TestCase):
    def test_km_e_minutos(self):
        from rota import distancia_km, minutos_viagem
        km = distancia_km(LOJA, LONGE)
        self.assertTrue(11 < km < 13.5, km)  # ~9,3 km em linha reta x 1,3 de ruas
        self.assertEqual(distancia_km(LOJA, LOJA), 0)
        self.assertEqual(minutos_viagem(0), 5)            # mínimo: estacionar e tocar a campainha
        self.assertEqual(minutos_viagem(12.5), 30)        # 25 km/h


class TestOrdem(unittest.TestCase):
    def test_ordem_mais_curta(self):
        from rota import melhor_ordem
        # visitas fora de ordem: longe, perto, meio -> deve ir perto, meio, longe
        self.assertEqual(melhor_ordem(LOJA, [LONGE, PERTO, MEIO]), [1, 2, 0])

    def test_sem_partida(self):
        from rota import melhor_ordem
        ordem = melhor_ordem(None, [MEIO, LONGE, PERTO])
        self.assertIn(ordem, ([2, 0, 1], [1, 0, 2]))  # uma ponta à outra

    def test_muitas_visitas(self):
        from rota import melhor_ordem
        pts = [(-8.0 - i * 0.01, -34.9) for i in (5, 1, 9, 3, 7, 0, 8, 2, 6, 4)]
        ordem = melhor_ordem((-8.0, -34.9), pts)
        self.assertEqual([pts[i][0] for i in ordem], sorted((p[0] for p in pts), reverse=True))


def visita(id, h, m, pt, dur=60, pet="Pet"):
    return {"id": id, "inicio": datetime(2026, 12, 21, h, m), "duracao_min": dur, "pet": pet,
            "lat": pt[0] if pt else None, "lon": pt[1] if pt else None}


class TestPlano(unittest.TestCase):
    def test_trechos_e_aviso(self):
        from rota import trechos
        vs = [visita(1, 9, 0, PERTO), visita(2, 10, 0, LONGE)]  # 9h+60min=10h, sem folga para 10+ km
        t = trechos(LOJA, vs)
        self.assertEqual(len(t), 2)
        self.assertTrue(t[0]["cabe"])        # da loja até a primeira: sem hora marcada antes
        self.assertFalse(t[1]["cabe"])       # não dá tempo de chegar
        self.assertGreater(t[1]["km"], 9)

    def test_sem_localizacao(self):
        from rota import trechos
        t = trechos(LOJA, [visita(1, 9, 0, PERTO), visita(2, 11, 0, None)])
        self.assertIsNone(t[1]["km"])

    def test_sugerir_horarios(self):
        from rota import sugerir
        vs = [visita(1, 9, 0, LONGE, 60), visita(2, 11, 0, PERTO, 30), visita(3, 14, 0, MEIO, 30)]
        s = sugerir(LOJA, vs)
        self.assertEqual([v["id"] for v in s["visitas"]], [2, 3, 1])
        horas = [v["novo_inicio"].strftime("%H:%M") for v in s["visitas"]]
        self.assertEqual(horas[0], "09:00")          # começa no mesmo horário do dia
        self.assertLess(s["km_novo"], s["km_atual"])
        for a, b in zip(s["visitas"], s["visitas"][1:]):  # nunca sobrepõe
            self.assertGreaterEqual(b["novo_inicio"], a["novo_fim"])


class TestTelaRota(Base):
    def setUp(self):
        super().setUp()
        conn = sqlite3.connect(self.db)
        conn.execute("INSERT INTO ajustes(chave,valor) VALUES('loja_local', ?)", (f"{LOJA[0]},{LOJA[1]}",))
        for i, (h, pt, pet, tutor) in enumerate([("09:00", LONGE, 1, 1), ("11:00", PERTO, 2, 2), ("14:00", MEIO, 3, 3)], 1):
            conn.execute(
                """INSERT INTO agendamentos(data_hora,motivo,status,tutor_id,pet_id,servico_id,modalidade,profissional_id,
                   endereco,lat,lon) VALUES(?,?,'Agendado',?,?,4,'casa',1,'Rua X',?,?)""",
                (f"2030-01-07 {h}:00", "Corte de unhas", tutor, pet, pt[0], pt[1]))
        conn.commit()
        conn.close()

    def test_tela_mostra_rota(self):
        t = self.texto(self.c.get("/casa?dia=2030-01-07"))
        self.assertIn("km", t)
        self.assertIn("Organizar rota", t)

    def test_aplica_rota_e_avisa(self):
        r = self.c.post("/casa/rota/1", data={"dia": "2030-01-07"}, follow_redirects=True)
        horas = [x[0][11:16] for x in sqlite3.connect(self.db).execute(
            "SELECT data_hora FROM agendamentos WHERE modalidade='casa' ORDER BY data_hora")]
        pets = [x[0] for x in sqlite3.connect(self.db).execute(
            "SELECT pet_id FROM agendamentos WHERE modalidade='casa' ORDER BY data_hora")]
        self.assertEqual(pets, [2, 3, 1])         # perto, meio, longe
        self.assertEqual(horas[0], "09:00")
        self.assertIn("wa.me", self.texto(r))     # links para avisar os tutores

    def test_salva_local_da_loja(self):
        self.c.post("/casa/partida", data={"local": "https://maps.google.com/?q=-8.06,-34.88"})
        self.assertEqual(self.um("SELECT valor FROM ajustes WHERE chave='loja_local'")["valor"], "-8.06,-34.88")

    def test_visita_com_link_do_mapa(self):
        self.c.post("/casa", data={"tutor_id": "1", "pet_id": "1", "servico_id": "1", "profissional_id": "2",
                                   "data_hora": "2030-01-08T09:00", "endereco": "Rua A, 1",
                                   "local": "-8.11, -34.91"})
        a = self.um("SELECT lat,lon FROM agendamentos WHERE data_hora='2030-01-08 09:00:00'")
        self.assertEqual((a["lat"], a["lon"]), (-8.11, -34.91))
        self.assertEqual(self.um("SELECT lat FROM tutores WHERE id=1")["lat"], -8.11)


class TestTutorLocalizacao(Base):
    def test_tutor_manda_localizacao(self):
        from werkzeug.security import generate_password_hash
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE tutores SET senha_hash=? WHERE id=1", (generate_password_hash("senha-da-ana"),))
        conn.commit()
        conn.close()
        with self.c.session_transaction() as s:
            s.clear()
        self.c.post("/tutor/entrar", data={"email": "ana@email.com", "senha": "senha-da-ana"})
        self.c.post("/tutor/agendar", data={"pet_id": "1", "servico_id": "1", "modalidade": "casa", "dia": "2030-01-07",
                                            "hora": "09:00", "endereco": "Rua A", "lat": "-8.1", "lon": "-34.9"})
        a = self.um("SELECT lat,lon FROM agendamentos WHERE data_hora='2030-01-07 09:00:00'")
        self.assertEqual((a["lat"], a["lon"]), (-8.1, -34.9))


if __name__ == "__main__":
    unittest.main()
