"""O Hy-MT2 no app: download, pacote, servidor local e tradução (30/11/2026).

Nada vem da internet, e o modelo de verdade não é usado. Os arquivos são pequenos e vêm de
um servidor local; o llama-server é um programa falso em Python, aberto como um processo
de verdade. As pastas são temporárias e têm acento e espaço no nome, como as de um usuário.
"""

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import psutil

import baixador as B
import motores_traducao as M
import pacote_hymt2 as P
import servidor_hymt2 as S
import tradutor_engine as E
import tradutor_hymt2 as T
from interface_config import TODOS_IDIOMAS
from secao_hymt2 import texto_do_progresso

PROJETO = Path(__file__).resolve().parents[1]
# Os de verdade, antes de os testes os trocarem pelos falsos
DE_VERDADE = (P.MODELO, P.LLAMA)


def nada(*_):
    """Um aviso de progresso que não faz nada."""


@contextmanager
def servindo(tratador):
    """Um servidor HTTP local com este tratador; dá o endereço dele."""
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), tratador)
    # Confere a cada 10 ms se deve parar; o padrão, 0,5 s, atrasaria cada teste
    thread = threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_address[1]}"
    finally:
        servidor.shutdown()
        servidor.server_close()


class Arquivos(BaseHTTPRequestHandler):
    """Serve os arquivos do dicionário, com as falhas que cada teste pede."""

    conteudos: dict = {}
    pedidos: list = []
    aceita_continuar = True
    corta_em = 0  # fecha a conexão depois deste tanto de bytes

    def do_GET(self):  # pylint: disable=invalid-name
        """Responde com o arquivo, inteiro ou do ponto pedido em diante."""
        tipo = type(self)
        pedido = self.headers.get("Range", "")
        tipo.pedidos.append(pedido)
        conteudo = tipo.conteudos.get(self.path.strip("/"))
        if conteudo is None:
            self.send_error(404)
            return
        comeco = int(pedido[6:-1]) if pedido and tipo.aceita_continuar else 0
        self.send_response(206 if comeco else 200)
        if comeco:
            self.send_header("Content-Range",
                             f"bytes {comeco}-{len(conteudo) - 1}/{len(conteudo)}")
        self.send_header("Content-Length", str(len(conteudo) - comeco))
        self.end_headers()
        self.wfile.write(conteudo[comeco:tipo.corta_em or None])

    def log_message(self, format, *args):  # pylint: disable=redefined-builtin
        """Sem registro na tela dos testes."""


class ComArquivos(unittest.TestCase):
    """Uma pasta temporária e o servidor de arquivos."""

    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "Usuário José" / "hymt2"
        Arquivos.conteudos, Arquivos.pedidos = {}, []
        Arquivos.aceita_continuar, Arquivos.corta_em = True, 0
        contexto = servindo(Arquivos)
        self.endereco = contexto.__enter__()  # pylint: disable=unnecessary-dunder-call
        self.addCleanup(contexto.__exit__, None, None, None)
        self.cancelar = threading.Event()

    def publicar(self, nome, conteudo):
        """Põe o arquivo no servidor e devolve o Arquivo certo dele."""
        Arquivos.conteudos[nome] = conteudo
        return B.Arquivo(nome, f"{self.endereco}/{nome}", len(conteudo),
                         hashlib.sha256(conteudo).hexdigest())

    def baixar(self, arquivo, avisar=nada):
        """Baixa para a pasta temporária."""
        return B.baixar(arquivo, self.pasta, avisar, self.cancelar)


class TestBaixador(ComArquivos):
    """O download de um arquivo grande."""

    def setUp(self):
        super().setUp()
        self.conteudo = os.urandom(2 * B.BLOCO + 12345)
        self.arquivo = self.publicar("modelo.gguf", self.conteudo)
        self.parte = self.pasta / "modelo.gguf.parte"

    def test_baixa_e_confere(self):
        """O arquivo chega igual, a parte some e o progresso vai até o fim."""
        avisos = []
        destino = self.baixar(self.arquivo, lambda *aviso: avisos.append(aviso))
        self.assertEqual(destino.read_bytes(), self.conteudo)
        self.assertFalse(self.parte.exists())
        self.assertIn(("Baixando modelo.gguf", len(self.conteudo), len(self.conteudo)), avisos)

    def test_se_ja_esta_certo_nao_baixa(self):
        """Um arquivo que já está na pasta só é conferido."""
        self.baixar(self.arquivo)
        self.baixar(self.arquivo)
        self.assertEqual(len(Arquivos.pedidos), 1)

    def test_continua_de_onde_parou(self):
        """Só o que falta é pedido."""
        self.pasta.mkdir(parents=True)
        self.parte.write_bytes(self.conteudo[:1000])
        self.assertEqual(self.baixar(self.arquivo).read_bytes(), self.conteudo)
        self.assertEqual(Arquivos.pedidos, ["bytes=1000-"])

    def test_servidor_que_nao_continua(self):
        """Se o servidor manda tudo de novo, o arquivo recomeça, sem misturar os pedaços."""
        Arquivos.aceita_continuar = False
        self.pasta.mkdir(parents=True)
        self.parte.write_bytes(b"x" * 1000)
        self.assertEqual(self.baixar(self.arquivo).read_bytes(), self.conteudo)

    def test_conexao_cortada_guarda_e_continua(self):
        """A conexão cai no meio: o que chegou fica, e a próxima tentativa continua dali."""
        Arquivos.corta_em = B.BLOCO + 5000
        with self.assertRaisesRegex(B.ErroDownload, "continua de onde parou"):
            self.baixar(self.arquivo)
        guardado = self.parte.stat().st_size
        self.assertGreaterEqual(guardado, B.BLOCO)
        Arquivos.corta_em = 0
        self.assertEqual(self.baixar(self.arquivo).read_bytes(), self.conteudo)
        self.assertEqual(Arquivos.pedidos[-1], f"bytes={guardado}-")

    def test_conteudo_trocado_e_apagado(self):
        """Um arquivo do tamanho certo, mas diferente, nunca ganha o nome final."""
        Arquivos.conteudos["modelo.gguf"] = os.urandom(len(self.conteudo))
        with self.assertRaisesRegex(B.ErroDownload, "diferente do esperado"):
            self.baixar(self.arquivo)
        self.assertEqual(list(self.pasta.iterdir()), [])

    def test_maior_que_o_esperado_para(self):
        """Um servidor que manda demais não enche o disco."""
        Arquivos.conteudos["modelo.gguf"] = self.conteudo + os.urandom(3 * B.BLOCO)
        with self.assertRaisesRegex(B.ErroDownload, "maior que o esperado"):
            self.baixar(self.arquivo)
        self.assertLessEqual(self.parte.stat().st_size, len(self.conteudo))

    def test_cancelar_guarda_o_que_chegou(self):
        """O cancelamento para no meio e deixa a parte para depois."""
        with self.assertRaises(B.Cancelado):
            self.baixar(self.arquivo, lambda *_: self.cancelar.set())
        self.assertEqual(self.parte.stat().st_size, B.BLOCO)

    def test_endereco_que_nao_existe(self):
        """O erro do site vira uma mensagem pronta."""
        Arquivos.conteudos.clear()
        with self.assertRaisesRegex(B.ErroDownload, "Confira a internet"):
            self.baixar(self.arquivo)


def zip_do_llama(nomes):
    """Um zip com estes nomes; o conteúdo de cada um é o próprio nome."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as pacote:
        for nome in nomes:
            pacote.writestr(nome, nome)
    return memoria.getvalue()


class TestPacote(ComArquivos):
    """Instalar, reconhecer, atualizar e apagar o Hy-MT2."""

    CERTOS = sorted(P.DO_ZIP | {"ggml-cpu-x64.dll", "ggml-cpu-haswell.dll"})

    def setUp(self):
        super().setUp()
        self.preparar(zip_do_llama(
            [*self.CERTOS, "llama-cli.exe", "../fora.dll", "ggml-cpu-/../../fora2.dll"]
        ))

    def preparar(self, conteudo_do_zip, modelo=b"modelo de mentira"):
        """Troca a pasta e os dois arquivos pelos falsos."""
        for nome, valor in (
            ("PASTA", self.pasta),
            ("MODELO", self.publicar("modelo.gguf", modelo)),
            ("LLAMA", self.publicar("llama-b1.zip", conteudo_do_zip)),
        ):
            troca = mock.patch.object(P, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def instalar(self):
        """Instala com os arquivos falsos."""
        P.instalar(nada, self.cancelar)

    def test_instala_so_o_necessario(self):
        """Só os arquivos da lista saem do zip, e nada sai da pasta."""
        self.assertFalse(P.instalado())
        self.instalar()
        self.assertTrue(P.instalado())
        self.assertEqual(sorted(a.name for a in P.pasta_llama().iterdir()), self.CERTOS)
        self.assertEqual(sorted(a.name for a in self.pasta.iterdir()),
                         ["llama-b1", "modelo.gguf", "pronto.json"])
        self.assertEqual(list(self.pasta.parent.parent.rglob("fora*")), [])

    def test_zip_incompleto(self):
        """Se faltar uma DLL, nada fica como pronto."""
        self.preparar(zip_do_llama([n for n in self.CERTOS if n != "llama.dll"]))
        with self.assertRaisesRegex(B.ErroDownload, "arquivos esperados"):
            self.instalar()
        self.assertFalse(P.instalado())

    def test_zip_sem_processador(self):
        """Sem nenhuma DLL de processador, o servidor não abriria."""
        self.preparar(zip_do_llama(sorted(P.DO_ZIP)))
        with self.assertRaisesRegex(B.ErroDownload, "arquivos esperados"):
            self.instalar()

    def test_zip_quebrado(self):
        """Um arquivo que não é zip vira uma mensagem pronta."""
        self.preparar(b"isto nao e um zip")
        with self.assertRaisesRegex(B.ErroDownload, "Não consegui instalar"):
            self.instalar()

    def test_sem_espaco_nem_comeca(self):
        """Sem espaço no disco, nada é baixado, e a mensagem diz quanto falta."""
        with mock.patch.object(P.shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            with self.assertRaisesRegex(B.ErroDownload, r"0,3 GB livres em [A-Z]:"):
                self.instalar()
        self.assertEqual(Arquivos.pedidos, [])

    def test_cancelar_e_continuar(self):
        """Cancelado no meio, não fica pronto; da próxima vez, termina."""
        self.cancelar.set()
        with self.assertRaises(B.Cancelado):
            self.instalar()
        self.assertFalse(P.instalado())
        self.cancelar.clear()
        self.instalar()
        self.assertTrue(P.instalado())

    def test_versao_nova_pede_outro_download(self):
        """Quando o código pede outro modelo, o antigo não vale e sai do disco."""
        self.instalar()
        novo = self.publicar("modelo-novo.gguf", b"outro modelo")
        with mock.patch.object(P, "MODELO", novo):
            self.assertFalse(P.instalado())
            self.instalar()
            self.assertTrue(P.instalado())
            self.assertFalse((self.pasta / "modelo.gguf").exists())

    def test_apagar(self):
        """Apaga tudo, até um download pela metade, e apagar de novo não dá erro."""
        self.instalar()
        (self.pasta / "modelo.gguf.parte").write_bytes(b"x")
        P.apagar()
        self.assertFalse(self.pasta.exists() or P.instalado() or P.tem_algo_no_disco())
        P.apagar()

    def test_os_arquivos_de_verdade(self):
        """Os endereços são os oficiais, com uma versão fixa e o SHA-256 completo."""
        modelo, llama = DE_VERDADE
        self.assertRegex(
            modelo.endereco,
            r"^https://huggingface\.co/tencent/Hy-MT2-1\.8B-GGUF/resolve/[0-9a-f]{40}/")
        self.assertRegex(
            llama.endereco,
            r"^https://github\.com/ggml-org/llama\.cpp/releases/download/b\d+/")
        for arquivo in DE_VERDADE:
            self.assertRegex(arquivo.sha256, r"^[0-9a-f]{64}$")
            self.assertTrue(arquivo.endereco.endswith("/" + arquivo.nome))


# Um llama-server falso: demora para ficar pronto e exige a senha do ambiente
SERVIDOR_FALSO = '''
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer

PRONTO_EM = time.time() + float(sys.argv[2])

class Tratador(BaseHTTPRequestHandler):
    def responder(self, codigo, dados):
        corpo = json.dumps(dados).encode()
        self.send_response(codigo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        self.responder(200 if time.time() >= PRONTO_EM else 503, {})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        certa = self.headers.get("Authorization") == "Bearer " + os.environ["LLAMA_API_KEY"]
        self.responder(200 if certa else 401, {})

    def log_message(self, *_):
        pass

class Servidor(HTTPServer):
    allow_reuse_address = False

Servidor(("127.0.0.1", int(sys.argv[1])), Tratador).serve_forever()
'''


class TestServidor(unittest.TestCase):
    """O processo do servidor: quando abre, quando fecha e o que acontece se algo falha."""

    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)
        self.programa = self.pasta / "falso.py"
        self.programa.write_text(SERVIDOR_FALSO, encoding="utf-8")
        self.demora = "0.2"
        for alvo, nome, valor in (
            (S, "_comando", self.comando),
            (S.pacote_hymt2, "instalado", lambda: True),
            (S.pacote_hymt2, "pasta_llama", lambda: self.pasta),
        ):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)
        self.servidor = S.Servidor()
        self.addCleanup(self.servidor.encerrar)

    def comando(self, porta):
        """O programa falso no lugar do llama-server."""
        return [sys.executable, str(self.programa), str(porta), self.demora]

    def ate(self, condicao, segundos=5.0):
        """Espera a condição valer; devolve se valeu."""
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            if condicao():
                return True
            time.sleep(0.02)
        return False

    def test_uso_avulso_abre_e_fecha(self):
        """Sem ser o motor escolhido, o servidor só fica aberto durante o uso."""
        with self.servidor.usar() as acesso:
            self.assertTrue(self.servidor.aberto())
            with S.nova_sessao() as sessao:
                url = f"{acesso.endereco}/v1/chat/completions"
                sem_senha = sessao.post(url, json={}, timeout=5)
                com_senha = sessao.post(url, json={}, timeout=5,
                                        headers={"Authorization": f"Bearer {acesso.senha}"})
            self.assertEqual((sem_senha.status_code, com_senha.status_code), (401, 200))
        self.assertFalse(self.servidor.aberto())

    def test_motor_escolhido_fica_aberto(self):
        """Como motor escolhido, abre em segundo plano e serve o mesmo processo a todos."""
        self.servidor.manter(True)
        self.assertTrue(self.ate(self.servidor.aberto))
        with self.servidor.usar() as primeiro:
            pass
        with self.servidor.usar() as segundo:
            pass
        self.assertEqual(primeiro, segundo)
        self.assertTrue(self.servidor.aberto())
        self.servidor.manter(False)
        self.assertFalse(self.servidor.aberto())

    def test_trocar_de_motor_espera_a_traducao(self):
        """Com uma tradução em andamento, o servidor só fecha quando ela termina."""
        self.servidor.manter(True)
        with self.servidor.usar():
            self.servidor.manter(False)
            self.assertTrue(self.servidor.aberto())
        self.assertFalse(self.servidor.aberto())

    def test_duas_threads_abrem_um_servidor_so(self):
        """Dois pedidos ao mesmo tempo esperam o mesmo servidor."""
        acessos = []

        def usar():
            with self.servidor.usar() as acesso:
                acessos.append(acesso)
                self.ate(lambda: len(acessos) == 2)

        threads = [threading.Thread(target=usar) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(len(acessos), 2)
        self.assertEqual(acessos[0], acessos[1])

    def test_se_cair_abre_de_novo(self):
        """Depois de o processo morrer, o próximo uso abre outro, com outra senha."""
        self.servidor.manter(True)
        with self.servidor.usar() as antes:
            processo = self.servidor._processo  # pylint: disable=protected-access
            assert processo is not None
            processo.kill()
            processo.wait(5)
        with self.servidor.usar() as depois:
            self.assertNotEqual(antes.senha, depois.senha)

    def test_fechar_enquanto_abre_nao_trava(self):
        """Parar no meio da abertura solta logo quem estava esperando."""
        self.demora = "60"
        erros = []

        def usar():
            try:
                with self.servidor.usar():
                    pass
            except S.ErroServidor as erro:
                erros.append(str(erro))

        thread = threading.Thread(target=usar)
        thread.start()
        self.assertTrue(self.ate(self.servidor.aberto))
        self.servidor.parar()
        thread.join(5)
        self.assertEqual(erros, ["ele foi fechado enquanto abria"])

    def test_depois_de_encerrar_nao_abre(self):
        """Com o app fechando, nenhum pedido atrasado abre o servidor de novo."""
        self.servidor.encerrar()
        with self.assertRaisesRegex(S.ErroServidor, "fechando"), self.servidor.usar():
            pass
        self.assertFalse(self.servidor.aberto())

    def test_programa_que_fecha_ao_abrir(self):
        """O código de saída aparece na mensagem, e a próxima tentativa ainda é possível."""
        with mock.patch.object(S, "_comando",
                               lambda _: [sys.executable, "-c", "import sys; sys.exit(3)"]):
            with self.assertRaisesRegex(S.ErroServidor, "0x3"), self.servidor.usar():
                pass
        with self.servidor.usar():
            pass

    def test_porta_tomada_tenta_outra(self):
        """Se outro programa pegar a porta antes, o servidor abre em outra."""
        with servindo(Arquivos) as ocupado:
            tomada = int(ocupado.rsplit(":", 1)[1])
            portas = iter([tomada, S._porta_livre()])  # pylint: disable=protected-access
            with mock.patch.object(S, "_porta_livre", lambda: next(portas)):
                with self.servidor.usar() as acesso:
                    self.assertNotEqual(acesso.endereco, ocupado)

    def test_nao_baixado(self):
        """Sem o pacote, a mensagem diz onde baixar, e manter não tenta abrir."""
        with mock.patch.object(S.pacote_hymt2, "instalado", lambda: False):
            self.servidor.manter(True)
            with self.assertRaisesRegex(S.ErroServidor, "baixe em"), self.servidor.usar():
                pass

    def test_prioridade_abaixo_do_normal(self):
        """O jogo tem a vez no processador."""
        with self.servidor.usar():
            processo = self.servidor._processo  # pylint: disable=protected-access
            assert processo is not None
            self.assertEqual(psutil.Process(processo.pid).nice(),
                             psutil.BELOW_NORMAL_PRIORITY_CLASS)

    def test_se_o_app_cair_o_servidor_fecha_junto(self):
        """Um app que morre sem fechar nada não deixa o servidor aberto no PC."""
        app = (
            "import os, sys\n"
            "from pathlib import Path\n"
            f"sys.path.insert(0, {str(PROJETO)!r})\n"
            "import servidor_hymt2 as S\n"
            f"S._comando = lambda porta: [sys.executable, {str(self.programa)!r}, "
            "str(porta), '0.1']\n"
            "S.pacote_hymt2.instalado = lambda: True\n"
            f"S.pacote_hymt2.pasta_llama = lambda: Path({str(self.pasta)!r})\n"
            "servidor = S.Servidor()\n"
            "servidor._manter = True\n"
            "with servidor.usar():\n"
            "    print(servidor._processo.pid, flush=True)\n"
            "    sys.stdin.readline()\n"
            "    os._exit(1)\n"
        )
        with subprocess.Popen([sys.executable, "-c", app], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as falso:
            assert falso.stdin is not None and falso.stdout is not None
            pid = int(falso.stdout.readline())
            self.assertTrue(psutil.pid_exists(pid))
            falso.stdin.write("\n")
            falso.stdin.flush()
            falso.wait(10)
        self.assertTrue(self.ate(lambda: not psutil.pid_exists(pid)))


class TestComando(unittest.TestCase):
    """Como o llama-server de verdade seria aberto."""

    def test_protecoes(self):
        """Só este PC, sem página, sem rede, sem outras origens e sem o cache de até 8 GB."""
        comando = S._comando(1234)  # pylint: disable=protected-access
        for opcao in ("--offline", "--no-ui", "--no-cors-credentials", "--log-disable"):
            self.assertIn(opcao, comando)
        for opcao, valor in (("--host", "127.0.0.1"), ("--port", "1234"),
                             ("--cors-origins", "localhost"), ("--cache-ram", "0"),
                             ("-np", "4"), ("-c", "4096")):
            self.assertEqual(comando[comando.index(opcao) + 1], valor)

    def test_senha_so_no_ambiente(self):
        """A senha não vai na linha de comando, e as opções LLAMA_* do PC não valem."""
        with mock.patch.dict(os.environ, {"LLAMA_ARG_HOST": "0.0.0.0", "llama_api_key": "x"}):
            ambiente = S._ambiente("segredo")  # pylint: disable=protected-access
        self.assertEqual([n for n in ambiente if n.upper().startswith("LLAMA_")],
                         ["LLAMA_API_KEY"])
        self.assertEqual(ambiente["LLAMA_API_KEY"], "segredo")
        self.assertNotIn("segredo", " ".join(S._comando(1)))  # pylint: disable=protected-access

    def test_runtime_do_app_instalado(self):
        """No app instalado, a pasta das DLLs entra no fim do PATH, depois das do PC."""
        with mock.patch.object(S.sys, "_MEIPASS", r"C:\App\_internal", create=True):
            caminho = S._ambiente("x")["PATH"]  # pylint: disable=protected-access
        self.assertTrue(caminho.endswith(r"C:\App\_internal"))

    def test_motivos_com_conserto(self):
        """A falta do Visual C++ vem com o endereço, com o código positivo ou negativo."""
        for codigo in (0xC0000135, 0xC0000135 - 2**32):
            self.assertIn("vc_redist", S._motivo(codigo))  # pylint: disable=protected-access

    def test_sem_proxy(self):
        """O texto nunca passa por um proxy configurado no PC."""
        with S.nova_sessao() as sessao:
            self.assertFalse(sessao.trust_env)


class Modelo(BaseHTTPRequestHandler):
    """Responde como o llama-server; o teste escolhe o que vem em cada linha."""

    respostas: dict = {}
    pedidos: list = []

    def do_POST(self):  # pylint: disable=invalid-name
        """Acha a linha no fim da instrução e devolve a resposta dela."""
        pedido = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).pedidos.append((self.headers.get("Authorization"), pedido))
        linha = pedido["messages"][0]["content"].split("\n\n")[-1]
        resposta = type(self).respostas.get(linha, f"pt:{linha}")
        if linha == "devagar":
            time.sleep(0.3)
        codigo, corpo = resposta if isinstance(resposta, tuple) else (200, {
            "choices": [{"message": {"content": resposta}, "finish_reason": "stop"}]})
        dados = json.dumps(corpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, format, *args):  # pylint: disable=redefined-builtin
        """Sem registro na tela dos testes."""


class TestTradutor(unittest.TestCase):
    """Do texto do app aos pedidos, e das respostas à tradução."""

    def setUp(self):
        Modelo.respostas, Modelo.pedidos = {}, []
        contexto = servindo(Modelo)
        endereco = contexto.__enter__()  # pylint: disable=unnecessary-dunder-call
        self.addCleanup(contexto.__exit__, None, None, None)

        @contextmanager
        def usar():
            yield S.Acesso(endereco, "senha-do-teste")

        for alvo, nome, valor in (
            (T.pacote_hymt2, "instalado", lambda: True),
            (T, "SERVIDOR", mock.Mock(usar=usar)),
        ):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def test_uma_linha_por_pedido_na_ordem(self):
        """As linhas vão juntas, mas voltam na ordem, mesmo se a primeira demorar."""
        texto = "devagar\nSecond\n\nThird"
        self.assertEqual(T.traduzir_hymt2(texto, "en", "pt"),
                         "pt:devagar\npt:Second\npt:Third")
        self.assertEqual(len(Modelo.pedidos), 3)

    def test_instrucao_senha_e_parametros(self):
        """O pedido leva a senha, a instrução medida e os parâmetros do README."""
        T.traduzir_hymt2("Hello", "en", "pt")
        autorizacao, pedido = Modelo.pedidos[0]
        self.assertEqual(autorizacao, "Bearer senha-do-teste")
        self.assertEqual(pedido["messages"], [{"role": "user", "content": (
            "Translate the following text into Brazilian Portuguese. Note that you should "
            "only output the translated result without any additional explanation:\n\nHello"
        )}])
        self.assertEqual(
            [pedido[p] for p in ("temperature", "top_p", "top_k", "repeat_penalty")],
            [0.7, 0.6, 20, 1.05])

    def test_resposta_em_varias_linhas_vira_uma(self):
        """Uma linha continua uma linha: as quebras da tela não mudam de lugar."""
        Modelo.respostas = {"Hello": " Olá,\n\n viajante. "}
        self.assertEqual(T.traduzir_hymt2("Hello\nBye", "en", "pt"), "Olá, viajante.\npt:Bye")

    def test_respostas_ruins_viram_erro(self):
        """Erro do servidor, resposta cortada, vazia ou estranha: a reserva assume."""
        cortada = {"choices": [{"message": {"content": "Olá olá olá"},
                                "finish_reason": "length"}]}
        for nome, resposta in (("500", (500, {})), ("cortada", (200, cortada)),
                               ("vazia", "  "), ("estranha", (200, {"nada": 1}))):
            Modelo.respostas = {"Hello": resposta}
            with self.subTest(nome), self.assertRaises(T.ErroHyMT2):
                T.traduzir_hymt2("Hello", "en", "pt")

    def test_lingua_que_o_modelo_nao_conhece(self):
        """O aviso vem antes de abrir o servidor, na origem e no destino."""
        for origem, destino in (("sv", "pt"), ("en", "sw")):
            with self.assertRaisesRegex(T.ErroHyMT2, "não traduz esta língua"):
                T.traduzir_hymt2("Hej", origem, destino)
        self.assertEqual(Modelo.pedidos, [])

    def test_nao_baixado(self):
        """Sem o pacote, a mensagem diz onde baixar."""
        with mock.patch.object(T.pacote_hymt2, "instalado", lambda: False):
            with self.assertRaisesRegex(T.ErroHyMT2, "baixe em"):
                T.traduzir_hymt2("Hello", "en", "pt")

    def test_servidor_que_nao_abre(self):
        """O motivo do servidor chega à tela."""
        falha = mock.Mock(side_effect=S.ErroServidor("pode faltar memória"))
        with mock.patch.object(T, "SERVIDOR", mock.Mock(usar=falha)):
            with self.assertRaisesRegex(T.ErroHyMT2, "pode faltar memória"):
                T.traduzir_hymt2("Hello", "en", "pt")

    def test_as_linguas_existem_no_app(self):
        """Todo código da lista é um código do app."""
        self.assertEqual(set(T.LINGUAS) - set(TODOS_IDIOMAS.values()), set())


class TestNoApp(unittest.TestCase):
    """O Hy-MT2 entre os outros motores."""

    def setUp(self):
        troca = mock.patch.object(E, "SERVIDOR")
        self.servidor = troca.start()
        self.addCleanup(troca.stop)

    def test_so_fica_aberto_quando_e_o_escolhido(self):
        """Escolher abre; trocar de motor fecha."""
        tradutor = E.MotorTradutor(motor="hymt2")
        self.servidor.manter.assert_called_with(True)
        tradutor.configurar("offline", {})
        self.servidor.manter.assert_called_with(False)

    def test_reservas_locais(self):
        """Com um motor local, o texto não sai do PC, mesmo com chaves salvas."""
        chaves = {"azure": {"chave": "a"}, "deepl": {"chave": "d"}}
        self.assertEqual(E.MotorTradutor(motor="hymt2", credenciais=chaves).ordem(),
                         ["hymt2", "offline"])
        self.assertEqual(E.MotorTradutor(motor="offline", credenciais=chaves).ordem(),
                         ["offline"])

    def test_nao_e_reserva_dos_pagos(self):
        """Uma falha da Azure não abre um servidor de 2 GB."""
        tradutor = E.MotorTradutor(motor="azure", credenciais={"azure": {"chave": "a"}})
        self.assertEqual(tradutor.ordem(), ["azure", "offline"])

    def test_sem_baixar_usa_o_argos_e_avisa(self):
        """Escolhido sem ter sido baixado: traduz com o Argos e mostra o nome dele."""

        def traduzir(motor, *_):
            if motor == "hymt2":
                raise M.ErroMotor("ele ainda não foi baixado")
            return "Olá"

        tradutor = E.MotorTradutor(motor="hymt2")
        with mock.patch.object(E, "traduzir_com", side_effect=traduzir), \
                mock.patch("builtins.print"):
            self.assertEqual(tradutor.traduzir_texto("Hello"), "[Offline] Olá")

    def test_erro_vira_erro_de_motor(self):
        """O erro do Hy-MT2 chega ao tradutor no formato dos outros motores."""
        with mock.patch.object(M.tradutor_hymt2, "traduzir_hymt2",
                               side_effect=T.ErroHyMT2("sem memória")):
            with self.assertRaisesRegex(M.ErroMotor, "sem memória"):
                M.traduzir_com("hymt2", "Hello", "en", "pt", {})

    def test_texto_do_progresso(self):
        """O progresso em GB, com vírgula, e só a etapa quando não há total."""
        self.assertEqual(texto_do_progresso("Baixando x", 400_000_000, 1_133_080_448),
                         "Baixando x: 0,40 de 1,13 GB (35%)")
        self.assertEqual(texto_do_progresso("Instalando", 0, 0), "Instalando...")


if __name__ == "__main__":
    unittest.main()
