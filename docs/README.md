# Índice dos documentos

Para saber como o projeto está hoje, comece por [O estado atual do projeto](estado-atual.md).
Os outros documentos guardam os detalhes e a história. Os números deles valem para a data
que aparece ao lado.

- **Criado:** a data do trabalho que o documento descreve. O primeiro registro no git pode
  ser de um ou dois dias depois.
- **Atualizado:** a última mudança no arquivo, mesmo que pequena. Isso não quer dizer que
  todos os números sejam desse dia. O `tests/test_documentos.py` avisa se a data ficar para
  trás.

## O presente

| Documento | O que tem | Criado | Atualizado |
|---|---|---|---|
| [O estado atual do projeto](estado-atual.md) | O que o app faz, os números atuais, a prova em jogos novos e o que falta decidir | 30/11/2026 | 05/12/2026 |
| [Referência da validação](referencia-validacao.md) | O que está congelado, os portões da rodada 2 e o que reprovaria cada regra | 19/11/2026 | 04/12/2026 |
| [Plano de validação](plano-de-validacao.md) | Como coletar, medir e corrigir, e a situação de cada rodada | 17/11/2026 | 04/12/2026 |
| [Estudo dos concorrentes](estudo-de-concorrentes.md) | O que os outros tradutores de tela oferecem e o plano da primeira build | 26/11/2026 | 04/12/2026 |
| [Bibliotecas e ferramentas](bibliotecas-e-ferramentas.md) | O que o projeto usa, usou ou testou, e por quê | 25/11/2026 | 04/12/2026 |
| [Licenças](licencas.md) | A licença de cada peça e o que ela permite para distribuir ou vender o app | 25/11/2026 | 04/12/2026 |
| [Verificação de código](verificacao-de-codigo.md) | A regra do Pylint e do Pylance e a conferência dos documentos | 23/11/2026 | 30/11/2026 |
| [O benchmark](../benchmark/README.md) | Como coletar prints, escrever gabaritos, rodar o benchmark e ler as medidas | 02/11/2026 | 04/12/2026 |

## A leitura e a montagem do texto

| Documento | O que tem | Criado | Atualizado |
|---|---|---|---|
| [Estudo de caso](estudo-de-caso-ocr.md) | A história inteira da leitura, com os erros e o que aprendi | 02/11/2026 | 04/12/2026 |
| [Comparação de motores de OCR](comparacao-motores-ocr.md) | EasyOCR, RapidOCR e OCR do Windows, medidos antes da troca | 16/11/2026 | 30/11/2026 |
| [Resultados com o RapidOCR](resultados-benchmark.md) | Os 90 prints, um a um, em 19/11 | 16/11/2026 | 30/11/2026 |
| [Resultados com o EasyOCR](resultados-benchmark-easyocr.md) | Os 90 prints, um a um, em 15/11, antes da troca de motor | 16/11/2026 | 30/11/2026 |
| [Problemas em aberto](problemas-em-aberto.md) | Os problemas de leitura e montagem em 19/11 e o que não funcionou | 17/11/2026 | 05/12/2026 |
| [Quinze problemas, cinco IAs e uma régua](consulta-outras-ias.md) | As perguntas às outras IAs, rodada a rodada, e o placar | 19/11/2026 | 26/11/2026 |
| [O nome de quem fala, grudado nas falas curtas](nome-de-quem-fala.md) | Um problema achado nas sessões do modo automático, a causa na montagem, uma regra sem memória, a ideia de um cache da montagem entre leituras e a rodada com as outras IAs que falta fazer | 05/12/2026 | 05/12/2026 |

## A prova em jogos novos

| Documento | O que tem | Criado | Atualizado |
|---|---|---|---|
| [Resultados da validação: rodada 1](resultados-validacao.md) | A medida em 5 jogos novos, que não passou, e a primeira em espanhol | 24/11/2026 | 04/12/2026 |
| [Por que as linhas se perderam](classificacao-linhas-perdidas.md) | A causa de cada erro da rodada 1, as nove correções e a releitura dos gabaritos | 24/11/2026 | 26/11/2026 |

## A tradução e o modo automático

| Documento | O que tem | Criado | Atualizado |
|---|---|---|---|
| [Os tradutores, lado a lado](comparacao-tradutores.md) | Sete motores com notas às cegas, e o que a amostra consegue separar | 26/11/2026 | 30/11/2026 |
| [O Hy-MT2 1.8B, avaliado para o app](avaliacao-hymt2.md) | Velocidade, placas de vídeo, memória e licença, antes de entrar no app | 27/11/2026 | 30/11/2026 |
| [O Hy-MT2 no app](hymt2-no-app.md) | Como ele funciona no app, como é protegido e o que foi testado | 30/11/2026 | 30/11/2026 |
| [O cache das traduções em disco](cache-de-traducoes.md) | Como as traduções ficam guardadas no PC, as decisões do dono do projeto e o que foi testado | 04/12/2026 | 04/12/2026 |
| [O modo automático num jogo de verdade](teste-modo-automatico.md) | Os testes no Doki Doki Literature Club e os cinco motores nas mesmas falas | 28/11/2026 | 05/12/2026 |

## Sobre os próprios documentos

| Documento | O que tem | Criado | Atualizado |
|---|---|---|---|
| [A auditoria dos documentos](auditoria-documentos.md) | As críticas do ChatGPT e do Grok, conferidas uma a uma | 30/11/2026 | 04/12/2026 |
