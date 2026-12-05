# O estado atual do projeto

*Atualizado em 05/12/2026. Só esta página diz como o projeto está hoje. Os outros documentos
trazem os detalhes e a história, com datas. Se algum discordar dela sobre o presente, vale o
que está aqui. O [índice](README.md) lista todos.*

## Onde o projeto está

| Parte | Situação |
|---|---|
| Versão pública | Nenhuma. O último instalador gerado é de 16/11 e não tem o que veio depois |
| Primeira build, bloco 1 | **Prontos:** atalhos, janela fora da captura, modo automático, primeira execução guiada, a retirada do Google grátis e, desde 04/12, o cache das traduções em disco. **Faltam:** aparência com o clique atravessando a janela e histórico |
| Hy-MT2 | No app desde 30/11, como segundo tradutor offline |
| Blocos 2 e 3 e bloco de aceleração | Não começados ([o plano](estudo-de-concorrentes.md#o-que-entra-na-primeira-build)) |
| Validação em jogos novos | A rodada 1 **não passou** (24/11). Nove correções foram feitas. A rodada 2 ainda não foi coletada, mas as regras dela foram fechadas em 04/12 |

**O que está congelado.** Até a rodada 2 ser medida, estes módulos precisam ficar iguais aos
da tag `referencia-validacao-2026-11-26`: `paragrafos.py`, `espacos.py`, `quantidades.py`,
`releitura.py`, `ocr_engine.py`, `pipeline_ocr.py` e `processador_texto.py`. O resto do app
pode mudar ([referência da validação](referencia-validacao.md)).

## O que o app faz hoje

| Função | Como está |
|---|---|
| Traduzir uma área | Botão **Traduzir Área** ou Ctrl+Alt+T |
| Modo automático | Ctrl+Alt+A. Lê a área quando o texto muda e para de se mexer. Precisa da janela fora da captura. Testado num jogo só, o Doki Doki Literature Club ([relatório](teste-modo-automatico.md)) |
| Mostrar ou esconder, e limpar | Ctrl+Alt+H e Ctrl+Alt+L. Dá para trocar todos os atalhos |
| Janela fora da captura | Ligada por padrão, no Windows 10 2004 ou mais novo. Dá para desligar |
| Leitura da tela (OCR) | 83 línguas: 43 pelo RapidOCR, no processador, e 40 pelo EasyOCR, que pode usar uma placa NVIDIA. **Só foram medidos** o inglês e 10 prints em espanhol |
| Tradutores com chave | Microsoft Azure Translator, DeepL e Google Cloud Translation, pelas APIs oficiais, com controle de uso do mês |
| Tradutores offline | Offline (Argos Translate), o padrão para quem não tem chave, e Offline (Hy-MT2), um download opcional de 1,16 GB |
| Se o tradutor falhar | O app tenta os outros que têm chave e depois o Argos. Quem escolhe um offline fica só no PC: Hy-MT2 e depois Argos, ou só o Argos |
| Memória de traduções | Até 5.000 linhas na memória, com o app aberto, e até 100.000 no disco, que continuam depois de fechar o app (cerca de 20 MB, em `%LOCALAPPDATA%\RealTimeScreenTranslator\cache`). Cada tradução fica com o nome do motor que a fez: a de uma reserva nunca volta como se fosse do motor escolhido. Dá para desligar o disco e apagar tudo nas configurações, e o desinstalador apaga a pasta ([como funciona](cache-de-traducoes.md)) |
| Chaves | Guardadas só neste PC, protegidas pelo Windows (DPAPI) |
| Interface | Só em português do Brasil |

**Ainda não tem:** ajustes de aparência, clique que atravessa a janela, histórico, LLMs, contexto, glossário, perfis por jogo, várias áreas, tela inteira nem
interface em inglês. A comparação com os concorrentes está no [estudo](estudo-de-concorrentes.md).

## Os números da leitura

*Medidos em 26/11/2026 nos **90 prints de ajuste**, com os gabaritos relidos em 25/11 e o
código da tag `referencia-validacao-2026-11-26`. O relatório, `benchmark_20261126_001157.csv`,
fica fora do git.*

| Medida | Acerto | Erro | Como é a conta |
|---|---:|---:|---|
| Letras sem ordem | 97,4% | 2,65% | média dos prints |
| Letras (CER) | 95,9% | 4,09% | média dos prints |
| Palavras (WER) | 92,1% | 7,86% | média dos prints |

| Medida | Resultado | Como é a conta |
|---|---:|---|
| Linhas inteiras | 549 de 671 (81,8%) | soma de todos os prints |
| Quebras achadas / certas | 90,3% / 92,0% | soma de todos: 689 das 763 do gabarito e 689 das 749 que o app pôs |
| Quebras a mais | 60 | soma de todos os prints |
| Tempo por print | cerca de 1 s | varia com o uso do PC: de 0,68 a 1,27 s de média entre 17 e 26/11 |

- **Média dos prints:** cada print tem o mesmo peso, tenha uma linha ou 40. O [README do
  benchmark](../benchmark/README.md) explica cada medida.
- **Linha inteira:** uma linha do gabarito com duas palavras ou mais que sai inteira e
  sozinha, pronta para o tradutor. Das 122 que não saem assim, 45 saem junto de outra linha,
  17 saem partidas e 60 têm alguma palavra que o OCR não leu ou leu errado.
- **Estes números não mostram como o app vai em jogos novos,** porque as regras foram
  escolhidas olhando estes mesmos prints. Para isso serve a prova abaixo.
- **Os resultados por tipo de tela** estão na [referência da
  validação](referencia-validacao.md).

## A prova em jogos novos

*Rodada 1, medida em 24/11/2026: 50 prints de 5 jogos que as regras nunca tinham visto, com
o código da tag `referencia-validacao-2026-11-22`. O portão foi fixado antes da coleta. O
relatório, `benchmark_20261124_164705.csv`, fica fora do git.*

| Medida | Portão | Resultado |
|---|---:|---:|
| Letras sem ordem | 93% ou mais | 92,3% |
| Linhas inteiras | 75% ou mais | 190 de 290 (65,5%) |

**A rodada 1 não passou em nenhum dos dois.** Também não passou no terceiro portão, que
compara cada tipo de tela com os 90 prints: os letreiros ficaram mais de 5 pontos abaixo nas
letras, e os cinco tipos, nas linhas inteiras. Na rodada 2, essa comparação é só um
alerta. O relatório completo está em [Resultados da validação](resultados-validacao.md).

### O efeito das nove correções

Aqui, as duas versões usam **os gabaritos de hoje**. Sem isso, não dá para comparar:
539 de 661 (81,5%), o resultado de 22/11, usava gabaritos antigos.

| Linhas inteiras | App de 22/11 | App de 26/11 | Ganho |
|---|---:|---:|---:|
| 90 prints | 525 de 671 (78,2%) | 549 de 671 (81,8%) | +24 |
| Rodada 1 (50 prints) | 190 de 290 (65,5%) | 219 de 290 (75,5%) | +29 |
| Espanhol (10 prints) | 8 de 21 | 14 de 21 | +6 |

Nenhum print terminou com menos linhas inteiras. **Mas isso não é uma nova prova:** as
correções foram feitas olhando esses prints. Os 75,5% não mudam o resultado da rodada 1. Só
a rodada 2, com jogos que nenhuma correção viu, pode mostrar se elas valem em outros jogos.

## A tradução

As notas vão de 1 a 5 e foram dadas às cegas em 132 linhas. Elas e os intervalos estão em
[Os tradutores, lado a lado](comparacao-tradutores.md). Em resumo:
- **Google Cloud, Azure e DeepL:** a amostra não separa os três.
- **Hy-MT2:** comete menos erros graves que o Argos (11% contra 20%). A vantagem na nota
  média (4,08 contra 3,83) fica no limite. É bem mais lento que o Argos.
- **Argos:** é o offline leve.
- **A conta usa o texto do gabarito,** sem os erros do OCR.

## Antes da rodada 2

As duas decisões que faltavam antes da coleta foram tomadas pelo dono do projeto e estão
registradas no [plano](plano-de-validacao.md):
1. **O resultado por tipo de tela (decidido em 04/12/2026):** virou alerta. A rodada 2
   passa ou reprova só pelos portões gerais, de 93% nas letras sem ordem e 75% nas linhas
   inteiras. Um tipo mais de 5 pontos abaixo dos 90 prints é investigado, e o relatório
   mostra o que a regra antiga daria ([a decisão](referencia-validacao.md#o-resultado-por-tipo-de-tela-virou-alerta)).
2. **O registro dos gabaritos (decidido em 04/12/2026):** antes de medir, a impressão
   digital (SHA-256) de cada print e gabarito vai para o git. Depois da medida, um script
   confere se algo mudou ([como funciona](referencia-validacao.md#o-registro-sha-256-dos-prints-e-gabaritos)).

Fora da coleta, também falta decidir se cada linha que uma regra nova perde precisa ser
explicada antes de ela entrar ([a sugestão](auditoria-documentos.md#o-que-ficou-de-fora)).

## Problemas conhecidos, para depois

- **O nome de quem fala grudado nas falas curtas (achado em 05/12/2026).** No Doki Doki
  Literature Club, a montagem dos parágrafos junta o nome da aba com a fala quando ela é
  curta, como em `Sayori "Fine, fine."`. Nas sessões gravadas do modo automático, isso
  aconteceu em 3 falas, ou 15 das 65 leituras com um nome em cima. Nenhum dos 90 prints de
  ajuste nem dos 50 da rodada 1 tem esse caso. A correção mexe no `paragrafos.py`, que está congelado, e
  espera o teste do cache em disco e a rodada 2. Antes, a ideia é fazer uma rodada com as
  outras IAs. O documento traz as evidências, uma regra sem memória e a ideia de um cache
  da montagem entre leituras, que ajudaria no acerto, mas quase não no tempo ([o
  problema](nome-de-quem-fala.md)).

## O que ainda não foi testado

- **O modo automático** em outros jogos além do Doki Doki Literature Club.
- **O Hy-MT2** num jogo pesado, com o modelo baixado da internet pelo app e em outras línguas
  além do inglês e do espanhol para o português. A qualidade com 4 pedidos ao mesmo tempo
  também não foi avaliada às cegas.
- **O app instalado:** falta gerar o instalador completo com a versão de hoje e testá-lo num
  PC sem o Visual C++ Runtime.
- **A leitura** nas outras línguas, fora o inglês e os 10 prints em espanhol.
- **O cache em disco** com o app aberto de verdade, num jogo e com um motor de verdade. Os
  testes e a prova em dois processos usam um motor falso. Também não foram testados dois
  apps abertos ao mesmo tempo nem o tamanho de 100.000 linhas reais
  ([o que foi testado](cache-de-traducoes.md#o-que-foi-testado)).

## Como esta página é mantida

**Ao mudar o app ou medir de novo:**
1. atualize esta página primeiro, inclusive a data no topo;
2. atualize o README e, se houver novo ponto de congelamento, a referência da validação;
3. atualize a data do documento no [índice](README.md);
4. rode os testes.

**Nos outros documentos:**
- um número vem sempre com a data, os prints e o tipo de média;
- um resultado novo não apaga o antigo: os dois ficam lado a lado;
- dois resultados só são comparados com os mesmos gabaritos;
- "hoje" e "atual" apontam para esta página, sem copiar os números dela.

**O que o teste confere.** O `tests/test_documentos.py` roda com os outros testes. Ele
compara esta página com o README, a referência da validação e o código. Neste PC, compara
também com os relatórios do benchmark. Confere ainda os links e o índice. **O que ele não
confere:** o sentido das frases, a tabela dos concorrentes, o efeito das nove correções, a
tradução, os problemas conhecidos e a lista do que falta testar. Esses pontos precisam de revisão a cada mudança.
