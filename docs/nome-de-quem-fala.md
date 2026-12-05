# O nome de quem fala, grudado nas falas curtas

*05/12/2026. Um problema registrado, com as evidências, para resolver depois. Ele foi
escrito para quem for pesquisar uma solução, pessoa ou modelo de IA, como os [problemas em
aberto](problemas-em-aberto.md). **O app não mudou.** Como o projeto está hoje, veja [O estado
atual do projeto](estado-atual.md).*

## Resumo

- **O problema.** Num jogo com o nome de quem fala numa aba acima da caixa de diálogo, o app
  às vezes separa o nome da fala e às vezes os junta numa linha só (`Sayori "Fine, fine."`).
  Junto, o nome vai para o tradutor no meio da fala.
- **Não é acaso.** Nas sessões gravadas do Doki Doki Literature Club, o nome grudou em 15 de
  65 leituras: sempre nas mesmas 3 falas curtas, nas 5 sessões. A mesma imagem dá sempre o
  mesmo resultado.
- **A causa é uma regra da montagem** (`paragrafos.py`): a quebra depois do nome depende do
  tamanho da primeira palavra e da largura da fala de baixo.
- **Por que esperar.** O `paragrafos.py` está congelado até a rodada 2 da validação ser
  medida. E o dono do projeto ainda está testando o [cache das traduções em
  disco](cache-de-traducoes.md), de 04/12: mexer agora misturaria as duas mudanças, e um
  problema no teste ficaria sem dono.
- **Os caminhos.** Nas sessões gravadas, uma regra sem memória resolveria as 3 falas, ou 15
  leituras. Uma memória entre leituras, um cache da montagem, resolveria 2 das 3 falas, ou
  10 leituras. **Para este defeito, a regra é o melhor caminho;** a memória fica como uma
  evolução possível da arquitetura. O ChatGPT, que tinha sugerido a memória, concordou
  depois de ver as evidências. Antes de escolher, a ideia é fazer uma rodada com as outras
  IAs, para buscar soluções diferentes.

## O problema

No Doki Doki Literature Club, o nome fica numa aba rosa, em cima e à esquerda da caixa da
fala. Ele se repete por várias falas, no mesmo lugar. O texto ideal para o tradutor tem o
nome numa linha e a fala na outra:

```
Sayori
"I overslept again!"
```

Nas falas curtas, sai assim:

```
Sayori "Fine, fine."
```

Isso tem dois efeitos:
- **a linha da tradução sai com o nome no meio,** e não numa linha própria, como nas outras
  falas;
- **o tradutor recebe o nome junto da fala.** Quase sempre ele o mantém, mas pode apagá-lo
  ou traduzi-lo. Um nome que é palavra comum, como "Hope", viraria "Esperança".

Às vezes, o nome nem deveria ser traduzido. Isso é outro assunto: o glossário, item 3 do
bloco 2 da [primeira build](estudo-de-concorrentes.md#o-que-entra-na-primeira-build).

## As evidências

### As sessões gravadas do modo automático

*Sessões de 30/11/2026 no Doki Doki Literature Club, em `benchmark/dataset/_auto`, fora do
git. São as mesmas 20 falas, uma sessão por motor (Azure, Argos, Hy-MT2, DeepL e Google
Cloud): 100 leituras com texto novo. O relatório do teste está em [O modo automático num
jogo de verdade](teste-modo-automatico.md).*

| Primeira linha da leitura | Leituras |
|---|---:|
| "Sayori", sozinho | 30 |
| "daniel" (o nome do jogador), sozinho | 15 |
| "???" (quem fala ainda não se sabe), sozinho | 5 |
| **"Sayori" grudado na fala** | **15** |
| Narração, sem nome | 35 |

As 15 grudadas são sempre estas três falas: `"Haaahhh...haaahhh..."`, `"Fine, fine."` e
`"Ehehe~"`. **São 3 casos, cada um repetido nas 5 sessões, e não 15 problemas
independentes.** Por isso, os resultados abaixo dão as duas contas: falas distintas e
leituras.

### A causa, medida nas imagens gravadas

*Medido em 05/12/2026: as imagens de três leituras da sessão `2026-11-30_000743` passaram de
novo pelo OCR e pela montagem, com o código de hoje. A altura típica de letra do print é de
51 px.*

Três pistas poderiam separar o nome da fala, e nenhuma basta:
- **o vão entre as linhas** é de 30 px, e o limite de parágrafo é 0,8 altura, ou 41 px;
- **a margem esquerda** muda 50 px, e o recuo só conta acima de 1,5 altura, ou 76 px;
- **a letra do nome** é só um pouco maior que a da fala: a razão é 0,89, e a regra de fonte
  pede 1,5.

Sobra a regra "a primeira palavra da linha de baixo caberia no fim da de cima, então a de
cima acabou ali" (`_comeca_paragrafo`). A margem direita é a da linha mais larga, que aqui
é a própria fala:

| Fala | Primeira palavra | Espaço no fim da linha do nome | Espaço que a palavra pede | Resultado |
|---|---|---:|---:|---|
| `"I overslept again!"` | `"I` | 119 px | 45 px | separa |
| `"Haaahhh...haaahhh..."` | a fala inteira | 162 px | 359 px | gruda |
| `"Fine, fine."` | `"Fine,` | 9 px | 103 px | gruda |

**A caixa do nome é idêntica nas três imagens:** de (108, 14) a (239, 68). O OCR sempre lê
"Sayori" numa caixa própria. Quem junta o nome com a fala é a montagem.

### O que os motores fizeram com o nome

- **Sozinho, "Sayori" ficou "Sayori" nos 5 motores.** O Argos punha um ponto ("Sayori.") e
  traduzia "???" como "O que é isso?"; as duas regras de 30/11 já corrigem isso. A Azure, o
  Google Cloud e o Argos escreveram "daniel" com maiúscula.
- **Grudado, 14 das 15 traduções mantiveram o nome.** O Argos o apagou uma vez:
  `Sayori "Haaahhh...haaahhh..."` virou `"Haaahhh..."`.
- **Com o cache de 04/12,** o nome sozinho vai ao serviço uma vez só por motor e par de
  línguas. Grudado, cada fala é uma linha nova para o cache.

### Por que o benchmark não pegou

*Procurado em 05/12/2026 nos gabaritos dos 90 prints de ajuste e dos 50 da rodada 1.*

Uma linha curta seguida de uma fala entre aspas aparece em 6 prints: 2 do Doki Doki entre
os 90 e 4 do Katawa Shoujo na rodada 1. Nos 6, o app separa o nome certo, porque todas as
falas são longas. **Nenhum print com gabarito tem uma fala curta embaixo de um nome.** O
problema só apareceu nas sessões do modo automático, que leem uma fala atrás da outra. O
relatório dessas sessões já o anotava em 30/11, mas sem a causa.

## Os caminhos

### A. Uma regra sem memória

A forma mais simples seria: a linha de cima tem cara de título e a de baixo começa com
aspas, então é outro parágrafo. "Cara de título" já existe no código (`_parece_titulo`):
poucas palavras, todas com maiúscula, sem pontuação no fim.

- **Resolveria as 3 falas (15 leituras)** nas sessões gravadas, desde a primeira leitura, e
  também no botão Traduzir Área.
- **Não pegaria** um nome em minúscula, como "daniel" ou "joshi", nem um jogo cujas falas não
  usam aspas.
- **O efeito no resto não foi medido.** Ela precisa passar pelos 90 prints e pelos 50 da
  rodada 1 sem piorar nenhum.

**As pistas como evidências somadas, não como exigências.** O nome em minúscula mostra que a
maiúscula não vale para todos os nomes. Em vez de exigir cada pista, a regra pode pedir que
várias apontem para o mesmo lado. Cada uma sozinha não basta:
- **a linha de cima é curta:** uma ou duas palavras, sem pontuação no fim;
- **a de baixo começa com aspas** ou com outro sinal de fala, como o travessão;
- **a posição:** a linha curta fica em cima e à esquerda da fala, como numa aba;
- **a maiúscula** conta a favor, mas a falta dela não impede.

Esta versão também precisa do laboratório: quanto mais pistas fracas a regra aceita, maior o
risco de separar um título ou uma linha de narração que deveria ficar junta.

### B. Um cache da montagem: a memória entre leituras

A ideia veio do dono do projeto, quando o cache das traduções foi feito, e foi desenvolvida
com o ChatGPT em 05/12. O app guardaria o que a montagem decidiu numa leitura e usaria isso
nas seguintes. Se a caixa "Sayori", de (108, 14) a (239, 68), foi um parágrafo sozinho, ela
continua sendo um parágrafo sozinho na próxima leitura, mesmo que a regra da primeira
palavra diga o contrário.

**Como funcionaria:**
- **a chave:** o texto da caixa e a posição dela, com uma tolerância de alguns pixels, dentro
  da mesma área de captura;
- **o que se guarda:** a decisão da montagem para aquela caixa, como "é um parágrafo
  sozinho" ou "quebra depois dela";
- **a confiança:** a decisão vale depois de vista pelo menos uma vez. Uma leitura que não a
  confirma não a apaga, mas uma que a contradiz, como outra caixa no mesmo lugar, faz a
  montagem decidir de novo. O ChatGPT chamou isso de histerese;
- **quando esquecer:** ao limpar a tela, mudar a área, salvar as configurações ou depois de
  um tempo sem ver a caixa. Um acerto antigo não pode virar uma verdade para sempre.

**O que as sessões gravadas mostram:**
- **mais acerto: 2 das 3 falas, ou 10 das 15 leituras.** Ela resolveria `"Fine, fine."` e
  `"Ehehe~"` nas 5 sessões, mas nunca `"Haaahhh...haaahhh..."`. Essa fala vem sempre
  primeiro, na primeira vez que a aba "Sayori" aparece, e ainda não há nada para lembrar;
- **quase nenhum processamento a menos.** Em 05/12/2026, as 20 leituras da sessão
  `2026-11-30_000743` passaram de novo pela leitura, com o jogo fechado. Na mediana, o OCR
  levou 233 ms, e a montagem e a correção juntas, 0,6 ms: 0,3% do tempo. Durante a sessão,
  com o jogo aberto, a mediana do OCR tinha sido de 0,28 s ([o
  relatório](teste-modo-automatico.md#os-cinco-motores-no-mesmo-trecho-3011-de-madrugada)).
  A diferença deve vir da carga do PC, mas isso não foi medido. Nas duas contas, a montagem
  fica abaixo de 1% do tempo, e guardar a decisão dela quase não poupa nada;
- **o que pouparia tempo é não ler de novo o que não mudou.** Se a aba do nome está igual,
  o app poderia passar pelo OCR só a parte da imagem que mudou e reaproveitar a caixa do
  nome. Isso mexe no OCR, também congelado, e o ganho não foi medido.

**Os riscos e os custos:**
- **ele precisa das posições das caixas,** que hoje não saem do `pipeline_ocr.py`, também
  congelado. Uma versão só com o texto, fora dos módulos congelados, separaria errado uma
  narração que começa com o nome, como "Sayori waves at me.";
- **o benchmark mede um print por vez.** Uma memória entre leituras precisa de sequências
  gravadas, e hoje só há as de um jogo, com 20 falas;
- **não ajuda no botão Traduzir Área,** em que cada leitura é avulsa.

**Onde ele pode valer mais que uma regra:** num jogo em que nenhuma pista da imagem separa o
nome da fala, mas a posição se repete. Também pode servir a outros elementos fixos, como
rótulos de menu e campos de ficha.

### Os dois lado a lado

| | A. Regra sem memória | B. Cache da montagem |
|---|---|---|
| Nas sessões gravadas: falas (leituras) | 3 de 3 (15 de 15) | 2 de 3 (10 de 15) |
| Na primeira leitura | funciona | não funciona |
| No botão Traduzir Área | funciona | quase não ajuda |
| Tempo poupado | nenhum | quase nenhum (a montagem é menos de 1% do tempo) |
| Pode errar quando | faltam várias pistas ao mesmo tempo, como um nome em minúscula numa fala sem aspas, ou elas aparecem juntas num título ou numa narração | a memória fica velha, ou a posição muda |
| Como medir | 90 prints e 50 da rodada 1 | sessões gravadas, que hoje são de um jogo só |
| Arquivos | `paragrafos.py` | `paragrafos.py` e `pipeline_ocr.py` |

### A memória como evolução da arquitetura

Para este defeito, a regra ganha: a causa é uma condição da montagem que falha num padrão
conhecido, e o certo é corrigir a condição. A memória não deve ser usada para esconder uma
regra errada. Ela continua uma boa ideia para outros problemas, e cada problema tem a sua
ferramenta:

| Problema | Ferramenta |
|---|---|
| Uma regra da montagem falha num padrão conhecido | corrigir a regra |
| O mesmo elemento volta, no mesmo lugar, em leituras seguidas | memória entre leituras |
| O OCR às vezes não lê um elemento que fica na tela | o histórico do que já foi lido ali |
| O mesmo texto é traduzido de novo | o cache das traduções, feito em 04/12 |
| Um elemento muda de lugar ou de contexto | esquecer e decidir de novo |

*Tabela adaptada da segunda resposta do ChatGPT, de 05/12/2026.*

## O que vem depois

1. **O dono do projeto termina o teste do cache das traduções.** Até lá, nada muda na
   montagem. O comportamento de hoje fica como referência: os módulos de OCR, inclusive o
   `paragrafos.py`, são os da etiqueta `referencia-validacao-2026-11-26`.
2. **Uma rodada com as outras IAs** (ChatGPT, Copilot, Gemini e Grok), como as anteriores
   ([o balanço das rodadas](consulta-outras-ias.md)). A pergunta leva este documento, as
   duas imagens (`0010.png`, que gruda, e `0011.png`, que separa) e a tabela da causa. Ela
   pede uma solução diferente das duas acima, que funcione na primeira leitura e não dependa
   de aspas nem de maiúscula.
3. **Medir as propostas num laboratório,** sem mudar o app: nos 90 prints, nos 50 da rodada
   1 e nas 5 sessões gravadas. O resultado conta duas coisas em separado: **o que corrigiu**,
   em falas distintas e em leituras, e **as quebras novas e erradas** que a proposta criou
   em outros prints. Uma proposta que piorar algum print não entra.
4. **Gravar mais sessões com falas curtas,** em outros jogos de diálogo, para que exista uma
   medida em sequência além da de um jogo só.
5. **Depois da rodada 2,** a proposta que passar entra no `paragrafos.py`, com testes em
   `tests/`.
