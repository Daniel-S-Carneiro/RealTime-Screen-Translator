# A auditoria dos documentos

*30/11/2026. O ChatGPT e o Grok leram os documentos do projeto, não o código, e apontaram
números desatualizados, conclusões sem base e riscos na validação. Cada crítica importante
foi conferida nos arquivos ou refeita com os relatórios já gravados. O OCR e os tradutores
não rodaram de novo. Este relatório mostra o que se confirmou, o que mudou e o que ainda
espera uma decisão. As decisões sobre o portão por tipo de tela e o registro SHA-256 foram
acrescentadas em 04/12/2026.*

## Resumo

| Crítica | De quem | O que a conferência mostrou | O que foi feito |
|---|---|---|---|
| Há números e funções antigos escritos como se fossem atuais | os dois | Confirmado em 7 documentos | Corrigidos, e [O estado atual do projeto](estado-atual.md) virou a única referência do presente |
| O portão por tipo de tela é sensível demais ao acaso | Grok | Confirmado: cerca de 73% de alarmes falsos na simulação | Em 04/12/2026, antes da coleta, o dono do projeto decidiu: **o resultado por tipo virou alerta** |
| Quase todo o ganho da fase 4 era gabarito errado | Grok | Não se confirmou: com os mesmos gabaritos, 525 → 549 de 671 | A comparação certa entrou nos documentos |
| Falta dizer qual é o tipo de média | Grok | Confirmado | Explicado no benchmark, na referência e no resultado |
| `cer_sem_ordem` é o nome do erro, mas a tabela mostra o acerto | Grok | Confirmado. O cálculo está certo | Rótulos corrigidos |
| A seção 8 do estudo de caso mistura datas | Grok | Confirmado: os 3,9% eram de 17/11 | Seção datada e tabela com as três datas |
| As conclusões sobre os tradutores precisam de um intervalo | Grok | Confirmado em parte | Intervalos calculados e conclusões corrigidas |
| Faltam datas, índice e uma fonte única | ChatGPT (a fonte única, os dois) | Confirmado | [Índice](README.md) com datas, estado atual e teste automático |
| O motivo de excluir o `nltk` não ficou registrado | ChatGPT | Ele estava no `build_instaler.cmd` | Motivo copiado para o documento |

**A causa comum** é a cópia. O mesmo número estava escrito em vários documentos, e ninguém
sabia qual deles era o oficial. Um documento histórico pode e deve guardar o número antigo,
mas não apresentá-lo como atual.

## Como foi conferido

- **Arquivos:** as respostas do ChatGPT e do Grok foram lidas inteiras. Os arquivos do Qwen,
  do Mistral e do DeepSeek estavam vazios.
- **Leitura:** os relatórios do benchmark guardam o texto lido em cada print. Com ele, as
  medidas foram refeitas contra os gabaritos antigos e os de hoje, sem rodar o OCR. As contas
  reproduziram os números publicados.
- **Tradução:** foram usadas as notas às cegas e as traduções já guardadas. Nenhum tradutor
  rodou, e nenhuma cota foi gasta.
- **Simulações:** cada uma sorteou prints ou linhas 20 mil vezes.

## O portão por tipo de tela

**Decidido em 04/12/2026.** O dono do projeto aceitou a recomendação do fim desta seção,
antes da coleta da rodada 2. A regra nova está na [referência da
validação](referencia-validacao.md#o-resultado-por-tipo-de-tela-virou-alerta). Esta seção mostra os dados em
que a decisão se baseou.

**A regra até 04/12/2026.** Na rodada 2, nenhum tipo de tela podia ficar mais de 5 pontos abaixo do
mesmo tipo nos 90 prints, nem nas letras sem ordem nem nas linhas inteiras. O Grok avisou que
alguns tipos têm tão poucas linhas que uma ou duas já passam dos 5 pontos.

**O teste.** Cada simulação monta uma rodada sorteando prints dos próprios 90, com
reposição. O app é, por definição, tão bom quanto nos 90 prints. Toda reprovação, portanto,
é um **alarme falso**.

| Rodada simulada | Algum tipo reprova | Portão geral de linhas | Portão geral de letras |
|---|---:|---:|---:|
| 50 prints, com os tipos da rodada 1 | 77% | 4,3% | 0,4% |
| **56 prints: 8 jogos com 6 prints e mais um letreiro cada** | **73%** | 3,2% | 0,0% |
| 100 prints, o dobro da rodada 1 | 60% | 0,9% | 0,0% |

Na rodada de 56 prints, o alarme quase sempre vem das linhas inteiras: elas disparam em 73%
das vezes, e as letras, em 21%. Sem os letreiros, as letras disparam em 0,1%. As duas causas
podem acontecer juntas. Os dois 73% vêm de simulações separadas e estão arredondados.

**A queda que o acaso explica** nas linhas inteiras, na mesma rodada de 56 prints:

| Tipo | Prints na simulação | Queda que acontece 1 vez em 20 | 1 vez em 100 |
|---|---:|---:|---:|
| ficha | 16 | 8 pontos ou mais | 12 |
| legenda | 16 | 12 | 18 |
| menu | 8 | 21 | 34 |
| texto | 8 | 10 | 15 |
| letreiro | 8 | 14 | 20 |

Em todos os tipos, a queda de 1 vez em 20 passa dos 5 pontos do portão.

**Os portões gerais aguentam melhor.** Nesta outra simulação, primeiro são sorteados 8 jogos
e depois 6 prints de cada um. Só entram jogos com 3 prints ou mais:

| De onde vêm os prints | Abaixo de 75% das linhas | Abaixo de 75%, com média por jogo | Abaixo de 93% das letras |
|---|---:|---:|---:|
| 90 prints, app de 26/11 (11 jogos): **alarme falso** | 14% | 37% | 0% |
| Rodada 1, app da medida (5 jogos): **reprovação esperada** | 96% | 96% | 52% |

O portão geral de linhas reprovou 96% dos sorteios feitos com a rodada 1 e 14% dos feitos
com os 90 prints. O de letras não deu alarme falso nesses sorteios, mas só reprovou cerca de
metade dos feitos com a rodada 1.

**O limite dessas contas.** Elas só sorteiam prints e jogos que já estão no dataset. Jogos
novos variam mais do que isso, e a composição da rodada 2 ainda pode mudar. Use os números
como ordem de grandeza.

**A recomendação**, aceita em 04/12/2026:
1. manter os portões gerais, de 93% nas letras sem ordem e 75% nas linhas inteiras;
2. publicar o resultado por tipo só como **alerta**: uma queda de mais de 5 pontos seria
   investigada, mas não reprovaria a rodada;
3. no relatório, mostrar também se a rodada passaria pela regra antiga.

Isso **afrouxa** uma regra definida antes. Por isso, a decisão precisa ser registrada antes
da coleta e com o motivo. A rodada 1 continua reprovada, porque também falhou nos dois
portões gerais. A decisão foi registrada em 04/12/2026, antes de qualquer print da
rodada 2.

## O ganho da fase 4 é real

O Grok disse que quase todo o ganho de 3,5 pontos (81,5% para 85,0%) vinha de gabaritos que
concordavam com os erros do app. Para conferir, as duas versões foram medidas com os mesmos
gabaritos:

| Linhas inteiras | App de 22/11 | App de 26/11 | Ganho | Prints que pioraram |
|---|---:|---:|---:|---:|
| 90 prints, gabaritos de hoje | 525 de 671 (78,2%) | 549 de 671 (81,8%) | +24 | 0 |
| 90 prints, gabaritos antigos | 539 de 661 (81,5%) | 562 de 661 (85,0%) | +23 | não contado |
| Rodada 1 | 190 de 290 (65,5%) | 219 de 290 (75,5%) | +29 | 0 |
| Espanhol | 8 de 21 | 14 de 21 | +6 | 0 |

O ganho é quase o mesmo com os gabaritos antigos e com os de hoje. O engano vem de comparar
539 de 661 com 549 de 671, porque a releitura de 25/11 mudou 12 gabaritos. "Piorar" quer
dizer terminar com menos linhas inteiras; um print ainda pode ganhar uma linha e perder
outra.

**Isso não prova que as correções valem em jogos novos**: todas foram feitas olhando esses
prints. A [referência da validação](referencia-validacao.md) traz agora a comparação por
tipo de tela com os mesmos gabaritos.

## A média e o resultado da rodada 1

O Grok percebeu que o portão de letras usa a média **dos prints**, e que isso aumenta o peso
dos letreiros do The Big Con. Ele está certo:

| Erro, em % | Por print (o que publicamos) | Por letra |
|---|---:|---:|
| 90 prints, 26/11: CER | 4,09 | 6,02 |
| 90 prints, 26/11: letras sem ordem | 2,65 | 3,31 |
| Rodada 1, medida: CER | 8,67 | 4,15 |
| Rodada 1, medida: letras sem ordem | 7,74 | 3,10 |

Por letra, a rodada 1 teria 96,9% de acerto sem ordem e passaria nos 93%. **O portão
continua com a média por print.** Ela valia antes da coleta, e trocar a conta depois de ver
o resultado anularia a prova. As linhas inteiras reprovam a rodada do mesmo jeito. O que
faltava era dizer qual média é usada, e agora os documentos dizem.

**A média por jogo** também foi testada nas linhas inteiras. A rodada 1 teria 63,9% em vez
de 65,5% e reprovaria do mesmo jeito, então não foi o Disco Elysium, que tem 140 das 290
linhas, que decidiu o resultado. Como portão, essa média daria 37% de alarmes falsos, contra
14% do portão atual. Ela pode aparecer no relatório, mas não é uma boa regra de aprovação.

## As outras medidas

**O tempo não indica piora.** Os benchmarks de 25/11 às 23h49 e de 26/11 à 0h11 leram o
**mesmo texto nos 90 prints**, mas levaram 0,75 e 1,06 s por print. Entre 17 e 26/11, a
média variou de 0,68 a 1,27 s. A referência também atribuía ao relatório de 22/11 os 0,8 e
2,5 s do de 19/11. Os números certos são 0,71 e 1,81 s; os dois relatórios têm o mesmo
texto lido nos 90 prints.

**A seção 8 do estudo de caso misturava datas.** Os 3,9% de erro sem ordem vinham da
madrugada de 17/11, e o resto da seção, quase todo de 19/11. Além disso, esse número usa o
método antigo, com as palavras em ordem alfabética, diferente das letras sem ordem de hoje.
Com o método antigo, o erro foi de 3,93% em 17/11, 3,31% em 19/11 e 2,75% em 26/11. Pela
medida de hoje, foi de 2,98% em 22/11 e 2,65% em 26/11.

**Tratar "×" e "x" como iguais** renderia 7 linhas inteiras nos 90 prints (549 → 556), todas
do mesmo print do Persona. Na rodada 1, nenhuma linha inteira mudaria. Um ajuste na régua
não deve nascer de um print só. A ideia volta depois da rodada 2, se aparecer em outro jogo.

**O zero do Undertale é erro de leitura, não de montagem.** As 6 linhas dos 3 prints têm
alguma falha pequena: o "*" que abre as falas não foi lido, uma reticência virou ponto final
ou alguns caracteres saíram errados. Nenhuma saiu partida nem junto de outra.

**Duas regras mudaram de categoria.** A margem do painel (Morrowind e Caves of Qud) e as
listas de rótulo e valor (2 jogos) estavam como "gerais". Pela definição da [referência da
validação](referencia-validacao.md), são "especializadas". O código não mudou.

## Os tradutores

Os intervalos completos, pedidos pelo Grok, estão em [O que a amostra
separa](comparacao-tradutores.md#o-que-a-amostra-separa-30112026). Eles mudaram quatro
conclusões:
- **OPUS-MT:** a amostra não o separa do Argos. Ele saiu porque só traduz do inglês.
- **Hy-MT2 no espanhol:** a nota de 4,59 não o coloca acima do Google Cloud (4,55, em 22
  linhas). Do Argos, ele se separa.
- **Hy-MT2 e Argos no geral:** a diferença nos erros graves é clara; na nota média, fica no
  limite.
- **Quatro pedidos ao mesmo tempo:** "a mesma qualidade" virou "não avaliada às cegas". As
  traduções idênticas às do modo de uma linha por vez (77% a 80%) são quase tantas quanto
  entre duas rodadas desse modo (80% a 82%).

**0,08 e 0,14 s por linha no Argos:** os dois estão certos. O primeiro usa 1.300 linhas; o
segundo, 305. As duas contas incluem os dois prints em que os modelos carregam, que pesam
mais na menor. Sem eles, dão 0,059 e 0,055 s.

**O download do Argos também estava errado.** Ninguém apontou isso; apareceu na
conferência. O pacote inglês → português tem 66 MB, e o espanhol → inglês, 285 MB. Os 81 e
304 MB dos documentos eram mais ou menos o espaço no disco (84 e 318 MB). O README dizia
"cerca de 80 MB" por idioma. Dois textos do app diziam o mesmo e também foram corrigidos: o
guia da primeira execução e a descrição do Argos nas configurações. Um comentário do
`tradutor_offline.py`, que falava em 100 MB, também mudou. As traduções não mudam.

## O que ficou de fora

| Sugestão | De quem | Por que ficou de fora |
|---|---|---|
| Registro SHA-256 dos prints e gabaritos da rodada 2, antes de medir | ChatGPT | **Adotado em 04/12/2026** ([como funciona](referencia-validacao.md#o-registro-sha-256-dos-prints-e-gabaritos)). Mostra se algo mudou depois da medida e ajuda a seguir o conselho do Grok de não mudar os gabaritos |
| Não aceitar regra que perca alguma linha | Grok | Teria barrado uma regra boa, a do problema 13. Ela tinha +7 e −1, e a única perda era um gabarito errado; com ele corrigido, ficou +10 e −0. **Explicar cada linha perdida antes de aceitar a regra** faz mais sentido, mas também espera a decisão do dono do projeto |
| Média por jogo como portão | Grok | Mais alarmes falsos: 37% contra 14% |
| Tratar "×" e "x" como iguais | Grok | Só muda um print; ver depois da rodada 2 |
| Mover os documentos para outras pastas | os dois | Mexeria em cerca de 257 referências em 23 arquivos. Uma delas está no `paragrafos.py`, congelado |
| Renomear os problemas (LAYOUT-001 etc.) e pôr um cabeçalho YAML em cada arquivo | ChatGPT (o YAML, os dois) | Daria mais trabalho do que resolveria |
| Tirar todos os números do README | Grok | Quem abre o projeto quer ver o resultado. Os números ficam, com a data, ao lado da reprovação e conferidos por um teste |
| Testar os concorrentes nos mesmos prints | ChatGPT | Pode ser útil depois da primeira build, mas exige instalar cada um |

## Onde as IAs erraram

**O Grok:**
- O ganho da fase 4 **não era** quase todo erro de gabarito (veja acima).
- A releitura dos gabaritos **não** se limitou aos casos em que eles e o app discordavam. Em
  10 tomos do Immortal Clan, os dois erravam igual, e a comparação com a imagem achou o erro.
- O arquivo se chama mesmo `build_instaler.cmd`. O comando do README funciona.
- Os 0,7 s tinham um relatório: o de 22/11. Os que estavam no lugar errado eram os 0,8 s.

**O ChatGPT:**
- Analisou versões antigas de alguns documentos. A retirada do Google grátis já estava
  registrada, e as licenças do Hy-MT2 e do llama.cpp entraram em 30/11.
- "Corrigiu" uma informação que já estava certa: o documento de bibliotecas fala da janela
  fora da captura (`SetWindowDisplayAffinity`) desde 27/11.

## Como evitar que isso volte

A ideia da conferência automática é do Grok. O `tests/test_documentos.py` falha quando:
- o README ou a referência da validação discorda dos números de [O estado
  atual](estado-atual.md);
- a página discorda do código (atalhos, motores, línguas, tamanho do Hy-MT2 ou módulos
  congelados) ou, neste PC, dos relatórios do benchmark;
- outro documento tem um título que apresenta números "de hoje";
- um link local está quebrado;
- um documento não está no índice, ou a data dele ficou para trás.

**O teste não entende o texto.** Ele não percebe, por exemplo, uma frase antiga fora
dessas tabelas, nem uma linha errada na tabela dos concorrentes. A página de estado atual
diz [o que precisa de revisão a cada mudança](estado-atual.md#como-esta-página-é-mantida).

**O teste também foi testado.** Em 30/11, 32 erros foram simulados na memória, um por
vez, sem mexer nos arquivos: números antigos, um portão trocado, a nota do ajuste no
lugar da prova, links quebrados, datas atrasadas e outros. Todos foram pegos pelo teste
certo. Uma data dentro da folga de dois dias passou, como deveria. Sem git, com o
histórico incompleto ou sem os relatórios, só os testes que dependem deles são pulados.

## O que não foi verificado

- O ganho de 31% no tempo do Hy-MT2 com 4 pedidos ao mesmo tempo: a medida não foi repetida.
- A qualidade do Hy-MT2 nesse modo, às cegas.
- As "cerca de 45" línguas latinas do modelo do RapidOCR. O app usa 40.
- O tamanho dos outros pacotes do Argos, além dos dois que estão neste PC.
- As páginas dos concorrentes, que continuam como em 26/11. Só a coluna "Nós" mudou.

## Onde estão os arquivos

Fora do git:
- os scripts, em `laboratorios/validacao/`: `conferir_criticas.py` e os de número 2, 3 e
  4. Eles só leem arquivos já gravados. O 4 foi feito durante as correções: linhas
  inteiras por tipo de tela com os mesmos gabaritos, a tabela da seção 8 do estudo de
  caso, e o tempo e o tamanho do Argos;
- a saída dos quatro, em `relatorios/validacao/criticas_gpt_grok_2026-11-30.txt`;
- os gabaritos antigos, em `relatorios/validacao/gabaritos_antes_da_releitura/`.
