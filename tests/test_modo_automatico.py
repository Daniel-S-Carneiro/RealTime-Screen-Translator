"""O modo automático e a memória das linhas traduzidas (27 e 28/11/2026).

As telas são sintéticas: uma caixa de diálogo desenhada com o OpenCV, do tamanho da área
útil do overlay padrão a 125% de escala (612 x 156 px). As capturas chegam ao Vigia a cada
INTERVALO_MS, como no app. Nenhum teste chama um serviço de tradução.
"""

# pylint: disable=no-member

import unittest
from unittest import mock

import cv2
import numpy as np

import modo_automatico as M
import motores_traducao as MT
import tradutor_engine as E

TEXTO = ["The gate is closed until dawn.", "Come back tomorrow, traveler.", "Press any key"]
PASSO = M.INTERVALO_MS / 1000


def caixa(linhas, escala=0.7, seta=0, ruido=None):
    """Uma caixa de diálogo com o texto.

    seta é o brilho (0 a 255) da setinha que pulsa no canto das caixas; 0 = apagada.
    """
    imagem = np.zeros((156, 612, 3), np.uint8)
    imagem[:] = (60, 30, 20)
    if ruido is not None:
        imagem[:] = ruido.integers(0, 255, imagem.shape, dtype=np.uint8)
    cv2.rectangle(imagem, (4, 4), (607, 151), (200, 200, 200), 2)
    for i, linha in enumerate(linhas):
        cv2.putText(imagem, linha, (16, 34 + i * int(40 * escala / 0.7)),
                    cv2.FONT_HERSHEY_SIMPLEX, escala, (255, 255, 255),
                    2 if escala > 0.5 else 1, cv2.LINE_AA)
    if seta:
        pontos = np.array([[582, 132], [594, 132], [588, 142]])
        cv2.fillPoly(imagem, [pontos], (seta, seta, seta))
    return imagem


def capturas(segundos):
    """Quantas capturas cabem neste tempo."""
    return round(segundos / PASSO)


def leituras(vigia, telas, inicio=0.0, texto_novo=None):
    """Mostra as telas, uma a cada PASSO; devolve os índices das que foram lidas.

    texto_novo(i) diz se a leitura i deu um texto diferente (o padrão é que sim).
    """
    lidas = []
    for i, tela in enumerate(telas):
        if vigia.observar(tela, inicio + i * PASSO):
            lidas.append(i)
            vigia.registrar_resultado(texto_novo(i) if texto_novo else True)
    return lidas


def pulso(i):
    """O brilho da seta que pulsa sem parar, como a do Doki Doki Literature Club."""
    return (60, 140, 220, 140)[i % 4]


class TestDiferenca(unittest.TestCase):
    """O tamanho de cada mudança, que decidiu os limites."""

    def medir(self, outra, base=None):
        """A fração de pixels diferentes entre a base e a outra tela."""
        return M.diferenca(M.miniatura(base if base is not None else caixa(TEXTO)),
                           M.miniatura(outra))

    def test_texto_novo_e_palavra_trocada_sao_grandes(self):
        """Um diálogo novo ou uma palavra trocada passam do limite grande."""
        novo = caixa(["Welcome to the Inn!", "Rooms cost 10 gold.", "Stay the night?"])
        self.assertGreater(self.medir(novo), M.FRACAO_GRANDE)
        trocada = caixa(["The door is closed until dawn.", TEXTO[1], TEXTO[2]])
        self.assertGreater(self.medir(trocada), M.FRACAO_GRANDE)

    def test_seta_e_numero_sao_pequenos_mas_contam(self):
        """A seta e um número de ficha ficam entre o ruído e o limite grande."""
        for nome, outra, base in (
            ("seta", caixa(TEXTO, seta=255), None),
            ("número", caixa(["Strength 13", "Dexterity 14"], escala=0.45),
             caixa(["Strength 12", "Dexterity 14"], escala=0.45)),
        ):
            with self.subTest(nome):
                self.assertTrue(M.FRACAO_RUIDO < self.medir(outra, base) <= M.FRACAO_GRANDE)

    def test_tamanho_diferente_conta_como_mudanca(self):
        """A janela redimensionada muda o tamanho da área."""
        self.assertEqual(M.diferenca(np.zeros((10, 10), np.uint8), np.zeros((10, 12), np.uint8)),
                         1.0)

    def test_sobreposicao(self):
        """A mesma caixa dá 1; caixas lado a lado, 0."""
        self.assertEqual(M.sobreposicao((0, 0, 4, 4), (0, 0, 4, 4)), 1.0)
        self.assertEqual(M.sobreposicao((0, 0, 4, 4), (4, 0, 8, 4)), 0.0)


class TestVigia(unittest.TestCase):
    """Quando o Vigia manda ler a área."""

    def setUp(self):
        self.vigia = M.Vigia()

    def test_primeira_captura_e_tela_parada(self):
        """Ao ligar, lê na hora; depois, com a tela parada, não lê mais."""
        self.assertEqual(leituras(self.vigia, [caixa(TEXTO)] * 10), [0])

    def test_texto_novo_espera_parar(self):
        """O diálogo novo é lido depois de CAPTURAS_PARADAS capturas iguais."""
        novo = caixa(["Welcome to the Inn!", "Rooms cost 10 gold."])
        lidas = leituras(self.vigia, [caixa(TEXTO)] * 3 + [novo] * 5)
        self.assertEqual(lidas, [0, 3 + M.CAPTURAS_PARADAS])

    def test_texto_letra_por_letra(self):
        """O texto que leva mais que a espera máxima para aparecer só é lido completo."""
        frase = "Come back tomorrow, traveler. The gate opens at dawn."
        telas = [caixa([frase[:n]]) for n in range(0, len(frase) + 1, 6)]
        self.assertGreater(len(telas) * PASSO, M.ESPERA_MAXIMA_S)
        telas += [caixa([frase])] * (M.CAPTURAS_PARADAS + 2)
        lidas = leituras(self.vigia, telas)
        self.assertEqual(len(lidas), 2)
        self.assertTrue(np.array_equal(telas[lidas[-1]], caixa([frase])))

    def test_pausa_de_virgula_nao_e_fim(self):
        """Uma captura igual no meio da digitação (a pausa da vírgula) não dispara a leitura."""
        telas = [caixa([""])]
        telas += [caixa(["Look there,"])] * 2 + [caixa(["Look there, the old stone bridge"])]
        telas += [caixa(["Look there, the old stone bridge fell long ago."])] * 4
        lidas = leituras(self.vigia, telas)
        # a frase completa aparece na captura 4; a pausa nas capturas 1 e 2 não conta
        self.assertEqual(lidas, [0, 4 + M.CAPTURAS_PARADAS])

    def test_seta_que_pulsa_vira_icone(self):
        """A seta pulsa a cada captura: depois de aprendida, não faz reler nada."""
        telas = [caixa(TEXTO, seta=pulso(i)) for i in range(capturas(20))]
        self.assertEqual(leituras(self.vigia, telas, texto_novo=lambda i: i == 0), [0])
        self.assertIsNotNone(self.vigia.ignorar)

    def test_dialogo_novo_com_a_seta_pulsando(self):
        """Com a seta aprendida, o diálogo novo é lido como se ela não existisse."""
        leituras(self.vigia, [caixa(TEXTO, seta=pulso(i)) for i in range(12)])
        novo = ["Welcome to the Inn!", "Rooms cost 10 gold."]
        telas = [caixa(novo, seta=pulso(i)) for i in range(12)]
        self.assertEqual(leituras(self.vigia, telas, inicio=3.0), [M.CAPTURAS_PARADAS])

    def test_seta_que_pisca_a_cada_meio_segundo(self):
        """Acesa 0,5 s e apagada 0,5 s: também é aprendida, e o diálogo novo sai logo."""
        leituras(self.vigia, [caixa(TEXTO, seta=255 * (int(i * PASSO / 0.5) % 2))
                              for i in range(capturas(3))])
        novo = ["Welcome to the Inn!", "Rooms cost 10 gold."]
        telas = [caixa(novo, seta=255 * (int(i * PASSO / 0.5) % 2)) for i in range(12)]
        lidas = leituras(self.vigia, telas, inicio=3.0)
        self.assertTrue(lidas)
        self.assertLessEqual(lidas[0], M.CAPTURAS_PARADAS + 1)

    def test_digitacao_nao_vira_icone(self):
        """As letras aparecem cada vez num lugar novo: nada é aprendido como ícone."""
        frase = "Come back tomorrow, traveler. The gate opens at dawn."
        leituras(self.vigia, [caixa([frase[:n]]) for n in range(0, len(frase) + 1, 3)])
        self.assertIsNone(self.vigia.ignorar)

    def test_esquecer_icones(self):
        """Quando a janela muda de lugar, os ícones aprendidos saem."""
        leituras(self.vigia, [caixa(TEXTO, seta=pulso(i)) for i in range(12)])
        self.vigia.esquecer_icones()
        self.assertIsNone(self.vigia.ignorar)

    def test_numero_da_ficha_aparece_com_espera_alta(self):
        """Com a espera das mudanças pequenas no máximo, um número novo ainda é lido."""
        ficha = caixa(["Strength 12", "Dexterity 14"], escala=0.45)
        self.vigia.observar(ficha, 0.0)
        self.vigia.espera_pequena = M.ESPERA_PEQUENA_MAXIMA_S
        nova = caixa(["Strength 13", "Dexterity 14"], escala=0.45)
        lidas = leituras(self.vigia, [nova] * capturas(12), inicio=PASSO)
        self.assertTrue(lidas)
        self.assertLessEqual((lidas[0] + 1) * PASSO, M.ESPERA_PEQUENA_MAXIMA_S + 3 * PASSO)

    def test_mudanca_pequena_repetida_rareia(self):
        """Um número que alterna devagar (a cada 2 s) e dá o mesmo texto: as leituras rareiam."""
        telas = [caixa(["Strength 12" if int(i * PASSO / 2) % 2 else "Strength 13"],
                       escala=0.45) for i in range(capturas(40))]
        lidas = leituras(self.vigia, telas, texto_novo=lambda i: i == 0)
        intervalos = [(b - a) * PASSO for a, b in zip(lidas, lidas[1:])]
        self.assertTrue(all(x >= M.ESPERA_PEQUENA_INICIAL_S for x in intervalos[1:]))

    def test_texto_novo_nao_espera_a_espera_pequena(self):
        """A espera das mudanças pequenas não atrasa um diálogo novo."""
        self.vigia.observar(caixa(TEXTO), 0.0)
        self.vigia.espera_pequena = M.ESPERA_PEQUENA_MAXIMA_S
        novo = caixa(["Welcome to the Inn!", "Rooms cost 10 gold."])
        lidas = leituras(self.vigia, [novo] * 5, inicio=PASSO)
        self.assertEqual(lidas, [M.CAPTURAS_PARADAS])

    def test_fundo_animado_le_depois_da_espera_maxima(self):
        """Uma área que nunca para é lida a cada ESPERA_MAXIMA_S, contados da 1ª mudança.

        A primeira captura diferente vem uma captura depois da leitura: daí os + PASSO.
        """
        gerador = np.random.default_rng(7)
        telas = [caixa(TEXTO, ruido=gerador) for _ in range(capturas(8))]
        lidas = leituras(self.vigia, telas)
        intervalos = {round((b - a) * PASSO, 2) for a, b in zip(lidas, lidas[1:])}
        self.assertEqual(intervalos, {M.ESPERA_MAXIMA_S + PASSO})

    def test_reiniciar_le_de_novo(self):
        """Depois de reiniciar (configurações salvas, modo religado), lê na hora."""
        self.vigia.observar(caixa(TEXTO), 0.0)
        self.vigia.reiniciar()
        self.assertTrue(self.vigia.observar(caixa(TEXTO), PASSO))


class TestMemoriaDeLinhas(unittest.TestCase):
    """O tradutor só manda as linhas que ainda não traduziu."""

    def setUp(self):
        self.pedidos = []
        self.trava = mock.patch.object(E.uso_motores, "trava_ligada", return_value=False)
        self.trava.start()

    def tearDown(self):
        self.trava.stop()

    def traduzir(self, motor, texto, *_):
        """Um motor falso: "pt:" na frente de cada linha; a Azure falha se pedido."""
        self.pedidos.append((motor, texto))
        if motor == "azure" and "falha" in texto:
            raise MT.ErroMotor("falhou")
        return "\n".join(f"pt:{linha}" for linha in texto.split("\n"))

    def rodar(self, tradutor, texto):
        """Traduz com o motor falso."""
        with mock.patch.object(E, "traduzir_com", side_effect=self.traduzir):
            return tradutor.traduzir_texto(texto)

    def test_so_as_linhas_novas_vao_ao_servico(self):
        """A segunda tela repete duas linhas: só a nova é pedida."""
        tradutor = E.MotorTradutor(motor="offline")
        self.assertEqual(self.rodar(tradutor, "Start\nOptions"), "pt:Start\npt:Options")
        self.assertEqual(self.rodar(tradutor, "Start\nOptions\nQuit"),
                         "pt:Start\npt:Options\npt:Quit")
        self.assertEqual(self.pedidos[-1], ("offline", "Quit"))
        self.rodar(tradutor, "Options\nStart")
        self.assertEqual(len(self.pedidos), 2)

    def test_linhas_repetidas_e_em_branco(self):
        """A mesma linha duas vezes vai uma vez só; a linha em branco fica."""
        tradutor = E.MotorTradutor(motor="offline")
        self.assertEqual(self.rodar(tradutor, "Skills\n\nSkills\nArmor 2"),
                         "pt:Skills\n\npt:Skills\npt:Armor 2")
        self.assertEqual(self.pedidos, [("offline", "Skills\nArmor 2")])

    def test_outra_lingua_ou_outro_motor_nao_aproveita(self):
        """A memória vale para o motor e as línguas de agora."""
        tradutor = E.MotorTradutor(motor="offline")
        self.rodar(tradutor, "Start")
        tradutor.destino = "es"
        self.rodar(tradutor, "Start")
        self.assertEqual(len(self.pedidos), 2)

    def test_reserva_nao_fica_guardada(self):
        """A tradução de uma reserva vem marcada e é pedida de novo da próxima vez."""
        tradutor = E.MotorTradutor(motor="azure", credenciais={"azure": {"chave": "a"}})
        self.assertEqual(self.rodar(tradutor, "falha"), "[Offline] pt:falha")
        self.rodar(tradutor, "falha")
        self.assertEqual([m for m, _ in self.pedidos], ["azure", "offline", "azure", "offline"])

    def test_linha_sem_letra_nao_vai_ao_servico(self):
        """"???" e números ficam como estão; a linha com letras é traduzida."""
        tradutor = E.MotorTradutor(motor="offline")
        self.assertEqual(self.rodar(tradutor, "???\nHello\n7/12"), "???\npt:Hello\n7/12")
        self.assertEqual(self.pedidos, [("offline", "Hello")])
        self.assertEqual(self.rodar(tradutor, "65\n-"), "65\n-")
        self.assertEqual(len(self.pedidos), 1)

    def test_letra_de_outra_escrita_vai_ao_servico(self):
        """Japonês, chinês, russo e árabe também têm letras."""
        for texto in ("はい", "确定", "Да", "نعم"):
            with self.subTest(texto=texto):
                self.assertTrue(E.tem_letra(texto))

    def test_ponto_final_a_mais(self):
        """O ponto sai só quando o original não termina com pontuação."""
        for original, traducao, esperada in (
            ("Sayori", "Sayori.", "Sayori"),
            ("DEF", "DEF.", "DEF"),
            ("Come back.", "Volte.", "Volte."),
            ("Come back!", "Volte.", "Volte."),
            ("Loading", "Carregando...", "Carregando..."),
            ("Name:", "Nome.", "Nome."),
            ("Options", "Opções", "Opções"),
        ):
            with self.subTest(original=original):
                self.assertEqual(E.sem_ponto_a_mais(original, traducao), esperada)

    def test_a_memoria_guarda_sem_o_ponto(self):
        """A tradução guardada já sai corrigida, sem pedir de novo."""
        tradutor = E.MotorTradutor(motor="offline")
        with mock.patch.object(E, "traduzir_com", return_value="Sayori.\nOlá.") as pedir:
            self.assertEqual(tradutor.traduzir_texto("Sayori\nHello."), "Sayori\nOlá.")
            self.assertEqual(tradutor.traduzir_texto("Sayori"), "Sayori")
        pedir.assert_called_once()

    def test_servico_que_junta_linhas(self):
        """Se o número de linhas não bate, vale a tradução do texto inteiro, sem guardar."""
        tradutor = E.MotorTradutor(motor="offline")
        with mock.patch.object(E, "traduzir_com", return_value="tudo junto"):
            self.assertEqual(tradutor.traduzir_texto("Um\nDois"), "tudo junto")
            self.assertEqual(tradutor.traduzir_texto("Um\nDois"), "tudo junto")

    def test_erro_nao_fica_guardado(self):
        """Sem nenhum motor funcionando, volta a mensagem de erro, e nada é guardado."""
        tradutor = E.MotorTradutor(motor="offline")
        with mock.patch.object(E, "traduzir_com", side_effect=MT.ErroMotor("sem modelo")):
            self.assertTrue(tradutor.traduzir_texto("Start").startswith("Erro:"))
        self.assertEqual(self.rodar(tradutor, "Start"), "pt:Start")

    def test_limite_da_memoria(self):
        """Passando do máximo, as linhas menos usadas saem."""
        tradutor = E.MotorTradutor(motor="offline")
        with mock.patch.object(E, "MAXIMO_MEMORIA", 2):
            self.rodar(tradutor, "A\nB")
            self.rodar(tradutor, "A")  # o A passa a ser o mais recente
            self.rodar(tradutor, "C")  # o B sai
            self.rodar(tradutor, "A\nB")
        self.assertEqual(self.pedidos[-1], ("offline", "B"))


if __name__ == "__main__":
    unittest.main()
