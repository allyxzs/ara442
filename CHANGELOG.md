# Changelog

## 1.0.0 — 2026-12-14

- Primeira versão do ARA 442 Fila: auditor local de filas/mensageria a
  partir de configs (JSON, YAML simples, INI/.env), logs e código-fonte,
  sem conectar em broker.
- Regras F01–F10 (DLQ, retry/backoff/jitter, ack, idempotência, TTL,
  visibilidade, prefetch, ordem × concorrência), L01–L05 (logs) e
  C01–C04 (código), nota 0–100 e carimbos ENTREGUE/RETIDA/DEVOLVIDA.
- Exemplo determinístico: 6 filas, 18 achados, nota média 59,0.
- CLI `demo`/`scan`/`serve`/`grafico`/`help`, agência de correios antiga
  em 127.0.0.1:4420 e API JSON (200/400/404/405).
- Assets 820x460 (demo.gif/print.png via PIL), logo e grafico.svg
  gerado pelo código.
