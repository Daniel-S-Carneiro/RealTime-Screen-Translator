"""O cache das traduções em disco (04/12/2026).

Cada teste usa um arquivo numa pasta temporária: nenhum toca no cache, no config.json nem
nas preferências de verdade, e nenhum chama um serviço de tradução (o motor é falso).
"""

import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import cache_traducoes as C
import interface_config as I
import motores_traducao as MT
import preferencias as P
import tradutor_engine as E

RAIZ = Path(__file__).resolve().parents[1]
CHAVE = ("azure", "en", "pt", "Start")


class BaseCache(unittest.TestCase):
    """Uma pasta temporária e os caches abertos nela, fechados no fim de cada teste."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(self.pasta.cleanup)
        self.arquivo = Path(self.pasta.name) / "cache" / "traducoes.sqlite3"
        self.pedidos = []
        trava = mock.patch.object(E.uso_motores, "trava_ligada", return_value=False)
        trava.start()
        self.addCleanup(trava.stop)

    def abrir(self, **opcoes) -> C.CacheTraducoes:
        """Um cache no arquivo temporário; o SQLite precisa estar fechado para a pasta sair."""
        cache = C.CacheTraducoes(self.arquivo, **opcoes)
        self.addCleanup(cache.fechar)
        return cache

    def traduzir(self, motor, texto, *_):
        """Um motor falso: "pt:" na frente de cada linha; a Azure falha se pedido."""
        self.pedidos.append((motor, texto))
        if motor == "azure" and "falha" in texto:
            raise MT.ErroMotor("falhou")
        return "\n".join(f"pt:{linha}" for linha in texto.split("\n"))

    def rodar(self, tradutor, texto):
        """Traduz com o motor falso e espera a gravação no disco."""
        with mock.patch.object(E, "traduzir_com", side_effect=self.traduzir):
            resultado = tradutor.traduzir_texto(texto)
        if tradutor.cache is not None:
            self.assertTrue(tradutor.cache.esperar_gravacao())
        return resultado

    def linhas_no_arquivo(self) -> int:
        """Conta as linhas abrindo o arquivo por fora, como outro programa faria."""
        conexao = sqlite3.connect(self.arquivo)
        try:
            return conexao.execute("SELECT COUNT(*) FROM traducoes").fetchone()[0]
        finally:
            conexao.close()


class TestCacheEmDisco(BaseCache):
    """O cache sozinho: a chave, o limite, a versão e os arquivos com problema."""

    def test_onde_fica(self):
        """No LOCALAPPDATA, fora do repositório (o arquivo tem texto de jogos de terceiros)."""
        local = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        self.assertEqual(C.ARQUIVO_CACHE,
                         local / "RealTimeScreenTranslator" / "cache" / "traducoes.sqlite3")
        self.assertNotIn(RAIZ, C.ARQUIVO_CACHE.parents)

    def test_continua_depois_de_fechar(self):
        """O que foi guardado volta igual num cache aberto de novo."""
        cache = self.abrir()
        cache.guardar({CHAVE: "Iniciar"})
        cache.fechar()
        self.assertFalse(cache.ligado)
        self.assertEqual(self.abrir().consultar(CHAVE), "Iniciar")

    def test_a_chave_tem_motor_linguas_e_texto(self):
        """Outro motor, outra língua ou outra caixa de letra não aproveitam a tradução."""
        cache = self.abrir()
        cache.guardar({CHAVE: "Iniciar"})
        self.assertTrue(cache.esperar_gravacao())
        for outra in (("deepl", "en", "pt", "Start"), ("azure", "es", "pt", "Start"),
                      ("azure", "en", "es", "Start"), ("azure", "en", "pt", "START")):
            with self.subTest(chave=outra):
                self.assertIsNone(cache.consultar(outra))
        self.assertEqual(cache.consultar(CHAVE), "Iniciar")

    def test_a_gravacao_fica_para_a_thread(self):
        """O guardar volta na hora; a linha chega ao arquivo depois, na thread do cache."""
        with mock.patch.object(C, "INTERVALO_GRAVACAO", 30):
            cache = self.abrir()
            inicio = time.perf_counter()
            cache.guardar({CHAVE: "Iniciar"})
            self.assertLess(time.perf_counter() - inicio, 0.5)
            self.assertEqual(self.linhas_no_arquivo(), 0)
            self.assertTrue(cache.esperar_gravacao())
        self.assertEqual(self.linhas_no_arquivo(), 1)

    def test_fechar_grava_o_que_falta_sem_esperar_o_intervalo(self):
        """Ao fechar o app, a última linha vai para o disco na hora."""
        with mock.patch.object(C, "INTERVALO_GRAVACAO", 30):
            cache = self.abrir()
            cache.guardar({CHAVE: "Iniciar"})
            inicio = time.perf_counter()
            cache.fechar()
            self.assertLess(time.perf_counter() - inicio, C.ESPERA_AO_FECHAR)
        self.assertEqual(self.linhas_no_arquivo(), 1)

    def test_limite_tira_as_menos_usadas(self):
        """Passando do máximo, sai a linha usada há mais tempo, não a mais antiga."""
        cache = self.abrir(maximo=2)
        a, b, c = (("azure", "en", "pt", texto) for texto in "ABC")
        cache.guardar({a: "a", b: "b"})
        self.assertTrue(cache.esperar_gravacao())
        self.assertEqual(cache.consultar(a), "a")  # o A passa a ser o mais recente
        cache.guardar({c: "c"})
        self.assertTrue(cache.esperar_gravacao())
        self.assertIsNone(cache.consultar(b))
        self.assertEqual((cache.consultar(a), cache.consultar(c)), ("a", "c"))
        self.assertEqual(cache.resumo()[0], 2)

    def test_ordem_de_uso_continua_depois_de_reabrir(self):
        """A ordem de uso não recomeça do zero ao abrir o app de novo."""
        cache = self.abrir(maximo=2)
        a, b, c = (("azure", "en", "pt", texto) for texto in "ABC")
        cache.guardar({a: "a"})
        cache.guardar({b: "b"})
        cache.fechar()
        cache = self.abrir(maximo=2)
        cache.tocar(a)
        cache.guardar({c: "c"})
        self.assertTrue(cache.esperar_gravacao())
        self.assertIsNone(cache.consultar(b))
        self.assertEqual(cache.consultar(a), "a")

    def test_outra_versao_recomeca_vazio(self):
        """Um arquivo de outra versão do formato não é lido: o cache recomeça."""
        cache = self.abrir()
        cache.guardar({CHAVE: "Iniciar"})
        cache.fechar()
        conexao = sqlite3.connect(self.arquivo)
        conexao.execute(f"PRAGMA user_version = {C.VERSAO + 1}")
        conexao.close()
        cache = self.abrir()
        self.assertIsNone(cache.consultar(CHAVE))
        self.assertEqual(cache.resumo()[0], 0)
        conexao = sqlite3.connect(self.arquivo)
        self.assertEqual(conexao.execute("PRAGMA user_version").fetchone()[0], C.VERSAO)
        conexao.close()

    def test_arquivo_corrompido_vai_para_o_lado(self):
        """Um arquivo ilegível vira .corrompido, e o cache recomeça funcionando."""
        self.arquivo.parent.mkdir(parents=True)
        self.arquivo.write_bytes(b"isto nao e um banco SQLite " * 200)
        with mock.patch("builtins.print"):
            cache = self.abrir()
        self.assertTrue(cache.ligado)
        self.assertTrue(self.arquivo.with_name("traducoes.sqlite3.corrompido").exists())
        cache.guardar({CHAVE: "Iniciar"})
        self.assertTrue(cache.esperar_gravacao())
        self.assertEqual(cache.consultar(CHAVE), "Iniciar")

    def test_sem_conseguir_abrir_fica_desligado(self):
        """Sem poder criar a pasta, o cache fica desligado, sem erro."""
        bloqueio = Path(self.pasta.name) / "cache"
        bloqueio.write_text("um arquivo no lugar da pasta", encoding="utf-8")
        with mock.patch("builtins.print"):
            cache = self.abrir()
        self.assertFalse(cache.ligado)
        cache.guardar({CHAVE: "Iniciar"})
        self.assertIsNone(cache.consultar(CHAVE))

    def test_desligado_nao_toca_no_disco(self):
        """Desligado nas configurações, o cache nem cria a pasta."""
        cache = self.abrir(ligado=False)
        cache.guardar({CHAVE: "Iniciar"})
        self.assertIsNone(cache.consultar(CHAVE))
        self.assertEqual(cache.resumo(), (None, 0))
        self.assertFalse(self.arquivo.parent.exists())

    def test_desligar_e_ligar(self):
        """Desligar grava o que falta e para de ler; ao ligar, as traduções voltam."""
        cache = self.abrir()
        cache.guardar({CHAVE: "Iniciar"})
        cache.ligar(False)
        self.assertIsNone(cache.consultar(CHAVE))
        self.assertIsNone(cache.resumo()[0])
        self.assertGreater(cache.resumo()[1], 0)
        cache.ligar(True)
        self.assertEqual(cache.consultar(CHAVE), "Iniciar")
        self.assertEqual(cache.resumo()[0], 1)

    def test_apagar_tira_o_texto_do_disco(self):
        """Depois do Apagar, o texto não fica nem nas páginas livres do arquivo."""
        cache = self.abrir()
        cache.guardar({("azure", "en", "pt", f"Segredo do jogo {i}"): f"Segredo traduzido {i}"
                       for i in range(300)})
        self.assertTrue(cache.esperar_gravacao())
        self.assertTrue(cache.apagar())
        self.assertEqual(cache.resumo()[0], 0)
        self.assertIsNone(cache.consultar(("azure", "en", "pt", "Segredo do jogo 1")))
        conteudo = b"".join(arquivo.read_bytes() for arquivo in cache.arquivos_no_disco())
        self.assertNotIn(b"Segredo", conteudo)
        cache.guardar({CHAVE: "Iniciar"})  # e o cache continua funcionando
        self.assertTrue(cache.esperar_gravacao())
        self.assertEqual(cache.consultar(CHAVE), "Iniciar")

    def test_apagar_desligado_remove_os_arquivos(self):
        """Com o cache desligado, o Apagar remove os arquivos que sobraram."""
        cache = self.abrir()
        cache.guardar({CHAVE: "Iniciar"})
        cache.fechar()
        self.assertTrue(self.arquivo.exists())
        cache = self.abrir(ligado=False)
        self.assertTrue(cache.apagar())
        self.assertEqual(cache.arquivos_no_disco(), [])


class TestTradutorComCache(BaseCache):
    """O MotorTradutor com o cache: a memória continua depois de fechar o app."""

    def test_continua_depois_de_fechar_o_app(self):
        """Um tradutor novo, com o mesmo arquivo, não pede de novo o que já foi traduzido."""
        cache = self.abrir()
        primeiro = E.MotorTradutor(motor="offline", cache=cache)
        self.assertEqual(self.rodar(primeiro, "Start\nOptions"), "pt:Start\npt:Options")
        cache.fechar()
        segundo = E.MotorTradutor(motor="offline", cache=self.abrir())
        self.assertEqual(self.rodar(segundo, "Options\nStart\nQuit"),
                         "pt:Options\npt:Start\npt:Quit")
        self.assertEqual(self.pedidos, [("offline", "Start\nOptions"), ("offline", "Quit")])

    def test_reserva_fica_com_o_nome_dela(self):
        """A tradução do Argos no lugar da Azure fica como do Argos, nunca como da Azure."""
        cache = self.abrir()
        tradutor = E.MotorTradutor(motor="azure", credenciais={"azure": {"chave": "a"}},
                                   cache=cache)
        with mock.patch("builtins.print"):
            self.assertEqual(self.rodar(tradutor, "falha"), "[Offline] pt:falha")
            self.assertEqual(self.rodar(tradutor, "falha"), "[Offline] pt:falha")
        self.assertEqual([m for m, _ in self.pedidos], ["azure", "offline", "azure", "offline"])
        self.assertIsNone(cache.consultar(("azure", "en", "pt", "falha")))
        self.assertEqual(cache.consultar(("offline", "en", "pt", "falha")), "pt:falha")
        offline = E.MotorTradutor(motor="offline", cache=cache)
        self.assertEqual(self.rodar(offline, "falha"), "pt:falha")
        self.assertEqual(len(self.pedidos), 4)

    def test_linguas_trocadas_no_meio_do_pedido(self):
        """Salvar outra língua durante o pedido não grava a tradução na língua nova."""
        cache = self.abrir()
        tradutor = E.MotorTradutor(motor="offline", cache=cache)

        def traduzir_e_trocar(motor, texto, *resto):
            tradutor.destino = "es"
            return self.traduzir(motor, texto, *resto)

        with mock.patch.object(E, "traduzir_com", side_effect=traduzir_e_trocar):
            self.assertEqual(tradutor.traduzir_texto("Start"), "pt:Start")
        self.assertEqual(self.pedidos, [("offline", "Start")])
        self.assertTrue(cache.esperar_gravacao())
        self.assertEqual(cache.consultar(("offline", "en", "pt", "Start")), "pt:Start")
        self.assertIsNone(cache.consultar(("offline", "en", "es", "Start")))

    def test_guarda_sem_o_ponto_a_mais(self):
        """O disco guarda a tradução já corrigida, como a memória."""
        cache = self.abrir()
        tradutor = E.MotorTradutor(motor="offline", cache=cache)
        with mock.patch.object(E, "traduzir_com", return_value="Sayori."):
            tradutor.traduzir_texto("Sayori")
        self.assertTrue(cache.esperar_gravacao())
        self.assertEqual(cache.consultar(("offline", "en", "pt", "Sayori")), "Sayori")

    def test_apagar_memoria_esquece_tudo(self):
        """O botão Apagar esquece a memória e o disco: a linha é pedida de novo."""
        tradutor = E.MotorTradutor(motor="offline", cache=self.abrir())
        self.rodar(tradutor, "Start")
        self.assertTrue(tradutor.apagar_memoria())
        self.rodar(tradutor, "Start")
        self.assertEqual(len(self.pedidos), 2)
        self.assertEqual(tradutor.resumo_do_disco(), (1, mock.ANY))

    def test_sem_cache_e_como_antes(self):
        """Sem cache (os outros testes e quem desliga), a memória da sessão continua."""
        tradutor = E.MotorTradutor(motor="offline")
        self.rodar(tradutor, "Start")
        self.rodar(tradutor, "Start")
        self.assertEqual(len(self.pedidos), 1)
        self.assertIsNone(tradutor.resumo_do_disco())
        self.assertTrue(tradutor.apagar_memoria())
        self.rodar(tradutor, "Start")
        self.assertEqual(len(self.pedidos), 2)


class TestPreferenciaDoCache(unittest.TestCase):
    """A caixa "Guardar as traduções no disco" no preferencias.json."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(self.pasta.cleanup)
        self.arquivo = Path(self.pasta.name) / "preferencias.json"
        troca = mock.patch.object(P, "ARQUIVO_PREFERENCIAS", self.arquivo)
        troca.start()
        self.addCleanup(troca.stop)

    def test_ligado_por_padrao(self):
        """Na primeira execução, as traduções ficam guardadas no disco."""
        self.assertTrue(P.carregar()["cache_em_disco"])

    def test_cada_secao_salva_so_as_suas(self):
        """Salvar os atalhos não apaga a caixa do cache, e o contrário também."""
        P.salvar({"cache_em_disco": False})
        prefs = P.carregar()
        self.assertFalse(prefs["cache_em_disco"])
        self.assertEqual(prefs["atalhos"], P.PADRAO["atalhos"])
        P.salvar({"atalhos": {**P.PADRAO["atalhos"], "limpar": ""}, "fora_da_captura": False})
        prefs = P.carregar()
        self.assertFalse(prefs["cache_em_disco"])
        self.assertEqual(prefs["atalhos"]["limpar"], "")

    def test_tipo_errado_vale_o_padrao(self):
        """Um valor que não é sim ou não é ignorado."""
        self.arquivo.write_text(json.dumps({"cache_em_disco": "não"}), encoding="utf-8")
        self.assertTrue(P.carregar()["cache_em_disco"])


class TestTextoDaTela(unittest.TestCase):
    """A frase da seção "Memória de traduções" nas configurações."""

    def test_frases(self):
        """Ligado, desligado com e sem arquivo de antes, e sem cache nenhum."""
        self.assertEqual(I.texto_da_memoria(None), "")
        self.assertEqual(
            I.texto_da_memoria((12345, 2_480_000)),
            "Guardadas neste PC: 12.345 linhas (2,5 MB), de no máximo 100.000. As menos "
            "usadas saem primeiro.",
        )
        self.assertIn("(1 KB)", I.texto_da_memoria((0, 300)))
        self.assertNotIn("Ainda há", I.texto_da_memoria((None, 0)))
        self.assertIn("Ainda há 3,0 MB guardados de antes", I.texto_da_memoria((None, 3_000_000)))


if __name__ == "__main__":
    unittest.main()
