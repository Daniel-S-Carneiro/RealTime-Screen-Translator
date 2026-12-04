"""Confere os documentos: números atuais, dados do código, links, índice e datas (30/11/2026).

A página docs/estado-atual.md é a única que diz como o projeto está hoje. O README e a
referência da validação repetem alguns números dela e precisam bater. Os testes não
entendem o texto: só comparam tabelas, nomes, links e datas.

Dois testes só rodam onde dá: o dos relatórios do benchmark, que ficam fora do git, e o das
datas, que precisa do histórico do git. Nos outros PCs, eles são pulados.
"""

import csv
import json
import re
import statistics
import subprocess
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

import atalhos
import ocr_engine
import pacote_hymt2
from motores_traducao import MOTORES

RAIZ = Path(__file__).resolve().parents[1]
DOCS = RAIZ / "docs"
README = RAIZ / "README.md"
INDICE = DOCS / "README.md"
ESTADO = DOCS / "estado-atual.md"
REFERENCIA = DOCS / "referencia-validacao.md"
RELATORIOS = RAIZ / "relatorios" / "benchmark"

FORA_DO_GIT = {"post-linkedin.md"}
PASTAS_FORA_DO_GIT = {"laboratorios", "relatorios", "modelos"}
# O commit pode sair um ou dois dias depois da edição
FOLGA = timedelta(days=2)


def documentos() -> list:
    """Os .md do projeto que estão (ou vão estar) no git."""
    em_docs = [p for p in sorted(DOCS.glob("*.md")) if p.name not in FORA_DO_GIT]
    return [README, RAIZ / "benchmark" / "README.md", *em_docs]


def ler(caminho: Path) -> str:
    """O texto do documento."""
    return caminho.read_text(encoding="utf-8")


def secao(texto: str, titulo: str) -> str:
    """Do título "## ..." até o próximo do mesmo nível."""
    achado = re.search(rf"^## {re.escape(titulo)}\n(.*?)(?=^## |\Z)", texto, re.M | re.S)
    if achado is None:
        raise AssertionError(f"não achei a seção {titulo!r}")
    return achado.group(1)


def celulas(texto: str, rotulo: str) -> list:
    """As outras células da única linha de tabela que começa com o rótulo."""
    achadas = []
    for linha in texto.splitlines():
        if linha.startswith("|"):
            partes = [p.strip() for p in linha.replace("**", "").strip().strip("|").split("|")]
            if partes[0].startswith(rotulo):
                achadas.append(partes[1:])
    if len(achadas) != 1:
        raise AssertionError(f"{len(achadas)} linhas de tabela começam com {rotulo!r}")
    return achadas[0]


def numeros(texto: str) -> list:
    """Os números do texto, na ordem em que aparecem e com ponto no lugar da vírgula."""
    return re.findall(r"\d+(?:\.\d+)?", texto.replace(",", "."))


def ancora(titulo: str) -> str:
    """O nome que o GitHub dá à seção: minúsculas, sem pontuação e com hífens."""
    titulo = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titulo).strip().lower()
    return re.sub(r"[^\w\- ]", "", titulo).replace(" ", "-")


def sem_codigo(texto: str) -> str:
    """O texto sem os blocos e os trechos de código, que não têm links nem títulos."""
    return re.sub(r"`[^`\n]*`", "", re.sub(r"^```.*?^```", "", texto, flags=re.M | re.S))


def git(*argumentos: str) -> str:
    """A saída do git na pasta do projeto, ou SkipTest se ele não responder."""
    try:
        return subprocess.run(
            ["git", "-c", "core.quotepath=off", *argumentos], cwd=RAIZ, capture_output=True,
            text=True, encoding="utf-8", check=True, timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError) as erro:
        raise unittest.SkipTest(f"sem o histórico do git: {erro}") from erro


class TestFerramentas(unittest.TestCase):
    """As funções que leem os documentos: se elas falharem, os outros testes não valem."""

    def test_numeros_em_portugues_e_em_ingles(self):
        """A vírgula ou o ponto não importa; o valor e a ordem, sim."""
        self.assertEqual(numeros("549 de 671 (81,8%)"), numeros("549 of 671 (81.8%)"))
        self.assertNotEqual(numeros("539 de 661 (81,5%)"), numeros("549 of 671 (81.8%)"))
        self.assertNotEqual(numeros("90,3% / 92,0%"), numeros("92.0% / 90.3%"))

    def test_linha_que_falta_ou_se_repete_e_erro(self):
        """Uma linha apagada ou repetida não pode passar despercebida."""
        tabela = "| Medida | Valor |\n|---|---|\n| **Letras** | 1 |\n| Linhas | 2 |\n"
        self.assertEqual(celulas(tabela, "Letras"), ["1"])
        for rotulo in ("Palavras", "L"):
            with self.subTest(rotulo=rotulo), self.assertRaises(AssertionError):
                celulas(tabela, rotulo)

    def test_secao_termina_na_seguinte(self):
        """Só a seção pedida volta, com as subseções dela."""
        self.assertEqual(secao("## A\num\n### B\ndois\n## C\ntrês\n", "A"), "um\n### B\ndois\n")
        with self.assertRaises(AssertionError):
            secao("## A\num\n", "Z")

    def test_ancora_como_no_github(self):
        """Acentos ficam; parênteses e barras saem."""
        self.assertEqual(ancora("A releitura dos gabaritos (25/11/2026)"),
                         "a-releitura-dos-gabaritos-25112026")
        self.assertEqual(ancora("A [licença](x.md)"), "a-licença")


class TestNumeros(unittest.TestCase):
    """O README e a referência repetem os números do estado atual."""

    def setUp(self):
        self.leitura = secao(ler(ESTADO), "Os números da leitura")
        self.prova = secao(ler(ESTADO), "A prova em jogos novos")

    def test_readme_prints_de_ajuste(self):
        """O README usa o erro de letras e palavras, as quebras e as linhas inteiras."""
        readme = secao(ler(README), "📊 OCR accuracy").split("**On new games")[0]
        pares = (
            ("Character error rate", celulas(self.leitura, "Letras (CER)")[1]),
            ("Word error rate", celulas(self.leitura, "Palavras (WER)")[1]),
            ("Line breaks found / correct", celulas(self.leitura, "Quebras achadas")[0]),
            ("Text lines", celulas(self.leitura, "Linhas inteiras")[0]),
        )
        for rotulo, atual in pares:
            with self.subTest(medida=rotulo):
                self.assertEqual(numeros(celulas(readme, rotulo)[0]), numeros(atual))

    def test_readme_data_da_medida(self):
        """A data dos números do README é a da medida."""
        medida = re.search(r"Medidos em (\d\d/\d\d/\d{4})", self.leitura)
        assert medida is not None, "o estado atual precisa dizer quando mediu"
        self.assertIn(f"measured on {medida.group(1)}", ler(README))

    def test_readme_mostra_a_prova(self):
        """O README mostra os portões e o resultado da prova e diz que ela não passou."""
        readme = secao(ler(README), "📊 OCR accuracy").split("**On new games", 1)[1]
        self.assertIn("did not pass", readme.split("**", 1)[0])
        for rotulo, atual in (("Characters right", "Letras sem ordem"),
                              ("Text lines", "Linhas inteiras")):
            portao, resultado = celulas(self.prova.split("### ")[0], atual)
            with self.subTest(medida=atual):
                no_readme = celulas(readme, rotulo)
                self.assertEqual(numeros(no_readme[0]), numeros(portao))
                self.assertEqual(numeros(no_readme[1]), numeros(resultado))

    def test_referencia_da_validacao(self):
        """A coluna dos 90 prints na referência, que mostra o acerto."""
        referencia = secao(ler(REFERENCIA), "A régua (rodada 2)")
        pares = (
            ("Letras sem ordem", celulas(self.leitura, "Letras sem ordem")[0]),
            ("Letras (100%", celulas(self.leitura, "Letras (CER)")[0]),
            ("Palavras (100%", celulas(self.leitura, "Palavras (WER)")[0]),
            ("Linhas inteiras", celulas(self.leitura, "Linhas inteiras")[0]),
            ("Quebras achadas", celulas(self.leitura, "Quebras achadas")[0]),
            ("Quebras a mais", celulas(self.leitura, "Quebras a mais")[0]),
        )
        for rotulo, atual in pares:
            with self.subTest(medida=rotulo):
                self.assertEqual(numeros(celulas(referencia, rotulo)[1]), numeros(atual))

    def test_portoes_da_rodada_2(self):
        """Os portões gerais são os da prova, e o resultado por tipo é só um alerta (04/12)."""
        referencia = secao(ler(REFERENCIA), "A régua (rodada 2)")
        for rotulo in ("Letras sem ordem", "Linhas inteiras"):
            portao = celulas(self.prova.split("### ")[0], rotulo)[0]
            with self.subTest(medida=rotulo):
                self.assertEqual(numeros(celulas(referencia, rotulo)[-1]), numeros(portao))
        por_tipo = celulas(referencia, "Por tipo de tela")[-1]
        self.assertTrue(por_tipo.startswith("alerta, sem portão"), por_tipo)

    def test_so_o_estado_atual_fala_de_hoje_no_titulo(self):
        """Uma seção chamada "Os números de hoje" noutro documento envelhece sem aviso."""
        for caminho in documentos():
            if caminho == ESTADO:
                continue
            titulos = re.findall(r"^#+ (.*)$", sem_codigo(ler(caminho)), re.M)
            with self.subTest(documento=caminho.name):
                self.assertEqual(
                    [t for t in titulos if re.search(r"números (de hoje|atuais)", t, re.I)], [])


class TestRelatorios(unittest.TestCase):
    """O estado atual contra os relatórios do benchmark, que só existem neste PC."""

    def _relatorio(self, texto):
        """As linhas da produção do relatório citado no texto."""
        nome = re.search(r"benchmark_\d{8}_\d{6}\.csv", texto)
        assert nome is not None, "a seção precisa citar o relatório"
        caminho = RELATORIOS / nome.group(0)
        if not caminho.exists():
            self.skipTest(f"{nome.group(0)} fica fora do git")
        csv.field_size_limit(10**8)  # o texto lido de um print pode ser longo
        with open(caminho, encoding="utf-8-sig", newline="") as arquivo:
            return [x for x in csv.DictReader(arquivo) if x["configuracao"] == "producao"]

    @staticmethod
    def _linhas_inteiras(prints):
        inteiras = sum(int(x["linhas_inteiras"]) for x in prints)
        total = sum(int(x["linhas_gabarito"]) for x in prints)
        return f"{inteiras} de {total} ({inteiras / total:.1%})"

    def test_prints_de_ajuste(self):
        """As médias por print e as somas dos 90 prints."""
        texto = secao(ler(ESTADO), "Os números da leitura")
        prints = self._relatorio(texto)
        self.assertEqual(len(prints), 90)
        for rotulo, coluna in (("Letras sem ordem", "cer_sem_ordem"), ("Letras (CER)", "cer"),
                               ("Palavras (WER)", "wer")):
            erro = statistics.mean(float(x[coluna]) for x in prints)
            with self.subTest(medida=rotulo):
                acerto_na_pagina, erro_na_pagina = celulas(texto, rotulo)[:2]
                self.assertEqual(numeros(erro_na_pagina), numeros(f"{erro:.2f}"))
                self.assertEqual(numeros(acerto_na_pagina), numeros(f"{100 - erro:.1f}"))

        certas, postas, gabarito = (
            sum(int(x[c]) for x in prints)
            for c in ("quebras_certas", "quebras_postas", "quebras_gabarito"))
        resultado, conta = celulas(texto, "Quebras achadas")
        self.assertEqual(numeros(resultado),
                         numeros(f"{certas / gabarito:.1%} / {certas / postas:.1%}"))
        self.assertEqual(numeros(conta), numeros(f"{certas} {gabarito} {certas} {postas}"))
        self.assertEqual(celulas(texto, "Quebras a mais")[0], str(postas - certas))
        self.assertEqual(numeros(celulas(texto, "Linhas inteiras")[0]),
                         numeros(self._linhas_inteiras(prints)))

    def test_prova_em_jogos_novos(self):
        """O resultado da rodada 1 é o do relatório do veredito."""
        texto = secao(ler(ESTADO), "A prova em jogos novos").split("### ")[0]
        prints = self._relatorio(texto)
        self.assertEqual(len(prints), 50)
        erro = statistics.mean(float(x["cer_sem_ordem"]) for x in prints)
        self.assertEqual(numeros(celulas(texto, "Letras sem ordem")[1]),
                         numeros(f"{100 - erro:.1f}"))
        self.assertEqual(numeros(celulas(texto, "Linhas inteiras")[1]),
                         numeros(self._linhas_inteiras(prints)))


class TestCodigo(unittest.TestCase):
    """O que os documentos dizem do app contra o próprio código."""

    def test_atalhos(self):
        """Os atalhos padrão aparecem na página e no README."""
        for acao, atalho in atalhos.PADRAO.items():
            with self.subTest(acao=acao):
                self.assertIn(atalho, secao(ler(ESTADO), "O que o app faz hoje"))
                self.assertIn(f"**{atalho}**", ler(README))

    def test_motores(self):
        """Cada motor aparece na página; na tabela do README, são esses e só esses."""
        estado = secao(ler(ESTADO), "O que o app faz hoje")
        for motor in MOTORES.values():
            with self.subTest(motor=motor.nome):
                self.assertIn(motor.nome, estado)
        tabela = secao(ler(README), "🌐 Translation engines")
        self.assertEqual(set(re.findall(r"^\| \*\*(.+?)\*\*", tabela, re.M)),
                         {motor.nome for motor in MOTORES.values()})

    def test_tamanho_do_hymt2(self):
        """O download do Hy-MT2, em GB, nos dois."""
        tamanho = f"{pacote_hymt2.TAMANHO_DOWNLOAD / 1e9:.2f}"
        self.assertIn(f"{tamanho.replace('.', ',')} GB", ler(ESTADO))
        self.assertIn(f"{tamanho} GB", ler(README))

    def test_linguas(self):
        """Quantas línguas cada motor de OCR lê."""
        dados = json.loads(ler(RAIZ / "idiomas.json"))
        codigos = {lingua["codigo"] for lingua in dados["idiomas_suportados"]}
        rapid = len(codigos & ocr_engine.LINGUAS_RAPID)
        latinas = len(codigos & (ocr_engine.LINGUAS_RAPID - ocr_engine.LINGUAS_CJK))
        self.assertIn(f"{len(codigos)} línguas: {rapid} pelo RapidOCR", ler(ESTADO))
        self.assertIn(f"e {len(codigos) - rapid} pelo EasyOCR", ler(ESTADO))
        self.assertIn(f"{latinas} Latin-script languages, English included", ler(README))

    def test_congelamento(self):
        """A página cita a mesma tag e os mesmos módulos do comando da referência."""
        comandos = re.findall(r"^git (?:diff|restore --source=)\s?(\S+) -- (.+)$",
                              ler(REFERENCIA), re.M)
        self.assertEqual(len(comandos), 2)
        self.assertEqual(comandos[0], comandos[1])
        tag, modulos = comandos[0]
        estado = secao(ler(ESTADO), "Onde o projeto está")
        self.assertIn(f"`{tag}`", estado)
        self.assertEqual(set(re.findall(r"`(\w+\.py)`", estado)), set(modulos.split()))


class TestLinks(unittest.TestCase):
    """Os links locais existem e não apontam para as pastas fora do git."""

    def test_links_locais(self):
        """Arquivo, âncora e pasta fora do git."""
        total = 0
        for caminho in documentos():
            for link in re.findall(r"\]\(([^)\s]+)\)", sem_codigo(ler(caminho))):
                if re.match(r"[a-z]+:", link):
                    continue
                total += 1
                with self.subTest(documento=caminho.name, link=link):
                    self._conferir(caminho, link)
        self.assertGreater(total, 100, "a busca deixou de achar os links")

    def _conferir(self, caminho, link):
        destino, _, nome_da_secao = link.partition("#")
        alvo = (caminho.parent / destino).resolve() if destino else caminho
        self.assertTrue(alvo.exists(), "o arquivo não existe")
        relativo = alvo.relative_to(RAIZ)
        self.assertNotIn(relativo.parts[:1], {(pasta,) for pasta in PASTAS_FORA_DO_GIT})
        self.assertNotIn(alvo.name, FORA_DO_GIT)
        if nome_da_secao:
            titulos = re.findall(r"^#+ (.*)$", ler(alvo), re.M)
            self.assertIn(nome_da_secao, {ancora(titulo) for titulo in titulos})


class TestIndice(unittest.TestCase):
    """O índice tem todos os documentos, com datas que fazem sentido."""

    def setUp(self):
        self.datas = {}
        for link, criado, atualizado in re.findall(
            r"^\| \[[^\]]+\]\(([^)]+)\) \|.*\| (\d\d/\d\d/\d{4}) \| (\d\d/\d\d/\d{4}) \|$",
            ler(INDICE), re.M,
        ):
            caminho = (DOCS / link).resolve()
            self.assertNotIn(caminho, self.datas, "documento repetido no índice")
            self.datas[caminho] = tuple(
                datetime.strptime(dia, "%d/%m/%Y").date() for dia in (criado, atualizado))

    def test_todos_os_documentos(self):
        """Todos, menos o README do projeto e o próprio índice."""
        self.assertEqual(set(self.datas), set(documentos()) - {README, INDICE})

    def test_ordem_das_datas(self):
        """Um documento não é atualizado antes de ser criado."""
        for caminho, (criado, atualizado) in self.datas.items():
            with self.subTest(documento=caminho.name):
                self.assertLessEqual(criado, atualizado)

    def test_data_do_estado_atual(self):
        """A data no topo da página é a mesma do índice."""
        atualizado = self.datas[ESTADO][1]
        self.assertIn(f"*Atualizado em {atualizado:%d/%m/%Y}.", ler(ESTADO))

    def test_datas_acompanham_o_git(self):
        """"Atualizado" não fica para trás do último commit nem de uma edição de hoje."""
        if git("rev-parse", "--is-shallow-repository").strip() != "false":
            self.skipTest("o histórico do git está incompleto")
        mudancas = {}
        dia = date.min
        # Do commit mais novo para o mais antigo: vale a primeira data de cada arquivo
        for linha in git("log", "--format=@%cs", "--name-only", "--", "*.md").splitlines():
            if linha.startswith("@"):
                dia = date.fromisoformat(linha[1:])
            elif linha:
                mudancas.setdefault((RAIZ / linha).resolve(), dia)
        abertas = git("status", "--porcelain", "--untracked-files=all", "--", "*.md")
        for linha in abertas.splitlines():
            mudancas[(RAIZ / linha[3:].strip('"')).resolve()] = date.today()

        for caminho, (_, atualizado) in self.datas.items():
            with self.subTest(documento=caminho.name):
                self.assertIn(caminho, mudancas, "o documento não está no git")
                self.assertGreaterEqual(
                    atualizado, mudancas[caminho] - FOLGA,
                    f"mudou em {mudancas[caminho]:%d/%m/%Y}: atualize a data no índice")


if __name__ == "__main__":
    unittest.main()
