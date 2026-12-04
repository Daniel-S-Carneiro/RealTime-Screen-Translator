"""Preferências que não são segredo: os atalhos e a janela fora da captura (27/11/2026) e o
cache das traduções em disco (04/12/2026).

Ficam em %APPDATA%\\RealTimeScreenTranslator\\preferencias.json, separadas do config.json,
que guarda o motor e as chaves criptografadas, e do uso.json. Sem o arquivo, com ele
ilegível ou sem uma das chaves, vale o padrão de cada preferência.
"""

import copy
import json
import os

import atalhos
from config_usuario import PASTA_CONFIG

ARQUIVO_PREFERENCIAS = PASTA_CONFIG / "preferencias.json"

PADRAO = {
    "atalhos": dict(atalhos.PADRAO),
    # A janela não aparece nos prints, gravações e transmissões; assim o app lê a tela
    # sem esconder a janela a cada leitura
    "fora_da_captura": True,
    # As traduções ficam guardadas no disco (cache_traducoes.py) e continuam depois de
    # fechar o app. Desligado, vale só a memória de enquanto o app está aberto
    "cache_em_disco": True,
}


def carregar() -> dict:
    """As preferências salvas, completadas com o padrão do que faltar ou estiver errado."""
    try:
        dados = json.loads(ARQUIVO_PREFERENCIAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    if not isinstance(dados, dict):
        dados = {}
    preferencias = copy.deepcopy(PADRAO)
    salvos = dados.get("atalhos")
    if isinstance(salvos, dict):
        for acao in preferencias["atalhos"]:
            if isinstance(salvos.get(acao), str):
                preferencias["atalhos"][acao] = salvos[acao]
    for chave in ("fora_da_captura", "cache_em_disco"):
        if isinstance(dados.get(chave), bool):
            preferencias[chave] = dados[chave]
    return preferencias


def salvar(preferencias: dict) -> None:
    """Grava as preferências dadas; as que não vierem continuam como estão no arquivo.

    Cada seção das configurações salva só as suas. Um arquivo temporário evita deixar o
    anterior pela metade.
    """
    completas = {**carregar(), **preferencias}
    ARQUIVO_PREFERENCIAS.parent.mkdir(parents=True, exist_ok=True)
    temporario = ARQUIVO_PREFERENCIAS.with_suffix(".tmp")
    temporario.write_text(json.dumps(completas, ensure_ascii=False, indent=2),
                          encoding="utf-8")
    os.replace(temporario, ARQUIVO_PREFERENCIAS)
