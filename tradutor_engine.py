"""Módulo responsável pelo motor de tradução de texto."""

import threading
import time
from collections import OrderedDict
from typing import Optional

import uso_motores
from motores_traducao import (
    HYMT2,
    LOCAIS,
    MOTORES,
    PAGOS,
    SEM_CHAVE,
    ErroMotor,
    motor_valido,
    tem_chave,
    traduzir_com,
)
from servidor_hymt2 import SERVIDOR

# Quantas linhas traduzidas a memória guarda; as menos usadas saem primeiro
MAXIMO_MEMORIA = 5000

# Se o original termina num destes, o ponto final da tradução fica como está
FIM_DE_FRASE = tuple(".!?…:;,)]}~-–—*/%+\"“”„«»'‘’。！？")


def tem_letra(texto: str) -> bool:
    """True se há alguma letra, em qualquer escrita.

    Uma linha sem letra ("???", "65", "7/12") não vai para o tradutor. Nas 39 linhas
    assim do benchmark, as 7 mudanças dos motores foram erros: o Argos pôs ponto em
    números e trocou "-" por "- Não.", e o DeepL trocou "7/12" por "12/7" (30/11/2026).
    """
    return any(letra.isalpha() for letra in texto)


def sem_ponto_a_mais(original: str, traducao: str) -> str:
    """Tira o ponto final que o original não tem ("Sayori" -> "Sayori.").

    Nas 984 linhas do benchmark sem pontuação no fim, ele apareceu em 180 do Argos, 59 do
    Google Cloud, 21 do Hy-MT2 e 1 do DeepL, e tirá-lo não estragou nenhuma (30/11/2026).
    """
    if (original.endswith(FIM_DE_FRASE) or not traducao.endswith(".")
            or traducao.endswith("...")):
        return traducao
    return traducao[:-1]


class MotorTradutor:
    """Traduz com o motor escolhido nas configurações e usa as reservas se ele falhar.

    As reservas são os outros motores pagos que têm chave (cada um dentro da trava de custo)
    e, por último, o Argos. Quem escolhe um motor local (o Hy-MT2 ou o Argos) só tem
    reservas locais. Até 27/11/2026, a primeira reserva era o Google Tradutor
    grátis, que saiu do app.
    """

    def __init__(
        self,
        origem: str = "en",
        destino: str = "pt",
        motor: str = SEM_CHAVE,
        credenciais: Optional[dict] = None,
    ) -> None:
        """Inicializa o tradutor com os idiomas e o motor definidos."""
        self.origem = origem
        self.destino = destino
        self.motor = SEM_CHAVE
        self.credenciais: dict = {}
        # Motor -> até quando (time.monotonic) ele fica de fora depois de bloqueio ou cota
        self._pausado_ate: dict = {}
        # (motor, origem, destino, linha) -> tradução, desde 27/11/2026: a mesma linha não
        # é mandada de novo ao serviço, o que poupa a cota e o tempo no modo automático
        self._memoria: OrderedDict = OrderedDict()
        self._trava_memoria = threading.Lock()
        self.configurar(motor, credenciais or {})

    def configurar(self, motor: str, credenciais: dict) -> None:
        """Troca o motor e as chaves (chamado ao salvar as configurações)."""
        self.motor = motor_valido(motor, credenciais)
        self.credenciais = credenciais
        # Chave nova merece uma nova chance
        self._pausado_ate.clear()
        # O Hy-MT2 usa uns 2 GB de RAM: só fica aberto quando é o escolhido
        SERVIDOR.manter(self.motor == HYMT2)

    def ordem(self) -> list:
        """O motor escolhido, os outros pagos com chave e o offline, nesta ordem.

        Quem escolheu um motor local fica só com os locais: o texto não sai do PC. O
        Hy-MT2 não é reserva dos outros, para não ocupar 2 GB de RAM sem a pessoa pedir.
        """
        if self.motor in LOCAIS:
            return list(dict.fromkeys((self.motor, SEM_CHAVE)))
        reservas = [m for m in PAGOS if m != self.motor and tem_chave(m, self.credenciais)]
        return [self.motor] + reservas + [SEM_CHAVE]

    def traduzir_texto(self, texto: str) -> str:
        """
        Traduz o texto com o motor escolhido; se ele falhar, com as reservas.

        O texto chega com um parágrafo por linha. Só as linhas com letras que ainda não
        estão na memória vão para o serviço; as traduções do motor escolhido ficam
        guardadas, sem o ponto final que o original não tem.

        Args:
            texto (str): O texto a ser traduzido.

        Returns:
            str: O texto traduzido ou mensagem de erro em caso de falha.
        """
        if not texto.strip():
            return ""

        linhas = [linha.strip() for linha in texto.split("\n")]
        guardadas = {
            linha: self._lembrar(linha) if tem_letra(linha) else linha
            for linha in dict.fromkeys(linhas) if linha
        }
        novas = [linha for linha, traducao in guardadas.items() if traducao is None]
        traducoes: dict[str, str] = {
            linha: traducao for linha, traducao in guardadas.items() if traducao is not None
        }
        reserva = ""
        if novas:
            traducao, motor = self._traduzir_com_reservas("\n".join(novas))
            if motor is None:
                return traducao  # a mensagem de erro
            partes = [parte.strip() for parte in traducao.split("\n") if parte.strip()]
            if len(partes) != len(novas):
                # O serviço juntou ou separou linhas: não dá para saber qual é qual, então
                # vale a tradução do texto inteiro, sem guardar nada
                return self._marcar(*self._traduzir_com_reservas(texto))
            partes = [sem_ponto_a_mais(linha, parte) for linha, parte in zip(novas, partes)]
            traducoes.update(zip(novas, partes))
            if motor == self.motor:
                self._guardar(dict(zip(novas, partes)))
            else:
                reserva = MOTORES[motor].nome_curto
        resultado = "\n".join(traducoes[linha] if linha else "" for linha in linhas)
        return f"[{reserva}] {resultado}" if reserva else resultado

    def _chave_da_memoria(self, linha: str) -> tuple:
        return (self.motor, self.origem, self.destino, linha)

    def _lembrar(self, linha: str) -> Optional[str]:
        """A tradução guardada desta linha, com o motor e as línguas de agora, ou None."""
        chave = self._chave_da_memoria(linha)
        with self._trava_memoria:
            traducao = self._memoria.get(chave)
            if traducao is not None:
                self._memoria.move_to_end(chave)
            return traducao

    def _guardar(self, traducoes: dict) -> None:
        with self._trava_memoria:
            for linha, traducao in traducoes.items():
                self._memoria[self._chave_da_memoria(linha)] = traducao
            while len(self._memoria) > MAXIMO_MEMORIA:
                self._memoria.popitem(last=False)

    def _marcar(self, traducao: str, motor: Optional[str]) -> str:
        """Põe o nome da reserva na frente da tradução que veio dela."""
        if motor is None or motor == self.motor:
            return traducao
        return f"[{MOTORES[motor].nome_curto}] {traducao}"

    def _traduzir_com_reservas(self, texto: str) -> tuple:
        """(tradução, motor que traduziu), ou (mensagem de erro, None) se nenhum funcionou."""
        motivos = []
        for motor in self.ordem():
            nome = MOTORES[motor].nome_curto
            if time.monotonic() < self._pausado_ate.get(motor, 0.0):
                motivos.append(f"{nome}: em pausa depois de um bloqueio")
                continue
            if self._passaria_do_limite(motor, texto):
                motivos.append(f"{nome}: limite grátis do mês atingido (trava de custo)")
                continue
            try:
                traducao = traduzir_com(motor, texto, self.origem, self.destino, self.credenciais)
            except ErroMotor as erro:
                if erro.pausar_segundos:
                    self._pausado_ate[motor] = time.monotonic() + erro.pausar_segundos
                print(f"Tradutor {nome} falhou: {erro}")
                motivos.append(f"{nome}: {erro}")
                continue
            # Quem chama marca a tradução que veio de uma reserva: a qualidade pode ser outra
            return traducao, motor

        return "Erro: nenhum tradutor funcionou (" + "; ".join(motivos) + ").", None

    @staticmethod
    def _passaria_do_limite(motor: str, texto: str) -> bool:
        """True se a trava está ligada e este texto faria o motor passar do limite grátis."""
        info = MOTORES[motor]
        if not info.trava_de_custo or not uso_motores.trava_ligada():
            return False
        return uso_motores.usado_no_mes(motor) + len(texto) > info.limite_gratis


if __name__ == "__main__":
    # Teste rápido do tradutor isolado
    MOTOR = MotorTradutor(origem="en", destino="pt")

    TEXTO_TESTE = "Hello world! This is a real-time translator project."
    print(f"Texto original: {TEXTO_TESTE}")

    TEXTO_TRADUZIDO = MOTOR.traduzir_texto(TEXTO_TESTE)
    print(f"Texto traduzido: {TEXTO_TRADUZIDO}")
