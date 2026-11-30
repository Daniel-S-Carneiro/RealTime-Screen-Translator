"""Baixa um arquivo grande, continua de onde parou e só aceita o conteúdo certo (30/11/2026).

Cada arquivo tem o tamanho e o SHA-256 fixados no código. O download vai para um arquivo
".parte" ao lado do destino e só ganha o nome certo depois de conferido: um arquivo pela
metade ou trocado no caminho nunca é usado.
"""

import hashlib
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

BLOCO = 1024 * 1024
TEMPO_LIMITE = 30  # segundos sem receber nada

# Recebe (o que está fazendo, bytes feitos, bytes no total)
Avisar = Callable[[str, int, int], None]


class ErroDownload(Exception):
    """Falha com uma mensagem pronta para mostrar à pessoa."""


class Cancelado(ErroDownload):
    """A pessoa cancelou. O que já foi baixado fica guardado."""


@dataclass(frozen=True)
class Arquivo:
    """Um arquivo publicado: o nome, o endereço e o que ele precisa ser."""

    nome: str
    endereco: str
    tamanho: int
    sha256: str


def _parar_se_cancelou(cancelar: threading.Event) -> None:
    if cancelar.is_set():
        raise Cancelado("Download cancelado. Da próxima vez, ele continua de onde parou.")


def confere(caminho: Path, arquivo: Arquivo, avisar: Avisar, cancelar: threading.Event) -> bool:
    """True se o arquivo no disco tem o tamanho e o SHA-256 esperados."""
    if not caminho.is_file() or caminho.stat().st_size != arquivo.tamanho:
        return False
    resumo, feito = hashlib.sha256(), 0
    with open(caminho, "rb") as entrada:
        while dados := entrada.read(BLOCO):
            _parar_se_cancelou(cancelar)
            resumo.update(dados)
            feito += len(dados)
            avisar(f"Conferindo {arquivo.nome}", feito, arquivo.tamanho)
    return resumo.hexdigest() == arquivo.sha256


def _receber(arquivo: Arquivo, parte: Path, avisar: Avisar, cancelar: threading.Event) -> None:
    """Baixa o que falta da parte. Se o servidor não souber continuar, recomeça do zero."""
    feito = parte.stat().st_size if parte.exists() else 0
    # Sem compactação no caminho: os bytes contados são os do arquivo
    cabecalhos = {"Accept-Encoding": "identity"}
    if feito:
        cabecalhos["Range"] = f"bytes={feito}-"
    with requests.get(arquivo.endereco, headers=cabecalhos, stream=True,
                      timeout=TEMPO_LIMITE) as resposta:
        resposta.raise_for_status()
        continua = resposta.headers.get("Content-Range", "").startswith(f"bytes {feito}-")
        if not (feito and resposta.status_code == 206 and continua):
            feito = 0
        with open(parte, "ab" if feito else "wb") as saida:
            for dados in resposta.iter_content(BLOCO):
                _parar_se_cancelou(cancelar)
                feito += len(dados)
                if feito > arquivo.tamanho:
                    raise ErroDownload(f"{arquivo.nome} veio maior que o esperado.")
                saida.write(dados)
                avisar(f"Baixando {arquivo.nome}", feito, arquivo.tamanho)
    if feito < arquivo.tamanho:
        raise ErroDownload(
            "A conexão caiu antes do fim. Tente de novo; o download continua de onde parou."
        )


def baixar(arquivo: Arquivo, pasta: Path, avisar: Avisar, cancelar: threading.Event) -> Path:
    """Deixa o arquivo conferido na pasta e devolve o caminho dele.

    Se ele já estiver lá e for o certo, nada é baixado. Um erro vira ErroDownload, com uma
    mensagem pronta.
    """
    destino = pasta / arquivo.nome
    parte = pasta / (arquivo.nome + ".parte")
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        if confere(destino, arquivo, avisar, cancelar):
            return destino
        if parte.exists() and parte.stat().st_size > arquivo.tamanho:
            parte.unlink()
        if not parte.exists() or parte.stat().st_size < arquivo.tamanho:
            _receber(arquivo, parte, avisar, cancelar)
        if not confere(parte, arquivo, avisar, cancelar):
            parte.unlink()
            raise ErroDownload(
                f"{arquivo.nome} veio diferente do esperado e foi apagado. Tente de novo."
            )
        os.replace(parte, destino)
        return destino
    except requests.RequestException as erro:
        raise ErroDownload(
            "Não consegui baixar. Confira a internet e tente de novo; o download continua "
            f"de onde parou. ({type(erro).__name__})"
        ) from erro
    except OSError as erro:
        raise ErroDownload(f"Não consegui gravar no disco: {erro}") from erro
