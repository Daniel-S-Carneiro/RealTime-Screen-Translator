"""A gravação das sessões do modo automático e o resumo delas (29/11/2026).

Tudo vai para uma pasta temporária, e o relógio das sessões simuladas é falso. Nenhum
teste captura a tela, roda o OCR ou chama um serviço de tradução.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import gravador_auto as G
import modo_automatico as M
from benchmark import benchmark as B
from benchmark import resumo_auto as R
from tests.test_modo_automatico import PASSO, caixa, pulso


class ComPasta(unittest.TestCase):
    """Uma pasta temporária por teste; os gravadores abertos são fechados no fim."""

    def setUp(self):
        self.temporaria = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(self.temporaria.cleanup)
        # Com acento, como pode ser a pasta de um usuário
        self.base = Path(self.temporaria.name) / "sessões"

    def abrir(self):
        """Uma sessão nova, fechada antes de a pasta ser apagada."""
        gravador = G.GravadorAuto(self.base, {"motor": "offline"})
        self.addCleanup(gravador.fechar)
        return gravador

    def gravar(self, telas, ocupadas=()):
        """Grava as telas, uma a cada PASSO, e devolve a pasta da sessão fechada."""
        gravador = self.abrir()
        for i, tela in enumerate(telas):
            gravador.captura(tela, gravador.inicio + i * PASSO, i in ocupadas)
        gravador.fechar()
        return gravador.pasta


class TestGravador(ComPasta):
    """O que vai para o disco e volta."""

    def test_capturas_voltam_iguais(self):
        """Pedaço, tela igual, tela nova e área de outro tamanho: tudo volta sem perda."""
        ruido = np.random.default_rng(3).integers(0, 255, (90, 200, 3), dtype=np.uint8)
        telas = [
            caixa(["Come back"]), caixa(["Come back tomorrow"]), caixa(["Come back tomorrow"]),
            caixa(["Come back tomorrow"], seta=200), caixa(["Welcome to the Inn!"]), ruido,
        ]
        pasta = self.gravar(telas, ocupadas={1, 2})
        capturas = list(G.ler_capturas(pasta))
        self.assertEqual(len(capturas), len(telas))
        for i, (captura, tela) in enumerate(zip(capturas, telas)):
            with self.subTest(captura=i):
                self.assertTrue(np.array_equal(captura.imagem, tela))
                self.assertAlmostEqual(captura.t, i * PASSO, places=2)
                self.assertEqual(captura.ocupada, i in (1, 2))

    def test_so_o_que_mudou_vai_para_o_disco(self):
        """A captura igual não gera arquivo, e a seta gera um pedaço bem pequeno."""
        pasta = self.gravar([caixa(["Come back"])] * 5 + [caixa(["Come back"], seta=200)])
        quadros = sorted((pasta / G.PASTA_QUADROS).iterdir())
        self.assertEqual(len(quadros), 2)
        self.assertLess(quadros[1].stat().st_size, quadros[0].stat().st_size / 10)

    def test_leitura_guarda_print_e_rascunho(self):
        """O par da leitura tem o formato da coleta manual, com os acentos certos."""
        gravador = self.abrir()
        gravador.leitura(7, caixa(["Olá"]), "Olá,\nviajante")
        gravador.fechar()
        pasta = gravador.pasta / G.PASTA_LEITURAS
        self.assertEqual((pasta / "0007.rascunho.txt").read_text("utf-8"), "Olá,\nviajante\n")
        imagem = B.ler_imagem(pasta / "0007.png")
        assert imagem is not None
        self.assertTrue(np.array_equal(imagem, caixa(["Olá"])))

    def test_comeco_e_fim(self):
        """O registro abre com os dados da sessão e fecha com as contas."""
        eventos = G.ler_eventos(self.gravar([caixa(["A"]), caixa(["B"])]))
        self.assertEqual((eventos[0]["evento"], eventos[0]["motor"]), ("inicio", "offline"))
        self.assertEqual(eventos[-1]["evento"], "fim")
        self.assertEqual((eventos[-1]["quadros"], eventos[-1]["perdidas"]), (2, 0))

    def test_depois_de_fechar_nada_entra(self):
        """Uma resposta que chega depois do fim é ignorada, e fechar de novo não trava."""
        gravador = self.abrir()
        gravador.fechar()
        gravador.anotar("traducao", texto="tarde")
        gravador.captura(caixa(["A"]), gravador.inicio, False)
        gravador.fechar()
        self.assertEqual([e["evento"] for e in G.ler_eventos(gravador.pasta)], ["inicio", "fim"])

    def test_limite_de_espaco(self):
        """No limite, as imagens param, o aviso sai uma vez só e o registro continua."""
        with mock.patch.object(G, "LIMITE_BYTES", 1), mock.patch("builtins.print"):
            gravador = self.abrir()
            for i in range(3):
                gravador.captura(caixa([str(i)]), gravador.inicio + i * PASSO, False)
            gravador.leitura(1, caixa(["A"]), "A")
            gravador.anotar("mostrada", leitura=1)
            gravador.fechar()
        nomes = [e["evento"] for e in G.ler_eventos(gravador.pasta)]
        self.assertEqual(nomes, ["inicio", "limite", "mostrada", "fim"])
        self.assertEqual(list(G.ler_capturas(gravador.pasta)), [])

    def test_fila_cheia_perde_a_captura_e_avisa(self):
        """Com o disco lento, a captura é perdida e marcada, e as outras continuam certas."""
        gravador = self.abrir()
        gravador.captura(caixa(["A"]), gravador.inicio, False)
        with mock.patch.object(G, "MAXIMO_NA_FILA", 0):
            gravador.captura(caixa(["B"]), gravador.inicio + PASSO, True)
        gravador.captura(caixa(["C"]), gravador.inicio + 2 * PASSO, False)
        gravador.fechar()
        eventos = G.ler_eventos(gravador.pasta)
        self.assertEqual([e.get("perdida", False) for e in eventos if e["evento"] == "captura"],
                         [False, True, False])
        self.assertEqual(eventos[-1]["perdidas"], 1)
        imagens = [captura.imagem for captura in G.ler_capturas(gravador.pasta)]
        self.assertTrue(np.array_equal(imagens[1], caixa(["C"])))

    def test_erro_encerra_so_a_gravacao(self):
        """Um erro na gravação não sobe para o app, e nada mais entra na fila."""
        with mock.patch.object(G, "_png", side_effect=OSError("disco cheio")), \
                mock.patch("builtins.print") as aviso:
            gravador = self.abrir()
            gravador.captura(caixa(["A"]), gravador.inicio, False)
            gravador.fechar()
        self.assertIn("disco cheio", aviso.call_args.args[0])
        gravador.captura(caixa(["B"]), gravador.inicio, False)
        gravador.fechar()

    def test_duas_sessoes_no_mesmo_segundo(self):
        """Cada sessão tem a sua pasta, mesmo com a mesma hora no nome."""
        criar = G.GravadorAuto._criar_pasta  # pylint: disable=protected-access
        self.assertNotEqual(criar(self.base, "2026-11-29_101010"),
                            criar(self.base, "2026-11-29_101010"))

    def test_linha_cortada(self):
        """Se o app cair no meio de uma linha, as anteriores continuam valendo."""
        pasta = self.gravar([caixa(["A"])])
        with open(pasta / G.REGISTRO, "a", encoding="utf-8") as registro:
            registro.write('{"t": 9, "even')
        self.assertEqual(G.ler_eventos(pasta)[-1]["evento"], "fim")

    def test_o_benchmark_nao_pega_as_sessoes(self):
        """As imagens de _auto não entram nas medidas, nem como pendentes."""
        gravador = G.GravadorAuto(self.base / "_auto", {})
        self.addCleanup(gravador.fechar)
        gravador.captura(caixa(["A"]), gravador.inicio, False)
        gravador.leitura(1, caixa(["A"]), "A")
        gravador.fechar()
        (gravador.pasta / G.PASTA_LEITURAS / "0001.txt").write_text("A", encoding="utf-8")
        with mock.patch.object(B, "PASTA_DATASET", self.base):
            self.assertEqual(B.carregar_dataset(), ([], []))


class SessaoSimulada:  # pylint: disable=too-many-instance-attributes
    """O laço do overlay com um relógio falso: captura, detector, OCR e tradução."""

    OCR_S = 0.6
    TRADUCAO_S = 1.5

    def __init__(self, base):
        self.relogio = 1000.0
        self.troca = mock.patch.object(G.time, "monotonic", side_effect=lambda: self.relogio)
        self.troca.start()
        # No app são 4 capturas por segundo; aqui, todas de uma vez, e a fila de verdade
        # perderia parte delas
        self.fila = mock.patch.object(G, "MAXIMO_NA_FILA", 10_000)
        self.fila.start()
        self.gravador = G.GravadorAuto(base, {"motor": "offline"})
        self.vigia = M.Vigia()
        self.agenda = []  # (quando, o que fazer)
        self.ocupada = False
        self.numero = 0
        self.ultimo = None

    def rodar(self, telas):
        """telas: (imagem, o texto que o OCR leria), uma a cada PASSO. Devolve a pasta."""
        comeco = self.relogio
        for i, (imagem, texto) in enumerate(telas):
            self.avancar(comeco + i * PASSO)
            self.gravador.captura(imagem, self.relogio, self.ocupada)
            if not self.ocupada and self.vigia.observar(imagem, self.relogio):
                self.ler(texto)
        self.avancar(self.relogio + 10)
        self.gravador.fechar()
        self.fila.stop()
        self.troca.stop()
        return self.gravador.pasta

    def avancar(self, ate):
        """Faz o que estava marcado até esta hora, na ordem, e acerta o relógio."""
        while self.agenda and min(self.agenda)[0] <= ate:
            tarefa = min(self.agenda)
            self.agenda.remove(tarefa)
            self.relogio = tarefa[0]
            getattr(self, tarefa[1])(*tarefa[2:])
        self.relogio = ate

    def ler(self, texto):
        """O começo de uma leitura, como no _iniciar_leitura."""
        self.numero += 1
        self.ocupada = True
        self.gravador.anotar("leitura", leitura=self.numero, automatica=True,
                             captada_em=self.gravador.segundos(self.relogio),
                             motivo=self.vigia.motivo, esperou=round(self.vigia.esperou, 3))
        self.agenda.append((self.relogio + self.OCR_S, "fim_do_ocr", self.numero, texto))

    def fim_do_ocr(self, numero, texto):
        """O OCR terminou: libera a próxima leitura e, se o texto é novo, traduz."""
        novo = bool(texto) and texto != self.ultimo
        self.ultimo = texto or self.ultimo
        self.gravador.anotar("ocr", leitura=numero, segundos=self.OCR_S, texto=texto, novo=novo)
        self.ocupada = False
        self.vigia.registrar_resultado(novo)
        if novo:
            self.agenda.append((self.relogio + self.TRADUCAO_S, "fim_da_traducao", numero))

    def fim_da_traducao(self, numero):
        """A tradução chegou e foi para a tela."""
        self.gravador.anotar("traducao", leitura=numero, segundos=self.TRADUCAO_S,
                             motor="offline", texto="...")
        self.gravador.anotar("mostrada", leitura=numero)


class TestResumo(ComPasta):
    """Os tempos de cada leitura e o detector repetido nas imagens gravadas."""

    def analisar(self, telas):
        """Simula a sessão e devolve a análise dela."""
        return R.analisar(SessaoSimulada(self.base).rodar(telas))

    def test_tempos_de_uma_fala(self):
        """Parada na 5ª captura: notar = 2 capturas; total = notar + OCR + tradução."""
        primeira, segunda = caixa(["Come back"]), caixa(["Welcome to the Inn!"])
        analise = self.analisar([(primeira, "A")] * 4 + [(segunda, "B")] * 12)
        linha = analise.linhas[-1]
        self.assertEqual((linha.texto, linha.motivo, linha.situacao), ("B", "parou", "mostrada"))
        notar = M.CAPTURAS_PARADAS * PASSO
        self.assertAlmostEqual(linha.notar, notar, places=2)
        self.assertAlmostEqual(
            linha.total or 0, notar + SessaoSimulada.OCR_S + SessaoSimulada.TRADUCAO_S, places=2
        )

    def test_fala_que_chega_durante_o_ocr(self):
        """A fala apareceu com o OCR ocupado: a espera começa quando ela apareceu."""
        primeira, segunda = caixa(["Come back"]), caixa(["Welcome to the Inn!"])
        # A 1ª captura já é lida, e o OCR dela ocupa as capturas 1 e 2
        analise = self.analisar([(primeira, "A")] + [(segunda, "B")] * 12)
        linha = analise.linhas[-1]
        self.assertEqual(linha.texto, "B")
        self.assertAlmostEqual(linha.notar, linha.lida - PASSO, places=2)

    def test_detector_repetido_le_nas_mesmas_capturas(self):
        """Letra por letra, seta pulsando e OCR ocupado: a gravação basta para repetir tudo."""
        telas = []
        for frase in ("Come back tomorrow, traveler.", "Welcome to the Inn! Rooms cost 10."):
            telas += [(caixa([frase[:n]]), frase[:n]) for n in range(0, len(frase), 4)]
            telas += [(caixa([frase], seta=pulso(i)), frase) for i in range(16)]
        analise = self.analisar(telas)
        self.assertEqual(analise.perdidas, 0)
        self.assertGreaterEqual(len(analise.ao_vivo), 3)
        self.assertEqual(analise.repetidas, analise.ao_vivo)

    def test_relatorio(self):
        """O texto tem a linha da fala, as medianas e a conta do detector repetido."""
        pasta = SessaoSimulada(self.base).rodar([(caixa(["Come back"]), "Come\nback")] * 12)
        texto = R.relatorio(pasta)
        self.assertIn("Come | back", texto)
        self.assertIn("total: mediana", texto)
        self.assertIn("1 nas mesmas capturas das 1 ao vivo", texto)
        self.assertNotIn("Atenção", texto)

    def test_relatorio_avisa_das_perdidas(self):
        """Com capturas perdidas, o resumo diz que a comparação não é completa."""
        gravador = self.abrir()
        with mock.patch.object(G, "MAXIMO_NA_FILA", 0):
            gravador.captura(caixa(["A"]), gravador.inicio, False)
        gravador.fechar()
        self.assertIn("Atenção", R.relatorio(gravador.pasta))


if __name__ == "__main__":
    unittest.main()
