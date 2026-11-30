"""O servidor local do Hy-MT2 (llama-server): abre, espera ficar pronto e fecha (30/11/2026).

Ele ocupa uns 2 GB de RAM, então só fica aberto enquanto o Hy-MT2 é o motor escolhido
(manter) ou durante uma tradução avulsa, como a do botão Testar (usar).

- Só este PC fala com ele: escuta em 127.0.0.1, numa porta livre. Como qualquer programa
  ou página do navegador poderia tentar, cada abertura tem uma senha nova, que vai pelo
  ambiente e não aparece na linha de comando. A página de chat e o acesso à rede ficam
  desligados, e o servidor não aceita outras origens.
- Roda com prioridade abaixo do normal, para o jogo ter a vez no processador.
- O cache de pedidos fica desligado: por padrão, ele pode guardar até 8 GB na RAM.
- Fica preso ao app por um "job" do Windows: se o app cair, o Windows fecha o servidor.
"""

import ctypes
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from ctypes import wintypes
from typing import Iterator, NamedTuple, Optional

import psutil
import requests

import pacote_hymt2

VAGAS = 4  # linhas traduzidas ao mesmo tempo, o melhor modo medido
CONTEXTO = 4096  # dividido entre as vagas: cada linha tem 1.024 tokens
ESPERA_ABRIR_S = 120.0  # num HD, ler 1,1 GB demora
ESPERA_FECHAR_S = 5.0
TENTATIVAS_DE_PORTA = 3
# No Windows, conectar numa porta local fechada leva uns 2 s para dar erro; numa aberta,
# é na hora. Sem este limite, o app demoraria para ver que o servidor abriu ou falhou
LIMITE_CONEXAO_S = 0.25

# Saídas do processo que têm um conserto conhecido
FALTA_DLL = 0xC0000135
INSTRUCAO_INVALIDA = 0xC000001D
ENDERECO_RUNTIME = "https://aka.ms/vs/17/release/vc_redist.x64.exe"

SEM_JANELAS_DE_ERRO = 0x0001 | 0x8000  # SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX


class ErroServidor(Exception):
    """Falha com uma mensagem pronta para mostrar à pessoa."""


class Acesso(NamedTuple):
    """Como falar com o servidor aberto."""

    endereco: str
    senha: str


class _LimitesBasicos(ctypes.Structure):  # pylint: disable=too-few-public-methods
    """JOBOBJECT_BASIC_LIMIT_INFORMATION, da API do Windows."""

    _fields_ = [
        ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
        ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _LimitesEstendidos(ctypes.Structure):  # pylint: disable=too-few-public-methods
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION; os contadores de disco não são usados."""

    _fields_ = [
        ("BasicLimitInformation", _LimitesBasicos),
        ("IoInfo", ctypes.c_ulonglong * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _Job:  # pylint: disable=too-few-public-methods
    """Um job que fecha os processos dele quando este app termina, até se ele cair.

    O Windows fecha o job quando o último acesso a ele some; o único é o deste app.
    """

    FECHAR_JUNTO = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    LIMITES_ESTENDIDOS = 9  # JobObjectExtendedLimitInformation
    ACESSO_AO_PROCESSO = 0x0100 | 0x0001  # PROCESS_SET_QUOTA | PROCESS_TERMINATE

    def __init__(self) -> None:
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self._kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        self._kernel.SetInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        self._kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]

        self._job = self._kernel.CreateJobObjectW(None, None)
        limites = _LimitesEstendidos()
        limites.BasicLimitInformation.LimitFlags = self.FECHAR_JUNTO
        if not self._job or not self._kernel.SetInformationJobObject(
            self._job, self.LIMITES_ESTENDIDOS, ctypes.byref(limites), ctypes.sizeof(limites)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def prender(self, pid: int) -> None:
        """Põe o processo no job."""
        processo = self._kernel.OpenProcess(self.ACESSO_AO_PROCESSO, False, pid)
        if not processo:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not self._kernel.AssignProcessToJobObject(self._job, processo):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            self._kernel.CloseHandle(processo)


def nova_sessao() -> requests.Session:
    """Uma sessão que nunca passa por um proxy: o texto não pode sair do PC."""
    sessao = requests.Session()
    sessao.trust_env = False
    return sessao


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as teste:
        teste.bind(("127.0.0.1", 0))
        return teste.getsockname()[1]


def _comando(porta: int) -> list:
    """A linha de comando do servidor; as opções são as da medida de 27/11, mais a proteção."""
    nucleos = psutil.cpu_count(logical=False) or VAGAS
    return [
        str(pacote_hymt2.pasta_llama() / pacote_hymt2.SERVIDOR),
        "-m", str(pacote_hymt2.caminho_modelo()),
        "--host", "127.0.0.1", "--port", str(porta),
        "-c", str(CONTEXTO), "-np", str(VAGAS), "-t", str(nucleos),
        "--cache-ram", "0",
        "--offline", "--no-ui", "--cors-origins", "localhost", "--no-cors-credentials",
        "--log-disable",
    ]


def _ambiente(senha: str) -> dict:
    """O ambiente do servidor: a senha dele e nenhuma opção LLAMA_* que a pessoa tenha no PC."""
    ambiente = {nome: valor for nome, valor in os.environ.items()
                if not nome.upper().startswith("LLAMA_")}
    ambiente["LLAMA_API_KEY"] = senha
    # No app instalado, o runtime do Visual C++ vem junto: serve se o PC não tiver o dele
    embutidos = getattr(sys, "_MEIPASS", "")
    if embutidos:
        ambiente["PATH"] = os.pathsep.join([ambiente.get("PATH", ""), embutidos])
    return ambiente


def _motivo(saida: int) -> str:
    """Por que o servidor fechou sozinho, com o que fazer quando há conserto."""
    if saida & 0xFFFFFFFF == FALTA_DLL:
        return f"falta o Visual C++ Runtime no Windows; instale-o: {ENDERECO_RUNTIME}"
    if saida & 0xFFFFFFFF == INSTRUCAO_INVALIDA:
        return "o processador deste PC não é compatível"
    return f"ele fechou ao abrir (código {saida & 0xFFFFFFFF:#x}); pode faltar memória"


class Servidor:
    """O llama-server deste app. Pode ser usado de várias threads."""

    def __init__(self) -> None:
        self._abertura = threading.Lock()  # só uma thread abre e espera por vez
        self._estado = threading.Lock()  # protege os campos abaixo; nunca espera por nada
        self._processo: Optional[subprocess.Popen] = None
        self._acesso = Acesso("", "")
        self._pronto = False
        self._manter = False  # o Hy-MT2 é o motor escolhido
        self._usos = 0  # traduções em andamento
        self._encerrado = False  # o app está fechando: não abre mais
        self._job: Optional[_Job] = None

    def manter(self, ligado: bool) -> None:
        """Deixa o servidor aberto (abre já, em segundo plano) ou só para usos avulsos.

        Com uma tradução em andamento, ele fecha quando ela terminar.
        """
        with self._estado:
            self._manter = ligado
        if ligado:
            self.preparar()
        else:
            self._fechar_se_sobrou()

    def preparar(self) -> None:
        """Se o servidor deve ficar aberto, abre em segundo plano, para a 1ª tradução."""
        with self._estado:
            deve = self._manter and not self._encerrado
        if deve and pacote_hymt2.instalado():
            threading.Thread(target=self._abrir_antes, daemon=True).start()

    def _abrir_antes(self) -> None:
        try:
            with self.usar():
                pass
        except ErroServidor as erro:
            print(f"Aviso: o Hy-MT2 não abriu: {erro}")

    @contextmanager
    def usar(self) -> Iterator[Acesso]:
        """Dá o acesso ao servidor pronto; abre e espera, se preciso. Falha com ErroServidor."""
        with self._estado:
            self._usos += 1
        try:
            yield self._acesso_pronto()
        finally:
            with self._estado:
                self._usos -= 1
            self._fechar_se_sobrou()

    def aberto(self) -> bool:
        """True se o processo do servidor está rodando."""
        with self._estado:
            return self._processo is not None and self._processo.poll() is None

    def parar(self) -> None:
        """Fecha já, mesmo com traduções em andamento (elas falham e vão para a reserva)."""
        with self._estado:
            processo, self._processo, self._pronto = self._processo, None, False
        if processo is None:
            return
        processo.terminate()
        try:
            processo.wait(ESPERA_FECHAR_S)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait(ESPERA_FECHAR_S)

    def encerrar(self) -> None:
        """O app está fechando: fecha o servidor e não abre mais."""
        with self._estado:
            self._encerrado = True
        self.parar()

    def _fechar_se_sobrou(self) -> None:
        with self._estado:
            sobrou = self._usos == 0 and not self._manter
        if sobrou:
            self.parar()

    def _acesso_pronto(self) -> Acesso:
        with self._abertura:
            for _ in range(TENTATIVAS_DE_PORTA):
                with self._estado:
                    if self._encerrado:
                        raise ErroServidor("o app está fechando")
                    processo, acesso, pronto = self._processo, self._acesso, self._pronto
                if processo is None or processo.poll() is not None:
                    processo, acesso = self._abrir()
                    pronto = False
                if pronto or self._esperar(processo, acesso):
                    return acesso
        raise ErroServidor("não encontrei uma porta livre no PC")

    def _abrir(self) -> tuple:
        """Abre o processo, preso ao app, e devolve (processo, acesso)."""
        if not pacote_hymt2.instalado():
            raise ErroServidor("ele ainda não foi baixado; baixe em ⚙ → Motor de tradução")
        porta, senha = _porta_livre(), secrets.token_urlsafe(32)
        acesso = Acesso(f"http://127.0.0.1:{porta}", senha)
        with self._estado:
            if self._encerrado:
                raise ErroServidor("o app está fechando")
            try:
                if self._job is None:
                    self._job = _Job()
                # O servidor herda isto: um erro ao abrir não vira janela em cima do jogo
                ctypes.windll.kernel32.SetErrorMode(SEM_JANELAS_DE_ERRO)
                processo = subprocess.Popen(  # pylint: disable=consider-using-with
                    _comando(porta), env=_ambiente(senha), cwd=pacote_hymt2.pasta_llama(),
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=(subprocess.CREATE_NO_WINDOW
                                   | subprocess.BELOW_NORMAL_PRIORITY_CLASS),
                )
            except OSError as erro:
                raise ErroServidor(f"o Windows não deixou abrir ({erro})") from erro
            try:
                self._job.prender(processo.pid)
            except OSError as erro:
                # Sem o job, o servidor poderia sobrar se o app caísse
                processo.kill()
                raise ErroServidor(f"o Windows não deixou controlar ({erro})") from erro
            self._processo, self._acesso, self._pronto = processo, acesso, False
        return processo, acesso

    def _esperar(self, processo: subprocess.Popen, acesso: Acesso) -> bool:
        """Espera o modelo carregar. False se outro programa pegou a porta antes."""
        limite = time.monotonic() + ESPERA_ABRIR_S
        with nova_sessao() as sessao:
            while time.monotonic() < limite:
                with self._estado:
                    if self._processo is not processo:
                        raise ErroServidor("ele foi fechado enquanto abria")
                saida = processo.poll()
                if saida == 1 and not self._porta_disponivel(acesso):
                    return False
                if saida is not None:
                    raise ErroServidor(_motivo(saida))
                try:
                    resposta = sessao.get(f"{acesso.endereco}/health",
                                          timeout=(LIMITE_CONEXAO_S, 2))
                    if resposta.status_code == 200:
                        with self._estado:
                            self._pronto = self._processo is processo
                        return True
                except requests.RequestException:
                    pass
                time.sleep(0.1)
        self.parar()
        raise ErroServidor("ele demorou demais para abrir; pode faltar memória")

    @staticmethod
    def _porta_disponivel(acesso: Acesso) -> bool:
        """True se ninguém está usando a porta do servidor que acabou de fechar."""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as teste:
            teste.settimeout(LIMITE_CONEXAO_S)
            return teste.connect_ex(("127.0.0.1", int(acesso.endereco.rsplit(":", 1)[1]))) != 0


SERVIDOR = Servidor()
