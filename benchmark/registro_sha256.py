"""Registro SHA-256 dos prints e gabaritos de uma rodada da validação.

A impressão digital (SHA-256) de um arquivo muda se ele mudar, mesmo que só uma letra.
O registro é gravado depois de escritos todos os gabaritos e vai para o git antes de
medir: a data do commit mostra que ele já existia antes do resultado. Depois da medida,
"conferir" diz se algum print, gabarito ou anotação da pasta mudou.

O formato é o do sha256sum, e dá para conferir sem este script (no Git Bash):
    cd benchmark/dataset/segunda-validacao
    sha256sum -c ../../sha256/segunda-validacao.sha256

Uso:
    env/Scripts/python.exe benchmark/registro_sha256.py criar [pasta]
    env/Scripts/python.exe benchmark/registro_sha256.py conferir [pasta]

A pasta fica em benchmark/dataset/, e o padrão é segunda-validacao. O registro vai para
benchmark/sha256/<pasta>.sha256. As regras estão em docs/referencia-validacao.md.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PASTA_DATASET = RAIZ / "benchmark" / "dataset"
PASTA_REGISTROS = RAIZ / "benchmark" / "sha256"
# As mesmas do benchmark.py, que não é importado aqui porque carrega o OCR
EXTENSOES_IMAGEM = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
# Arquivos que o Windows cria sozinho numa pasta com imagens
DO_WINDOWS = {"thumbs.db", "desktop.ini"}
LINHA = re.compile(r"^([0-9a-f]{64}) [ *](.+)$")


def sha256(caminho: Path) -> str:
    """A impressão digital do arquivo, lido em bytes."""
    resumo = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def relativo(caminho: Path, pasta: Path) -> str:
    """O caminho dentro da pasta, com "/" como no sha256sum."""
    return caminho.relative_to(pasta).as_posix()


def eh_rascunho(caminho: Path) -> bool:
    """O rascunho do OCR, que não é gabarito e fica fora do registro."""
    return caminho.name.lower().endswith(".rascunho.txt")


def arquivos(pasta: Path) -> list[Path]:
    """Os arquivos do registro, em ordem: todos, menos rascunhos e os do Windows."""
    escolhidos = [
        caminho for caminho in pasta.rglob("*")
        if caminho.is_file() and not eh_rascunho(caminho)
        and not caminho.name.startswith(".") and caminho.name.lower() not in DO_WINDOWS
    ]
    return sorted(escolhidos, key=lambda caminho: relativo(caminho, pasta))


def eh_imagem(caminho: Path) -> bool:
    """Um print, pela extensão."""
    return caminho.suffix.lower() in EXTENSOES_IMAGEM


def sem_gabarito(pasta: Path) -> list[str]:
    """Os prints que ainda não têm o .txt ao lado."""
    return [relativo(caminho, pasta) for caminho in arquivos(pasta)
            if eh_imagem(caminho) and not caminho.with_suffix(".txt").is_file()]


def montar(escolhidos: list[Path], pasta: Path) -> str:
    """O texto do registro: uma linha por arquivo, no formato do sha256sum."""
    return "".join(f"{sha256(caminho)}  {relativo(caminho, pasta)}\n" for caminho in escolhidos)


def ler(texto: str) -> dict[str, str]:
    """Caminho -> SHA-256, a partir do texto do registro."""
    registro: dict[str, str] = {}
    for numero, linha in enumerate(texto.splitlines(), 1):
        if not linha.strip():
            continue
        achado = LINHA.match(linha)
        if achado is None:
            raise ValueError(f"a linha {numero} está fora do formato: {linha!r}")
        caminho = achado.group(2)
        if caminho in registro:
            raise ValueError(f"{caminho} aparece duas vezes")
        registro[caminho] = achado.group(1)
    return registro


def comparar(pasta: Path, texto: str) -> dict[str, list[str]]:
    """O que mudou desde o registro: arquivos alterados, que sumiram e novos."""
    antes = ler(texto)
    agora = {relativo(caminho, pasta): sha256(caminho) for caminho in arquivos(pasta)}
    return {
        "alterados": sorted(k for k in antes.keys() & agora.keys() if antes[k] != agora[k]),
        "sumiram": sorted(antes.keys() - agora.keys()),
        "novos": sorted(agora.keys() - antes.keys()),
    }


def situacao_no_git(registro: Path) -> str:
    """Se o registro está no git e desde quando: ele precisa estar lá antes da medida."""
    try:
        dentro = registro.resolve().relative_to(RAIZ).as_posix()
    except ValueError:
        return "O registro está fora do projeto, então o git não mostra a data dele."
    try:
        def git(*argumentos: str) -> str:
            return subprocess.run(
                ["git", *argumentos], cwd=RAIZ, capture_output=True, text=True,
                encoding="utf-8", check=True, timeout=30,
            ).stdout.strip()
        dia = git("log", "-1", "--format=%cs", "--", dentro)
        mudou = git("status", "--porcelain", "--", dentro)
    except (OSError, subprocess.SubprocessError):
        return "Não consegui consultar o git."
    if not dia:
        return ("Atenção: o registro ainda não está no git. Faça o commit e o push dele antes "
                "de medir.")
    dia = f"{date.fromisoformat(dia):%d/%m/%Y}"
    if mudou:
        return f"Atenção: o registro mudou depois do commit de {dia}."
    return f"O registro está no git desde {dia}."


def criar(pasta: Path, registro: Path, substituir: bool) -> int:
    """Grava o registro, se todos os prints já têm gabarito."""
    if registro.exists() and not substituir:
        print(f"Já existe um registro em {registro}.\nEle só pode ser trocado antes de medir: "
              "use --substituir.")
        return 1
    faltam = sem_gabarito(pasta)
    if faltam:
        print("O registro só é feito depois de todos os gabaritos. Estes prints não têm o .txt:")
        print("\n".join(f"  {nome}" for nome in faltam))
        return 1
    escolhidos = arquivos(pasta)
    if not escolhidos:
        print(f"A pasta {pasta} está vazia.")
        return 1

    registro.parent.mkdir(parents=True, exist_ok=True)
    registro.write_text(montar(escolhidos, pasta), encoding="utf-8", newline="\n")
    prints = sum(1 for caminho in escolhidos if eh_imagem(caminho))
    gabaritos = sum(1 for caminho in escolhidos if caminho.suffix.lower() == ".txt" and any(
        caminho.with_suffix(extensao).is_file() for extensao in EXTENSOES_IMAGEM))
    print(f"Registro gravado em {registro}: {len(escolhidos)} arquivos ({prints} prints, "
          f"{gabaritos} gabaritos e {len(escolhidos) - prints - gabaritos} outros).")
    rascunhos = [c for c in pasta.rglob("*") if c.is_file() and eh_rascunho(c)]
    if rascunhos:
        print(f"Há {len(rascunhos)} rascunho(s) do OCR na pasta. Eles ficam fora do registro, "
              "mas na validação o rascunho fica na pasta do dia (README do benchmark).")
    print("Agora faça o commit e o push do registro antes de medir, junto com o "
          "categorias.json dos prints novos.")
    return 0


def conferir(pasta: Path, registro: Path) -> int:
    """Compara a pasta com o registro e diz o que mudou."""
    if not registro.is_file():
        print(f"Não achei o registro {registro}.")
        return 2
    try:
        diferencas = comparar(pasta, registro.read_text(encoding="utf-8"))
    except ValueError as erro:
        print(f"O registro está estragado: {erro}")
        return 2
    print(situacao_no_git(registro))
    if not any(diferencas.values()):
        print(f"Os {len(arquivos(pasta))} arquivos estão iguais ao registro.")
        return 0
    rotulos = {"alterados": "Mudaram", "sumiram": "Sumiram",
               "novos": "Não estavam no registro"}
    for chave, nomes in diferencas.items():
        if nomes:
            print(f"{rotulos[chave]} ({len(nomes)}):")
            print("\n".join(f"  {nome}" for nome in nomes))
    print("Se um gabarito foi corrigido depois da medida, publique o resultado com o gabarito "
          "original ao lado do novo.")
    return 1


def main(argumentos: list[str] | None = None) -> int:
    """Lê a linha de comando e cria ou confere o registro."""
    parser = argparse.ArgumentParser(
        description="Registro SHA-256 dos prints e gabaritos de uma rodada da validação.")
    parser.add_argument("acao", choices=("criar", "conferir"))
    parser.add_argument("pasta", nargs="?", default="segunda-validacao",
                        help="pasta dentro de benchmark/dataset/ (padrão: segunda-validacao)")
    parser.add_argument("--registro", type=Path,
                        help="outro arquivo de registro (padrão: benchmark/sha256/<pasta>.sha256)")
    parser.add_argument("--substituir", action="store_true",
                        help="em criar, troca um registro que já existe; só antes de medir")
    opcoes = parser.parse_args(argumentos)

    pasta = PASTA_DATASET / opcoes.pasta
    registro = opcoes.registro or PASTA_REGISTROS / f"{pasta.name}.sha256"
    if not pasta.is_dir():
        print(f"A pasta {pasta} não existe.")
        return 2
    if opcoes.acao == "criar":
        return criar(pasta, registro, opcoes.substituir)
    return conferir(pasta, registro)


if __name__ == "__main__":
    sys.exit(main())
