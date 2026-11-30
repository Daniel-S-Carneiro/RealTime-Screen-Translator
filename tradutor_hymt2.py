"""Tradução com o Hy-MT2 1.8B, da Tencent, no próprio PC (30/11/2026).

Cada linha (um parágrafo ou item) vira um pedido ao servidor local, e até 4 vão ao mesmo
tempo: o melhor modo medido em 27/11 (docs/avaliacao-hymt2.md). A instrução e os
parâmetros são os do README do modelo, sem system prompt.

O modelo sorteia as palavras (temperature 0,7, a recomendada). A semente fixa faz a mesma
linha tender à mesma tradução de uma vez para outra.
"""

from concurrent.futures import ThreadPoolExecutor

import requests

import pacote_hymt2
from servidor_hymt2 import SERVIDOR, VAGAS, Acesso, ErroServidor, nova_sessao

INSTRUCAO = (
    "Translate the following text into {lingua}. Note that you should only output the "
    "translated result without any additional explanation:\n\n{texto}"
)
PARAMETROS = {
    "temperature": 0.7, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05, "seed": 1,
}
TEMPO_LIMITE = 60  # segundos por linha: com um jogo aberto, o processador é dividido

# As línguas do README do modelo que o app também tem (código do app -> nome na instrução).
# O README só tem "Portuguese"; "Brazilian Portuguese" é o que foi medido
LINGUAS = {
    "ar": "Arabic", "bn": "Bengali", "ch_sim": "Chinese", "ch_tra": "Traditional Chinese",
    "cs": "Czech", "de": "German", "en": "English", "es": "Spanish", "fa": "Persian",
    "fr": "French", "hi": "Hindi", "id": "Indonesian", "it": "Italian", "ja": "Japanese",
    "ko": "Korean", "mn": "Mongolian", "mr": "Marathi", "ms": "Malay", "nl": "Dutch",
    "pl": "Polish", "pt": "Brazilian Portuguese", "ru": "Russian", "ta": "Tamil",
    "te": "Telugu", "th": "Thai", "tl": "Filipino", "tr": "Turkish", "ug": "Uyghur",
    "uk": "Ukrainian", "ur": "Urdu", "vi": "Vietnamese",
}


class ErroHyMT2(Exception):
    """Falha com uma mensagem pronta para mostrar à pessoa."""


def _maximo_de_tokens(linha: str) -> int:
    """Folga para qualquer língua, mas sem deixar o modelo repetir palavras sem parar."""
    return min(32 + 4 * len(linha), 512)


def _traduzir_linha(acesso: Acesso, linha: str, lingua: str) -> str:
    """A tradução de uma linha, também numa linha só."""
    try:
        with nova_sessao() as sessao:
            resposta = sessao.post(
                f"{acesso.endereco}/v1/chat/completions",
                headers={"Authorization": f"Bearer {acesso.senha}"},
                json={
                    "messages": [{
                        "role": "user",
                        "content": INSTRUCAO.format(lingua=lingua, texto=linha),
                    }],
                    "max_tokens": _maximo_de_tokens(linha),
                    **PARAMETROS,
                },
                timeout=TEMPO_LIMITE,
            )
    except requests.RequestException as erro:
        raise ErroHyMT2(f"o servidor local não respondeu ({type(erro).__name__})") from erro
    if not resposta.ok:
        raise ErroHyMT2(f"o servidor local respondeu {resposta.status_code}")
    try:
        escolha = resposta.json()["choices"][0]
        traducao = " ".join(escolha["message"]["content"].split())
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as erro:
        raise ErroHyMT2("o servidor local deu uma resposta que não entendi") from erro
    if not traducao or escolha.get("finish_reason") == "length":
        raise ErroHyMT2("o modelo não terminou a tradução")
    return traducao


def traduzir_hymt2(texto: str, origem: str, destino: str) -> str:
    """Traduz no próprio PC, uma linha por linha. Falha com ErroHyMT2."""
    for codigo in (origem, destino):
        if codigo not in LINGUAS:
            raise ErroHyMT2(f"o Hy-MT2 não traduz esta língua ({codigo})")
    if not pacote_hymt2.instalado():
        raise ErroHyMT2("ele ainda não foi baixado; baixe em ⚙ → Motor de tradução")
    linhas = [linha.strip() for linha in texto.split("\n") if linha.strip()]
    try:
        with SERVIDOR.usar() as acesso, ThreadPoolExecutor(max_workers=VAGAS) as grupo:
            return "\n".join(
                grupo.map(lambda linha: _traduzir_linha(acesso, linha, LINGUAS[destino]), linhas)
            )
    except ErroServidor as erro:
        raise ErroHyMT2(str(erro)) from erro
