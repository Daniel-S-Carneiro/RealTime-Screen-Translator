"""Seção do Hy-MT2 na tela de configurações: baixar, acompanhar, cancelar e apagar.

Só aparece com o Hy-MT2 escolhido na lista de motores. O download roda noutra thread e
continua se a tela for fechada; se o app for fechado, ele continua de onde parou.
"""

import threading

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import pacote_hymt2
from baixador import ErroDownload
from servidor_hymt2 import SERVIDOR

PASSOS = 1000  # a barra de progresso vai de 0 a isto
ESTILO_TEXTO = "color: #BBB; font-size: 12px; border: none;"


def _gb(quantidade: float) -> str:
    return f"{quantidade / 1e9:.2f}".replace(".", ",")


def texto_do_progresso(etapa: str, feito: int, total: int) -> str:
    """"Baixando x: 0,40 de 1,13 GB (35%)"; sem total, só a etapa."""
    if not total:
        return f"{etapa}..."
    return f"{etapa}: {_gb(feito)} de {_gb(total)} GB ({feito / total:.0%})"


class SecaoHyMT2(QWidget):
    """O que falta para usar o Hy-MT2 e os botões para resolver."""

    # (texto, passo da barra), vindos da thread do download
    avancou = Signal(str, int)
    # A mensagem final do download; vazia se deu tudo certo
    terminou = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._baixando = False
        self._cancelar = threading.Event()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.situacao = QLabel()
        self.situacao.setWordWrap(True)
        self.situacao.setStyleSheet(ESTILO_TEXTO)
        layout.addWidget(self.situacao)
        self.barra = QProgressBar()
        self.barra.setRange(0, PASSOS)
        self.barra.setTextVisible(False)
        layout.addWidget(self.barra)

        self.btn_baixar = QPushButton(
            f"Baixar o Hy-MT2 ({_gb(pacote_hymt2.TAMANHO_DOWNLOAD)} GB)"
        )
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_apagar = QPushButton("Apagar do disco")
        botoes = QHBoxLayout()
        for botao, acao in (
            (self.btn_baixar, self.baixar),
            (self.btn_cancelar, self._cancelar.set),
            (self.btn_apagar, self.apagar),
        ):
            getattr(botao.clicked, "connect")(lambda _marcado=False, fazer=acao: fazer())
            botoes.addWidget(botao)
        botoes.addStretch()
        layout.addLayout(botoes)

        getattr(self.avancou, "connect")(self._mostrar_avanco)
        getattr(self.terminou, "connect")(self._ao_terminar)
        self.atualizar()

    def mostrar(self, motor: str) -> None:
        """Aparece só com o Hy-MT2 escolhido na lista."""
        self.setVisible(motor == "hymt2")
        if not self._baixando:
            self.atualizar()

    def atualizar(self, aviso: str = "") -> None:
        """Relê o disco e mostra a situação; o aviso, se houver, vem antes."""
        instalado = pacote_hymt2.instalado()
        self.barra.setVisible(False)
        self.btn_cancelar.setVisible(False)
        self.btn_baixar.setVisible(not instalado)
        self.btn_apagar.setVisible(pacote_hymt2.tem_algo_no_disco())
        if instalado:
            texto = "Baixado e pronto para usar. Ocupa 1,2 GB no disco."
        else:
            texto = (
                "Ainda não foi baixado. Ele ocupa 1,2 GB no disco e vem dos sites oficiais da "
                "Tencent e do llama.cpp. Enquanto isso, o app traduz com o Argos."
            )
        self.situacao.setText(f"{aviso}\n{texto}" if aviso else texto)

    def baixar(self) -> None:
        """Começa ou continua o download, noutra thread."""
        if self._baixando:
            return
        self._baixando = True
        self._cancelar.clear()
        self.btn_baixar.setVisible(False)
        self.btn_apagar.setVisible(False)
        self.btn_cancelar.setVisible(True)
        self.barra.setValue(0)
        self.barra.setVisible(True)
        self.situacao.setText("Começando...")
        threading.Thread(target=self._instalar, daemon=True).start()

    def _instalar(self) -> None:
        """Roda noutra thread: não mexe em widgets, só emite os sinais."""
        try:
            pacote_hymt2.instalar(self._avisar, self._cancelar)
            mensagem = ""
        except ErroDownload as erro:
            mensagem = str(erro)
        except Exception as erro:  # pylint: disable=broad-exception-caught
            # Sem isto, um erro inesperado deixaria a tela "baixando" para sempre
            mensagem = f"Não consegui instalar o Hy-MT2: {erro}"
        self.terminou.emit(mensagem)

    def _avisar(self, etapa: str, feito: int, total: int) -> None:
        passo = int(PASSOS * feito / total) if total else 0
        self.avancou.emit(texto_do_progresso(etapa, feito, total), passo)

    def _mostrar_avanco(self, texto: str, passo: int) -> None:
        self.situacao.setText(texto)
        self.barra.setValue(passo)

    def _ao_terminar(self, mensagem: str) -> None:
        self._baixando = False
        self.atualizar(mensagem)
        if not mensagem:
            SERVIDOR.preparar()  # abre já, se o Hy-MT2 for o motor em uso

    def apagar(self) -> None:
        """Pergunta, fecha o servidor e apaga o que foi baixado."""
        resposta = QMessageBox.question(
            self, "Apagar o Hy-MT2",
            "Apagar o Hy-MT2 deste PC? Para usá-lo de novo, será preciso baixar "
            f"{_gb(pacote_hymt2.TAMANHO_DOWNLOAD)} GB outra vez.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        SERVIDOR.parar()
        try:
            pacote_hymt2.apagar()
            self.atualizar()
        except ErroDownload as erro:
            self.atualizar(str(erro))
