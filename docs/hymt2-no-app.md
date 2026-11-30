# O Hy-MT2 no app

*30/11/2026. O Hy-MT2 1.8B, da Tencent, entrou no app como segundo motor offline, ao lado
do Argos. A decisão foi do dono do projeto, depois da [avaliação do
modelo](avaliacao-hymt2.md) e do [teste no jogo](teste-modo-automatico.md), em que ele usou
o Argos porque o Hy-MT2 ainda não estava na lista. Este relatório diz como ele funciona,
por que foi feito assim e o que foi testado.*

## Resumo

| | Argos | Hy-MT2 |
|---|---|---|
| Na lista de motores | Offline (Argos Translate) | Offline (Hy-MT2) |
| Download | um pacote por par de línguas, na 1ª tradução: 66 MB no inglês → português e 285 MB no espanhol → inglês | 1,16 GB, só se a pessoa clicar em Baixar |
| No disco | 84 MB (inglês → português) e 318 MB (espanhol → inglês) | 1,2 GB, em `%LOCALAPPDATA%\RealTimeScreenTranslator\hymt2` |
| Memória | não medida | cerca de 2 GB, só enquanto é o motor escolhido |
| Tradução de uma fala do jogo, com o PC livre | não medida | 1,0 a 1,1 s |
| A mesma tradução, com o jogo aberto (mediana / pior) | 0,13 / 0,27 s | 1,21 / 3,04 s |
| Avaliação às cegas de 26/11 | 3,83 | 4,08 |

- **O Argos continua sendo o padrão e a reserva.** O Hy-MT2 é para quem prefere qualidade e
  aceita esperar mais.
- **O texto não sai do PC.** Com o Hy-MT2, a única reserva é o Argos, mesmo que a pessoa
  tenha chaves dos motores pagos. E uma falha da Azure, por exemplo, nunca abre o Hy-MT2,
  para não ocupar 2 GB sem a pessoa pedir.
- **Com um jogo leve aberto, ele funcionou bem (30/11):** da fala pronta à tradução, a
  mediana foi de 1,87 s, e o dono do projeto não notou engasgos. Num caso extremo, com o
  processador ocupado sem parar, uma fala passou de cerca de 1 s para uns 3,6 s. Falta
  testar com um jogo pesado.

## Como se usa

1. Em ⚙ → Motor de tradução, escolher **Offline (Hy-MT2)** e clicar em **Baixar o Hy-MT2
   (1,16 GB)**. A barra mostra o progresso. Dá para cancelar ou fechar o app: da próxima
   vez, o download continua de onde parou.
2. Clicar em **Salvar**. O modelo abre em segundo plano, em poucos segundos, e fica aberto
   enquanto for o motor escolhido. O botão **Testar** abre o modelo só para o teste, se ele
   não for o motor em uso.
3. **Apagar do disco**, na mesma tela, libera o espaço. O desinstalador do app também apaga
   o Hy-MT2.

Se o Hy-MT2 for escolhido sem ter sido baixado, ou se ele falhar, o Argos traduz, e a
tradução vem com "[Offline]" na frente. Ele traduz 31 das línguas do app, as que estão no
README do modelo. Para as outras, o Argos assume do mesmo jeito. Só foram medidos o inglês
→ português do Brasil e o espanhol → português do Brasil.

## Como foi feito

| Parte | O que faz |
|---|---|
| `baixador.py` | Baixa um arquivo grande, continua de onde parou e confere o tamanho e o SHA-256 |
| `pacote_hymt2.py` | Diz o que baixar e de onde, instala, reconhece a versão e apaga |
| `servidor_hymt2.py` | Abre, protege e fecha o `llama-server` |
| `tradutor_hymt2.py` | Manda as linhas e trata as respostas |
| `secao_hymt2.py` | A seção da tela de configurações |

### O download

- **Só dos sites oficiais e numa versão fixa:** o modelo vem do Hugging Face da Tencent,
  no commit que foi medido, e o llama.cpp b12751, do GitHub do projeto.
- **Só o conteúdo certo é usado.** O tamanho e o SHA-256 estão no código. O do modelo é o
  publicado pelo Hugging Face e é igual ao do arquivo medido no laboratório; o do llama.cpp
  é o publicado pelo GitHub. O arquivo baixa com outro nome (`.parte`) e só ganha o nome
  certo depois de conferido.
- **Do llama.cpp, só 23 dos 52 arquivos são instalados:** o servidor, as DLLs de que ele
  precisa (conferidas com o pefile), uma DLL para cada família de processador e a licença
  da `libomp.dll`.
- **Fica em `%LOCALAPPDATA%`, e não em `%APPDATA%`,** onde estão as configurações: em
  contas de empresa, o Windows pode copiar o `%APPDATA%` pela rede.
- **Uma versão nova do modelo ou do llama.cpp pede uma medida nova.** Quando o código mudar
  de versão, o app oferece o download de novo e apaga o que for antigo.

### O servidor

O llama.cpp roda como um servidor local, que o app abre e fecha. Ler as opções do
`llama-server` antes de usar mudou quatro decisões:

1. **Só o app consegue usar o servidor.** Ele escuta em `127.0.0.1`, numa porta livre. Por
   padrão, ele aceitaria pedidos de qualquer página aberta no navegador e teria uma página
   de chat. No app, cada abertura tem uma senha nova e aleatória, que vai pelo ambiente e
   não aparece na linha de comando. A página, o acesso à rede e os pedidos de outras
   origens ficam desligados. O app também ignora os proxies do PC ao falar com ele.
2. **O cache de pedidos fica desligado** (`--cache-ram 0`). Por padrão, ele pode guardar
   até 8 GB na RAM. A medida está abaixo.
3. **A prioridade fica abaixo do normal,** para o jogo ter a vez no processador.
4. **O Visual C++ Runtime pode faltar num PC novo.** No app instalado, o servidor pode usar
   as DLLs que já vêm com o app. Se mesmo assim faltar, a mensagem traz o endereço oficial
   da Microsoft. Isso só foi conferido pela lista de dependências e por uma build antiga;
   falta testar o app instalado num PC sem o runtime.

**O servidor nunca fica aberto à toa.** Ele fecha quando a pessoa troca de motor (depois
que a tradução em andamento termina) ou fecha o app. Se o app travar ou for encerrado à
força, quem fecha o servidor é o Windows: ele fica preso ao app por um *job*, com a opção
de fechar junto.

### A tradução

- **Uma linha por pedido, com até 4 ao mesmo tempo,** o modo mais rápido da avaliação de
  27/11, com a instrução e os parâmetros do README do modelo. A qualidade desse modo não
  foi avaliada às cegas. Pedir a tela inteira de uma vez juntava linhas.
- **A semente do sorteio é fixa,** e a mesma linha tende à mesma tradução. Não é garantido:
  as linhas que rodam juntas podem mudar o resultado. Enquanto o app está aberto, a memória
  de linhas evita traduzir a mesma linha outra vez.
- **Uma resposta vazia, estranha ou cortada** não é mostrada, e o Argos assume. O limite de
  palavras acompanha o tamanho da linha, para o modelo não ficar repetindo texto.

### Duas regras para todos os motores

Elas saíram da comparação dos motores no jogo e foram medidas nas 1.300 linhas do
benchmark antes de entrar (`tradutor_engine.py`; a medida está no [relatório do
teste](teste-modo-automatico.md)):

1. **Uma linha sem nenhuma letra não vai para o tradutor** ("???", "65", "7/12").
2. **O ponto final que o original não tem é tirado da tradução** ("Sayori." volta a ser
   "Sayori").

Com o código do app, as 1.300 linhas dão os mesmos números da medida que aprovou as regras:

| | Azure | DeepL | Google Cloud | Argos | Hy-MT2 |
|---|---:|---:|---:|---:|---:|
| Erros evitados nas 39 linhas sem letra | 0 | 1 | 0 | 6 | 0 |
| Pontos tirados | 0 | 1 | 59 | 180 | 21 |

Nas sessões do jogo, elas corrigem 1 invenção e 9 nomes do Argos e não mudam nada na da
Azure.

## O que foi testado

### Com o modelo e o servidor de verdade

Nada veio da internet. Um servidor local entregou os arquivos do laboratório ao código de
download do app, numa pasta temporária com acento e espaço no nome. O modelo e o SHA-256
dele são os de verdade. O zip original do llama.cpp não existia mais no laboratório: ele
foi remontado com os mesmos arquivos, e só o tamanho e o SHA-256 do zip foram trocados no
teste. Nesse teste, o download pela internet e o zip original ficaram de fora; o zip foi
testado depois, no uso real (abaixo).

| O que foi conferido | Resultado |
|---|---|
| Cancelar o download com 0,57 GB e continuar | Continuou e instalou: 1,18 GB no disco, 23 arquivos do llama.cpp |
| Abrir o servidor | Pronto em 2,3 s; 1,9 GB na RAM, dos quais 1,1 GB de memória própria |
| Traduzir sem a senha ou com a senha errada | Recusado (401); com a certa, 200 |
| `/props`, `/slots`, `/v1/models` e `/metrics`, sem a senha | Recusados (401) |
| A página de chat | Desligada (404) |
| Um pedido de outra origem | Nenhuma permissão de acesso (CORS) |
| Onde ele escuta | Só em `127.0.0.1` |
| Senha na linha de comando; prioridade | Não aparece; abaixo do normal |
| As 20 falas da sessão do jogo, duas vezes | Medianas de 1,11 e 0,99 s; piores de 2,63 e 2,49 s; nenhuma linha se juntou |
| Traduções iguais nas duas vezes | 17 de 20; depois de fechar e abrir o servidor, 6 de 6 |
| Trocar de motor | O servidor fechou |
| O app encerrado à força | O servidor fechou em 0,18 s |

**No overlay de verdade,** com o OCR de verdade, o modo automático e quatro frases
inventadas para o teste, num jogo falso:

| Medida | Resultado |
|---|---|
| Da fala pronta à tradução | mediana de 1,88 s e pior caso de 2,00 s (a estimativa para o jogo era de 1,8 s) |
| Só a tradução | mediana de 1,18 s e pior caso de 1,23 s |
| Uma linha "???" | Ficou como estava |
| Trocar para o Argos e voltar | O servidor fechou na hora e ficou pronto de novo em 1,6 s |
| Fechar o app | O servidor não ficou aberto |

A primeira fala, que é lida assim que o Auto liga, não tem espera pelo texto parar. As
quatro leituras foram gravadas, e o detector repetido leu nas mesmas capturas.

### Com um jogo aberto, pelo dono do projeto

Na madrugada de 30/11, o dono do projeto instalou o Hy-MT2 pela tela do app e jogou o
mesmo trecho do Doki Doki Literature Club, com a sessão gravada.

- **A instalação:** o modelo foi copiado do laboratório, para não baixar 1,13 GB de novo,
  e o app conferiu a cópia. O zip original do llama.cpp foi baixado do GitHub, passou na
  conferência do SHA-256, e os 23 arquivos foram instalados. **Só o download do modelo
  pela internet continua sem teste.**
- **As 20 falas:** todas foram traduzidas pelo Hy-MT2, sem usar a reserva. A tradução
  teve mediana de 1,21 s e pior caso de 3,04 s; da fala pronta à tradução, 1,87 e
  4,02 s.
- **O efeito do jogo:** com a configuração do app e o PC livre, as medianas tinham sido
  de 0,99 e 1,11 s. Fala a fala, ele levou 1,23 vez o tempo da medida à parte no
  laboratório e foi mais lento nas 20. Aquela medida usou outra prioridade e o cache
  ligado, então a diferença não é só do jogo.
- **O ritmo do app:** as capturas saíram a cada 0,25 s, com no máximo 0,30 s entre elas,
  como com os outros motores. Isso não mede a fluidez do jogo.
- **A fluidez do jogo:** o dono do projeto **não notou engasgos**. É a impressão dele,
  numa sessão de 115 s; os quadros por segundo do jogo não foram medidos.
- **O jogo é leve.** Num jogo que use muito o processador, a tradução pode demorar mais.

A comparação com os outros quatro motores está em
[O modo automático num jogo de verdade](teste-modo-automatico.md).

### O cache de pedidos

400 linhas diferentes do benchmark, em inglês, com até 4 ao mesmo tempo. A memória própria
é a que o Windows não pode tirar do servidor; a da RAM inclui o arquivo do modelo:

| | Própria, do começo ao fim | Própria a cada 100 linhas | RAM no fim | Por linha |
|---|---|---|---:|---:|
| **Cache desligado (o do app)** | 1.145 → **1.156 MB** | 1.155, 1.156, 1.156, 1.156 | 1.194 MB | 0,63 s |
| Cache no padrão | 1.145 → 1.834 MB | 1.366, 1.562, 1.716, 1.834 | 2.813 MB | 0,58 s |

Com o padrão, a memória ainda estava crescendo no fim. Isso deve explicar os 3,2 GB
medidos em 26/11, depois de 1.300 linhas. Sem o cache, cada linha levou 0,05 s a mais nesta
única medida, e a memória ficou estável.

### O OCR e o Hy-MT2 ao mesmo tempo

Um caso extremo: o OCR lê sem parar os 20 prints da sessão do jogo, enquanto o Hy-MT2
traduz sem parar. No uso normal, os dois só se cruzam por instantes.

| | OCR: mediana / pior |
|---|---:|
| Sozinho | 0,27 / 0,43 s |
| **Com o Hy-MT2 em prioridade abaixo do normal (a do app)** | **0,30 / 0,53 s** |
| Com o Hy-MT2 em prioridade normal | 0,40 / 0,64 s |

- **A prioridade baixa protege o OCR:** ele ficou 11% mais lento, contra 48% com a
  prioridade normal. Um jogo deve ter uma proteção parecida, mas isso não foi medido.
- **O Hy-MT2 fica bem mais lento com o processador ocupado.** Na prioridade do app, as 4
  falas traduzidas tiveram mediana de 3,6 s, contra cerca de 1 s com o PC livre. Na
  prioridade normal, as 3 falas tiveram mediana de 6,7 s. São poucas falas, e não as
  mesmas: as duas medidas não servem para comparar a velocidade das prioridades. Um jogo
  pesado pode causar o mesmo atraso.

### Os testes automáticos

O `tests/test_hymt2.py` tem 49 testes, e nenhum usa a internet ou o modelo. Os arquivos são
pequenos e vêm de um servidor local. O `llama-server` é um programa falso, mas aberto como
um processo de verdade:

- **O download:** continuar, recomeçar quando o servidor não sabe continuar, conexão
  cortada, conteúdo trocado, arquivo maior que o esperado, cancelamento e endereço que não
  existe.
- **O pacote:** só os arquivos da lista saem do zip, e nenhum sai da pasta certa; zip
  incompleto ou quebrado; falta de espaço; versão nova; apagar.
- **O servidor:** abrir uma vez só para várias threads, reabrir se cair, fechar no meio da
  abertura, porta tomada por outro programa e app que morre sem fechar nada. Nesse último
  caso, o Windows fecha o servidor de verdade.
- **A tradução e os motores:** a ordem das linhas, a senha, os parâmetros, as respostas
  ruins, as línguas e as reservas locais.

**O teste achou um atraso no app.** No Windows, tentar conectar numa porta local ainda
fechada pode levar cerca de 2 s até dar erro. Enquanto o servidor abria, isso atrasava o
app para perceber que ele tinha ficado pronto, falhado ou sido cancelado. Agora, cada
tentativa de conexão é limitada a 0,25 s.

As duas regras têm 4 testes, em `tests/test_modo_automatico.py`. Também foram conferidos:
- a tela de configurações nas três situações (antes de baixar, baixando e pronta),
  desenhada fora da tela;
- as linhas novas do desinstalador, compiladas num instalador mínimo. O instalador
  completo não foi gerado.

## As licenças

- **O Hy-MT2 1.8B é Apache 2.0** (Copyright (C) 2026 Tencent), sem termos extras, conferida
  em 27/11.
- **O llama.cpp é MIT.** A `libomp.dll`, que vem com ele, é do projeto LLVM (Apache 2.0 com
  as exceções do LLVM), e o arquivo da licença dela é instalado junto.
- **O app não distribui esses arquivos:** quem baixa é a pessoa, dos sites oficiais. O
  crédito está no README e na tela de configurações, com o link da licença do modelo. Os
  detalhes estão em [Licenças](licencas.md).

## O que falta

- **Testar com um jogo pesado,** que use muito o processador: a demora da tradução e se o
  jogo engasga. Com um jogo leve, a demora foi medida, e não houve engasgos notados.
- **Testar o download do modelo pela internet.** O do zip do llama.cpp já foi testado.
- **Testar o app instalado,** principalmente num PC sem o Visual C++ Runtime, e gerar o
  instalador completo.
- **Medir as outras línguas,** além do inglês e do espanhol para o português.
- **Usar a placa de vídeo:** por enquanto, só o processador. As placas estão no bloco de
  aceleração ([o plano](estudo-de-concorrentes.md)).
- **Dar contexto ao modelo:** as linhas vizinhas e quem fala, para os botões e o gênero. É
  o bloco 2.

## Onde estão os arquivos

Fora do git:
- os roteiros, em `laboratorios/traducao/`: `testar_hymt2_no_app.py` (instalação,
  proteção, memória e OCR) e `conferir_regras_do_app.py` (as regras nas 1.300 linhas e nas
  sessões); em `laboratorios/modo_automatico/`, `comparar_motores.py` e
  `ritmo_das_sessoes.py` (as sessões com o jogo aberto);
- os arquivos do laboratório, em `laboratorios/traducao/modelos/`.
