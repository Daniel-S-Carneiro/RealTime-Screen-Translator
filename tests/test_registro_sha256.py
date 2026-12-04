"""Testes do registro SHA-256 dos prints e gabaritos da validação.

Tudo roda numa pasta temporária; o dataset de verdade não é lido nem tocado.
"""

import ast
import hashlib
import io
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# pylint: disable=wrong-import-position
from benchmark import registro_sha256 as R  # noqa: E402


class TestRegistro(unittest.TestCase):
    """Criar o registro e conferir a pasta contra ele."""

    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(temporaria.cleanup)
        raiz = Path(temporaria.name)
        self.pasta = raiz / "segunda-validacao"
        self.registro = raiz / "sha256" / "segunda-validacao.sha256"
        self.escrever("jogo_menu_1.png", b"\x89PNG imagem 1")
        self.escrever("jogo_menu_1.txt", "Novo jogo\nOpções\n".encode())
        self.escrever("jogo_ficha_1.png", b"\x89PNG imagem 2")
        self.escrever("jogo_ficha_1.txt", b"Strength 10\n")
        self.escrever("manifesto.csv", b"arquivo;jogo\n")

    def escrever(self, nome: str, conteudo: bytes):
        """Cria um arquivo na pasta da rodada."""
        caminho = self.pasta / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(conteudo)

    def rodar(self, *argumentos: str) -> tuple:
        """Roda o script como na linha de comando e devolve o código e o que ele escreveu."""
        saida = io.StringIO()
        with redirect_stdout(saida):
            codigo = R.main([*argumentos, str(self.pasta), "--registro", str(self.registro)])
        return codigo, saida.getvalue()

    def linhas(self) -> list:
        """As linhas do registro gravado."""
        return self.registro.read_text(encoding="utf-8").splitlines()

    def test_formato_do_sha256sum(self):
        """Uma linha por arquivo, em ordem: o SHA-256, dois espaços e o caminho."""
        codigo, saida = self.rodar("criar")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("5 arquivos (2 prints, 2 gabaritos e 1 outros)", saida)
        self.assertEqual([linha.split("  ", 1)[1] for linha in self.linhas()], [
            "jogo_ficha_1.png", "jogo_ficha_1.txt", "jogo_menu_1.png", "jogo_menu_1.txt",
            "manifesto.csv"])
        for linha in self.linhas():
            self.assertRegex(linha, r"^[0-9a-f]{64}  \S")
        esperado = hashlib.sha256("Novo jogo\nOpções\n".encode()).hexdigest()
        self.assertIn(f"{esperado}  jogo_menu_1.txt", self.linhas())
        self.assertNotIn(b"\r", self.registro.read_bytes())

    def test_subpasta_com_barra(self):
        """Um arquivo numa subpasta entra com "/", como no sha256sum."""
        self.escrever("extra/notas.txt", b"anotacao\n")
        self.rodar("criar")
        self.assertTrue(any(linha.endswith("  extra/notas.txt") for linha in self.linhas()))

    def test_rascunho_e_arquivos_do_windows_ficam_fora(self):
        """O rascunho do OCR não é gabarito, e o Windows cria arquivos sozinho."""
        self.escrever("jogo_menu_1.rascunho.txt", b"Novo jogo Opcoes\n")
        self.escrever("Thumbs.db", b"miniaturas")
        self.escrever("desktop.ini", b"[.ShellClassInfo]")
        codigo, saida = self.rodar("criar")
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(len(self.linhas()), 5)
        self.assertIn("1 rascunho(s)", saida)

    def test_print_sem_gabarito_impede_o_registro(self):
        """O registro só é feito depois de todos os gabaritos."""
        self.escrever("jogo_texto_1.png", b"\x89PNG imagem 3")
        codigo, saida = self.rodar("criar")
        self.assertEqual(codigo, 1)
        self.assertIn("jogo_texto_1.png", saida)
        self.assertFalse(self.registro.exists())

    def test_pasta_vazia(self):
        """Sem arquivos, não há o que registrar."""
        shutil.rmtree(self.pasta)
        self.pasta.mkdir()
        codigo, _ = self.rodar("criar")
        self.assertEqual(codigo, 1)
        self.assertFalse(self.registro.exists())

    def test_nao_troca_um_registro_sem_pedir(self):
        """Trocar o registro só vale antes de medir, e precisa de --substituir."""
        self.assertEqual(self.rodar("criar")[0], 0)
        antes = self.registro.read_bytes()
        self.escrever("jogo_menu_1.txt", b"Novo jogo\n")
        codigo, saida = self.rodar("criar")
        self.assertEqual(codigo, 1)
        self.assertIn("--substituir", saida)
        self.assertEqual(self.registro.read_bytes(), antes)
        self.assertEqual(self.rodar("criar", "--substituir")[0], 0)
        self.assertNotEqual(self.registro.read_bytes(), antes)

    def test_conferir_sem_mudanca(self):
        """A pasta igual ao registro passa."""
        self.rodar("criar")
        codigo, saida = self.rodar("conferir")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("Os 5 arquivos estão iguais ao registro.", saida)

    def test_conferir_acha_uma_letra_mudada(self):
        """Uma letra trocada num gabarito aparece."""
        self.rodar("criar")
        self.escrever("jogo_ficha_1.txt", b"Strength 11\n")
        codigo, saida = self.rodar("conferir")
        self.assertEqual(codigo, 1)
        self.assertIn("Mudaram (1):\n  jogo_ficha_1.txt", saida)

    def test_conferir_acha_o_que_sumiu_e_o_que_entrou(self):
        """Um print apagado e um print novo aparecem, cada um no seu grupo."""
        self.rodar("criar")
        (self.pasta / "jogo_menu_1.png").unlink()
        self.escrever("jogo_menu_2.png", b"\x89PNG imagem 4")
        diferencas = R.comparar(self.pasta, self.registro.read_text(encoding="utf-8"))
        self.assertEqual(diferencas, {
            "alterados": [], "sumiram": ["jogo_menu_1.png"], "novos": ["jogo_menu_2.png"]})

    def test_conferir_sem_registro(self):
        """Sem o arquivo do registro, não há o que conferir."""
        codigo, saida = self.rodar("conferir")
        self.assertEqual(codigo, 2)
        self.assertIn("Não achei o registro", saida)

    def test_registro_fora_do_projeto(self):
        """Fora do projeto, o git não pode dar a data do registro."""
        self.rodar("criar")
        self.assertIn("fora do projeto", self.rodar("conferir")[1])

    def test_sha256sum_confere_o_mesmo_registro(self):
        """O registro funciona também com o sha256sum, sem este script."""
        programa = shutil.which("sha256sum")
        if programa is None:
            self.skipTest("o sha256sum não está no PATH")
        self.rodar("criar")
        resultado = subprocess.run(
            [programa, "--check", "--strict", "--quiet", str(self.registro)],
            cwd=self.pasta, capture_output=True, text=True, check=False, timeout=30)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)


class TestLeitura(unittest.TestCase):
    """O texto do registro."""

    HASH = "a" * 64

    def test_fim_de_linha_do_windows(self):
        """O git pode trocar o fim de linha; a leitura é a mesma."""
        texto = f"{self.HASH}  a.png\n{'b' * 64}  a.txt\n"
        self.assertEqual(R.ler(texto), R.ler(texto.replace("\n", "\r\n")))
        self.assertEqual(R.ler(texto), {"a.png": self.HASH, "a.txt": "b" * 64})

    def test_modo_binario_do_sha256sum(self):
        """O sha256sum também escreve "hash *caminho"."""
        self.assertEqual(R.ler(f"{self.HASH} *a b.png\n"), {"a b.png": self.HASH})

    def test_linha_estragada(self):
        """Uma linha fora do formato ou repetida é erro, não um arquivo a menos."""
        for texto in (f"{self.HASH[:-1]}  a.png\n", "texto qualquer\n",
                      f"{self.HASH}  a.png\n{self.HASH}  a.png\n"):
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    R.ler(texto)

    def test_extensoes_iguais_as_do_benchmark(self):
        """O script não importa o benchmark, que carrega o OCR; as listas não podem divergir."""
        codigo = (Path(R.__file__).parent / "benchmark.py").read_text(encoding="utf-8")
        achado = re.search(r"^EXTENSOES_IMAGEM = (\(.*\))$", codigo, re.M)
        assert achado is not None, "o benchmark.py não tem mais EXTENSOES_IMAGEM"
        self.assertEqual(ast.literal_eval(achado.group(1)), R.EXTENSOES_IMAGEM)


if __name__ == "__main__":
    unittest.main()
