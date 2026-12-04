"""Módulo contendo a interface de configurações para o tradutor."""

import json
import threading
from typing import Callable, Any, Optional
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QKeySequenceEdit,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
import aceleracao_gpu
import atalhos
import preferencias
from cache_traducoes import MAXIMO_LINHAS
from config_usuario import carregar_config, salvar_config
from gerenciador_idiomas import JanelaGerenciarIdiomas
from motores_traducao import (
    MOTORES,
    ErroMotor,
    consultar_uso_deepl,
    motor_valido,
    traduzir_com,
)
from secao_hymt2 import SecaoHyMT2
import uso_motores

ROTULOS_CAMPOS = {"chave": "Chave:", "regiao": "Região:"}
FRASE_TESTE = "Welcome, adventurer! Your quest begins now."
ESTILO_TEXTO_AJUDA = "color: #BBB; font-size: 12px; border: none;"

# O que o app não consegue saber pela chave de cada motor que conta o uso sozinho
AVISOS_USO = {
    "azure": (
        "A chave não diz se o recurso é F0 (grátis: ao passar do limite, a Azure só "
        "recusa) ou S1 (pago por uso). Confira o tipo de preço do recurso no portal do Azure."
    ),
    "google_cloud": (
        "O Google não informa o uso pela chave e cobra o que passar do grátis. Para "
        'garantir, use o link "Limitar o uso por dia" e defina uns 16.000 caracteres por dia.'
    ),
}


def _milhar(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def _porcentagem(parte: int, total: int) -> str:
    return f"{parte / total:.1%}".replace(".", ",") if total else "0%"


def _tamanho(bytes_no_disco: int) -> str:
    """O tamanho de um arquivo, em KB até 1 MB e em MB com uma casa depois disso."""
    if bytes_no_disco < 1_000_000:
        return f"{max(bytes_no_disco // 1000, 1)} KB"
    return f"{bytes_no_disco / 1_000_000:.1f} MB".replace(".", ",")


def texto_da_memoria(resumo: Optional[tuple]) -> str:
    """A frase da seção "Memória de traduções" para o resumo do cache em disco.

    resumo é (linhas, bytes), com as linhas None se o cache está desligado, ou None sem
    cache nenhum.
    """
    if resumo is None:
        return ""
    linhas, bytes_no_disco = resumo
    if linhas is None:
        texto = "Desligado: o app lembra as traduções só enquanto está aberto."
        if bytes_no_disco:
            texto += (f" Ainda há {_tamanho(bytes_no_disco)} guardados de antes; o botão "
                      "abaixo os apaga.")
        return texto
    return (f"Guardadas neste PC: {_milhar(linhas)} linhas ({_tamanho(bytes_no_disco)}), de "
            f"no máximo {_milhar(MAXIMO_LINHAS)}. As menos usadas saem primeiro.")


class SecaoUso(QWidget):
    """Uso do mês e trava de custo do motor escolhido (só aparece nos motores pagos)."""

    # (motor, texto): o uso oficial do DeepL chega de outra thread
    uso_consultado = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._motor = ""

        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.texto.setStyleSheet(ESTILO_TEXTO_AJUDA)
        layout.addWidget(self.texto)

        # Texto curto: o QCheckBox não quebra linha e o overlay pode ser estreito
        self.check_trava = QCheckBox("Parar ao chegar no limite grátis do mês")
        self.check_trava.setToolTip(
            "Vale para o Azure e o Google Cloud. Ao chegar no limite, o app usa as "
            "reservas (os outros motores com chave e o Offline) até o mês virar."
        )
        self.check_trava.setStyleSheet("color: #DDD; font-size: 12px;")
        self.check_trava.setChecked(uso_motores.trava_ligada())
        layout.addWidget(self.check_trava)

        getattr(self.uso_consultado, "connect")(self._mostrar_uso_oficial)

    def mostrar(self, motor: str, credenciais: dict) -> None:
        """Atualiza a seção para o motor escolhido; credenciais é o dict de todos."""
        self._motor = motor
        info = MOTORES[motor]
        self.setVisible(info.limite_gratis > 0)
        self.check_trava.setVisible(info.trava_de_custo)
        if motor == "deepl":
            self._consultar_deepl(credenciais.get("deepl", {}))
        elif info.limite_gratis:
            usado = uso_motores.usado_no_mes(motor)
            texto = (
                f"Uso este mês, contado por este app: {_milhar(usado)} de "
                f"{_milhar(info.limite_gratis)} caracteres grátis "
                f"({_porcentagem(usado, info.limite_gratis)})."
            )
            if usado >= info.limite_gratis and uso_motores.trava_ligada():
                texto += " Limite atingido: até o mês virar, o app usa as reservas."
            self.texto.setText(f"{texto}\n{AVISOS_USO[motor]}")

    def _consultar_deepl(self, credenciais_deepl: dict) -> None:
        if not credenciais_deepl.get("chave", "").strip():
            self.texto.setText("Cole a chave do DeepL e clique em Testar para ver o uso do mês.")
            return
        self.texto.setText("Consultando o uso do mês no DeepL...")
        threading.Thread(
            target=self._buscar_uso_deepl, args=(dict(credenciais_deepl),), daemon=True
        ).start()

    def _buscar_uso_deepl(self, credenciais_deepl: dict) -> None:
        """Roda em outra thread: não mexe em widgets, só emite o texto."""
        try:
            usado, limite = consultar_uso_deepl(credenciais_deepl)
        except ErroMotor as erro:
            self.uso_consultado.emit("deepl", f"Não consegui consultar o uso no DeepL: {erro}")
            return
        if credenciais_deepl["chave"].strip().endswith(":fx"):
            plano = "Plano Free: ao chegar no limite, o DeepL só recusa as traduções, sem cobrança."
        else:
            plano = "Plano Pro: o DeepL cobra pelo uso."
        self.uso_consultado.emit(
            "deepl",
            f"Uso oficial do DeepL este mês: {_milhar(usado)} de {_milhar(limite)} "
            f"caracteres ({_porcentagem(usado, limite)}).\n{plano}",
        )

    def _mostrar_uso_oficial(self, motor: str, texto: str) -> None:
        if motor == self._motor:  # a pessoa pode ter trocado de motor durante a consulta
            self.texto.setText(texto)

# Línguas que o app lê (códigos do EasyOCR). O RapidOCR cobre as de ocr_engine.LINGUAS_RAPID;
# as outras escritas são lidas pelo EasyOCR
TODOS_IDIOMAS = {
    "Abaza": "abq",
    "Adyghe": "ady",
    "Afrikaans": "af",
    "Albanian": "sq",
    "Angika": "ang",
    "Arabic": "ar",
    "Assamese": "as",
    "Avar": "ava",
    "Azerbaijani": "az",
    "Belarusian": "be",
    "Bengali": "bn",
    "Bhojpuri": "bho",
    "Bihari": "bh",
    "Bosnian": "bs",
    "Bulgarian": "bg",
    "Chechen": "che",
    "Chinese (simplified)": "ch_sim",
    "Chinese (traditional)": "ch_tra",
    "Croatian": "hr",
    "Czech": "cs",
    "Danish": "da",
    "Dargwa": "dar",
    "Dutch": "nl",
    "English": "en",
    "Estonian": "et",
    "French": "fr",
    "German": "de",
    "Goan Konkani": "gom",
    "Hindi": "hi",
    "Hungarian": "hu",
    "Icelandic": "is",
    "Indonesian": "id",
    "Ingush": "inh",
    "Irish": "ga",
    "Italian": "it",
    "Japanese": "ja",
    "Kabardian": "kbd",
    "Kannada": "kn",
    "Korean": "ko",
    "Kurdish": "ku",
    "Lak": "lbe",
    "Latin": "la",
    "Latvian": "lv",
    "Lezghian": "lez",
    "Lithuanian": "lt",
    "Magahi": "mah",
    "Maithili": "mai",
    "Malay": "ms",
    "Maltese": "mt",
    "Maori": "mi",
    "Marathi": "mr",
    "Mongolian": "mn",
    "Nagpuri": "sck",
    "Nepali": "ne",
    "Newari": "new",
    "Norwegian": "no",
    "Occitan": "oc",
    "Pali": "pi",
    "Persian (Farsi)": "fa",
    "Polish": "pl",
    "Portuguese": "pt",
    "Romanian": "ro",
    "Russian": "ru",
    "Serbian (cyrillic)": "rs_cyrillic",
    "Serbian (latin)": "rs_latin",
    "Slovak": "sk",
    "Slovenian": "sl",
    "Spanish": "es",
    "Swahili": "sw",
    "Swedish": "sv",
    "Tabassaran": "tab",
    "Tagalog": "tl",
    "Tajik": "tjk",
    "Tamil": "ta",
    "Telugu": "te",
    "Thai": "th",
    "Turkish": "tr",
    "Ukrainian": "uk",
    "Urdu": "ur",
    "Uyghur": "ug",
    "Uzbek": "uz",
    "Vietnamese": "vi",
    "Welsh": "cy",
}


class SecaoGpu(QWidget):
    """Seção "Aceleração por GPU": diz se o app usa a placa NVIDIA e oferece o
    download que ficou para depois da instalação."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        titulo = QLabel("Aceleração por GPU")
        titulo.setStyleSheet("color: white; font-size: 14px; font-weight: bold; border: none;")
        layout.addWidget(titulo)

        self.situacao = QLabel()
        self.situacao.setWordWrap(True)
        self.situacao.setStyleSheet(ESTILO_TEXTO_AJUDA)
        layout.addWidget(self.situacao)

        self.btn_baixar = QPushButton("Baixar aceleração por GPU (2,5 GB)")
        self.btn_baixar.setToolTip("O Windows vai pedir permissão de administrador.")
        getattr(self.btn_baixar.clicked, "connect")(self._baixar)
        layout_botao = QHBoxLayout()
        layout_botao.addWidget(self.btn_baixar)
        layout_botao.addStretch()
        layout.addLayout(layout_botao)
        self.atualizar()

    def atualizar(self) -> None:
        """Relê a situação: o download roda em outra janela e pode ter terminado."""
        self.situacao.setText(aceleracao_gpu.descrever_situacao())
        self.btn_baixar.setVisible(aceleracao_gpu.pode_instalar())

    def _baixar(self) -> None:
        aceleracao_gpu.abrir_instalador()

    def showEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Toda vez que a tela de configurações aparece, a situação é atualizada."""
        super().showEvent(event)
        self.atualizar()


class SecaoAtalhos(QWidget):
    """Seção "Atalhos e janela": os atalhos globais e a janela fora da captura.

    Lê e grava o preferencias.json; o overlay registra os atalhos quando a tela de
    configurações fecha.
    """

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        titulo = QLabel("Atalhos e janela")
        titulo.setStyleSheet("color: white; font-size: 14px; font-weight: bold; border: none;")
        layout.addWidget(titulo)

        ajuda = QLabel(
            "Os atalhos funcionam com o jogo em primeiro plano. Clique no campo e aperte a "
            "combinação; o X do campo tira o atalho."
        )
        ajuda.setWordWrap(True)
        ajuda.setStyleSheet(ESTILO_TEXTO_AJUDA)
        layout.addWidget(ajuda)

        grade = QGridLayout()
        self.campos: dict[str, QKeySequenceEdit] = {}
        for linha, (acao, nome) in enumerate(atalhos.ACOES.items()):
            rotulo = QLabel(nome)
            rotulo.setStyleSheet("color: #DDD; font-size: 13px; border: none;")
            campo = QKeySequenceEdit()
            campo.setMaximumSequenceLength(1)
            campo.setClearButtonEnabled(True)
            grade.addWidget(rotulo, linha, 0)
            grade.addWidget(campo, linha, 1)
            self.campos.update({acao: campo})
        layout.addLayout(grade)

        self.check_captura = QCheckBox("Esconder a janela de prints e transmissões")
        self.check_captura.setToolTip(
            "Assim o app lê o jogo sem ler a própria tradução, e a janela não pisca a cada "
            "leitura. Desligue se quiser mostrar a tradução numa transmissão ou gravação: aí "
            "a janela some por um instante a cada leitura, como no Windows anterior ao 10 "
            "versão 2004."
        )
        self.check_captura.setStyleSheet("color: #DDD; font-size: 12px;")
        layout.addWidget(self.check_captura)

        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet("color: #FFB74D; font-size: 12px; border: none;")
        self.aviso.hide()
        layout.addWidget(self.aviso)
        self.carregar()

    def carregar(self) -> None:
        """Mostra o que está salvo (desfaz o que foi mudado sem salvar)."""
        prefs = preferencias.carregar()
        for acao, campo in self.campos.items():
            campo.setKeySequence(QKeySequence.fromString(
                prefs["atalhos"].get(acao, ""), QKeySequence.SequenceFormat.PortableText
            ))
        self.check_captura.setChecked(prefs["fora_da_captura"])

    def ler(self) -> dict:
        """As preferências como estão na tela."""
        return {
            "atalhos": {
                acao: campo.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
                for acao, campo in self.campos.items()
            },
            "fora_da_captura": self.check_captura.isChecked(),
        }

    def validar_e_salvar(self) -> bool:
        """Grava as preferências; com um atalho que não dá para usar, avisa e não grava."""
        prefs = self.ler()
        encontrados = atalhos.problemas(prefs["atalhos"])
        if encontrados:
            self.mostrar_falhas(encontrados)
            return False
        try:
            preferencias.salvar(prefs)
        except OSError as erro:
            self.aviso.setText(f"Não consegui salvar os atalhos: {erro}")
            self.aviso.show()
            return False
        self.aviso.hide()
        return True

    def mostrar_falhas(self, falhas: dict) -> None:
        """Os atalhos com problema, {ação: motivo}; sem nenhum, o aviso some."""
        self.aviso.setText("\n".join(
            f"{atalhos.ACOES.get(acao, acao)}: {motivo}." for acao, motivo in falhas.items()
        ))
        self.aviso.setVisible(bool(falhas))


class SecaoMemoria(QWidget):
    """Seção "Memória de traduções": o cache em disco (cache_traducoes.py), desde 04/12/2026.

    A caixa vai para o preferencias.json no Salvar, e o overlay liga ou desliga o cache ao
    voltar. O botão Apagar age na hora, depois de confirmar.
    """

    def __init__(
        self,
        resumo: Optional[Callable[[], Optional[tuple]]] = None,
        apagar: Optional[Callable[[], bool]] = None,
    ) -> None:
        super().__init__()
        self._resumo = resumo
        self._apagar = apagar
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        titulo = QLabel("Memória de traduções")
        titulo.setStyleSheet("color: white; font-size: 14px; font-weight: bold; border: none;")
        layout.addWidget(titulo)

        self.check_disco = QCheckBox("Guardar as traduções no disco")
        self.check_disco.setToolTip(
            "Uma linha já traduzida não é pedida de novo ao serviço, nem depois de fechar o "
            "app: poupa a cota das chaves e o tempo. As traduções ficam só neste PC. "
            "Desligado, o app lembra até 5.000 linhas enquanto está aberto."
        )
        self.check_disco.setStyleSheet("color: #DDD; font-size: 12px;")
        layout.addWidget(self.check_disco)

        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.texto.setStyleSheet(ESTILO_TEXTO_AJUDA)
        layout.addWidget(self.texto)

        linha_botao = QHBoxLayout()
        self.btn_apagar = QPushButton("Apagar as traduções guardadas")
        getattr(self.btn_apagar.clicked, "connect")(self._confirmar_e_apagar)
        self.btn_apagar.setVisible(apagar is not None)
        linha_botao.addWidget(self.btn_apagar)
        linha_botao.addStretch()
        layout.addLayout(linha_botao)

        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet("color: #FFB74D; font-size: 12px; border: none;")
        self.aviso.hide()
        layout.addWidget(self.aviso)
        self.carregar()

    def carregar(self) -> None:
        """Mostra o que está salvo e quanto o cache ocupa agora."""
        self.check_disco.setChecked(preferencias.carregar()["cache_em_disco"])
        self.aviso.hide()
        self.atualizar()

    def atualizar(self) -> None:
        """Relê quantas linhas estão guardadas."""
        texto = texto_da_memoria(self._resumo() if self._resumo is not None else None)
        self.texto.setText(texto)
        self.texto.setVisible(bool(texto))

    def salvar(self) -> bool:
        """Grava a caixa no preferencias.json; sem conseguir, avisa e devolve False."""
        try:
            preferencias.salvar({"cache_em_disco": self.check_disco.isChecked()})
        except OSError as erro:
            self.aviso.setText(f"Não consegui salvar a memória de traduções: {erro}")
            self.aviso.show()
            return False
        return True

    def _confirmar_e_apagar(self) -> None:
        if self._apagar is None:
            return
        resposta = QMessageBox.question(
            self,
            "Apagar as traduções guardadas",
            "Apagar todas as traduções guardadas, no disco e na memória?\n\nNão dá para "
            "desfazer. As linhas voltam a ser pedidas ao serviço, o que gasta a cota das "
            "chaves.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if resposta != QMessageBox.StandardButton.Yes:
            return
        if self._apagar():
            self.aviso.hide()
        else:
            self.aviso.setText(
                "Não consegui apagar todas as traduções guardadas. Feche outras janelas do "
                "app e tente de novo."
            )
            self.aviso.show()
        self.atualizar()


class JanelaConfiguracao(QWidget):  # pylint: disable=too-many-instance-attributes
    """Componente isolado para a interface de configurações."""

    # Leva o resultado do botão "Testar" (feito em outra thread) de volta para a interface
    resultado_teste = Signal(str)

    def __init__(
        self,
        callback_salvar: Callable[[Any, Any, str, dict], None],
        callback_voltar: Callable[[], None],
        resumo_memoria: Optional[Callable[[], Optional[tuple]]] = None,
        apagar_memoria: Optional[Callable[[], bool]] = None,
    ) -> None:
        """resumo_memoria e apagar_memoria vêm do MotorTradutor (o cache em disco)."""
        super().__init__()
        self.callback_salvar = callback_salvar
        self.callback_voltar = callback_voltar

        self.combo_origem: QComboBox = QComboBox()
        self.combo_destino: QComboBox = QComboBox()
        self.janela_extra: Optional[JanelaGerenciarIdiomas] = None

        # Motor de tradução: as chaves de todos os motores ficam aqui até o "Salvar"
        config = carregar_config()
        self.credenciais: dict = config["credenciais"]
        self.combo_motor = QComboBox()
        # Deixa o combo encolher com a janela em vez de forçar rolagem lateral
        self.combo_motor.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.combo_motor.setMinimumContentsLength(12)
        for codigo, info in MOTORES.items():
            self.combo_motor.addItem(info.nome, codigo)
        motor = motor_valido(config["motor"], self.credenciais)
        self.combo_motor.setCurrentIndex(max(self.combo_motor.findData(motor), 0))
        self.label_descricao_motor = QLabel()
        self.label_links_motor = QLabel()
        self.campos_motor: dict[str, tuple] = {}  # campo -> (linha, QLineEdit)
        self.btn_testar = QPushButton("Testar")
        self.label_teste = QLabel()
        self.label_aviso_origem = QLabel()
        self.secao_uso = SecaoUso()
        self.secao_hymt2 = SecaoHyMT2()
        self.secao_atalhos = SecaoAtalhos()
        self.secao_memoria = SecaoMemoria(resumo_memoria, apagar_memoria)
        self.rolagem = QScrollArea()

        # Dados Padrão (Top 10)
        self.top_10 = {
            "Inglês": "en",
            "Português": "pt",
            "Espanhol": "es",
            "Chinês": "ch_sim",
            "Hindi": "hi",
            "Árabe": "ar",
            "Francês": "fr",
            "Bengali": "bn",
            "Russo": "ru",
            "Japonês": "ja",
        }

        self.dados: dict = {}
        self.init_ui()

    def init_ui(self) -> None:
        """Inicializa a interface e constrói o layout principal."""
        layout_raiz = QVBoxLayout(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            JanelaConfiguracao {
                background-color: rgb(30, 30, 30);
                border-radius: 5px;
                border: 1px solid #555;
            }
            """)
        layout_raiz.setContentsMargins(10, 10, 10, 10)
        layout_raiz.setSpacing(10)

        # O conteúdo rola: com o motor de tradução, a tela não cabe num overlay pequeno
        conteudo = QWidget()
        conteudo.setObjectName("conteudoConfig")
        layout = QVBoxLayout(conteudo)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._montar_rolagem(conteudo)
        layout_raiz.addWidget(self.rolagem)

        label_titulo = QLabel("Configurações do Tradutor")
        label_titulo.setStyleSheet(
            "color: white; font-size: 16px; font-weight: bold; border: none;"
        )
        layout.addWidget(label_titulo)

        # Carregar ou criar JSON
        try:
            with open("idiomas.json", "r", encoding="utf-8") as f:
                self.dados = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.dados = {"mais_usados": self.top_10, "outros": {}}

        # Criação e uso do método _envolver_em_layout
        self.combo_origem = self._criar_combo()
        self._selecionar_por_texto(self.combo_origem, "Inglês")
        layout.addLayout(self._envolver_em_layout("Origem:", self.combo_origem))
        self.label_aviso_origem.setWordWrap(True)
        self.label_aviso_origem.setStyleSheet("color: #FFB74D; font-size: 12px; border: none;")
        self.label_aviso_origem.hide()
        layout.addWidget(self.label_aviso_origem)

        self.combo_destino = self._criar_combo()
        self._selecionar_por_texto(self.combo_destino, "Português")
        layout.addLayout(self._envolver_em_layout("Destino:", self.combo_destino))

        # Botão para adicionar novos idiomas
        btn_add = QPushButton("Adicionar nova língua...")
        getattr(btn_add.clicked, "connect")(self.abrir_gerenciador)
        layout.addWidget(btn_add)

        self._montar_secao_motor(layout)
        layout.addWidget(self.secao_memoria)
        layout.addWidget(self.secao_atalhos)
        layout.addWidget(SecaoGpu())

        layout.addStretch()

        # Botões de Voltar e Salvar (fora da rolagem, sempre visíveis)
        layout_botoes = QHBoxLayout()
        btn_voltar = QPushButton("Voltar")
        getattr(btn_voltar.clicked, "connect")(self.callback_voltar)
        layout_botoes.addWidget(btn_voltar)

        btn_salvar = QPushButton("Salvar")
        getattr(btn_salvar.clicked, "connect")(self._salvar)
        layout_botoes.addWidget(btn_salvar)

        layout_raiz.addLayout(layout_botoes)

    def _montar_rolagem(self, conteudo: QWidget) -> None:
        """A área que rola, transparente, com o conteúdo da tela dentro."""
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setFrameShape(QFrame.Shape.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rolagem.setStyleSheet(
            "QScrollArea, QWidget#qt_scrollarea_viewport, QWidget#conteudoConfig "
            "{ background: transparent; border: none; }"
        )
        self.rolagem.setWidget(conteudo)

    def _salvar(self) -> None:
        """Grava o motor e as chaves no config do usuário e aplica tudo no app.

        Um atalho que não dá para usar barra o salvamento inteiro, com o aviso à vista.
        """
        self.label_aviso_origem.hide()
        if not self.secao_atalhos.validar_e_salvar():
            self.rolagem.ensureWidgetVisible(self.secao_atalhos.aviso)
            return
        if not self.secao_memoria.salvar():
            self.rolagem.ensureWidgetVisible(self.secao_memoria.aviso)
            return
        motor = self.combo_motor.currentData()
        salvar_config(motor, self.credenciais)
        uso_motores.definir_trava(self.secao_uso.check_trava.isChecked())
        self.callback_salvar(
            self.combo_origem.currentData(),
            self.combo_destino.currentData(),
            motor,
            self.credenciais,
        )

    def _montar_secao_motor(self, layout: QVBoxLayout) -> None:
        """Escolha do motor de tradução, com links de cadastro e campos para a chave."""
        titulo = QLabel("Motor de tradução")
        titulo.setStyleSheet("color: white; font-size: 14px; font-weight: bold; border: none;")
        layout.addWidget(titulo)
        layout.addLayout(self._envolver_em_layout("Motor:", self.combo_motor))

        for rotulo in (self.label_descricao_motor, self.label_links_motor, self.label_teste):
            rotulo.setWordWrap(True)
            rotulo.setStyleSheet(ESTILO_TEXTO_AJUDA)
        self.label_links_motor.setTextFormat(Qt.TextFormat.RichText)
        self.label_links_motor.setOpenExternalLinks(True)
        layout.addWidget(self.label_descricao_motor)
        layout.addWidget(self.label_links_motor)
        layout.addWidget(self.secao_hymt2)

        for campo, texto in ROTULOS_CAMPOS.items():
            entrada = QLineEdit()
            linha = QWidget()
            layout_linha = QHBoxLayout(linha)
            layout_linha.setContentsMargins(0, 0, 0, 0)
            rotulo = QLabel(texto)
            rotulo.setStyleSheet("color: #DDD; font-size: 13px; border: none;")
            layout_linha.addWidget(rotulo)
            layout_linha.addWidget(entrada)

            if campo == "chave":
                entrada.setEchoMode(QLineEdit.EchoMode.Password)
                entrada.setPlaceholderText("Cole aqui a chave depois do cadastro")
                btn_mostrar = QPushButton("Mostrar")
                btn_mostrar.setCheckable(True)
                getattr(btn_mostrar.toggled, "connect")(
                    lambda visivel, e=entrada: e.setEchoMode(
                        QLineEdit.EchoMode.Normal if visivel else QLineEdit.EchoMode.Password
                    )
                )
                layout_linha.addWidget(btn_mostrar)
            else:
                entrada.setPlaceholderText("Ex.: brazilsouth, eastus ou global")

            getattr(entrada.textEdited, "connect")(
                lambda valor, c=campo: self._guardar_campo(c, valor)
            )
            layout.addWidget(linha)
            self.campos_motor.update({campo: (linha, entrada)})

        layout_teste = QHBoxLayout()
        getattr(self.btn_testar.clicked, "connect")(self.testar_motor)
        layout_teste.addWidget(self.btn_testar)
        layout_teste.addStretch()
        layout.addLayout(layout_teste)
        layout.addWidget(self.label_teste)
        layout.addWidget(self.secao_uso)

        getattr(self.resultado_teste, "connect")(self._mostrar_resultado_teste)
        getattr(self.combo_motor.currentIndexChanged, "connect")(self._atualizar_secao_motor)
        self._atualizar_secao_motor()

    def _atualizar_secao_motor(self) -> None:
        """Mostra a descrição, os links e só os campos que o motor escolhido usa."""
        motor = self.combo_motor.currentData()
        info = MOTORES[motor]
        self.label_descricao_motor.setText(info.descricao)
        self.label_links_motor.setText(
            "  ·  ".join(
                f'<a href="{url}" style="color: #4FC3F7;">{texto}</a>' for texto, url in info.links
            )
        )
        self.label_links_motor.setVisible(bool(info.links))
        self.secao_hymt2.mostrar(motor)

        valores = self.credenciais.get(motor, {})
        for campo, (linha, entrada) in self.campos_motor.items():
            linha.setVisible(campo in info.campos)
            entrada.setText(valores.get(campo, ""))
        self.label_teste.clear()
        # Fechada, a tela não consulta nada: o showEvent atualiza o uso quando ela abrir
        if self.isVisible():
            self.secao_uso.mostrar(motor, self.credenciais)

    def avisar_lingua_nao_carregada(self, codigo_atual: str) -> None:
        """A língua nova não carregou: a Origem volta para a que o app continua lendo."""
        indice = self.combo_origem.findData(codigo_atual)
        if indice >= 0:
            self.combo_origem.setCurrentIndex(indice)
        self.label_aviso_origem.setText(
            "Não foi possível carregar essa língua. Na primeira vez, ela precisa de internet "
            f"para baixar o modelo. O app continua lendo {self.combo_origem.currentText()}."
        )
        self.label_aviso_origem.show()

    def mostrar_falhas_atalhos(self, falhas: dict) -> None:
        """Os atalhos que o Windows recusou ao registrar, {ação: motivo}."""
        self.secao_atalhos.mostrar_falhas(falhas)

    def selecionar_motor(self, motor: str) -> None:
        """Deixa o motor escolhido na lista (usado pelo guia da primeira execução)."""
        indice = self.combo_motor.findData(motor)
        if indice >= 0:
            self.combo_motor.setCurrentIndex(indice)

    def _guardar_campo(self, campo: str, valor: str) -> None:
        """Guarda o que o usuário digitou na chave/região do motor escolhido."""
        motor = self.combo_motor.currentData()
        self.credenciais.setdefault(motor, {})[campo] = valor.strip()

    def testar_motor(self) -> None:
        """Traduz uma frase curta só com o motor escolhido, sem cair para as reservas."""
        self.btn_testar.setEnabled(False)
        self.label_teste.setText("Testando...")
        threading.Thread(
            target=self._executar_teste,
            args=(
                self.combo_motor.currentData(),
                self.combo_destino.currentData() or "pt",
                dict(self.credenciais),
            ),
            daemon=True,
        ).start()

    def _executar_teste(self, motor: str, destino: str, credenciais: dict) -> None:
        """Roda em outra thread: não mexe em widgets, só emite o resultado."""
        try:
            traducao = traduzir_com(motor, FRASE_TESTE, "en", destino, credenciais)
            self.resultado_teste.emit(f"Funcionou: {traducao}")
        except ErroMotor as erro:
            self.resultado_teste.emit(f"Não funcionou: {erro}")

    def _mostrar_resultado_teste(self, texto: str) -> None:
        self.label_teste.setText(texto)
        self.btn_testar.setEnabled(True)
        # O teste também conta no uso, e a chave pode ter acabado de ser colada
        self.secao_uso.mostrar(self.combo_motor.currentData(), self.credenciais)

    def showEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Ao abrir a tela, relê o uso do mês (que muda a cada tradução), a trava salva e
        quantas traduções estão guardadas."""
        super().showEvent(event)
        self.secao_uso.check_trava.setChecked(uso_motores.trava_ligada())
        self.secao_uso.mostrar(self.combo_motor.currentData(), self.credenciais)
        self.secao_atalhos.carregar()
        self.secao_memoria.carregar()

    def _criar_combo(self) -> QComboBox:
        """Cria e preenche um QComboBox com as línguas do sistema."""
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)

        # Adiciona top 10
        for nome, cod in self.top_10.items():
            combo.addItem(nome, cod)

        # Adiciona extras do JSON e coloca separador
        outros = self.dados.get("outros", {})
        if outros:
            combo.insertSeparator(combo.count())
            for nome, cod in outros.items():
                combo.addItem(nome, cod)

        return combo

    def abrir_gerenciador(self) -> None:
        """Abre a janela extra para selecionar mais idiomas."""
        self.janela_extra = JanelaGerenciarIdiomas(TODOS_IDIOMAS, self.atualizar_ui)
        self.janela_extra.show()

    def atualizar_ui(self) -> None:
        """Recarrega o JSON e atualiza as opções nos QComboBox dinamicamente."""
        try:
            with open("idiomas.json", "r", encoding="utf-8") as f:
                self.dados = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            pass

        # Salva as seleções atuais para não resetar na cara do usuário
        texto_origem = self.combo_origem.currentText()
        texto_destino = self.combo_destino.currentText()

        # Limpa tudo
        self.combo_origem.clear()
        self.combo_destino.clear()

        # Repopula Top 10
        for nome, cod in self.top_10.items():
            self.combo_origem.addItem(nome, cod)
            self.combo_destino.addItem(nome, cod)

        # Repopula Outros
        outros = self.dados.get("outros", {})
        if outros:
            self.combo_origem.insertSeparator(self.combo_origem.count())
            self.combo_destino.insertSeparator(self.combo_destino.count())
            for nome, cod in outros.items():
                self.combo_origem.addItem(nome, cod)
                self.combo_destino.addItem(nome, cod)

        # Restaura a seleção que o usuário estava vendo
        self._selecionar_por_texto(self.combo_origem, texto_origem)
        self._selecionar_por_texto(self.combo_destino, texto_destino)

    @staticmethod
    def _selecionar_por_texto(combo: QComboBox, texto: str) -> None:
        """Seleciona o item pelo nome.

        Num combo editável, setCurrentText só troca o texto digitado e deixa o item
        selecionado como estava: o currentData() continuava "en" mesmo mostrando
        "Português", e o app salvava o destino errado.
        """
        indice = combo.findText(texto)
        if indice >= 0:
            combo.setCurrentIndex(indice)

    def _envolver_em_layout(self, texto: str, combo: QWidget) -> QHBoxLayout:
        """Envolve um label e um combo em um layout horizontal padronizado."""
        h_layout = QHBoxLayout()
        lbl = QLabel(texto)
        lbl.setStyleSheet("color: #DDD; font-size: 13px; border: none;")
        h_layout.addWidget(lbl)
        h_layout.addWidget(combo)
        return h_layout
