# O cache das traduções em disco

*04/12/2026. Este é o item 4 do bloco 1 da [primeira build](estudo-de-concorrentes.md#o-que-entra-na-primeira-build).
As traduções agora ficam guardadas num arquivo no PC e continuam depois de fechar o app.
Este relatório diz como o cache funciona, quais decisões o dono do projeto tomou e o que
foi testado. Como o app está hoje, veja [O estado atual do projeto](estado-atual.md).*

## Resumo

| | Até 03/12 | Desde 04/12 |
|---|---|---|
| Onde fica a memória | só na memória do app | na memória e num arquivo do PC |
| Quantas linhas | até 5.000 | até 5.000 na memória e até 100.000 no disco |
| Depois de fechar o app | some | continua |
| A tradução de uma reserva | não era guardada | fica guardada com o nome da reserva |
| Nas configurações | nada | caixa para desligar o disco, linhas guardadas e botão para apagar |

- **Para quê:** a mesma linha não é pedida de novo ao serviço, nem depois de fechar o app.
  Isso poupa a cota das chaves pagas (Azure, DeepL e Google Cloud) e o tempo da resposta.
- **O texto fica só neste PC.** O arquivo guarda texto de jogos de terceiros, então nunca
  vai para o git, e o desinstalador o apaga.
- **Uma tradução feita por uma reserva nunca volta como se fosse do motor escolhido.** Se a
  Azure falha e o Argos traduz, a tradução fica guardada como do Argos. Na próxima vez, a
  Azure tenta de novo.

## Como funciona

| Parte | Como é |
|---|---|
| Módulo | `cache_traducoes.py`, usado pelo `tradutor_engine.py` |
| Arquivo | `%LOCALAPPDATA%\RealTimeScreenTranslator\cache\traducoes.sqlite3` |
| Formato | SQLite, que vem com o Python. Desde o build de 16/11, o `sqlite3.dll` já ia no instalador, puxado por outra biblioteca |
| Chave | motor que traduziu, língua de origem, língua de destino e a linha exata, sem os espaços das pontas. Maiúscula e minúscula contam: "OPTIONS" e "Options" podem ter traduções diferentes |
| O que é guardado | a tradução já corrigida, sem o ponto final que o original não tem |
| Limite | 100.000 linhas. Passando disso, saem as usadas há mais tempo |
| Consulta | primeiro na memória. O disco só é lido quando a linha não está nela, na thread da tradução |
| Gravação | uma thread só do cache junta os pedidos por 1 s e grava tudo de uma vez |
| Ao fechar o app | a thread grava o que falta na hora, com no máximo 2 s de espera |
| Versão do formato | `PRAGMA user_version = 1`. Um arquivo de outra versão recomeça vazio |
| Arquivo estragado | vira `traducoes.sqlite3.corrompido`, e o cache recomeça. Sem conseguir abrir nem assim, o app segue só com a memória, sem erro na tela |
| Configurações | seção **Memória de traduções**: a caixa "Guardar as traduções no disco", ligada por padrão; quantas linhas estão guardadas e quanto ocupam; o botão "Apagar as traduções guardadas", que pede confirmação |
| Preferência | `cache_em_disco`, no `%APPDATA%\RealTimeScreenTranslator\preferencias.json` |
| Desinstalar | apaga a pasta `cache`, sem perguntar, como a do Hy-MT2 |

**Por que a memória fica na frente.** Ela já existia desde 27/11 e é mais rápida. Com o disco
desligado, ela continua funcionando como antes.

**Por que o uso não é a hora.** A coluna `uso` guarda a ordem do último uso: 1, 2, 3 e assim
por diante. A hora do relógio pode voltar para trás, por exemplo quando o relógio do PC é
acertado, e aí as linhas mais usadas poderiam sair primeiro. A ordem continua de onde parou
quando o app abre de novo.

**Uma linha lida da memória também conta como usada no disco.** Sem isso, o "Options" de um
menu, lido da memória o tempo todo, sairia do disco antes das falas lidas uma vez só.

**A versão sobe quando uma regra mudar o texto guardado.** Um exemplo é a regra do ponto
final a mais, de 30/11. Com a versão nova, o cache recomeça vazio, e nenhuma tradução feita
com a regra antiga volta. Um arquivo gravado por uma versão mais nova do app também
recomeça vazio; como é só um cache, a perda custa só a cota de pedir de novo.

### Por que SQLite, e não JSON

- **Grava só as linhas novas.** Um JSON teria de ser reescrito inteiro a cada tradução: com
  100.000 linhas, seriam uns 20 MB a cada fala.
- **Uma queda no meio não estraga o arquivo.** O SQLite grava em transações. No modo WAL,
  quem lê não espera quem grava. Com `synchronous = NORMAL`, uma queda de energia pode perder
  as últimas linhas, mas o arquivo continua inteiro.
- **Não precisa de biblioteca nova.** O `sqlite3` é da biblioteca padrão do Python, e o
  SQLite é de domínio público.

### O apagar tira o texto do disco

Um `DELETE` do SQLite só marca as páginas como livres, e o texto continuaria no arquivo e no
`-wal`. Por isso, o botão Apagar faz o `DELETE`, depois o `VACUUM`, que reconstrói o
arquivo, e depois o `wal_checkpoint(TRUNCATE)`, que esvazia o `-wal`. Também apaga o
`.corrompido`, se houver. Um teste confere que o texto apagado não está em nenhum dos
arquivos. Com o cache desligado, o botão apaga os arquivos.

### As línguas ficam fixas durante o pedido

Antes, o tradutor lia as línguas de novo quando a resposta chegava. Se a pessoa salvasse
outra língua de destino no meio de um pedido à Azure, a tradução em português ficaria
guardada como se fosse do espanhol. Na memória, o erro sumia ao fechar o app; no disco, ele
ficaria. Desde 04/12, o motor e as línguas são lidos uma vez, no começo de cada tradução, e
a resposta é guardada com eles.

## As decisões do dono do projeto (04/12/2026)

O desenho foi mostrado antes de programar, com uma recomendação para cada pergunta.

| Pergunta | Escolha | Recomendação | A outra opção |
|---|---|---|---|
| Até quantas linhas guardar? | **100.000** (cerca de 20 MB) | 50.000 (cerca de 10 MB) | 20.000 (cerca de 4 MB) |
| O que a caixa faz quando é desligada? | **Desliga só o disco**; a memória da sessão continua | a mesma | desligar a memória também |
| E a tradução de uma reserva? | **Fica guardada com o nome do motor que traduziu** | a mesma | não guardar, como até 03/12 |
| Onde guardar e o que fazer ao desinstalar? | **`%LOCALAPPDATA%`, apagado ao desinstalar** | a mesma | `%APPDATA%`, junto das configurações, apagado só se a pessoa pedir |

- **Por que o `%LOCALAPPDATA%`:** em contas de empresa, o Windows pode copiar o `%APPDATA%`
  pela rede, como explica [O Hy-MT2 no app](hymt2-no-app.md).
- **O SQLite e o modo de gravar** não foram perguntas: são escolhas técnicas, explicadas
  acima.

## O tamanho

*Medido em 04/12/2026 com as 1.163 linhas diferentes dos gabaritos do benchmark, com média de
30,7 caracteres. A tradução foi simulada como o próprio original mais 11 caracteres. A tabela
tem a mesma estrutura da do app, e as linhas acima de 1.163 são repetições com um número no
fim.*

| Linhas | Tamanho do arquivo |
|---:|---:|
| 20.000 | 3,9 MB |
| 50.000 | 10,0 MB |
| 100.000 | 20,1 MB |

**Uma tradução para o português costuma ser mais longa que o original em inglês.** Por isso,
o arquivo real pode passar um pouco dos 20 MB. O tamanho com 100.000 linhas de jogos reais
não foi medido.

## O que foi testado

**Os testes automáticos.** O `tests/test_cache_traducoes.py` tem 24 testes. Cada um usa um
arquivo numa pasta temporária, e o motor de tradução é falso: nenhum teste toca no cache,
nas configurações ou nas preferências de verdade, nem gasta cota. Eles conferem:
- **a chave:** a tradução continua depois de fechar e abrir o cache, e outro motor, outra
  língua ou outra caixa de letra não a aproveitam;
- **o limite:** sai a linha usada há mais tempo, e não a mais antiga, inclusive depois de
  abrir o cache de novo;
- **a gravação:** o `guardar` volta na hora, e a linha só chega ao arquivo pela thread. Ao
  fechar, ela é gravada sem esperar o intervalo;
- **os arquivos com problema:** um arquivo de outra versão recomeça vazio, um arquivo
  ilegível vai para o lado, e sem poder criar a pasta o cache fica desligado, sem erro;
- **desligar:** desligado, o cache nem cria a pasta, e desligar e ligar de novo traz as
  traduções de volta;
- **apagar:** o texto some de todos os arquivos, e o cache continua funcionando;
- **o tradutor:** a reserva fica com o nome dela, a troca de língua no meio do pedido não
  estraga a chave, e o disco guarda a tradução sem o ponto a mais;
- **as configurações:** a caixa começa ligada, e salvar os atalhos não apaga a escolha do
  cache, nem o contrário.

Com eles, os 351 testes do projeto passaram em 04/12/2026, com `APPDATA` e `LOCALAPPDATA`
apontando para uma pasta temporária, que continuou vazia no fim.

**A prova em dois processos (04/12/2026).** Dois programas Python, um depois do outro, com
o Qt e pastas temporárias:
1. O primeiro traduziu duas falas com um motor falso e fechou pelo `aboutToQuit` do Qt, como
   o app fecha. O intervalo de gravação estava em 30 s, e o arquivo tinha 0 linhas antes de
   fechar: quem gravou as duas foi o fechamento.
2. O segundo abriu o mesmo arquivo com o motor configurado para falhar. As duas falas
   voltaram do disco, com 0 chamadas ao motor.

A primeira tentativa usou o Argos de verdade, mas ele não abriu no ambiente da prova: o
acesso a um arquivo do modelo foi negado. Por isso, a prova usou o motor falso.

**A tela de configurações** foi montada sem janela (o modo `offscreen` do Qt). A caixa
começou marcada, a frase saiu certa e o botão apareceu. Nesse modo não há fontes, então a
imagem só mostrou a posição de cada peça.

**O que não foi testado:**
- o app aberto de verdade, com um jogo e um motor de verdade;
- dois apps abertos ao mesmo tempo com o mesmo arquivo;
- o tamanho com 100.000 linhas de jogos reais;
- um disco cheio ou lento;
- a tela de configurações com as fontes de verdade.
