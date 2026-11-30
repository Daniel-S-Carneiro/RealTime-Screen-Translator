"""Grava uma sessão do modo automático, para analisar depois sem gravar a tela (29/11/2026).

Nenhum gravador de tela pega a janela do tradutor (ela fica fora da captura), e gravar com
o OBS ainda deixa o OCR mais lento. Aqui, o próprio app guarda o que viu e quando fez cada
coisa. Liga com "Salvar prints para o benchmark", no menu da bandeja, e o modo automático.

Cada sessão tem a sua pasta, em benchmark/dataset/_auto/AAAA-MM-DD_HHMMSS/, que fica fora
do git e das medidas do benchmark:
- registro.jsonl: um evento por linha, com os segundos desde o começo da sessão (t);
- quadros/: as capturas, sem perda. Só o pedaço que mudou desde a captura anterior vira
  um PNG; o evento "captura" diz onde ele entra. Uma captura igual não gera arquivo;
- leituras/: o print e o rascunho do OCR de cada texto novo, como na coleta manual.

A área é guardada como estava na tela: se outra janela ficar na frente do jogo, ela também
é gravada. As chaves dos tradutores nunca entram aqui.

Os arquivos são gravados numa thread à parte, para não atrasar a interface. Se o disco não
der conta, capturas são perdidas e marcadas no registro; a tradução nunca espera por isso.
"""

# O Pylint não enxerga as funções do OpenCV, que é uma extensão em C
# pylint: disable=no-member

import json
import queue
import threading
import time
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Iterator, NamedTuple, Optional, TextIO

import cv2
import numpy as np

REGISTRO = "registro.jsonl"
PASTA_QUADROS = "quadros"
PASTA_LEITURAS = "leituras"
# Capturas esperando a vez de ir para o disco; acima disso, as novas são perdidas
MAXIMO_NA_FILA = 20
# Depois disto, a sessão para de guardar imagens, mas o registro continua
LIMITE_BYTES = 1024 * 2**20
ESPERA_FECHAR_S = 5.0  # quanto o app espera a fila terminar ao fechar a sessão


class Captura(NamedTuple):
    """Uma captura da sessão, já remontada."""

    t: float  # segundos desde o começo da sessão
    imagem: np.ndarray
    ocupada: bool  # o OCR estava rodando: o modo automático não olhou esta captura


def pedaco_mudado(atual: np.ndarray, anterior: Optional[np.ndarray]) -> tuple:
    """(x, y, largura, altura) do que mudou; largura e altura 0 se as imagens são iguais."""
    altura, largura = atual.shape[:2]
    if anterior is None or anterior.shape != atual.shape:
        return 0, 0, largura, altura
    mascara = cv2.absdiff(atual, anterior).max(axis=2)
    return tuple(int(valor) for valor in cv2.boundingRect(mascara))


def _png(imagem: np.ndarray) -> bytes:
    """O PNG na memória: o cv2.imwrite falha calado em pastas com acento no nome."""
    ok, dados = cv2.imencode(".png", imagem, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    if not ok:
        raise OSError("não consegui montar o PNG")
    return dados.tobytes()


class GravadorAuto:  # pylint: disable=too-many-instance-attributes
    """Uma sessão sendo gravada. Os métodos só põem o trabalho na fila e voltam na hora."""

    def __init__(self, pasta_base: Path, dados: dict) -> None:
        """Cria a pasta da sessão (OSError se não der) e anota o evento "inicio".

        dados vai para o evento "inicio": o motor, as línguas e os limites do detector.
        Nunca passe as credenciais.
        """
        agora = datetime.now()
        self.inicio = time.monotonic()
        self.pasta = self._criar_pasta(pasta_base, agora.strftime("%Y-%m-%d_%H%M%S"))
        self._fila: queue.Queue = queue.Queue()
        self._fechado = False
        # Só a thread de gravação mexe nestes
        self._ultima: Optional[np.ndarray] = None
        self._bytes = 0
        self._quadros = 0
        self._perdidas = 0
        self._cheio = False
        self._thread = threading.Thread(target=self._gravar, daemon=True)
        self._thread.start()
        self.anotar("inicio", hora=agora.isoformat(timespec="milliseconds"), **dados)

    @staticmethod
    def _criar_pasta(pasta_base: Path, nome: str) -> Path:
        """A pasta da sessão; duas sessões no mesmo segundo não se misturam."""
        pasta = pasta_base / nome
        repeticao = 2
        while pasta.exists():
            pasta = pasta_base / f"{nome}_{repeticao}"
            repeticao += 1
        (pasta / PASTA_QUADROS).mkdir(parents=True)
        (pasta / PASTA_LEITURAS).mkdir()
        return pasta

    def segundos(self, instante: Optional[float] = None) -> float:
        """Segundos desde o começo da sessão; instante é um time.monotonic()."""
        return round((time.monotonic() if instante is None else instante) - self.inicio, 3)

    def anotar(self, evento: str, **dados) -> None:
        """Anota um evento com a hora de agora. Depois do fechar(), não faz nada."""
        self._enfileirar(partial(self._escrever, {"t": self.segundos(), "evento": evento,
                                                  **dados}))

    def captura(self, imagem: np.ndarray, instante: float, ocupada: bool) -> None:
        """Guarda uma captura da área, feita em instante (time.monotonic())."""
        t = self.segundos(instante)
        if self._fila.qsize() >= MAXIMO_NA_FILA:
            self._enfileirar(partial(self._perder_captura, t, ocupada))
        else:
            self._enfileirar(partial(self._gravar_captura, t, imagem.copy(), ocupada))

    def leitura(self, numero: int, imagem: np.ndarray, texto: str) -> None:
        """Guarda o print e o rascunho do OCR de uma leitura com texto novo."""
        self._enfileirar(partial(self._gravar_leitura, numero, imagem.copy(), texto))

    def fechar(self) -> None:
        """Termina a sessão e espera a fila ir para o disco (até ESPERA_FECHAR_S)."""
        if not self._fechado:
            self._fechado = True
            self._fila.put(None)
        self._thread.join(ESPERA_FECHAR_S)

    def _enfileirar(self, tarefa) -> None:
        if not self._fechado:
            self._fila.put(tarefa)

    # Daqui para baixo, tudo roda na thread de gravação

    def _gravar(self) -> None:
        """Faz o trabalho da fila. Um erro do disco encerra a gravação, e só ela."""
        try:
            with open(self.pasta / REGISTRO, "w", encoding="utf-8") as registro:
                while (tarefa := self._fila.get()) is not None:
                    tarefa(registro)
                self._escrever({"t": self.segundos(), "evento": "fim",
                                "quadros": self._quadros, "bytes": self._bytes,
                                "perdidas": self._perdidas}, registro)
        except Exception as erro:  # pylint: disable=broad-exception-caught
            # Seja qual for o erro, ninguém mais põe imagens na fila, e o app continua
            self._fechado = True
            print(f"Aviso: a gravação da sessão parou: {erro}")

    @staticmethod
    def _escrever(linha: dict, registro: TextIO) -> None:
        # O flush guarda a linha mesmo que o app feche de repente
        registro.write(json.dumps(linha, ensure_ascii=False) + "\n")
        registro.flush()

    def _cabe(self, t: float, tamanho: int, registro: TextIO) -> bool:
        """Se ainda há espaço na sessão; na primeira vez que não há, anota o limite."""
        if not self._cheio and self._bytes + tamanho > LIMITE_BYTES:
            self._cheio = True
            self._escrever({"t": t, "evento": "limite", "bytes": self._bytes}, registro)
            print("Aviso: a sessão gravada chegou ao limite e parou de guardar imagens.")
        return not self._cheio

    def _perder_captura(self, t: float, ocupada: bool, registro: TextIO) -> None:
        self._perdidas += 1
        self._escrever({"t": t, "evento": "captura", "ocupada": ocupada, "perdida": True},
                       registro)

    def _gravar_captura(self, t: float, imagem: np.ndarray, ocupada: bool,
                        registro: TextIO) -> None:
        if self._cheio:
            return
        linha = {"t": t, "evento": "captura", "ocupada": ocupada}
        x, y, largura, altura = pedaco_mudado(imagem, self._ultima)
        if largura and altura:
            dados = _png(imagem[y:y + altura, x:x + largura])
            if not self._cabe(t, len(dados), registro):
                return
            inteira = self._ultima is None or self._ultima.shape != imagem.shape
            self._quadros += 1
            nome = f"{self._quadros:06d}.png"
            (self.pasta / PASTA_QUADROS / nome).write_bytes(dados)
            self._bytes += len(dados)
            self._ultima = imagem
            linha.update({"quadro": nome, "x": x, "y": y, "inteira": inteira})
        self._escrever(linha, registro)

    def _gravar_leitura(self, numero: int, imagem: np.ndarray, texto: str,
                        registro: TextIO) -> None:
        dados = _png(imagem)
        if not self._cabe(self.segundos(), len(dados), registro):
            return
        base = self.pasta / PASTA_LEITURAS / f"{numero:04d}"
        base.with_suffix(".png").write_bytes(dados)
        base.with_suffix(".rascunho.txt").write_text(texto + "\n", encoding="utf-8")
        self._bytes += len(dados)


def ler_eventos(pasta: Path) -> list:
    """Os eventos da sessão, na ordem. Uma linha cortada (o app caiu) é deixada de lado."""
    eventos = []
    for linha in (pasta / REGISTRO).read_text(encoding="utf-8").splitlines():
        try:
            eventos.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return eventos


def ler_capturas(pasta: Path, eventos: Optional[list] = None) -> Iterator[Captura]:
    """Remonta as capturas, uma a uma, exatamente como o app as viu.

    As perdidas ficam de fora, e a sequência acaba no evento "limite", se houver: dali em
    diante, as imagens não foram guardadas.
    """
    atual: Optional[np.ndarray] = None
    for evento in eventos if eventos is not None else ler_eventos(pasta):
        if evento["evento"] == "limite":
            return
        if evento["evento"] != "captura" or evento.get("perdida"):
            continue
        if "quadro" in evento:
            arquivo = pasta / PASTA_QUADROS / evento["quadro"]
            pedaco = cv2.imdecode(np.frombuffer(arquivo.read_bytes(), np.uint8),
                                  cv2.IMREAD_COLOR)
            if pedaco is None:
                raise OSError(f"não consegui abrir {arquivo}")
            if evento["inteira"] or atual is None:
                atual = pedaco
            else:
                x, y = evento["x"], evento["y"]
                atual = atual.copy()
                atual[y:y + pedaco.shape[0], x:x + pedaco.shape[1]] = pedaco
        if atual is not None:
            yield Captura(evento["t"], atual, evento["ocupada"])
