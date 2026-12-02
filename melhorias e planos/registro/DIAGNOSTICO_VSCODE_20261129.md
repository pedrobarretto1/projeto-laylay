# Diagnósticos do VS Code em 29/11/2026

A janela aberta usa a instalação principal da Laylay, com HEAD
`372b57c5bc55e92e90498a04a75e5bc5395db56d` e alterações locais preexistentes.
O Pylance confirmou o interpretador `.venv314` com Python 3.14.6.

## Causas e validação

- O Pylance analisava cópias de investigação e baselines sob `artifacts`
  e `resultados_testes`. A configuração em `pyproject.toml` mantém os
  testes e o código ativo no modo `standard`. A descoberta do Pylance
  passou de 14.738 para 1.812 arquivos.
- O cliente Qt usava aliases de enum aceitos em execução, mas ausentes
  das declarações de tipo. Os nomes canônicos foram conferidos por
  identidade no PySide6 instalado. Os buffers usam `QByteArray.data()`.
- A composição dos registros, a origem dos resultados IoT e as
  fronteiras de estado opcional receberam ajustes no código ativo.
  Os testes foram executados sem exigir o hardware.

## Contagem

Com o escopo corrigido, o painel estabilizou inicialmente em 6.207
diagnósticos. Depois das correções locais, foram observados 5.563 no
painel. O Pyright de linha de comando passou de 6.203 para 5.567 em uma
varredura iniciada antes dos últimos ajustes de buffer.

Nessa varredura, 3.904 diagnósticos ficaram em `scripts`, 1.371 em
`mente_laylay` e 268 em `cliente`. A maior parte está em contratos de
argumentos, acesso a valores opcionais e atributos. Os testes e as
sondas continuam no escopo. A partir dos relatórios JSON do Pyright,
priorizar os contratos de retorno compartilhados por código e fixtures,
mantendo controles para ausências legítimas.

Relatórios locais em `%TEMP%/laylay-vscode-pyright.json` e
`%TEMP%/laylay-vscode-pyright-depois.json`.

Após a medição, Pedro autorizou retirar a suíte Python de `scripts/tests`.
A pasta inteira foi arquivada em `Documents/Codex/Laylay-testes-arquivados-20261129-191538`.
O VS Code deixou de tentar descobrir essa suíte. Os testes próprios do
sandbox continuam disponíveis.

## Pastas da mente

- `arquivos`: 83 diagnósticos antes e zero após a correção. A lixeira
  recusa uma confirmação sem resultado e conserva o arquivo. Leitura e
  escrita foram verificadas em armazenamento temporário.
- `autonomia`: 408 diagnósticos antes e 307 após os ajustes em sugestões,
  roteamento determinístico e coordenação de intenções. Uma sugestão com
  JSON válido fora do formato de objeto causava `AttributeError`;
  a fronteira agora recusa essa proposta. A composição isolada produziu
  as mesmas rotas de volume e playlist que o owner anterior. Há diferença
  preexistente entre a detecção direta de listagem IoT e a rota chamada
  pela composição isolada, observada também com o owner de HEAD.
