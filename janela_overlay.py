"""Overlay arrastável: captura a área, roda o OCR, traduz e mostra o resultado.

Importa as bibliotecas pesadas (OpenCV, captura de tela, OCR). O main.py carrega este
módulo numa thread, enquanto a tela de carregamento já está aparecendo.
"""

# pylint: disable=no-member

# 1. Imports da Biblioteca Padrão (Standard Library)
import ctypes
import os
import sys
import threading
import time
import traceback
import warnings
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from typing import Optional

# 2. Imports de Bibliotecas de Terceiros (Third-Party)
import cv2
import mss
import numpy as np
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

# 3. Imports Locais do Projeto (Local Application)
import aceleracao_gpu
import atalhos
import guia_inicial
import modo_automatico
import preferencias
from config_usuario import salvar_config
from gravador_auto import GravadorAuto
from motores_traducao import MOTORES, SEM_CHAVE
from ocr_engine import MotorOCR
from tradutor_engine import MotorTradutor
from interface_config import JanelaConfiguracao
from pipeline_ocr import reconhecer_texto
from servidor_hymt2 import SERVIDOR

# ==========================================
# CONFIGURAÇÃO DE PRODUÇÃO / AMBIENTE
# ==========================================
# Ligado só rodando pelo código: o app instalado não tem terminal para os logs, e a
# pasta do programa não aceita gravar os prints de depuração
DEBUG_MODE = not getattr(sys, "frozen", False)

DIRETORIO_PROJETO = os.path.dirname(os.path.abspath(__file__))
# Onde o "Salvar prints para o benchmark" (menu da bandeja) guarda as capturas
PASTA_DATASET = os.path.join(DIRETORIO_PROJETO, "benchmark", "dataset")
# Com a mesma opção, as sessões do modo automático (gravador_auto.py); o benchmark pula
# as pastas que começam com "_"
PASTA_AUTO = Path(PASTA_DATASET) / "_auto"

# Silencia avisos irritantes do PyTorch rodando na CPU
warnings.filterwarnings("ignore", category=UserWarning, module="torch")

# SetWindowDisplayAffinity: a janela fica de fora dos prints, gravações e transmissões
# (Windows 10 versão 2004 ou mais novo; nos anteriores, a chamada falha)
WDA_NONE = 0x00
WDA_EXCLUDEFROMCAPTURE = 0x11
# Sem a exclusão, a janela some por este tempo para a captura não pegar a tradução
ESPERA_JANELA_SUMIR_MS = 300


def log_debug(mensagem: str) -> None:
    """Imprime mensagens de log com timestamp apenas se o modo de debug estiver ativado."""
    if DEBUG_MODE:
        agora = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"[{agora}] {mensagem}")


def excluir_da_captura(hwnd: int, excluir: bool) -> bool:
    """Tira a janela (ou põe de volta) das capturas de tela; devolve se o Windows aceitou."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    return bool(user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE if excluir
                                                else WDA_NONE))


@dataclass(frozen=True)
class Leitura:
    """Uma leitura em andamento, que vai para a thread e volta pelos sinais."""

    numero: int  # a ordem das leituras: uma mais antiga nunca cobre uma mais nova
    geracao: int  # muda com o Limpar e ao salvar as configurações
    automatica: bool
    # A sessão gravada em que ela começou: a resposta que chega tarde fica nela
    gravador: Optional[GravadorAuto] = None

    def anotar(self, evento: str, **dados) -> None:
        """Anota um evento desta leitura na sessão gravada, se houver uma."""
        if self.gravador is not None:
            self.gravador.anotar(evento, leitura=self.numero, **dados)


class OverlayTradutor(QWidget):  # pylint: disable=too-many-instance-attributes
    """Janela de overlay arrastável que alterna entre Tradução e Configurações."""

    # Levam os resultados da thread de leitura de volta para a thread da interface.
    # O OCR terminou: (Leitura, se o texto é novo). A próxima leitura já pode começar,
    # enquanto esta ainda traduz
    leitura_concluida = Signal(object, bool)
    # A tradução chegou: (Leitura, texto)
    traducao_concluida = Signal(object, str)

    def __init__(self, motor_ocr: MotorOCR, motor_tradutor: MotorTradutor) -> None:
        super().__init__()
        self.ocr = motor_ocr
        self.tradutor = motor_tradutor
        self.posicao_mouse = None
        self.regiao_alvo: dict = {}
        self.idioma_atual = "en"
        self.processando = False
        self.salvar_para_benchmark = False
        self.btn_traduzir: Optional[QPushButton] = None

        self.paginas: Optional[QStackedWidget] = None
        self.label_texto: Optional[QLabel] = None
        self.combo_origem: Optional[QComboBox] = None
        self.combo_destino: Optional[QComboBox] = None

        self.widget_config: Optional[JanelaConfiguracao] = None
        self.tray_icon: Optional[QSystemTrayIcon] = None
        self.tamanho_antes_config: Optional[QSize] = None

        # Atalhos globais e a janela fora da captura (preferencias.json)
        self.registro_atalhos = atalhos.RegistroDeAtalhos()
        self.fora_da_captura = False  # o que o Windows aceitou, não só o que foi pedido
        self._escondida_para_captura = False
        self._estava_ativa = False

        # Modo automático (modo_automatico.py). A geração muda com o Limpar e ao salvar as
        # configurações: uma leitura de antes disso é descartada quando termina
        self.vigia = modo_automatico.Vigia()
        self.timer_auto = QTimer(self)
        self.timer_auto.setInterval(modo_automatico.INTERVALO_MS)
        getattr(self.timer_auto.timeout, "connect")(self._vigiar)
        self.btn_auto: Optional[QPushButton] = None
        self.geracao = 0
        self._ultimo_texto: Optional[str] = None  # o último texto lido pelo OCR
        # Cada leitura tem um número; uma tradução mais antiga que a da tela é descartada
        self._numero_leitura = 0
        self._numero_mostrado = 0
        self._regiao_vigiada: dict = {}  # a área da última captura do modo automático
        # A sessão do modo automático que está sendo gravada, se houver
        self.gravador: Optional[GravadorAuto] = None

        self.init_ui()
        self.init_tray_icon()
        self.aplicar_preferencias()
        # pylint: disable=no-member
        self.traducao_concluida.connect(self._exibir_resultado)
        self.leitura_concluida.connect(self._liberar_leitura)
        aplicativo = QApplication.instance()
        if aplicativo is not None:
            aplicativo.aboutToQuit.connect(self._fechar_gravacao)
            aplicativo.aboutToQuit.connect(SERVIDOR.encerrar)
            # Grava no disco as últimas traduções, que a thread do cache junta por 1 s
            if self.tradutor.cache is not None:
                aplicativo.aboutToQuit.connect(self.tradutor.cache.fechar)
        # Depois que a janela aparece: na primeira execução, pergunta como traduzir
        QTimer.singleShot(400, self.mostrar_guia_se_preciso)

    def mostrar_guia_se_preciso(self) -> None:
        """Na primeira execução (ou com um motor que saiu do app), pergunta como traduzir.

        O offline já fica salvo; a Azure e a outra chave abrem as configurações, e o guia
        só some quando a pessoa salvar ali.
        """
        if not guia_inicial.precisa_do_guia():
            return
        escolha = guia_inicial.perguntar(self)
        if escolha == guia_inicial.OFFLINE:
            salvar_config(SEM_CHAVE, self.tradutor.credenciais)
            self.tradutor.configurar(SEM_CHAVE, self.tradutor.credenciais)
            if self.widget_config:
                self.widget_config.selecionar_motor(SEM_CHAVE)
        elif escolha in (guia_inicial.AZURE, guia_inicial.OUTRA_CHAVE):
            if escolha == guia_inicial.AZURE and self.widget_config:
                self.widget_config.selecionar_motor("azure")
            self.ir_para_configuracao()

    def aplicar_preferencias(self) -> None:
        """Lê o preferencias.json: tira a janela da captura, registra os atalhos e liga ou
        desliga o cache das traduções em disco.

        Os atalhos que o Windows recusar (em geral, já usados por outro programa) aparecem
        num aviso da bandeja e na tela de configurações.
        """
        prefs = preferencias.carregar()
        if self.tradutor.cache is not None:
            self.tradutor.cache.ligar(prefs["cache_em_disco"])
        hwnd = int(self.winId())
        pedido = prefs["fora_da_captura"]
        self.fora_da_captura = excluir_da_captura(hwnd, pedido) and pedido
        if pedido and not self.fora_da_captura:
            log_debug("[CAPTURA] O Windows não tirou a janela da captura; ela vai sumir a "
                      "cada leitura.")
        falhas = self.registro_atalhos.registrar(hwnd, prefs["atalhos"])
        if self.widget_config:
            self.widget_config.mostrar_falhas_atalhos(falhas)
        if falhas and self.tray_icon:
            self.tray_icon.showMessage(
                "Atalhos que não funcionaram",
                "\n".join(f"{atalhos.ACOES[acao]}: {motivo}" for acao, motivo in falhas.items())
                + "\nTroque-os nas configurações (⚙).",
                QSystemTrayIcon.MessageIcon.Warning,
            )

    def nativeEvent(self, eventType, message):  # pylint: disable=invalid-name
        """Recebe os atalhos globais (WM_HOTKEY), que o Windows manda para esta janela."""
        acao = self.registro_atalhos.acao_da_mensagem(bytes(eventType), int(message))
        if acao is None:
            return super().nativeEvent(eventType, message)
        # Fora do tratamento da mensagem: a tradução chama o processEvents
        QTimer.singleShot(0, lambda: self._executar_atalho(acao))
        return True, 0

    def _executar_atalho(self, acao: str) -> None:
        """Faz o que o atalho pede, sem tirar o foco do jogo."""
        log_debug(f"[ATALHO] {acao}")
        if acao == "mostrar":
            if self.isVisible():
                self.hide()
            else:
                self._mostrar_sem_foco()
        elif acao == "limpar":
            self.resetar_overlay()
        elif acao == "automatico" and self.btn_auto is not None:
            if not self.isVisible():
                self._mostrar_sem_foco()
            self.btn_auto.toggle()
        elif acao == "traduzir":
            if self.paginas is not None and self.paginas.currentIndex() != 0:
                return
            if not self.isVisible():
                self._mostrar_sem_foco()
            self.processar_traducao_local()

    def _mostrar_sem_foco(self) -> None:
        """Mostra a janela sem ativá-la: o jogo continua recebendo o teclado."""
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.show()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

    def init_ui(self) -> None:
        """Configura a interface gráfica arrastável e empilhada."""
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.Window
        )

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        layout_raiz = QVBoxLayout()
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(0)

        self.paginas = QStackedWidget()
        self.montar_pagina_traducao()
        self.montar_pagina_configuracao()

        layout_raiz.addWidget(self.paginas)
        layout_rodape = QHBoxLayout()
        layout_rodape.addStretch()
        seletor_tamanho = QSizeGrip(self)
        layout_rodape.addWidget(seletor_tamanho)
        layout_raiz.addLayout(layout_rodape)

        self.setLayout(layout_raiz)
        self.setMinimumSize(300, 150)
        self.setGeometry(400, 400, 500, 180)

    def init_tray_icon(self) -> None:
        """Configura o ícone na bandeja do sistema (System Tray) e seu menu."""
        self.tray_icon = QSystemTrayIcon(self)

        # O ícone do app é definido no main.py
        icone = QApplication.windowIcon()
        if icone.isNull():  # build sem a pasta assets: usa o ícone genérico do Qt
            icone = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.tray_icon.setIcon(icone)
        self.tray_icon.setToolTip("Tradutor Gameplay")

        tray_menu = QMenu()

        acao_mostrar = QAction("Mostrar / Ocultar Overlay", self)
        # pylint: disable=no-member
        acao_mostrar.triggered.connect(self.alternar_visibilidade)
        tray_menu.addAction(acao_mostrar)

        acao_tela_inteira = QAction("Traduzir Tela Inteira (Em breve)", self)
        # pylint: disable=no-member
        acao_tela_inteira.triggered.connect(self.traduzir_tela_inteira)
        tray_menu.addAction(acao_tela_inteira)

        if DEBUG_MODE:
            acao_coleta = QAction("Salvar prints para o benchmark", self)
            acao_coleta.setCheckable(True)
            # pylint: disable=no-member
            acao_coleta.toggled.connect(self.alternar_coleta_benchmark)
            tray_menu.addAction(acao_coleta)

        if aceleracao_gpu.pode_instalar():
            acao_gpu = QAction("Ativar aceleração por GPU (NVIDIA)...", self)
            # pylint: disable=no-member
            acao_gpu.triggered.connect(self.abrir_instalador_gpu)
            tray_menu.addAction(acao_gpu)

        tray_menu.addSeparator()

        acao_sair = QAction("Encerrar Tradutor", self)
        # pylint: disable=no-member
        acao_sair.triggered.connect(QApplication.quit)
        tray_menu.addAction(acao_sair)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()
        self.tray_icon.activated.connect(self.evento_clique_bandeja)

    def evento_clique_bandeja(self, motivo) -> None:
        """Trata interações com o ícone da bandeja, como duplo clique."""
        if motivo == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.alternar_visibilidade()

    def alternar_visibilidade(self) -> None:
        """Alterna a visibilidade do overlay principal."""
        if self.isVisible():
            self.hide()
            log_debug("[UI] Overlay ocultado na bandeja.")
        else:
            self.show()
            self.activateWindow()
            log_debug("[UI] Overlay exibido.")

    def abrir_instalador_gpu(self) -> None:
        """Abre a janela que baixa o pacote GPU (o Windows pede permissão antes)."""
        aceleracao_gpu.abrir_instalador()

    def alternar_coleta_benchmark(self, ativo: bool) -> None:
        """Liga/desliga a coleta em benchmark/dataset.

        Cada "Traduzir Área" vai para a pasta do dia, e o modo automático grava a sessão
        inteira em _auto.
        """
        self.salvar_para_benchmark = ativo
        self._atualizar_gravacao()
        estado = "ligada" if ativo else "desligada"
        log_debug(f"[COLETA] Coleta de prints para o benchmark {estado}: {PASTA_DATASET}")

    def _atualizar_gravacao(self) -> None:
        """Grava a sessão enquanto a coleta e o modo automático estão ligados juntos."""
        if not (self.salvar_para_benchmark and self.timer_auto.isActive()):
            self._fechar_gravacao()
            return
        if self.gravador is not None:
            return
        try:
            self.gravador = GravadorAuto(PASTA_AUTO, {
                "motor": self.tradutor.motor,
                "origem": self.tradutor.origem,
                "destino": self.tradutor.destino,
                "area": self._regiao_da_area(),
                "detector": modo_automatico.parametros(),
            })
        except OSError as e:
            log_debug(f"[COLETA] Não consegui gravar a sessão: {e}")
            return
        # A sessão começa do zero, com a leitura do que está na tela: assim dá para
        # repetir o detector depois só com o que foi gravado
        self.vigia.reiniciar()
        self._ultimo_texto = None
        log_debug(f"[COLETA] Gravando a sessão do modo automático: {self.gravador.pasta}")

    def _fechar_gravacao(self) -> None:
        """Termina a sessão gravada, se houver uma."""
        if self.gravador is not None:
            self.gravador.fechar()
            log_debug(f"[COLETA] Sessão gravada: {self.gravador.pasta}")
            self.gravador = None

    def traduzir_tela_inteira(self) -> None:
        """Método placeholder para a futura funcionalidade de tradução em tela cheia."""
        log_debug("[AÇÃO] Função de tela inteira chamada (Pendente).")

    def ir_para_configuracao(self) -> None:
        """Navega para a página de configurações."""
        if self.paginas:
            # Os atalhos ficam desligados aqui: a tela precisa das teclas para gravá-los
            self.registro_atalhos.cancelar()
            # As configurações precisam de mais espaço que a tradução; o tamanho
            # original volta em voltar_para_traducao
            self.tamanho_antes_config = self.size()
            self.resize(max(self.width(), 460), max(self.height(), 520))
            self.paginas.setCurrentIndex(1)

    def montar_pagina_traducao(self) -> None:
        """Cria o painel principal de captura de tela e exibição com suporte a scroll."""
        widget_traducao = QWidget()
        layout = QVBoxLayout(widget_traducao)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        barra_controle = QHBoxLayout()
        btn_traduzir = QPushButton("Traduzir Área", widget_traducao)
        self.btn_traduzir = btn_traduzir
        # Quebra de linha no CSS para evitar o erro C0301 (Line too long)
        btn_traduzir.setStyleSheet("""
            QPushButton { 
                background-color: #0078D7; color: white; border: none; 
                padding: 4px 10px; border-radius: 3px; font-weight: bold; 
            }
            QPushButton:hover { background-color: #005A9E; }
        """)

        # Uso do decorador de pylint para suprimir avisos de no-member na classe do Qt
        # pylint: disable=no-member
        btn_traduzir.clicked.connect(self.processar_traducao_local)

        btn_limpar = QPushButton("Limpar", widget_traducao)
        btn_limpar.setStyleSheet("""
            QPushButton { 
                background-color: #555555; color: white; border: none; 
                padding: 4px 10px; border-radius: 3px; font-weight: bold; 
            }
            QPushButton:hover { background-color: #333333; }
        """)

        # pylint: disable=no-member
        btn_limpar.clicked.connect(self.resetar_overlay)

        # Ligado, lê a área sozinho quando o texto muda (modo_automatico.py)
        btn_auto = QPushButton("Auto", widget_traducao)
        btn_auto.setCheckable(True)
        btn_auto.setToolTip(
            "Modo automático: lê a área sozinho sempre que o texto mudar e parar de mexer."
        )
        btn_auto.setStyleSheet("""
            QPushButton {
                background-color: #555555; color: white; border: none;
                padding: 4px 10px; border-radius: 3px; font-weight: bold;
            }
            QPushButton:hover { background-color: #333333; }
            QPushButton:checked { background-color: #2E7D32; }
        """)
        btn_auto.toggled.connect(self._alternar_automatico)
        self.btn_auto = btn_auto

        btn_config = QPushButton("⚙️", widget_traducao)
        btn_config.setFixedSize(24, 24)
        btn_config.setStyleSheet("""
            QPushButton { 
                background-color: #444444; color: white; border: none; 
                border-radius: 3px; font-size: 14px; 
            }
            QPushButton:hover { background-color: #666666; }
        """)

        # pylint: disable=no-member
        btn_config.clicked.connect(self.ir_para_configuracao)

        btn_fechar = QPushButton("X", widget_traducao)
        btn_fechar.setFixedSize(24, 24)
        btn_fechar.setStyleSheet("""
            QPushButton { 
                background-color: rgba(200, 0, 0, 180); color: white; 
                border: none; border-radius: 3px; font-weight: bold; 
            }
            QPushButton:hover { background-color: rgba(255, 0, 0, 220); }
        """)

        # pylint: disable=no-member
        btn_fechar.clicked.connect(self.hide)

        barra_controle.addWidget(btn_traduzir)
        barra_controle.addWidget(btn_limpar)
        barra_controle.addWidget(btn_auto)
        barra_controle.addWidget(btn_config)
        barra_controle.addStretch()
        barra_controle.addWidget(btn_fechar)
        layout.addLayout(barra_controle)

        self.label_texto = QLabel(
            "Arraste esta janela sobre o texto e clique em 'Traduzir Área'",
            widget_traducao,
        )
        self.label_texto.setStyleSheet("""
            QLabel {
                color: #00FF00; 
                font-size: 16px; 
                font-family: 'Arial'; 
                font-weight: bold;
                background-color: transparent; 
                padding: 5px;
            }
        """)
        self.label_texto.setWordWrap(True)
        # Texto puro: mantém as quebras de parágrafo e não lê "<...>" do jogo como HTML
        self.label_texto.setTextFormat(Qt.TextFormat.PlainText)
        self.label_texto.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )

        scroll = QScrollArea(widget_traducao)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea { 
                background-color: rgba(0, 0, 0, 220); 
                border: 2px dashed #00FF00; 
                border-radius: 8px; 
            }
            QScrollBar:vertical { width: 10px; background: #222; }
            QScrollBar::handle:vertical { background: #555; border-radius: 5px; }
        """)
        scroll.setWidget(self.label_texto)

        layout.addWidget(scroll)

        if self.paginas is not None:
            self.paginas.addWidget(widget_traducao)

    def voltar_para_traducao(self) -> None:
        """Método seguro para mudar a página."""
        if self.paginas:
            self.paginas.setCurrentIndex(0)
        if self.tamanho_antes_config is not None:
            self.resize(self.tamanho_antes_config)
            self.tamanho_antes_config = None
        self.aplicar_preferencias()

    def montar_pagina_configuracao(self) -> None:
        """Cria o painel de configurações delegando para o arquivo importado."""
        self.widget_config = JanelaConfiguracao(
            callback_salvar=self.salvar_configuracoes,
            callback_voltar=self.voltar_para_traducao,
            resumo_memoria=self.tradutor.resumo_do_disco,
            apagar_memoria=self.tradutor.apagar_memoria,
        )
        if self.paginas:
            self.paginas.addWidget(self.widget_config)

    def salvar_configuracoes(self, novo_origem, novo_destino, motor, credenciais) -> None:
        """Aplica os novos idiomas e o motor de tradução selecionados.

        Se a língua de origem não carregar, o resto é aplicado com a língua anterior e a
        tela de configurações fica aberta, com o aviso.
        """
        # Uma leitura em andamento é da configuração anterior; o modo automático relê
        self.geracao += 1
        self.vigia.reiniciar()
        self._ultimo_texto = None
        if self.gravador is not None:
            self.gravador.anotar("reinicio")
        carregou = self._trocar_lingua_de_origem(novo_origem)
        if not carregou:
            novo_origem = self.idioma_atual
        self.tradutor.origem = novo_origem
        self.tradutor.destino = novo_destino
        self.tradutor.configurar(motor, credenciais)
        self.idioma_atual = novo_origem
        if self.label_texto:
            self.label_texto.setText(
                f"Idioma: {novo_origem} → {novo_destino} | Tradutor: {MOTORES[motor].nome_curto}"
            )
        if carregou:
            self.voltar_para_traducao()

    def _trocar_lingua_de_origem(self, codigo: str) -> bool:
        """Carrega a língua no OCR. Se falhar, a anterior continua e a tela avisa."""
        try:
            self.ocr.alterar_idioma(codigo)
            return True
        except Exception as e:  # pylint: disable=broad-exception-caught
            log_debug(f"[ERRO] Não carregou a língua {codigo}: {str(e)}")
            if DEBUG_MODE:
                traceback.print_exc()
            if self.widget_config:
                self.widget_config.avisar_lingua_nao_carregada(self.idioma_atual)
            return False

    def mousePressEvent(self, event) -> None:
        """Captura o clique inicial do mouse para arrastar."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.posicao_mouse = event.globalPosition().toPoint()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Calcula o deslocamento da janela conforme o mouse arrasta."""
        if self.posicao_mouse is not None:
            deslocamento = event.globalPosition().toPoint() - self.posicao_mouse
            self.move(self.x() + deslocamento.x(), self.y() + deslocamento.y())
            self.posicao_mouse = event.globalPosition().toPoint()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """Limpa a posição do mouse ao soltar o clique."""
        self.posicao_mouse = None
        super().mouseReleaseEvent(event)

    def resetar_overlay(self) -> None:
        """Reseta o texto para o padrão e força a janela ao tamanho inicial.

        Uma leitura que ainda estiver rodando é descartada quando terminar.
        """
        self.geracao += 1
        if self.label_texto is not None:
            log_debug("[AÇÃO] Resetando conteúdo do overlay...")
            self.label_texto.setText(
                "Arraste esta janela sobre o texto e clique em 'Traduzir Área'"
            )
        self.resize(500, 180)

    def _regiao_da_area(self) -> dict:
        """A área útil da janela (sem a barra de botões e o rodapé), em pixels da tela."""
        tela = QApplication.screenAt(self.geometry().center())
        fator_dpi = tela.devicePixelRatio() if tela else 1.0

        geo = self.geometry()
        x_inicial = geo.x() + 5
        y_inicial = geo.y() + 35
        x_final = geo.x() + geo.width() - 5
        y_final = geo.y() + geo.height() - 20

        # MSS exige width e height em vez de x_final e y_final
        return {
            "top": int(y_inicial * fator_dpi),
            "left": int(x_inicial * fator_dpi),
            "width": int((x_final - x_inicial) * fator_dpi),
            "height": int((y_final - y_inicial) * fator_dpi),
        }

    @staticmethod
    def _capturar(regiao: dict) -> np.ndarray:
        """O print da região com o MSS, em BGR, direto na memória."""
        with mss.MSS() as sct:
            sct_img = sct.grab(regiao)
        return cv2.cvtColor(np.array(sct_img), cv2.COLOR_BGRA2BGR)

    def processar_traducao_local(self) -> None:
        """Etapa 1: calcula a área útil e, se a janela aparece na captura, esconde-a."""
        if self.label_texto is None or self.processando:
            return

        log_debug("[AÇÃO] Traduzir Área (botão ou atalho)")

        # Impede um segundo OCR enquanto o primeiro ainda roda (o motor não é thread-safe)
        self.processando = True
        if self.btn_traduzir is not None:
            self.btn_traduzir.setEnabled(False)
        self.label_texto.setText("Processando...")
        self.regiao_alvo = self._regiao_da_area()

        if self.fora_da_captura:
            # A captura não vê a janela: lê a tela sem escondê-la, e nada pisca
            QTimer.singleShot(0, self._executar_print_e_ocr)
            return

        self._estava_ativa = self.isActiveWindow()
        self._escondida_para_captura = True
        self.setVisible(False)
        QApplication.processEvents()
        QTimer.singleShot(ESPERA_JANELA_SUMIR_MS, self._executar_print_e_ocr)

    def _voltar_depois_da_captura(self) -> None:
        """Mostra de novo a janela escondida para a captura; o foco só volta se ela o tinha."""
        if not self._escondida_para_captura:
            return
        self._escondida_para_captura = False
        if self._estava_ativa:
            self.setVisible(True)
            self.activateWindow()
        else:
            self._mostrar_sem_foco()

    def _executar_print_e_ocr(self) -> None:
        """Etapa 2: Tira o print (thread da interface) e dispara o OCR em segundo plano."""
        try:
            log_debug(
                f"[PROCESSO] Tirando print da região física real: {self.regiao_alvo}"
            )

            # 1. Captura da imagem bruta com MSS (BGRA -> BGR, direto na memória)
            imagem = self._capturar(self.regiao_alvo)
        except Exception as e:  # pylint: disable=broad-exception-caught
            log_debug(f"[ERRO CRÍTICO] Captura falhou: {str(e)}")
            if DEBUG_MODE:
                traceback.print_exc()
            self._voltar_depois_da_captura()
            self._liberar_ocr()
            if self.label_texto is not None:
                self.label_texto.setText(f"Erro: {str(e)}")
            return

        # 2. Restaura interface para o usuário; ela continua respondendo durante o OCR
        self._voltar_depois_da_captura()
        self._iniciar_leitura(imagem)

    def _iniciar_leitura(self, imagem: np.ndarray, captada_em: Optional[float] = None) -> None:
        """Dispara o OCR e a tradução numa thread; os resultados voltam pelos sinais.

        captada_em é o time.monotonic() da captura, só nas leituras automáticas.
        """
        # Fallback seguro caso a janela de configuração ainda não tenha definido o idioma
        idioma_origem = "en"
        if self.widget_config and self.widget_config.combo_origem:
            idioma_origem = self.widget_config.combo_origem.currentData()
        self.processando = True
        self._numero_leitura += 1
        leitura = Leitura(
            self._numero_leitura, self.geracao, captada_em is not None, self.gravador
        )
        if leitura.gravador is not None and captada_em is not None:
            leitura.anotar(
                "leitura", automatica=True, captada_em=leitura.gravador.segundos(captada_em),
                motivo=self.vigia.motivo, esperou=round(self.vigia.esperou, 3),
            )
        else:
            leitura.anotar("leitura", automatica=False)
        threading.Thread(
            target=self._processar_em_segundo_plano,
            args=(imagem, idioma_origem, leitura),
            daemon=True,
        ).start()

    def _processar_em_segundo_plano(
        self, imagem: np.ndarray, idioma_origem: str, leitura: Leitura
    ) -> None:
        """Etapa 3 (thread separada): imagem -> OCR -> limpeza -> tradução.

        Não mexe em widgets aqui: os resultados voltam pelos sinais. Assim que o OCR
        termina, o leitura_concluida libera a próxima leitura, e a tradução segue nesta
        thread: no modo automático, a fala seguinte é lida enquanto a anterior traduz. Um
        texto vazio ou igual ao da última leitura não é traduzido no modo automático, e a
        tradução que está na tela fica.
        """
        liberou = False
        try:
            log_debug("[PROCESSO] Enviando imagem para o pipeline de OCR...")
            inicio = time.perf_counter()
            reconhecimento = reconhecer_texto(imagem, self.ocr, idioma=idioma_origem)
            segundos_ocr = time.perf_counter() - inicio
            texto_final = reconhecimento.texto
            tempos = ", ".join(
                f"{etapa} {segundos:.2f}s" for etapa, segundos in reconhecimento.tempos.items()
            )
            log_debug(f"[TEMPOS] {tempos}")
            log_debug(f"[TEXTO PRONTO PARA TRADUÇÃO] '{texto_final}'")

            # As leituras do modo automático não vão para estes arquivos: seriam dezenas por
            # minuto. Com a coleta ligada, o gravador da sessão guarda as de texto novo
            if DEBUG_MODE and not leitura.automatica:
                cv2.imwrite(os.path.join(DIRETORIO_PROJETO, "captura.png"), imagem)
                cv2.imwrite(
                    os.path.join(DIRETORIO_PROJETO, "processada.png"),
                    reconhecimento.imagem_ocr,
                )
            if self.salvar_para_benchmark and not leitura.automatica:
                self._salvar_no_dataset(imagem, texto_final)

            novo = bool(texto_final.strip()) and texto_final != self._ultimo_texto
            if texto_final.strip():
                self._ultimo_texto = texto_final
            leitura.anotar("ocr", segundos=round(segundos_ocr, 3), texto=texto_final, novo=novo)
            if novo and leitura.gravador is not None:
                leitura.gravador.leitura(leitura.numero, imagem, texto_final)
            # O OCR está livre: a próxima leitura pode começar enquanto esta traduz
            self.leitura_concluida.emit(leitura, novo)
            liberou = True
            if leitura.automatica and not novo:
                return
            if not texto_final.strip():
                self.traducao_concluida.emit(leitura, "[Nenhum texto detectado]")
                return

            # Tradução: o motor escolhido e, se ele falhar, as reservas (tradutor_engine)
            log_debug(f"[PROCESSO] Enviando para o Tradutor (leitura {leitura.numero})...")
            inicio = time.perf_counter()
            texto_traduzido = self.tradutor.traduzir_texto(texto_final)
            leitura.anotar(
                "traducao", segundos=round(time.perf_counter() - inicio, 3),
                motor=self.tradutor.motor, texto=texto_traduzido,
            )
            log_debug(f"[RESULTADO TRADUÇÃO] (leitura {leitura.numero}) '{texto_traduzido}'")
            self.traducao_concluida.emit(leitura, texto_traduzido)

        except Exception as e:  # pylint: disable=broad-exception-caught
            log_debug(f"[ERRO CRÍTICO] Pipeline falhou: {str(e)}")
            if DEBUG_MODE:
                traceback.print_exc()
            leitura.anotar("erro", mensagem=str(e))
            if not liberou:
                self.leitura_concluida.emit(leitura, False)
            self.traducao_concluida.emit(leitura, f"Erro: {str(e)}")

    def _salvar_no_dataset(self, imagem: np.ndarray, texto_ocr: str) -> None:
        """Guarda o print e o texto lido como rascunho de gabarito para o benchmark.

        Cada dia de coleta tem a sua pasta (benchmark/dataset/AAAA-MM-DD), para o
        benchmark poder rodar só num período.
        """
        agora = datetime.now()
        pasta = os.path.join(PASTA_DATASET, agora.strftime("%Y-%m-%d"))
        os.makedirs(pasta, exist_ok=True)
        nome = agora.strftime("coleta_%Y%m%d_%H%M%S")
        cv2.imwrite(os.path.join(pasta, f"{nome}.png"), imagem)
        caminho_rascunho = os.path.join(pasta, f"{nome}.rascunho.txt")
        with open(caminho_rascunho, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto_ocr + "\n")
        log_debug(f"[COLETA] Print salvo para o benchmark: {pasta}\\{nome}.png")

    def _liberar_ocr(self) -> None:
        """Deixa a próxima leitura começar (thread da interface)."""
        self.processando = False
        if self.btn_traduzir is not None:
            self.btn_traduzir.setEnabled(True)

    def _liberar_leitura(self, leitura: Leitura, texto_novo: bool) -> None:
        """O OCR terminou (thread da interface): libera a próxima leitura."""
        self._liberar_ocr()
        if leitura.automatica:
            self.vigia.registrar_resultado(texto_novo=texto_novo)

    def _exibir_resultado(self, leitura: Leitura, texto: str) -> None:
        """Etapa 4 (thread da interface): mostra a tradução.

        Uma resposta atrasada não apaga a nova: a tradução de uma leitura mais antiga que
        a da tela é descartada, e também a de uma leitura começada antes do Limpar ou de
        salvar as configurações, ou a de uma leitura automática, se o modo foi desligado.
        """
        if (leitura.geracao != self.geracao or leitura.numero < self._numero_mostrado
                or (leitura.automatica and not self.timer_auto.isActive())):
            log_debug(f"[RESULTADO] Leitura {leitura.numero} descartada: ficou para trás.")
            leitura.anotar("descartada")
            return
        if texto and self.label_texto is not None:
            self.label_texto.setText(texto)
            self._numero_mostrado = leitura.numero
            leitura.anotar("mostrada")

    def _alternar_automatico(self, ligado: bool) -> None:
        """Liga ou desliga o modo automático (botão Auto ou atalho)."""
        if ligado and not self.fora_da_captura:
            if self.btn_auto is not None:
                self.btn_auto.blockSignals(True)
                self.btn_auto.setChecked(False)
                self.btn_auto.blockSignals(False)
            if self.label_texto is not None:
                self.label_texto.setText(
                    "O modo automático precisa da janela fora da captura: ligue a opção em "
                    "⚙ → Atalhos e janela. Ela funciona no Windows 10 versão 2004 ou mais novo."
                )
            return
        if ligado:
            self.vigia.reiniciar()
            self._ultimo_texto = None
            self.timer_auto.start()
        else:
            self.timer_auto.stop()
        self._atualizar_gravacao()
        log_debug(f"[AUTO] Modo automático {'ligado' if ligado else 'desligado'}.")

    def _vigiar(self) -> None:
        """A cada INTERVALO_MS: captura a área e, se o texto mudou e parou, lê.

        Enquanto o OCR roda, só captura se a sessão estiver sendo gravada; o detector não
        olha essas capturas.
        """
        if (not self.isVisible()
                or (self.paginas is not None and self.paginas.currentIndex() != 0)
                or (self.processando and self.gravador is None)):
            return
        regiao = self._regiao_da_area()
        if regiao != self._regiao_vigiada:
            # A janela andou ou mudou de tamanho: os ícones que piscavam ficaram em outro lugar
            self.vigia.esquecer_icones()
            self._regiao_vigiada = regiao
            if self.gravador is not None:
                self.gravador.anotar("area", area=regiao)
        try:
            imagem = self._capturar(regiao)
        except Exception as e:  # pylint: disable=broad-exception-caught
            log_debug(f"[AUTO] Captura falhou: {str(e)}")
            return
        agora = time.monotonic()
        if self.gravador is not None:
            self.gravador.captura(imagem, agora, ocupada=self.processando)
        if not self.processando and self.vigia.observar(imagem, agora):
            log_debug("[AUTO] A área mudou: lendo.")
            self._iniciar_leitura(imagem, captada_em=agora)
