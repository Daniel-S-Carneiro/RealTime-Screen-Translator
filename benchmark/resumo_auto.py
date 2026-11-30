"""Resume uma sessão gravada do modo automático (gravador_auto.py): de onde vem a demora.

Uso, na pasta do projeto:
    env/Scripts/python.exe benchmark/resumo_auto.py            a sessão mais nova
    env/Scripts/python.exe benchmark/resumo_auto.py PASTA      a sessão dessa pasta

Para cada leitura com texto novo, em segundos:
- lida: quando a captura lida foi feita, desde o começo da sessão;
- notar: de quando a tela ficou como na captura lida até a leitura começar. Como a área é
  capturada a cada 0,25 s, o texto pode ter ficado pronto até 0,25 s antes;
- OCR e tradução: quanto cada etapa levou;
- total: de quando a tela ficou como na captura lida até a tradução aparecer;
- motivo: "parou" (o texto parou de mexer), "espera" (a área não parava de mexer e o
  tempo máximo venceu) ou "primeira" (a leitura do começo).

No fim, o detector é repetido só com as imagens gravadas. Se ele lê nas mesmas capturas, a
gravação basta para testar mudanças no detector, sem precisar de um vídeo da tela.
"""

import argparse
import statistics
import sys
from collections import deque
from pathlib import Path
from typing import NamedTuple, Optional

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

# pylint: disable=wrong-import-position
import modo_automatico as M  # noqa: E402
from gravador_auto import ler_capturas, ler_eventos  # noqa: E402

PASTA_AUTO = RAIZ / "benchmark" / "dataset" / "_auto"
LARGURA_TEXTO = 40
# Quantas capturas para trás procurar quando a tela mudou (2 minutos a 0,25 s)
MAXIMO_HISTORICO = 480


class Linha(NamedTuple):
    """Uma leitura com texto novo; None é o que não aconteceu ou não foi gravado."""

    numero: int
    lida: float
    notar: float
    ocr: float
    traducao: Optional[float]
    total: Optional[float]
    motivo: str
    situacao: str
    texto: str


class Analise(NamedTuple):
    """O que sai de uma sessão."""

    linhas: list
    ao_vivo: list  # em que captura (t) cada leitura automática aconteceu
    repetidas: list  # o mesmo, com o detector repetido nas imagens gravadas
    perdidas: int  # capturas que não couberam na fila de gravação


def _por_leitura(eventos: list) -> dict:
    """{número da leitura: {evento: dados}}."""
    leituras: dict = {}
    for evento in eventos:
        if "leitura" in evento:
            leituras.setdefault(evento["leitura"], {})[evento["evento"]] = evento
    return leituras


def _desde_quando(historico: deque, ignorar) -> float:
    """Desde que captura a tela está como na última do histórico, fora os ícones que piscam."""
    desde, alvo = historico[-1]
    for t, mini in reversed(historico):
        mascara = ignorar if ignorar is not None and ignorar.shape == mini.shape else None
        if M.diferenca(mini, alvo, mascara) > M.FRACAO_RUIDO:
            break
        desde = t
    return desde


def _linha(numero: int, dados: dict, desde: float) -> Linha:
    """Os tempos de uma leitura; desde é quando a tela ficou como na captura lida."""
    mostrada = dados.get("mostrada")
    if mostrada:
        situacao = "mostrada"
    elif "erro" in dados:
        situacao = "erro"
    else:
        situacao = "descartada" if "descartada" in dados else "sem resposta"
    return Linha(
        numero=numero,
        lida=dados["leitura"]["captada_em"],
        notar=dados["leitura"]["t"] - desde,
        ocr=dados["ocr"]["segundos"],
        traducao=dados["traducao"]["segundos"] if "traducao" in dados else None,
        total=mostrada["t"] - desde if mostrada else None,
        motivo=dados["leitura"]["motivo"],
        situacao=situacao,
        texto=dados["ocr"]["texto"],
    )


def analisar(pasta: Path) -> Analise:
    """Remonta a sessão, mede cada leitura e repete o detector nas imagens gravadas."""
    eventos = ler_eventos(pasta)
    leituras = _por_leitura(eventos)
    automaticas = {
        dados["leitura"]["captada_em"]: numero
        for numero, dados in leituras.items()
        if dados.get("leitura", {}).get("automatica")
    }
    # A janela que andou faz o detector esquecer os ícones; as configurações, tudo
    avisos = [(e["t"], e["evento"]) for e in eventos if e["evento"] in ("area", "reinicio")]

    vigia = M.Vigia()
    historico: deque = deque(maxlen=MAXIMO_HISTORICO)
    linhas, repetidas = [], []
    for captura in ler_capturas(pasta, eventos):
        while avisos and avisos[0][0] <= captura.t:
            if avisos.pop(0)[1] == "area":
                vigia.esquecer_icones()
            else:
                vigia.reiniciar()
        historico.append((captura.t, M.miniatura(captura.imagem)))
        leu = not captura.ocupada and vigia.observar(captura.imagem, captura.t)
        numero = automaticas.get(captura.t)
        dados = leituras.get(numero, {}) if numero is not None else {}
        novo = bool(dados.get("ocr", {}).get("novo"))
        if leu:
            repetidas.append(captura.t)
            vigia.registrar_resultado(novo)
        if numero is not None and novo:
            linhas.append(_linha(numero, dados, _desde_quando(historico, vigia.ignorar)))
    return Analise(linhas, sorted(automaticas), repetidas,
                   sum(1 for e in eventos if e.get("perdida")))


def _segundos(valor: Optional[float]) -> str:
    return "-" if valor is None else f"{valor:.2f}".replace(".", ",")


def relatorio(pasta: Path) -> str:
    """O texto do resumo de uma sessão."""
    analise = analisar(pasta)
    inicio = next((e for e in ler_eventos(pasta) if e["evento"] == "inicio"), {})
    partes = [
        f"Sessão {pasta.name}: motor {inicio.get('motor', '?')}, "
        f"{inicio.get('origem', '?')} -> {inicio.get('destino', '?')}",
        f"{len(analise.ao_vivo)} leituras automáticas, {len(analise.linhas)} com texto novo, "
        f"{analise.perdidas} capturas perdidas",
        "",
        f"{'nº':>4} {'lida':>8} {'notar':>6} {'OCR':>6} {'trad.':>6} {'total':>6}  "
        f"{'motivo':<9} {'situação':<12} texto",
    ]
    for linha in analise.linhas:
        texto = linha.texto.replace("\n", " | ")[:LARGURA_TEXTO]
        partes.append(
            f"{linha.numero:>4} {_segundos(linha.lida):>8} {_segundos(linha.notar):>6} "
            f"{_segundos(linha.ocr):>6} {_segundos(linha.traducao):>6} "
            f"{_segundos(linha.total):>6}  {linha.motivo:<9} {linha.situacao:<12} {texto}"
        )
    partes.append("")
    for nome, campo in (("notar", "notar"), ("OCR", "ocr"), ("tradução", "traducao"),
                        ("total", "total")):
        valores = [getattr(linha, campo) for linha in analise.linhas]
        valores = [valor for valor in valores if valor is not None]
        if valores:
            partes.append(f"{nome}: mediana {_segundos(statistics.median(valores))} s, "
                          f"pior {_segundos(max(valores))} s")
    iguais = len(set(analise.ao_vivo) & set(analise.repetidas))
    partes.append(
        f"Detector repetido nas imagens gravadas: {len(analise.repetidas)} leituras, "
        f"{iguais} nas mesmas capturas das {len(analise.ao_vivo)} ao vivo"
    )
    if analise.perdidas:
        partes.append("Atenção: com capturas perdidas, o detector repetido e o \"notar\" "
                      "podem não bater com o que aconteceu.")
    return "\n".join(partes)


def main() -> int:
    """Mostra o resumo da sessão pedida ou da mais nova."""
    leitor = argparse.ArgumentParser(description="Resume uma sessão gravada do modo automático.")
    leitor.add_argument("pasta", nargs="?", type=Path, help="a pasta da sessão")
    pasta = leitor.parse_args().pasta
    if pasta is None:
        sessoes = sorted(p.parent for p in PASTA_AUTO.glob("*/registro.jsonl"))
        if not sessoes:
            print(f"Nenhuma sessão em {PASTA_AUTO}.")
            return 1
        pasta = sessoes[-1]
    print(relatorio(pasta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
