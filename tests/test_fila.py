import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fila import (analisar_codigo, analisar_log, analisar_texto,  # noqa: E402
                  auditar_fila, carimbo, escanear, exemplo, filas_de_ini,
                  filas_de_json, filas_de_yaml, montar_relatorio,
                  normalizar_fila, nota_fila, parse_yaml_simples)
from grafico import gerar_svg  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def fila_ok(**extra):
    base = {"nome": "ok.fila", "dlq": "ok.dlq",
            "retry": {"max": 5, "backoff": {"tipo": "exponencial",
                                             "base_s": 1, "jitter": True}},
            "ack": "manual", "idempotente": True, "ttl_s": 3600,
            "prefetch": 10}
    base.update(extra)
    return normalizar_fila(base)


def codigos(fila):
    return [a["codigo"] for a in auditar_fila(fila)]


class TestExemploAncora(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rel = exemplo()
        cls.por_nome = {f["nome"]: f for f in cls.rel["filas"]}

    def test_resumo(self):
        r = self.rel["resumo"]
        self.assertEqual(r["filas"], 6)
        self.assertEqual(r["achados"], 18)
        self.assertEqual(r["por_severidade"],
                         {"alta": 11, "media": 4, "baixa": 3})
        self.assertEqual(r["nota_media"], 59.0)
        self.assertEqual((r["sem_dlq"], r["sem_backoff"],
                          r["ack_automatico"], r["sem_idempotencia"]),
                         (2, 2, 1, 2))
        self.assertEqual((r["entregues"], r["retidas"], r["devolvidas"]),
                         (1, 2, 3))

    def test_notas_e_carimbos(self):
        esperado = {"pedidos.criados": (100, "ENTREGUE"),
                    "pagamentos.webhook": (0, "DEVOLVIDA"),
                    "emails.envio": (50, "DEVOLVIDA"),
                    "relatorios.geracao": (53, "DEVOLVIDA"),
                    "notificacoes.push": (63, "RETIDA"),
                    "auditoria.eventos": (88, "RETIDA")}
        for nome, (nota, selo) in esperado.items():
            self.assertEqual(self.por_nome[nome]["nota"], nota, nome)
            self.assertEqual(self.por_nome[nome]["carimbo"], selo, nome)

    def test_log_do_exemplo(self):
        r = self.rel["resumo"]
        self.assertEqual(r["linhas_log"], 185)
        self.assertEqual(r["eventos_log"]["reentregas"], 124)
        self.assertEqual(r["eventos_log"]["duplicadas"], 18)
        self.assertEqual(r["eventos_log"]["venenosas"], 3)
        codigos_log = {a["codigo"] for a in self.rel["achados"]
                       if a["codigo"].startswith("L")}
        self.assertEqual(codigos_log, {"L01", "L02", "L03"})

    def test_deterministico(self):
        self.assertEqual(json.dumps(exemplo(), sort_keys=True),
                         json.dumps(exemplo(), sort_keys=True))


class TestRegras(unittest.TestCase):
    def test_fila_perfeita_sem_achados(self):
        self.assertEqual(codigos(fila_ok()), [])
        self.assertEqual(nota_fila([]), 100)
        self.assertEqual(carimbo(90), "ENTREGUE")
        self.assertEqual(carimbo(60), "RETIDA")
        self.assertEqual(carimbo(59), "DEVOLVIDA")

    def test_sem_dlq(self):
        self.assertIn("F01", codigos(fila_ok(dlq=None)))

    def test_retry_ilimitado_e_ausente_e_zero_e_excessivo(self):
        self.assertIn("F02", codigos(fila_ok(retry={"max": "ilimitado"})))
        sem = fila_ok()
        sem["max_tentativas"] = None
        self.assertIn("F02", codigos(sem))
        self.assertIn("F02", codigos(fila_ok(retry={"max": 0})))
        self.assertIn("F02", codigos(fila_ok(
            retry={"max": 99, "backoff": {"tipo": "exponencial",
                                           "base_s": 1, "jitter": True}})))

    def test_sem_backoff(self):
        self.assertIn("F03", codigos(fila_ok(retry={"max": 3})))
        self.assertIn("F03", codigos(fila_ok(
            retry={"max": 3, "backoff": {"tipo": "fixo", "base_s": 0}})))

    def test_backoff_fixo_e_sem_jitter(self):
        achados = auditar_fila(fila_ok(
            retry={"max": 3, "backoff": {"tipo": "fixo", "base_s": 30}}))
        cod = {a["codigo"]: a["severidade"] for a in achados}
        self.assertEqual(cod.get("F03"), "baixa")
        self.assertEqual(cod.get("F04"), "baixa")

    def test_ack(self):
        self.assertIn("F05", codigos(fila_ok(ack="automatico")))
        sem = fila_ok()
        sem["ack"] = None
        achados = {a["codigo"]: a["severidade"] for a in auditar_fila(sem)}
        self.assertEqual(achados["F05"], "media")

    def test_idempotencia(self):
        self.assertIn("F06", codigos(fila_ok(idempotente=False)))
        sem = fila_ok()
        sem["idempotente"] = None
        self.assertIn("F06", codigos(sem))

    def test_ttl_visibilidade_prefetch_ordem(self):
        self.assertIn("F07", codigos(fila_ok(ttl_s=None)))
        self.assertIn("F08", codigos(fila_ok(visibilidade_s=10,
                                             processamento_s=60)))
        self.assertIn("F09", codigos(fila_ok(prefetch=0)))
        self.assertIn("F10", codigos(fila_ok(ordenacao_exigida=True,
                                             concorrencia=4)))

    def test_nota_desconta_por_severidade(self):
        achados = [{"severidade": s} for s in ("alta", "media", "baixa")]
        self.assertEqual(nota_fila(achados), 58)
        self.assertEqual(nota_fila([{"severidade": "alta"}] * 9), 0)


class TestParsers(unittest.TestCase):
    def test_json_aliases_ingles(self):
        filas = filas_de_json(json.dumps({"queues": [
            {"name": "orders", "dead_letter_queue": "orders.dlq",
             "max_retries": 4, "ack_mode": "manual",
             "idempotency_key": "order_id", "message_ttl": "1h"}]}))
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["dlq"], "orders.dlq")
        self.assertEqual(filas[0]["max_tentativas"], 4)
        self.assertTrue(filas[0]["idempotente"])
        self.assertEqual(filas[0]["ttl_s"], 3600)

    def test_json_lista_e_mapa(self):
        self.assertEqual(len(filas_de_json('[{"nome":"a"}]')), 1)
        filas = filas_de_json('{"filas": {"a": {"ack": "manual"}}}')
        self.assertEqual(filas[0]["nome"], "a")

    def test_yaml(self):
        texto = (RAIZ / "exemplos" / "filas.yaml").read_text("utf-8")
        filas = filas_de_yaml(texto)
        self.assertEqual([f["nome"] for f in filas],
                         ["emails.envio", "notificacoes.push"])
        self.assertEqual(filas[0]["backoff_base_s"], 0)
        self.assertTrue(filas[1]["jitter"])

    def test_yaml_simples_tipos(self):
        dados = parse_yaml_simples("a: 1\nb: true\nc:\n  - x\n  - 2\n")
        self.assertEqual(dados, {"a": 1, "b": True, "c": ["x", 2]})

    def test_ini(self):
        texto = (RAIZ / "exemplos" / "agencia.ini").read_text("utf-8")
        filas = {f["nome"]: f for f in filas_de_ini(texto)}
        self.assertEqual(set(filas),
                         {"auditoria.eventos", "relatorios.geracao"})
        self.assertEqual(filas["auditoria.eventos"]["max_tentativas"], 0)
        self.assertEqual(filas["relatorios.geracao"]["backoff_tipo"],
                         "exponencial")

    def test_consumidor_herda_ack_e_idempotencia(self):
        fila = normalizar_fila({"nome": "x", "consumidores": [
            {"nome": "w", "ack": "automatico", "idempotente": False}]})
        self.assertEqual(fila["ack"], "automatico")
        self.assertFalse(fila["idempotente"])

    def test_analisar_texto_colado(self):
        rel = analisar_texto('{"filas":[{"nome":"a","ack":"automatico"}]}')
        self.assertEqual(rel["resumo"]["filas"], 1)
        self.assertEqual(rel["resumo"]["ack_automatico"], 1)


class TestLogECodigo(unittest.TestCase):
    def test_log_contagens(self):
        eventos = analisar_log(
            "fila=a redelivery\nfila=a nack rejeitado\n"
            "fila=b mensagem descartada\nlinha comum\n")
        self.assertEqual(eventos["linhas"], 4)
        self.assertEqual(eventos["totais"]["reentregas"], 1)
        self.assertEqual(eventos["totais"]["nacks"], 1)
        self.assertEqual(eventos["totais"]["descartadas"], 1)
        self.assertEqual(eventos["por_fila"]["a"]["reentregas"], 1)

    def test_codigo_auto_ack_e_publicacao(self):
        texto = (RAIZ / "exemplos" / "consumidor.py").read_text("utf-8")
        achados = analisar_codigo(texto, "consumidor.py")
        codigos_achados = [a["codigo"] for a in achados]
        self.assertEqual(codigos_achados.count("C01"), 1)  # comentário fora
        self.assertIn("C03", codigos_achados)

    def test_relatorio_vazio(self):
        rel = montar_relatorio([])
        self.assertEqual(rel["resumo"]["filas"], 0)
        self.assertEqual(rel["resumo"]["nota_media"], 0)


class TestScanEGrafico(unittest.TestCase):
    def test_scan_exemplos(self):
        rel = escanear(str(RAIZ / "exemplos"))
        nomes = {f["nome"] for f in rel["filas"]}
        self.assertTrue({"pedidos.criados", "pagamentos.webhook",
                         "emails.envio", "notificacoes.push",
                         "auditoria.eventos", "relatorios.geracao"} <= nomes)
        self.assertGreaterEqual(rel["resumo"]["arquivos_lidos"], 5)
        self.assertIn("C01", {a["codigo"] for a in rel["achados"]})

    def test_scan_inexistente(self):
        with self.assertRaises(FileNotFoundError):
            escanear("/caminho/que/nao/existe-ara442")

    def test_scan_pasta_temporaria_com_erro(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "boa.json").write_text(
                '{"filas":[{"nome":"a","dlq":"a.dlq"}]}', "utf-8")
            Path(pasta, "ruim.json").write_text("{quebrado", "utf-8")
            rel = escanear(pasta)
            self.assertEqual(rel["resumo"]["filas"], 1)
            self.assertEqual(len(rel["erros"]), 1)

    def test_grafico_byte_a_byte(self):
        gravado = (RAIZ / "assets" / "grafico.svg").read_text("utf-8")
        self.assertEqual(gerar_svg(), gravado)
        self.assertIn("pagamentos.webhook", gravado)
        self.assertIn("DEVOLVIDA", gravado)


class TestWeb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import threading
        from http.server import ThreadingHTTPServer
        from web import Manipulador
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manipulador)
        cls.porta = cls.servidor.server_address[1]
        cls.fio = threading.Thread(target=cls.servidor.serve_forever,
                                   daemon=True)
        cls.fio.start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def _pedir(self, metodo, rota, corpo=None):
        import http.client
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta,
                                             timeout=5)
        dados = json.dumps(corpo) if corpo is not None else None
        conexao.request(metodo, rota, body=dados,
                        headers={"Content-Type": "application/json"})
        resposta = conexao.getresponse()
        bruto = resposta.read().decode("utf-8")
        conexao.close()
        return resposta.status, bruto

    def test_pagina_e_demo_e_saude(self):
        status, corpo = self._pedir("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Guichês numerados", corpo)
        self.assertIn("Correspondência retida", corpo)
        status, corpo = self._pedir("GET", "/api/demo")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(corpo)["resumo"]["achados"], 18)
        status, corpo = self._pedir("GET", "/api/saude")
        self.assertTrue(json.loads(corpo)["ok"])

    def test_scan_post_e_erros(self):
        status, corpo = self._pedir(
            "POST", "/api/scan",
            {"conteudo": '{"filas":[{"nome":"a"}]}', "nome": "x.json"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(corpo)["resumo"]["sem_dlq"], 1)
        self.assertEqual(self._pedir("POST", "/api/scan", {})[0], 400)
        self.assertEqual(self._pedir(
            "POST", "/api/scan", {"caminho": "/nao/existe-442"})[0], 400)
        self.assertEqual(self._pedir("GET", "/nada")[0], 404)
        self.assertEqual(self._pedir("GET", "/api/scan")[0], 405)
        self.assertEqual(self._pedir("POST", "/api/demo", {})[0], 405)
        self.assertEqual(self._pedir("PUT", "/api/scan", {})[0], 405)


if __name__ == "__main__":
    unittest.main()
