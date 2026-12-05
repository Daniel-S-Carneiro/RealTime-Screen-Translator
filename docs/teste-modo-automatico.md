# O modo automático num jogo de verdade

*28/11/2026. O primeiro teste do modo automático (bloco 1, item 3) fora das telas
sintéticas: o dono do projeto jogou o começo do Doki Doki Literature Club com o modo
ligado e a Azure como motor, gravando a tela com o OBS e com o registro do app aberto no
terminal. Ele achou a tradução lenta e viu alguns erros. Este relatório mostra de onde
vinha cada um e o que mudou.*

## Resumo

| | Antes (27/11) | Depois (28/11) |
|---|---|---|
| Da fala completa à tradução, mediana (reprodução do vídeo) | 4,1 a 4,9 s | 3,9 a 4,1 s |
| O pior caso nas falas do jogo | 7,3 a 7,4 s | 4,7 s |
| A seta "▶" do jogo dentro da área | relia o mesmo texto | é aprendida e ignorada |

- **A maior parte da demora é a Azure:** cerca de 3 s por pedido na rede do dono do
  projeto, com ou sem o OBS. Isso não depende do app. No laboratório, em 26/11, o Google
  Cloud (0,6 s por print) e o DeepL (1,1 s) foram mais rápidos, e o offline leva de 0,1 a
  0,5 s.
- **O app somava fila:** enquanto a Azure traduzia, ele não lia a tela. Quem avançava a
  conversa depressa via a tradução uma ou duas falas atrás. Agora, a próxima fala é lida
  enquanto a anterior traduz, e a resposta mais nova vence.
- **Os erros de tradução** vieram da linha de menu do jogo dentro da área, de um "???"
  lido como "333" e de botões soltos traduzidos sem contexto. As falas em si saíram bem
  traduzidas.

## Como foi o teste

- **O jogo:** Doki Doki Literature Club, escolhido por ser o mais leve dos jogos do
  benchmark e por ter dado 100% de letras e de linhas no OCR. As falas aparecem letra por
  letra numa caixa fixa, com pausas nas vírgulas, e uma setinha "▶" pulsa no canto da
  caixa quando a fala termina. Abaixo do texto, dentro da caixa, há uma linha de menu do
  jogo ("History Skip Auto Save Load Settings").
- **O app:** rodando pelo código, com a Azure e o modo automático ligado pelo atalho.
- **A gravação:** o OBS, em 1080p a 60 quadros, que avisou "Codificação sobrecarregada"
  durante todo o teste. A janela do tradutor **não aparece** na gravação: é a exclusão da
  captura (bloco 1, item 2), que vale para o OBS, o Print Screen e qualquer captura.
- **Como foi analisado:** o vídeo mostra o jogo, e o registro do terminal mostra, com a
  hora, cada leitura, o texto lido, a tradução e o tempo de cada etapa. Os dois usam o
  relógio do PC: o vídeo começa na hora do nome do arquivo do OBS, com erro de até 1 s.
  Para separar as partes sem gastar cota, o vídeo foi passado de novo pelo modo
  automático, com o OCR de verdade.

## De onde vinha a demora

Pelo registro do teste:

| Parte | Tempo | Por quê |
|---|---|---|
| Notar que o texto mudou e parou | 1 a 2 s | Captura a cada 0,4 s. A seta "▶", enquanto esteve dentro da área, fazia reler o mesmo texto |
| OCR | 0,6 a 2,0 s | O OBS sobrecarregava o processador. Sem ele, o mesmo OCR leva de 0,2 a 0,8 s, e um print manual do mesmo jogo, no mesmo dia, levou 0,39 s |
| Tradução pela Azure | 1,6 a 3,4 s, cerca de 3 s na maioria | A resposta do serviço |
| Fila | até 3 s | Enquanto traduzia, o app não lia a tela, e o jogador avançava cerca de 1 s depois de a fala terminar |

**A Azure, medida à parte (28/11, sem o OBS):** 10 pedidos com a mesma frase curta (19
caracteres). Com uma conexão nova a cada pedido, como o app fazia: 4,0, 4,6, 1,3, 3,3 e
4,0 s. Com a conexão aberta entre um pedido e outro: 3,2, 3,5, 3,1, 3,2 e 2,3 s. A busca
do endereço (DNS) leva 0,05 s. Ou seja, a demora é a própria resposta da Azure; manter a
conexão aberta ganha uns 0,4 s em média, dentro da oscilação. Em 26/11, no laboratório, a
mediana da Azure tinha sido 1,3 s por print.

## Os erros de tradução

| O que apareceu | De onde veio | O que fazer |
|---|---|---|
| A linha de menu do jogo traduzida junto ("Auto" virou "Carro", "Load" virou "Carga") | A área do overlay pegava a linha de menu dentro da caixa | O dono do projeto subiu a janela no meio do teste, e a linha saiu. Perfis por jogo, com linhas a ignorar, estão no bloco 2 |
| "333" no lugar do nome | O jogo escreve "???" quando ainda não se sabe quem fala, numa fonte enfeitada, e o OCR leu números | É do OCR, que está congelado até a rodada 2 |
| "Quit" virou "Desista" | Botão solto, sem contexto: a Azure traduziu como verbo | Contexto e glossário, no bloco 2 |
| "T E A M S A L V A T O" | O logotipo da tela de abertura, lido letra por letra | Inofensivo |

As falas em si saíram bem traduzidas, e a memória das linhas funcionou: quando o dono do
projeto moveu a janela, a fala foi lida de novo e a tradução saiu da memória, sem novo
pedido à Azure.

## O que mudou

1. **A próxima fala é lida enquanto a anterior traduz.** O OCR continua um de cada vez,
   porque o motor de leitura não aguenta dois ao mesmo tempo, mas a tradução corre à
   parte. Cada leitura tem um número, e a tradução de uma leitura mais antiga que a da
   tela é descartada (`janela_overlay.py`).
2. **A conexão com cada serviço fica aberta** entre um pedido e outro
   (`motores_traducao.py`, `requests.Session`).
3. **A detecção ficou mais rápida e ignora o que pisca** (`modo_automatico.py`):
   - a captura passou de 0,4 s para 0,25 s;
   - o texto conta como parado depois de duas capturas iguais seguidas (0,5 s); com uma
     só, a pausa de uma vírgula seria tomada pelo fim da frase;
   - uma mudança pequena (até 8% da largura e metade da altura da área) que volta a
     acontecer no mesmo lugar em até 1,5 s é aprendida como ícone e sai das comparações.
     A digitação muda sempre em lugares novos e não é confundida. Os ícones aprendidos são
     esquecidos quando a janela muda de lugar ou de tamanho.

## A reprodução do vídeo, antes e depois

O vídeo do teste passou, quadro a quadro, pelo modo de 27/11 e pelo de 28/11, nas mesmas
condições: o OCR de verdade, neste PC, sem o OBS, e a tradução como uma espera fixa de 3 s
(a mediana da Azure no registro); uma fala já traduzida sai na hora. A demora vai do
momento em que o texto lido ficou na tela até a tradução aparecer.

| Modo | Área | Leituras do OCR | Traduções novas | Demora mediana | Pior caso |
|---|---|---:|---:|---:|---:|
| 27/11 | a caixa inteira, com o menu e a seta | 21 | 14 | 4,9 s | 7,4 s |
| 28/11 | a caixa inteira, com o menu e a seta | 20 | 16 | 4,1 s | 6,3 s* |
| 27/11 | o nome e a fala, sem o menu | 18 | 14 | 4,1 s | 7,3 s |
| 28/11 | o nome e a fala, sem o menu | 20 | 16 | 3,9 s | 5,5 s* |

\* Nos dois casos, a pior demora do modo novo é a janela do OBS no fim do vídeo, e não o
jogo. Nas falas do jogo, o modo novo não passou de 4,7 s.

- **Os piores casos caíram** porque a fila acabou: no modo antigo, a fala que chegava
  durante a tradução da anterior esperava até 3 s a mais.
- **O que sobra é quase todo a Azure:** 3 s de tradução, cerca de 0,5 s para ver que o
  texto parou e cerca de 0,4 s de OCR.
- **Algumas leituras saíram pela metade** nos dois modos (uma fala lida até o meio de uma
  palavra e depois inteira). No vídeo, a digitação aparece parada por meio segundo no
  meio da palavra: com a codificação sobrecarregada, o OBS repetiu quadros. Ao vivo, a
  digitação não para assim, mas isso precisa ser conferido no próximo teste.

## A sessão gravada pelo próprio app (29/11)

Para o próximo teste não depender de um vídeo, o dono do projeto pediu que o app
guardasse o que acontece com o modo automático ligado. Com a opção **Salvar prints para
o benchmark** marcada, cada sessão do Auto vai para uma pasta separada,
`benchmark/dataset/_auto/` (`gravador_auto.py`; como usar, no
[README do benchmark](../benchmark/README.md)). O `benchmark/resumo_auto.py` mostra os
tempos de cada fala.

- **O que substitui o vídeo:** as capturas da área a cada 0,25 s, sem perda, até durante
  o OCR. No vídeo do OBS, o relógio tinha erro de até 1 s e os quadros repetidos
  pareciam pausas na digitação; aqui, tudo usa o mesmo relógio. A sessão guarda só a
  área do overlay, e não a tela inteira.
- **Como cada captura é guardada:** só o pedaço que mudou desde a anterior, em PNG. Na
  caixa de diálogo do vídeo do teste (1100 x 248 px), medido antes de escrever o
  gravador:

| Jeito | Espaço por minuto | Tempo por captura (mediana) |
|---|---:|---:|
| PNG inteiro | 52,9 MB | 15,2 ms |
| JPEG inteiro, qualidade 90, com perda | 13,0 MB | 0,9 ms |
| **Só o que mudou, PNG exato (o escolhido)** | 40,5 MB | 18,6 ms |
| Só o que mudou, sem as diferenças de até 12 níveis | 14,5 MB | 6,7 ms |

  Os 40,5 MB são um teto: a compressão do vídeo cria diferenças que a tela não tem. A
  última linha tira quase todo esse ruído e chega mais perto do real, mas perderia
  mudanças fracas de verdade. Com um "jogo" de mentira, de fundo parado, uma sessão de
  20 s ocupou 91 KB (0,27 MB por minuto). No Doki Doki Literature Club, as duas
  primeiras sessões deram 5,5 e 6,7 MB por minuto (30/11).
- **O peso no app:** o PNG e o disco ficam numa thread à parte. No overlay de verdade,
  com o OCR de verdade e o mesmo roteiro de 20 s, a mediana do OCR foi de 0,19 s sem
  gravar e de 0,16 s gravando, e a de cada captura, de 16,8 e 17,5 ms: diferenças
  dentro da oscilação, com 4 leituras em cada rodada. Nenhuma das 78 capturas foi
  perdida. Se o disco não der conta, o app perde capturas e avisa no resumo, sem
  atrasar a tradução.
- **A prova de que basta:** o detector, repetido só com as imagens gravadas, leu nas
  mesmas 4 capturas do app ao vivo. Uma sessão simulada, com texto letra por letra,
  seta pulsando e OCR ocupado, confere o mesmo em `tests/test_gravador_auto.py`. Na
  primeira versão desse teste, uma leitura não se repetiu: a simulação mandava as 49
  capturas de uma vez, e a fila de gravação, de 20, perdeu 29. Com a fila maior, todas
  bateram. Por isso, o resumo avisa quando uma sessão perdeu capturas.

## Os testes de 29 e 30/11, sem o OBS

O dono do projeto jogou mais três vezes o mesmo trecho do Doki Doki Literature Club, com o
código novo e sem o OBS. No primeiro teste, a opção de gravar estava desmarcada, e só
sobrou o registro do terminal. Os outros dois são as primeiras sessões gravadas pelo app.

| Teste | Motor | Sessão | Capturas | Perdidas | Detector repetido nas imagens | Espaço |
|---|---|---|---:|---:|---|---:|
| 29/11, 23h59 | Azure | não gravada | – | – | – | – |
| 30/11, 0h07 | Azure | `2026-11-30_000743` | 385 | 0 | nas mesmas 22 capturas das 22 ao vivo | 5,5 MB/min |
| 30/11, 0h14 | Argos (offline) | `2026-11-30_001414` | 301 | 0 | nas mesmas 20 capturas das 20 ao vivo | 6,7 MB/min |

### A demora

**Da leitura à tradução, nas mesmas 11 falas com a Azure** (medianas; sem o tempo de
notar, que os registros do terminal não mostram):

| Teste | OCR | Tradução | Da leitura à tradução |
|---|---:|---:|---:|
| 28/11, código antigo, com o OBS | 1,24 s | 2,94 s | 4,12 s |
| 29/11, 23h59, código novo, sem gravar | 0,29 s | 1,76 s | 2,03 s |
| 30/11, 0h07, código novo, gravando a sessão | 0,30 s | 0,53 s | 0,94 s |

- **De 28 para 29/11 mudaram três coisas juntas:** o código, o OBS e a própria Azure. O
  código do OCR é o mesmo, então o ganho dele deve vir da falta do OBS. O da tradução não
  dá para dividir.
- **De 29 para 30/11, o código era o mesmo,** com uns 8 minutos de diferença, e a Azure
  ficou três vezes mais rápida. O tempo dela muda mais do que as correções mudariam.
- **Gravar a sessão não deixou o OCR mais lento:** 0,29 s sem gravar e 0,30 s gravando.

**Da fala pronta à tradução, nas 20 falas das duas sessões:**

| Parte | Azure: mediana / pior | Argos: mediana / pior |
|---|---:|---:|
| Notar que o texto parou | 0,50 / 0,53 s | 0,52 / 0,55 s |
| OCR | 0,28 / 0,40 s | 0,33 / 0,50 s |
| Tradução | 0,44 / **3,18 s** | **0,13** / 0,27 s |
| **Total** | 1,23 / **4,09 s** | **0,98** / 1,28 s |

- O total pode ser até 0,25 s maior, o intervalo entre as capturas.
- **Com a Azure, a demora depende do serviço:** em 13 falas, ela respondeu em até 0,53 s, e
  o total foi de 1,1 a 1,4 s. Nas outras 7, ela passou de 1 s, e o total foi de 1,7 a 4,1 s.
  A lentidão não acompanhou o tamanho do texto (27 letras levaram 3,13 s, e 168, 0,53 s)
  nem o intervalo entre os pedidos. A causa não é conhecida.
- **O Argos foi mais rápido nas 20 falas,** e a espera quase não variou.
- **O OCR foi mais lento nas 20 falas da sessão do Argos,** 0,05 s na mediana. A causa não
  é conhecida: o OCR e a tradução não rodaram ao mesmo tempo.

### O que as imagens mostraram

- **As leituras repetidas** (duas, na sessão da Azure) aconteceram quando a janela do
  tradutor mudou de tamanho, de 222 para 226 pixels de altura, e depois andou 2 pixels.
  Reler nesse caso é o certo. Não houve novo pedido à Azure.
- **O OCR:** as 20 leituras novas da sessão da Azure foram comparadas com os prints, a
  olho, e o texto bateu em todas. O "???" foi lido certo.
- **O nome e a fala curta na mesma linha:** em 3 das 13 falas com nome. No jogo, eles
  estão em linhas separadas. O erro é da montagem, congelada até a rodada 2.
- **O que os testes não cobriram:** a seta que pisca ficou fora da área, e nenhum ícone
  foi aprendido; e nenhuma leitura das sessões começou com a tradução anterior pendente.
  No teste de 29/11, uma começou, por 0,07 s.

### As traduções, lado a lado

As mesmas 20 falas também passaram pelo Hy-MT2 1.8B, o candidato a segundo offline
([a avaliação dele](avaliacao-hymt2.md)). A medida foi à parte, sem jogo aberto, com uma
linha por pedido e até 4 ao mesmo tempo.

| | Azure | Argos | Hy-MT2 |
|---|---:|---:|---:|
| Tradução, mediana / pior | 0,44 / 3,18 s | 0,13 / 0,27 s | 0,93 / 2,55 s |
| Total, mediana / pior | 1,23 / 4,09 s | 0,98 / 1,28 s | 1,77 / 3,57 s (estimado) |
| Falas com problema de entendimento | 2 (5 e 15) | 5 (1, 2, 5, 7 e 8) | 3 (2, 9 e 13) |
| Gênero errado de quem fala ou ouve | 0 | 2 (5 e 17) | 2 (5 e 20) |

Os números das falas são os da sessão do Argos. O total do Hy-MT2 é uma estimativa: o da
sessão do Argos, com a tradução trocada pelo tempo do Hy-MT2. Com o jogo e o OCR
disputando o processador, ele pode demorar mais. Ele levou 2,6 s para carregar e usou 2,2
GB de RAM.

**A avaliação é minha e não foi às cegas:** eu sabia qual motor era qual. São só 20 falas,
de um jogo. O critério foi o do dono do projeto, se dá para entender. "Problema" é o que
foi inventado, perdeu ou trocou o sentido, ou ficou com a frase quebrada. A ordem bate com
a da avaliação às cegas de 26/11 (Azure 4,40, Hy-MT2 4,08 e Argos 3,83).

- **Argos:** inventou uma pergunta no lugar do "???" (1), trocou o sentido de parte de duas
  frases (2 e 5), deixou uma sem conjugar os verbos (7) e apagou o nome de quem falava (8).
  Na fala 15, ele foi melhor que a Azure: "Tudo bem, tudo bem.", em vez de "Bom, bom.".
- **Hy-MT2:** manteve o "???" e os nomes. Trocou o sentido de parte da fala 2 e da 9. Na
  13, leu *mean* ("maldoso") como "significa", e a fala ficou sem sentido.
- **Azure:** deixou um pedaço da fala 5 sem sentido, e a 15 perdeu o sentido. Na 17, o
  sentido mudou um pouco, mas dá para entender.
- **O gênero errado** é falta de contexto: a linha vai sozinha, e o motor não sabe quem
  fala. É assunto do bloco 2.

### Três padrões, medidos nas 1.300 linhas do benchmark

Um jogo só não vira regra. Os três erros do Argos que pareciam seguir um padrão foram
medidos nas traduções guardadas em 26/11, sem nenhum pedido novo:

| Padrão | Linhas | Azure | DeepL | Google Cloud | Argos | Hy-MT2 |
|---|---:|---:|---:|---:|---:|---:|
| O motor mudou uma linha sem nenhuma letra | 39 | 0 | 1 | 0 | 6 | 0 |
| A tradução ganhou um ponto final que o original não tem | 984 | 0 | 1 | 59 | 180 | 21 |
| Sumiram as aspas em volta da fala | 8 | 0 | 0 | 1 | 0 | 1 |

- **Linha sem letra ("???", "65", "7/12"): não mandar para o tradutor.** As 7 mudanças
  foram erros. O Argos pôs um ponto em cinco números e transformou "-" em "- Não.". O
  DeepL trocou "7/12" por "12/7", como se fosse uma data. A regra corrige as 7, não piora
  nenhuma e ainda poupa a cota.
- **Ponto final que o original não tem: tirar.** Das 261 linhas, 6 terminam em algo
  parecido com uma abreviação. Em 4 (DEF duas vezes, Min e Jun), tirar o ponto devolve a
  palavra do original. Nas outras duas ("dez." e "RES."), a palavra continua igual e só
  perde o ponto. No jogo, a regra acertaria os 9 nomes sozinhos na linha que o Argos
  deixou com ponto.
- **Aspas: sem regra.** São só 8 linhas, e o Argos acertou todas. No jogo, ele perdeu as
  aspas em 2 das 10 falas que estavam inteiras entre aspas.

As duas primeiras regras **entraram no app em 30/11** (`tradutor_engine.py`), e o
código do app dá os mesmos números da medida nas 1.300 linhas. Nas sessões gravadas,
elas corrigem o "???" e os 9 nomes do Argos e não mudam nada na da Azure. Com elas, o
Argos cairia de 5 para 4 falas com problema neste trecho. No mesmo dia, o Hy-MT2 também
entrou no app ([O Hy-MT2 no app](hymt2-no-app.md)).

### Os cinco motores no mesmo trecho (30/11, de madrugada)

Depois que o Hy-MT2 entrou no app, o dono do projeto jogou o mesmo trecho com os motores
que faltavam. Com as sessões da Azure e do Argos, são cinco, com as mesmas 20 falas. Em
cada coluna de tempo, a mediana e o pior caso:

| Motor | Sessão | Notar | OCR | Tradução | **Da fala pronta à tradução** | Traduções acima de 1 s |
|---|---|---:|---:|---:|---:|---:|
| **Argos** | `2026-11-30_001414` | 0,52 / 0,55 s | 0,33 / 0,50 s | 0,13 / 0,27 s | **0,98 / 1,28 s** | 0 |
| **Google Cloud** | `2026-11-30_011220` | 0,52 / 0,55 s | 0,22 / 0,42 s | 0,35 / 0,45 s | **1,09 / 1,25 s** | 0 |
| **DeepL** | `2026-11-30_010949` | 0,52 / 0,55 s | 0,26 / 0,51 s | 0,41 / 0,55 s | **1,20 / 1,56 s** | 0 |
| **Azure** | `2026-11-30_000743` | 0,50 / 0,53 s | 0,28 / 0,40 s | 0,44 / 3,18 s | **1,23 / 4,09 s** | 7 |
| **Hy-MT2** | `2026-11-30_010710` | 0,50 / 0,50 s | 0,34 / 0,55 s | 1,21 / 3,04 s | **1,87 / 4,02 s** | 11 |

- **Nenhuma captura se perdeu, e nenhuma tradução veio da reserva.** O detector, repetido
  nas imagens gravadas, leu nas mesmas capturas do app ao vivo nas cinco sessões.
- **O Google Cloud e o DeepL foram os mais estáveis pela internet:** nenhuma tradução
  passou de 0,55 s. A Azure teve uma mediana parecida, mas passou de 1 s em 7 das 20 falas.
- **É uma sessão por motor.** Os mesmos testes com a Azure, em horários diferentes, deram
  medianas de 0,53 a 2,94 s nas mesmas 11 falas (a maior, com o OBS ligado). Um motor
  rápido aqui pode estar mais lento em outra hora.
- **O total do Hy-MT2 ficou perto da estimativa:** 1,87 s, para uma estimativa de 1,77 s.
- **O OCR foi um pouco mais lento com os dois motores locais:** 0,33 e 0,34 s, contra 0,22
  a 0,28 s com os da internet. A causa não é conhecida: nas sessões, nenhuma leitura
  começou com a tradução anterior pendente.
- **O app não perdeu o ritmo:** as capturas saíram a cada 0,25 s, e o maior intervalo das
  cinco sessões foi de 0,30 s. Isso mede o app, e não a fluidez do jogo. Com o Hy-MT2, o
  motor local mais demorado, o dono do projeto não notou engasgos no jogo.

**As traduções.** Os números são a ordem das 20 falas no trecho. A avaliação é minha e
**não foi às cegas**, com o mesmo critério de antes: se dá para entender.

| | Google Cloud | DeepL | Azure | Hy-MT2 | Argos |
|---|---:|---:|---:|---:|---:|
| Falas com problema de entendimento | **0** | **0** | 2 (5 e 15) | 2 (9 e 13) | 5 (1, 2, 5, 7 e 8) |
| Gênero errado de quem fala ou ouve | 0 | 1 (7) | 0 | 1 (5) | 2 (5 e 17) |

- **A ordem é parecida com a da avaliação às cegas de 26/11** (Google Cloud 4,52, Azure
  4,40, DeepL 4,38, Hy-MT2 4,08 e Argos 3,83). Aqui, o DeepL ficou à frente da Azure, e
  20 falas de um jogo não bastam para separar motores tão próximos.
- **Google Cloud e DeepL:** nenhum problema de entendimento, só mudanças leves. O DeepL
  usou uma forma do português de Portugal na fala 18, apesar de o app pedir o português
  do Brasil.
- **Hy-MT2:** na medida à parte, foram 3 problemas (2, 9 e 13) e 2 erros de gênero. No app,
  a fala 2 ficou compreensível, e a 20 acertou o gênero. As palavras são sorteadas, e as
  opções do servidor não são as mesmas. A 13 repetiu o erro do *mean*.
- **Argos:** essa sessão é de antes das duas regras. Com elas, ele cairia para 4 falas com
  problema. As sessões do Hy-MT2, do DeepL e do Google Cloud já usaram as regras: nenhuma
  linha sem letra foi mudada, e nenhum ponto a mais ficou.

**Quanto as cotas grátis duram.** O trecho tem 1.353 caracteres e foi jogado em 74 a 115
segundos, o que dá de 42 mil a 66 mil caracteres por hora de diálogo sem parar. Nesse
ritmo, os 500 mil por mês do DeepL ou do Google Cloud durariam de 8 a 12 horas, e os 2
milhões da Azure, de 30 a 47 horas. É uma conta feita com sessões curtas: pausas, cenas sem
texto e linhas repetidas fazem a cota durar mais. Cada serviço pode contar os caracteres
de um jeito um pouco diferente.

## O que fica para depois

- **Testar o que as sessões não cobriram:** a seta que pisca dentro da área e um trecho
  avançando rápido, com a tradução anterior ainda pendente.
- **Testar o Hy-MT2 num jogo pesado.** No Doki Doki Literature Club, que é leve, a espera
  foi medida, e o dono do projeto não notou engasgos (30/11).
- **Achar por que a Azure às vezes demora,** anotando na sessão se cada pedido abriu
  uma conexão nova.
- **O nome e a fala curta na mesma linha:** em 30/11, ficou para depois da rodada 2, e só
  se aparecesse em mais jogos. Em 05/12, a causa foi achada: é uma regra da montagem, que
  vale para qualquer jogo com o nome numa linha curta acima da fala. **A condição de
  aparecer em mais jogos deixou de valer:** desde 05/12, é um problema a resolver depois da
  rodada 2. Sessões de outros jogos agora servem para medir a solução. As evidências destas
  sessões estão num documento próprio ([O nome de quem fala](nome-de-quem-fala.md)).
- **Medir o Google Cloud e o DeepL na rede do dono do projeto,** que foram mais rápidos
  que a Azure no laboratório.
- **As linhas de interface do jogo dentro da área** (o menu): perfis por jogo, no bloco 2.
- **O "???" lido como "333"** e **a seta "▼" lida como "V"** (do teste sintético de
  27/11): do OCR, depois da rodada 2.

## Onde estão os arquivos

Fora do git:
- o vídeo, na pasta Vídeos do dono do projeto;
- o registro do terminal, os roteiros da análise e o resultado da comparação, em
  `laboratorios/modo_automatico/`: `registro_ddlc_2026-11-28.txt`, `replay_video.py`
  (separa detecção, OCR e tradução), `replay_comparar.py` e `replay_comparar.txt` (antes e
  depois) e `medir_azure.py` (a medida da conexão);
- as sessões gravadas, em `benchmark/dataset/_auto/`, com a folha das leituras e as
  traduções do Hy-MT2;
- os roteiros dos testes de 29 e 30/11, na mesma pasta do laboratório:
  `comparar_registros.py`, `analisar_sessao.py`, `comparar_sessoes.py`,
  `falas_no_hymt2.py`, `estimar_hymt2.py`, `comparar_motores.py` e
  `ritmo_das_sessoes.py`. Os dos padrões estão em
  `laboratorios/traducao/`: `medir_padroes.py` e `conferir_ponto_extra.py`.
