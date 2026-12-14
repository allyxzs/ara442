"""CLI do ARA 442 Fila: demo, scan, serve, grafico, help."""

import json
import sys
from pathlib import Path

from fila import PORTA, escanear, exemplo, relatorio_texto
from grafico import gerar_svg
from web import servir

RAIZ = Path(__file__).resolve().parent.parent

AJUDA = """ARA 442 Fila — Nenhuma mensagem fica sem destino

Auditor local de filas/mensageria a partir de configs e logs que já estão
na sua máquina: DLQ ausente, retry sem backoff ou sem limite, ack
automático e falta de idempotência. Nunca conecta em broker.

Uso:
  ./bin/ara442 demo [--json]        relatório do exemplo embutido
  ./bin/ara442 scan <caminho> [--json]
                                    audita arquivo ou pasta local
                                    (JSON, YAML simples, INI/.env, logs,
                                    código-fonte)
  ./bin/ara442 serve [--porta N]    agência em http://127.0.0.1:4420
  ./bin/ara442 grafico [destino]    regrava assets/grafico.svg
  ./bin/ara442 help                 esta ajuda

Saída do scan: 0 sem achado alto, 1 com achado alto, 2 erro de uso/leitura.
Tudo 100% local: Python 3 só com biblioteca padrão, sem rede externa.
"""


def _imprimir(rel, como_json):
    if como_json:
        print(json.dumps(rel, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(relatorio_texto(rel))


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("help", "--help", "-h", "ajuda"):
        print(AJUDA)
        return 0
    comando, resto = args[0], args[1:]
    como_json = "--json" in resto
    resto = [a for a in resto if a != "--json"]

    if comando == "demo":
        if resto:
            print("demo não recebe caminho; use scan.", file=sys.stderr)
            return 2
        _imprimir(exemplo(), como_json)
        return 0
    if comando == "scan":
        if len(resto) != 1:
            print("uso: ./bin/ara442 scan <arquivo-ou-pasta> [--json]",
                  file=sys.stderr)
            return 2
        try:
            rel = escanear(resto[0])
        except FileNotFoundError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        _imprimir(rel, como_json)
        return 1 if rel["resumo"]["por_severidade"]["alta"] else 0
    if comando == "serve":
        porta = PORTA
        if resto:
            if len(resto) == 2 and resto[0] == "--porta":
                try:
                    porta = int(resto[1])
                except ValueError:
                    print("porta inválida", file=sys.stderr)
                    return 2
            else:
                print("uso: ./bin/ara442 serve [--porta N]", file=sys.stderr)
                return 2
        return servir(porta)
    if comando == "grafico":
        destino = Path(resto[0]) if resto else RAIZ / "assets" / "grafico.svg"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(gerar_svg(), encoding="utf-8")
        print(f"gráfico gravado em {destino}")
        return 0
    print(f"comando desconhecido: {comando}\n\n{AJUDA}", file=sys.stderr)
    return 2
