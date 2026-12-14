<p align="center">
  <img src="assets/demo.gif" alt="ARA 442 Fila em ação: a senha avança no painel da agência, o envelope desliza pelo balcão e recebe o carimbo DEVOLVIDA" width="820">
</p>

<p align="center">
  <img src="assets/logo.svg" alt="Logo do ARA 442 Fila: envelope com selo 442 e carimbo ENTREGUE" width="140">
</p>

# ARA 442 Fila

**Nenhuma mensagem fica sem destino**

Auditor local de filas e mensageria a partir de **configurações, logs e
código que já estão na sua máquina**. O Fila procura os riscos clássicos
de quem opera RabbitMQ, SQS, Kafka, NATS ou fila em banco: **DLQ
ausente**, **retry sem backoff ou sem limite**, **consumidor sem ack
manual**, **falta de idempotência**, visibilidade menor que o
processamento, prefetch ilimitado, ordem exigida com concorrência — e
sinais nos logs (reentregas em massa, duplicadas, mensagem venenosa,
descarte silencioso).

Ele **nunca conecta em broker**: não há cliente de mensageria, credencial
nem chamada de rede no código. Só lê arquivos locais e carimba o
resultado. Tudo roda **100% local**: Python 3 só com biblioteca padrão,
servidor web apenas em `127.0.0.1:4420`.

![A agência de correios antiga do ARA 442 Fila](assets/print.png)

## A agência

A interface é uma **agência de correios antiga**: letreiro azul com
filete dourado, **painel de chamada** preto com a senha em âmbar e o
guichê chamado (a fila de pior nota), **senha de papel** picotada,
**saco de malote**, balcão de madeira para postar o caminho ou colar a
configuração, **guichês numerados** com grade de madeira — um por fila,
com ficha datilografada (DLQ, tentativas, backoff, jitter, ack,
idempotência, TTL, prefetch), medidor de nota e **carimbo** — e os
achados como **correspondência retida**: envelopes com selo 442,
destinatário, evidência e a providência recomendada. Fontes do sistema,
sem CDN, sem recurso externo.

## Regras e nota

Cada fila começa com nota 100; achado **alto** desconta 25, **médio** 12
e **baixo** 5 (piso 0). Carimbo: **ENTREGUE** (nota ≥ 90), **RETIDA**
(≥ 60) e **DEVOLVIDA** (< 60).

| Código | Regra | Severidade |
| --- | --- | --- |
| F01 | Sem DLQ (dead-letter queue) | alta |
| F02 | Retry ilimitado/sem limite (alta), sem retry ou > 10 tentativas (média) | alta/média |
| F03 | Retry sem backoff (alta); backoff fixo curto (média) ou fixo (baixa) | alta/média/baixa |
| F04 | Backoff sem jitter | baixa |
| F05 | Ack automático/sem ack (alta); ack não declarado (média) | alta/média |
| F06 | Sem idempotência (alta); não declarada (média) | alta/média |
| F07 | Sem TTL/retenção declarados | baixa |
| F08 | Visibilidade menor que o tempo de processamento | alta |
| F09 | Prefetch ilimitado (`0`) | média |
| F10 | Ordenação exigida com concorrência > 1 | média |
| L01–L05 | Log: reentregas, duplicadas, venenosa/DLQ, descarte, timeout de ack | alta/média |
| C01–C04 | Código: `auto_ack`, retry em laço, publicação sem id, sleep fixo | alta/média/baixa |

Achados de log e de código entram no relatório, mas **não** descontam a
nota da fila (a nota mede a configuração declarada).

## Valores-âncora (exemplo embutido)

O exemplo determinístico tem **6 filas, 18 achados (11 altos, 4 médios,
3 baixos), nota média 59,0** — 2 sem DLQ, 2 sem backoff, 1 com ack
automático, 2 sem idempotência; carimbos: 1 ENTREGUE, 2 RETIDA,
3 DEVOLVIDA. O log embutido tem 185 linhas: 124 reentregas, 18
duplicadas e 3 venenosas, todas em `pagamentos.webhook`.

| Fila | Nota | Carimbo | Leitura |
| --- | ---: | --- | --- |
| `pedidos.criados` | **100** | ENTREGUE | DLQ, 5 tentativas, exponencial com jitter, ack manual, chave `pedido_id` |
| `auditoria.eventos` | **88** | RETIDA | tudo certo, mas sem retry (F02 média) |
| `notificacoes.push` | **63** | RETIDA | sem DLQ (F01) e ordem exigida com concorrência 8 (F10) |
| `relatorios.geracao` | **53** | DEVOLVIDA | visibilidade 30s < processamento 90s (F08), prefetch ilimitado, sem jitter, sem TTL |
| `emails.envio` | **50** | DEVOLVIDA | backoff fixo de 0s = sem backoff (F03) e sem idempotência (F06) |
| `pagamentos.webhook` | **0** | DEVOLVIDA | sem DLQ, retry ilimitado sem backoff, ack automático, sem idempotência, sem TTL — e o log confirma |

![Nota de cada guichê no exemplo embutido, gerado pelo código](assets/grafico.svg)

## Como rodar

Requer Python 3.10+ (testado em 3.12). Sem dependências para instalar.

```sh
./bin/ara442 demo                        # relatório do exemplo embutido
./bin/ara442 demo --json                 # o mesmo, em JSON
./bin/ara442 scan exemplos/filas.json    # um arquivo de configuração
./bin/ara442 scan pasta-do-projeto/      # pasta, recursivo
./bin/ara442 scan exemplos/ --json       # configs + log + código juntos
./bin/ara442 serve                       # agência em http://127.0.0.1:4420
./bin/ara442 grafico                     # regrava assets/grafico.svg
./bin/ara442 help
```

Ou pelos atalhos do `Makefile`: `make demo`, `make scan PASTA=...`,
`make serve`, `make grafico`, `make testes`.

Saída do `scan`: **0** sem achado alto, **1** com achado alto (serve
para CI local), **2** erro de uso ou caminho inexistente.

### Formatos aceitos

- **JSON** — lista de filas ou objeto com `filas`/`queues`/`topics`
  (lista ou mapa nome → config). Campos em português ou inglês:
  `nome/name`, `dlq/dead_letter_queue`, `retry.max/max_retries`,
  `backoff.tipo|type`, `backoff.base_s`, `jitter`, `ack/ack_mode`,
  `idempotente/idempotent`, `chave_idempotencia/idempotency_key`,
  `ttl_s/message_ttl`, `visibilidade_s/visibility_timeout`,
  `processamento_s`, `prefetch`, `concorrencia`, `ordenacao_exigida`,
  `consumidores/consumers`. Tempos aceitam `90`, `"90s"`, `"5min"`,
  `"1h"`, `"500ms"`; tentativas aceitam `"ilimitado"`.
  Veja [`exemplos/filas.json`](exemplos/filas.json).
- **YAML simples** — mapas, listas e escalares por indentação, sem
  âncoras nem multilinha. Veja [`exemplos/filas.yaml`](exemplos/filas.yaml).
- **INI / .env / properties** — uma seção `[fila:nome]` por fila, chaves
  pontuadas viram aninhamento (`retry.backoff.tipo = exponencial`).
  Veja [`exemplos/agencia.ini`](exemplos/agencia.ini).
- **Logs** (`.log`/`.txt`) — contagem de reentregas, duplicadas,
  venenosas/DLQ, descartadas/expiradas, nacks e timeouts de ack, no
  total e por fila citada (`fila=nome` ou `queue: nome`).
  Veja [`exemplos/broker.log`](exemplos/broker.log).
- **Código** (`.py`, `.js`, `.ts`, `.go`, `.java`, `.rb`, `.php`, `.cs`
  etc.) — heurísticas por linha: `auto_ack=True`/`noAck: true`,
  publicação sem id de mensagem aparente, retry em laço, sleep fixo
  como backoff. Comentários são ignorados.
  Veja [`exemplos/consumidor.py`](exemplos/consumidor.py).

Numa pasta, a leitura é recursiva em ordem alfabética, pulando `.git`,
`node_modules`, `venv` e afins; arquivo maior que 2 MB ou ilegível vira
erro relatado, sem derrubar os demais. A mesma fila declarada em vários
arquivos: a última declaração vence e a origem registra todas.

### API local

Com `./bin/ara442 serve` no ar (só `127.0.0.1:4420`):

| Rota | Método | Resposta |
| --- | --- | --- |
| `/` | GET | a agência (HTML) |
| `/api/demo` | GET | relatório do exemplo embutido (JSON) |
| `/api/saude` | GET | `{"ok": true, "servico": "ARA 442 Fila", ...}` |
| `/api/scan` | POST `{"caminho": "/pasta/local"}` | relatório da pasta/arquivo |
| `/api/scan` | POST `{"conteudo": "...", "nome": "filas.json"}` | relatório do conteúdo colado |

Erros em JSON: **400** corpo inválido, caminho inexistente ou conteúdo
ilegível; **404** rota desconhecida; **405** método errado na rota.

## Privacidade

- 100% local e privado: nenhum broker é contatado, nenhuma credencial é
  pedida ou lida, nenhuma rede externa é usada; o servidor escuta só em
  `127.0.0.1:4420`.
- O `scan` lê apenas o caminho que você apontar. Configurações podem
  conter segredos — o relatório mostra nomes de filas e evidências
  (trechos de linha de código/log), então trate a saída como material
  interno e não a cole em lugares públicos sem revisar.
- Nada é gravado fora do que você pedir (`grafico` grava o SVG).

## Limitações

- É auditoria **declarativa**: ele julga o que a configuração diz. Se a
  DLQ é criada por Terraform/operador fora dos arquivos apontados, ou a
  idempotência vive só no código sem declaração, o achado aparece como
  "não declarado" — a evidência vem junto para você conferir.
- O YAML é um subconjunto (sem âncoras, tags ou multilinha); para
  configs complexas, exporte em JSON.
- Heurísticas de código e log são por linha/padrão: podem gerar falso
  positivo (ex.: publicação com id montado em outra linha) e falso
  negativo. Não substituem teste de caos nem revisão do consumidor.
- A nota é um termômetro de higiene de configuração, não uma garantia
  de entrega: exatamente-uma-vez não existe; o objetivo é
  pelo-menos-uma-vez com idempotência e destino para o veneno.

## Estrutura

```
bin/ara442          lançador (Python 3, só biblioteca padrão)
src/fila.py         parsers, regras F/L/C, nota, exemplo, relatório
src/web.py          agência de correios + API JSON em 127.0.0.1:4420
src/cli.py          demo / scan / serve / grafico / help
src/grafico.py      SVG determinístico das notas por guichê
exemplos/           filas.json, filas.yaml, agencia.ini, broker.log, consumidor.py
tests/              suíte unittest (regras, parsers, scan, gráfico, API)
tools/make_assets.py  gera print.png e demo.gif (820x460, PIL)
assets/             demo.gif, print.png, logo.svg, grafico.svg
```

## Licença

MIT © 2026 allyxzs. Veja [LICENSE](LICENSE).
