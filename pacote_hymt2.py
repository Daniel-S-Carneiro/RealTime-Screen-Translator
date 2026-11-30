"""O pacote do Hy-MT2: o modelo da Tencent e o llama.cpp, baixados só se a pessoa pedir.

Fica em %LOCALAPPDATA%\\RealTimeScreenTranslator\\hymt2 (1,2 GB), e não em %APPDATA%: em
contas de empresa, o Windows copia o %APPDATA% pela rede. Os dois arquivos vêm dos sites
oficiais, numa versão fixa, com o tamanho e o SHA-256 dos que foram medidos no laboratório
(docs/avaliacao-hymt2.md). Trocar de versão pede uma medida nova.

Do zip do llama.cpp só saem o servidor, as DLLs de que ele precisa (conferidas em
30/11/2026, com o pefile) e a licença da libomp.dll.
"""

import json
import os
import shutil
import sys
import threading
import zipfile
from pathlib import Path

from baixador import Arquivo, Avisar, Cancelado, ErroDownload, baixar

PASTA = (Path(os.environ.get("LOCALAPPDATA", Path.home()))
         / "RealTimeScreenTranslator" / "hymt2")

# tencent/Hy-MT2-1.8B-GGUF, no commit medido; o SHA-256 é o publicado pelo Hugging Face
MODELO = Arquivo(
    nome="Hy-MT2-1.8B-Q4_K_M.gguf",
    endereco=(
        "https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF/resolve/"
        "a0c709d9fac510f2c807aa3af52872340dc37a4a/Hy-MT2-1.8B-Q4_K_M.gguf"
    ),
    tamanho=1_133_080_448,
    sha256="dc5f44fcf1fa496ee7ad725982c0c8c553a4de00259b53af84c4b89fb0c06699",
)
# O llama.cpp para o processador; o SHA-256 é o publicado pelo GitHub
LLAMA = Arquivo(
    nome="llama-b12751-bin-win-cpu-x64.zip",
    endereco=(
        "https://github.com/ggml-org/llama.cpp/releases/download/b12751/"
        "llama-b12751-bin-win-cpu-x64.zip"
    ),
    tamanho=25_238_820,
    sha256="09c916f56fb8ba4758fcfb6ce4e88eb628180c8214342556d1dab27cef730b85",
)
TAMANHO_DOWNLOAD = MODELO.tamanho + LLAMA.tamanho
# O llama.cpp extraído (47 MB) e uma folga para o PC não ficar sem espaço
FOLGA_NO_DISCO = 300 * 2**20

SERVIDOR = "llama-server.exe"
DO_ZIP = frozenset({
    SERVIDOR, "llama-server-impl.dll", "llama-common.dll", "llama.dll", "mtmd.dll", "ggml.dll",
    "ggml-base.dll", "libomp.dll", "LICENSE-LLVM-OpenMP",
})
# Uma DLL por família de processador; o servidor escolhe a melhor ao abrir
PREFIXO_PROCESSADOR = "ggml-cpu-"


def caminho_modelo() -> Path:
    """O arquivo do modelo."""
    return PASTA / MODELO.nome


def pasta_llama() -> Path:
    """A pasta do servidor; o nome tem a versão."""
    return PASTA / Path(LLAMA.nome).stem


def _arquivo_pronto() -> Path:
    return PASTA / "pronto.json"


def _versao() -> dict:
    """O que precisa estar instalado; muda quando o código pede outra versão."""
    return {"modelo": MODELO.sha256, "llama": LLAMA.sha256}


def instalado() -> bool:
    """True se a versão pedida pelo código está completa. É rápido: não relê o modelo."""
    try:
        return (
            json.loads(_arquivo_pronto().read_text(encoding="utf-8")) == _versao()
            and caminho_modelo().stat().st_size == MODELO.tamanho
            and (pasta_llama() / SERVIDOR).is_file()
        )
    except (OSError, ValueError):
        return False


def _ja_baixado(arquivo: Arquivo) -> int:
    """Quantos bytes do arquivo já estão no disco, inteiros ou na parte."""
    for caminho in (PASTA / arquivo.nome, PASTA / (arquivo.nome + ".parte")):
        if caminho.is_file():
            return min(caminho.stat().st_size, arquivo.tamanho)
    return 0


def _conferir_espaco() -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    falta = sum(arquivo.tamanho - _ja_baixado(arquivo) for arquivo in (MODELO, LLAMA))
    if shutil.disk_usage(PASTA).free < falta + FOLGA_NO_DISCO:
        precisa = f"{(falta + FOLGA_NO_DISCO) / 1e9:.1f}".replace(".", ",")
        raise ErroDownload(
            f"Falta espaço: são necessários {precisa} GB livres em {PASTA.anchor}"
        )


def _extrair_llama(zip_do_llama: Path, cancelar: threading.Event) -> None:
    """Extrai só o necessário numa pasta nova, que no fim ganha o nome certo."""
    nova = PASTA / "llama.novo"
    shutil.rmtree(nova, ignore_errors=True)
    nova.mkdir()
    with zipfile.ZipFile(zip_do_llama) as pacote:
        # Só nomes soltos, sem pasta: nada sai de dentro da pasta nova
        querem = {
            nome for nome in pacote.namelist()
            if nome in DO_ZIP or (nome.startswith(PREFIXO_PROCESSADOR) and nome.endswith(".dll")
                                  and Path(nome).name == nome)
        }
        faltam = DO_ZIP - querem
        if faltam or len(querem) == len(DO_ZIP):
            raise ErroDownload("O pacote do llama.cpp não tem os arquivos esperados.")
        for nome in sorted(querem):
            if cancelar.is_set():
                raise Cancelado("Instalação cancelada.")
            (nova / nome).write_bytes(pacote.read(nome))
    shutil.rmtree(pasta_llama(), ignore_errors=True)
    nova.rename(pasta_llama())


def _limpar_sobras() -> None:
    """Apaga o zip já extraído e o que for de outra versão."""
    ficam = {MODELO.nome, pasta_llama().name, _arquivo_pronto().name}
    for item in PASTA.iterdir():
        if item.name in ficam:
            continue
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            item.unlink(missing_ok=True)


def instalar(avisar: Avisar, cancelar: threading.Event) -> None:
    """Baixa, confere e deixa o Hy-MT2 pronto para usar. Falha com ErroDownload."""
    if sys.platform != "win32":
        raise ErroDownload("O Hy-MT2 só funciona no Windows.")
    try:
        _conferir_espaco()
        _arquivo_pronto().unlink(missing_ok=True)
        zip_do_llama = baixar(LLAMA, PASTA, avisar, cancelar)
        baixar(MODELO, PASTA, avisar, cancelar)
        avisar("Instalando", 0, 0)
        _extrair_llama(zip_do_llama, cancelar)
        _arquivo_pronto().write_text(json.dumps(_versao()), encoding="utf-8")
        _limpar_sobras()
    except (OSError, zipfile.BadZipFile) as erro:
        raise ErroDownload(f"Não consegui instalar o Hy-MT2: {erro}") from erro


def apagar() -> None:
    """Apaga tudo do disco, inclusive um download pela metade. O servidor precisa estar fechado."""
    try:
        _arquivo_pronto().unlink(missing_ok=True)
        if PASTA.exists():
            shutil.rmtree(PASTA)
    except OSError as erro:
        raise ErroDownload(f"Não consegui apagar tudo: {erro}") from erro


def tem_algo_no_disco() -> bool:
    """True se há o que apagar: instalado, pela metade ou de outra versão."""
    try:
        return any(PASTA.iterdir())
    except OSError:
        return False
