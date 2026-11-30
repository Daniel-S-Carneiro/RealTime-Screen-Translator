"""Modo automático: decide quando a área mudou e o texto parou de mexer (27/11/2026).

O overlay captura a área a cada INTERVALO_MS e mostra a captura ao Vigia, que compara
uma miniatura em cinza com a da última leitura. O OCR só roda quando a imagem mudou e
ficou igual por CAPTURAS_PARADAS comparações seguidas (o texto terminou de aparecer). Se
ela não para de mexer, a leitura sai assim mesmo: depois de ESPERA_MAXIMA_S, num fundo
animado, ou de ESPERA_LENTA_S, no texto que aparece letra por letra.

Há dois tamanhos de mudança, medidos em imagens sintéticas (tests/test_modo_automatico.py):
- grande (uma palavra trocada numa caixa de diálogo, 2,4% da miniatura; um texto novo,
  10%): lê assim que o texto parar;
- pequena (um número de uma ficha, 0,08%): lê também, mas, se as leituras seguidas derem
  o mesmo texto, o intervalo entre elas dobra até ESPERA_PEQUENA_MAXIMA_S.

Ícones que piscam (28/11/2026): no primeiro teste num jogo (Doki Doki Literature Club), a
setinha "▶" que pulsa no canto da caixa quando a fala termina fazia o app reler o mesmo
texto e atrasava o "parou". Agora, uma mudança pequena que se repete no mesmo lugar em
pouco tempo é aprendida como ícone, e os pixels dela ficam fora das comparações. O texto
que aparece letra por letra muda sempre em lugares novos e não é confundido com ícone.

Só funciona com a janela fora da captura: sem isso, a janela teria de sumir a cada
captura, e a própria tradução contaria como mudança.
"""

# O Pylint não enxerga as funções do OpenCV, que é uma extensão em C
# pylint: disable=no-member

from collections import deque
from typing import Optional

import cv2
import numpy as np

INTERVALO_MS = 250  # de quanto em quanto tempo a área é capturada (0,4 s até 28/11)
LARGURA_MINIATURA = 320  # px; a comparação é feita numa miniatura em cinza
DIFERENCA_PIXEL = 24  # níveis de cinza (0 a 255) para um pixel contar como mudado
# Até esta fração de pixels diferentes, as duas imagens contam como iguais
FRACAO_RUIDO = 0.0002
FRACAO_GRANDE = 0.004  # acima disto, é texto novo: lê sem esperar
# Comparações seguidas sem mudança para o texto contar como parado (0,5 s): uma só
# confundia a pausa de uma vírgula, no texto letra por letra, com o fim da frase
CAPTURAS_PARADAS = 2
# Se a área não para de mexer, lê assim mesmo depois de um tempo. Uma mudança enorme de
# uma captura para a outra (mais de FRACAO_ANIMACAO) é animação, e a leitura sai em
# ESPERA_MAXIMA_S; uma menor é, em geral, o texto aparecendo letra por letra, e a leitura
# espera até ESPERA_LENTA_S para não traduzir a frase pela metade
FRACAO_ANIMACAO = 0.03
ESPERA_MAXIMA_S = 2.0
ESPERA_LENTA_S = 6.0
ESPERA_PEQUENA_INICIAL_S = 1.0  # depois de uma leitura que repetiu o texto
ESPERA_PEQUENA_MAXIMA_S = 8.0
# Ícone que pisca: uma mudança de até este tamanho (frações da miniatura)...
LARGURA_MAXIMA_ICONE = 0.08
ALTURA_MAXIMA_ICONE = 0.5
# ...que cai no mesmo lugar (sobreposição mínima) de uma das últimas COMPARACOES_ICONE
SOBREPOSICAO_ICONE = 0.5
COMPARACOES_ICONE = 6  # 1,5 s a 0,25 s por captura
MARGEM_ICONE = 2  # px da miniatura em volta do ícone


def parametros() -> dict:
    """Os limites do detector, para o registro de uma sessão gravada."""
    return {nome: valor for nome, valor in globals().items() if nome.isupper()}


def miniatura(imagem: np.ndarray) -> np.ndarray:
    """A imagem em cinza, reduzida para LARGURA_MINIATURA de largura."""
    cinza = cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY) if imagem.ndim == 3 else imagem
    altura, largura = cinza.shape[:2]
    if largura <= LARGURA_MINIATURA:
        return cinza
    escala = LARGURA_MINIATURA / largura
    tamanho = (LARGURA_MINIATURA, max(1, round(altura * escala)))
    return cv2.resize(cinza, tamanho, interpolation=cv2.INTER_AREA)


def mudados(atual: np.ndarray, antes: np.ndarray,
            ignorar: Optional[np.ndarray] = None) -> np.ndarray:
    """Os pixels diferentes entre duas miniaturas do mesmo tamanho, fora dos ignorados."""
    mascara = cv2.absdiff(atual, antes) > DIFERENCA_PIXEL
    if ignorar is not None:
        mascara &= ~ignorar
    return mascara


def diferenca(atual: Optional[np.ndarray], antes: Optional[np.ndarray],
              ignorar: Optional[np.ndarray] = None) -> float:
    """A fração de pixels diferentes entre duas miniaturas; 1 se a área mudou de tamanho."""
    if atual is None or antes is None or atual.shape != antes.shape:
        return 1.0
    return float(np.mean(mudados(atual, antes, ignorar)))


def caixa_da_mudanca(mascara: np.ndarray) -> Optional[tuple]:
    """(x0, y0, x1, y1) dos pixels mudados, ou None se nada mudou."""
    ys, xs = np.nonzero(mascara)
    if xs.size == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def sobreposicao(a: tuple, b: tuple) -> float:
    """Interseção sobre a união de duas caixas (x0, y0, x1, y1)."""
    largura = min(a[2], b[2]) - max(a[0], b[0])
    altura = min(a[3], b[3]) - max(a[1], b[1])
    if largura <= 0 or altura <= 0:
        return 0.0
    comum = largura * altura
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return comum / (area_a + area_b - comum)


class Vigia:  # pylint: disable=too-many-instance-attributes
    """Recebe as capturas, uma por vez, e diz quando é hora de ler a área."""

    def __init__(self) -> None:
        self.lida: Optional[np.ndarray] = None  # miniatura da última leitura
        self.lida_em = 0.0  # quando foi a última leitura
        self.anterior: Optional[np.ndarray] = None  # miniatura da última captura
        self.mudou_em: Optional[float] = None  # quando a área deixou de ser a lida
        self.paradas = 0  # comparações seguidas sem mudança desde que a área mudou
        self.espera_pequena = 0.0  # intervalo mínimo entre leituras de mudanças pequenas
        self.ignorar: Optional[np.ndarray] = None  # pixels dos ícones que piscam
        self.caixas_recentes: deque = deque(maxlen=COMPARACOES_ICONE)
        # Por que saiu a última leitura ("primeira", "parou" ou "espera", quando a área
        # não parou de mexer) e quantos segundos depois de a mudança ser notada
        self.motivo = ""
        self.esperou = 0.0

    def reiniciar(self) -> None:
        """Esquece tudo: a próxima captura é lida na hora."""
        self.lida = self.anterior = None
        self.mudou_em = None
        self.paradas = 0
        self.espera_pequena = 0.0
        self.esquecer_icones()

    def esquecer_icones(self) -> None:
        """A área mudou de lugar ou de tamanho: os ícones aprendidos não valem mais."""
        self.ignorar = None
        self.caixas_recentes.clear()

    def observar(self, imagem: np.ndarray, agora: float) -> bool:
        """True quando a área mudou desde a última leitura e parou de mexer.

        agora é o time.monotonic() da captura. Ao devolver True, a captura passa a ser a
        última leitura: o overlay precisa lê-la e depois chamar registrar_resultado.
        """
        atual = miniatura(imagem)
        anterior, self.anterior = self.anterior, atual
        if anterior is not None and anterior.shape != atual.shape:
            self.esquecer_icones()
        self._aprender_icones(atual, anterior)
        if self.lida is None:
            return self._ler(atual, agora, "primeira")
        mudanca = diferenca(atual, self.lida, self.ignorar)
        if mudanca <= FRACAO_RUIDO:
            self.mudou_em = None
            return False
        if mudanca <= FRACAO_GRANDE and agora - self.lida_em < self.espera_pequena:
            return False
        if self.mudou_em is None:
            self.mudou_em = agora
            self.paradas = 0
        mexeu = diferenca(atual, anterior, self.ignorar)
        self.paradas = self.paradas + 1 if mexeu <= FRACAO_RUIDO else 0
        if self.paradas >= CAPTURAS_PARADAS:
            return self._ler(atual, agora, "parou")
        espera = ESPERA_MAXIMA_S if mexeu > FRACAO_ANIMACAO else ESPERA_LENTA_S
        if agora - self.mudou_em >= espera:
            return self._ler(atual, agora, "espera")
        return False

    def registrar_resultado(self, texto_novo: bool) -> None:
        """Depois da leitura: um texto repetido aumenta a espera das mudanças pequenas."""
        if texto_novo:
            self.espera_pequena = 0.0
        else:
            self.espera_pequena = min(max(self.espera_pequena * 2, ESPERA_PEQUENA_INICIAL_S),
                                      ESPERA_PEQUENA_MAXIMA_S)

    def _aprender_icones(self, atual: np.ndarray, anterior: Optional[np.ndarray]) -> None:
        """Uma mudança pequena no mesmo lugar de uma das últimas vira ícone ignorado."""
        if anterior is None or anterior.shape != atual.shape:
            return
        caixa = caixa_da_mudanca(mudados(atual, anterior, self.ignorar))
        altura, largura = atual.shape[:2]
        pequena = caixa is not None and (
            caixa[2] - caixa[0] <= LARGURA_MAXIMA_ICONE * largura
            and caixa[3] - caixa[1] <= ALTURA_MAXIMA_ICONE * altura
        )
        if not pequena or caixa is None:
            self.caixas_recentes.append(None)
            return
        repetida = [antes for antes in self.caixas_recentes
                    if antes is not None and sobreposicao(caixa, antes) >= SOBREPOSICAO_ICONE]
        if not repetida:
            self.caixas_recentes.append(caixa)
            return
        if self.ignorar is None:
            self.ignorar = np.zeros(atual.shape[:2], dtype=bool)
        for x0, y0, x1, y1 in [caixa, *repetida]:
            self.ignorar[max(0, y0 - MARGEM_ICONE):y1 + MARGEM_ICONE,
                         max(0, x0 - MARGEM_ICONE):x1 + MARGEM_ICONE] = True
        self.caixas_recentes.clear()

    def _ler(self, atual: np.ndarray, agora: float, motivo: str) -> bool:
        self.motivo = motivo
        self.esperou = 0.0 if self.mudou_em is None else agora - self.mudou_em
        self.lida = atual
        self.lida_em = agora
        self.mudou_em = None
        self.paradas = 0
        return True
