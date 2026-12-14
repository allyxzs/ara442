"""ARA 442 Fila — auditor local de filas e mensageria.

Lê apenas arquivos locais (configurações, logs e código-fonte) e aponta
riscos clássicos de mensageria: fila sem DLQ (dead-letter queue), retry
sem backoff ou sem limite, consumidor sem ack manual e processamento
sem idempotência. Nunca conecta em broker nenhum: não há socket de
cliente, credencial ou chamada de rede neste módulo.
"""

import json
import re
from pathlib import Path

VERSAO = "1.0.0"
PORTA = 4420

SEVERIDADES = ("alta", "media", "baixa")
DESCONTO = {"alta": 25, "media": 12, "baixa": 5}

EXTENSOES_CONFIG = {".json", ".yaml", ".yml", ".ini", ".cfg", ".conf",
                    ".properties", ".env", ".toml"}
EXTENSOES_LOG = {".log", ".txt"}
EXTENSOES_CODIGO = {".py", ".js", ".ts", ".mjs", ".go", ".java", ".rb",
                    ".php", ".cs", ".kt", ".scala", ".ex", ".exs"}
PASTAS_IGNORADAS = {".git", "node_modules", "__pycache__", ".venv", "venv",
                    "target", "dist", "build", ".idea", ".tox"}
TAMANHO_MAXIMO = 2_000_000


# ---------------------------------------------------------------- utilidades

def _norm(chave):
    return re.sub(r"[^a-z0-9]", "", str(chave).lower())


def _pegar(d, *nomes, padrao=None):
    """Busca a primeira chave presente, ignorando caixa e pontuação."""
    if not isinstance(d, dict):
        return padrao
    indice = {_norm(k): v for k, v in d.items()}
    for nome in nomes:
        if _norm(nome) in indice and indice[_norm(nome)] not in (None, ""):
            return indice[_norm(nome)]
    return padrao


def _bool(valor, padrao=None):
    if isinstance(valor, bool):
        return valor
    if valor is None:
        return padrao
    texto = str(valor).strip().lower()
    if texto in ("true", "sim", "yes", "1", "on", "verdadeiro"):
        return True
    if texto in ("false", "nao", "não", "no", "0", "off", "falso", "none",
                 "nenhum", "nenhuma", "null", "~", ""):
        return False
    return padrao


def _numero(valor, padrao=None):
    if isinstance(valor, bool) or valor is None:
        return padrao
    if isinstance(valor, (int, float)):
        return valor
    texto = str(valor).strip().lower()
    if texto in ("inf", "infinity", "infinito", "ilimitado", "unlimited",
                 "-1", "none", "sem limite"):
        return float("inf") if texto != "-1" else float("inf")
    m = re.match(r"^(-?\d+(?:[.,]\d+)?)\s*(ms|s|seg|segundos?|m|min|minutos?|h|horas?)?$", texto)
    if not m:
        return padrao
    n = float(m.group(1).replace(",", "."))
    unidade = m.group(2) or ""
    if unidade == "ms":
        return n / 1000.0
    if unidade.startswith("m") and unidade != "ms":
        return n * 60
    if unidade.startswith("h"):
        return n * 3600
    return n


def _inteiro(valor, padrao=None):
    n = _numero(valor, None)
    if n is None:
        return padrao
    if n == float("inf"):
        return n
    return int(n)


# ------------------------------------------------------------- normalização

def normalizar_fila(bruta, origem=""):
    """Converte um dict de configuração (pt ou en) na fila canônica."""
    if isinstance(bruta, str):
        bruta = {"nome": bruta}
    if not isinstance(bruta, dict):
        return None
    nome = _pegar(bruta, "nome", "name", "fila", "queue", "topico", "topic",
                  "subscription", "assinatura", "id")
    if not nome:
        return None

    retry = _pegar(bruta, "retry", "retries", "retentativa", "retentativas",
                   "redelivery", "reentrega", padrao={})
    if isinstance(retry, (int, float, str)):
        retry = {"max": retry}
    if not isinstance(retry, dict):
        retry = {}
    backoff = _pegar(bruta, "backoff", padrao=None)
    if backoff is None:
        backoff = _pegar(retry, "backoff", padrao=None)
    if isinstance(backoff, (int, float)):
        backoff = {"tipo": "fixo", "base_s": backoff}
    elif isinstance(backoff, str):
        backoff = {"tipo": backoff}
    elif not isinstance(backoff, dict):
        backoff = {}

    max_tentativas = _inteiro(_pegar(
        retry, "max", "maximo", "max_tentativas", "max_attempts", "attempts",
        "tentativas", "limite", padrao=_pegar(
            bruta, "max_retries", "max_tentativas", "max_attempts",
            "tentativas", "retries", "max_redeliveries",
            "max_delivery_attempts")))
    tipo_backoff = str(_pegar(
        backoff, "tipo", "type", "estrategia", "strategy",
        padrao=_pegar(bruta, "backoff_tipo", "backoff_type",
                      "retry_backoff", padrao="")) or "").strip().lower()
    base_backoff = _numero(_pegar(
        backoff, "base_s", "base", "inicial_s", "initial", "delay_s",
        "delay", "intervalo_s", "intervalo",
        padrao=_pegar(bruta, "backoff_base_s", "retry_delay_s",
                      "retry_delay", "delay_s")))
    jitter = _bool(_pegar(backoff, "jitter", "aleatorio",
                          padrao=_pegar(bruta, "jitter", "backoff_jitter")))

    ack_bruto = _pegar(bruta, "ack", "ack_mode", "modo_ack", "acknowledgement",
                       "acknowledgment", "confirmacao", "auto_ack",
                       "autoack", "manual_ack")
    ack = _normalizar_ack(ack_bruto)

    idem_bruto = _pegar(bruta, "idempotencia", "idempotency", "idempotente",
                        "idempotent", "deduplicacao", "deduplication",
                        "dedup")
    chave_idem = _pegar(bruta, "chave_idempotencia", "idempotency_key",
                        "chave_dedup", "dedup_key", "message_id",
                        "chave")
    if isinstance(idem_bruto, dict):
        chave_idem = chave_idem or _pegar(idem_bruto, "chave", "key",
                                          "campo", "field")
        idem_bruto = _pegar(idem_bruto, "ativo", "enabled", "usa", padrao=True)
    idempotente = _bool(idem_bruto)
    if idempotente is None and chave_idem:
        idempotente = True

    dlq = _pegar(bruta, "dlq", "dead_letter_queue", "deadletterqueue",
                 "fila_morta", "fila_de_mortos", "dead_letter",
                 "redrive_target", "dlq_name")
    if isinstance(dlq, dict):
        dlq = _pegar(dlq, "nome", "name", "fila", "queue", padrao="configurada")
    if _bool(dlq) is False:
        dlq = None

    consumidores = []
    lista = _pegar(bruta, "consumidores", "consumers", "workers",
                   "assinantes", "subscribers", padrao=[])
    if isinstance(lista, (str, dict)):
        lista = [lista]
    if isinstance(lista, list):
        for item in lista:
            consumidores.append(_normalizar_consumidor(item))
    # Campos de consumidor podem vir achatados na própria fila.
    if not consumidores and _pegar(bruta, "consumidor", "consumer"):
        consumidores.append(_normalizar_consumidor(
            _pegar(bruta, "consumidor", "consumer")))
    for c in consumidores:
        if c["ack"] and not ack:
            ack = c["ack"]
        if c["idempotente"] is not None and idempotente is None:
            idempotente = c["idempotente"]

    return {
        "nome": str(nome),
        "origem": origem,
        "dlq": str(dlq) if dlq else None,
        "max_tentativas": max_tentativas,
        "backoff_tipo": tipo_backoff or None,
        "backoff_base_s": base_backoff,
        "jitter": jitter,
        "ack": ack,
        "idempotente": idempotente,
        "chave_idempotencia": str(chave_idem) if chave_idem else None,
        "ttl_s": _numero(_pegar(bruta, "ttl_s", "ttl", "message_ttl",
                                "expiracao_s", "expiration",
                                "retention_s", "retencao_s",
                                "message_retention")),
        "visibilidade_s": _numero(_pegar(
            bruta, "visibilidade_s", "visibility_timeout",
            "visibility_timeout_s", "ack_deadline_s", "ack_wait",
            "tempo_visibilidade")),
        "processamento_s": _numero(_pegar(
            bruta, "processamento_s", "tempo_processamento_s",
            "processing_time_s", "duracao_media_s")),
        "prefetch": _inteiro(_pegar(bruta, "prefetch", "prefetch_count",
                                    "max_inflight", "inflight")),
        "concorrencia": _inteiro(_pegar(
            bruta, "concorrencia", "concurrency", "paralelismo",
            "max_concurrent", "consumidores_simultaneos")),
        "ordenacao_exigida": _bool(_pegar(
            bruta, "ordenacao_exigida", "ordenacao", "ordered",
            "ordering", "fifo")),
        "consumidores": consumidores,
    }


def _normalizar_ack(valor):
    if valor is None:
        return None
    if isinstance(valor, bool):
        return "automatico" if valor else "manual"
    texto = str(valor).strip().lower()
    if texto in ("manual", "explicit", "explicito", "explícito", "client",
                 "cliente", "apos_processar", "after_processing"):
        return "manual"
    if texto in ("automatico", "automático", "auto", "automatic", "none",
                 "nenhum", "sem_ack", "no_ack", "noack", "true"):
        return "automatico"
    if texto in ("false", "nao", "não"):
        return "manual"
    return texto or None


def _normalizar_consumidor(item):
    if isinstance(item, str):
        return {"nome": item, "ack": None, "idempotente": None,
                "concorrencia": None}
    if not isinstance(item, dict):
        return {"nome": str(item), "ack": None, "idempotente": None,
                "concorrencia": None}
    return {
        "nome": str(_pegar(item, "nome", "name", "id", padrao="consumidor")),
        "ack": _normalizar_ack(_pegar(item, "ack", "ack_mode", "auto_ack",
                                      "autoack", "manual_ack")),
        "idempotente": _bool(_pegar(item, "idempotente", "idempotent",
                                    "idempotencia", "deduplicacao")),
        "concorrencia": _inteiro(_pegar(item, "concorrencia", "concurrency",
                                        "paralelismo")),
    }


# ------------------------------------------------------------------- regras

def _achado(codigo, severidade, fila, titulo, evidencia, recomendacao):
    return {"codigo": codigo, "severidade": severidade, "fila": fila,
            "titulo": titulo, "evidencia": evidencia,
            "recomendacao": recomendacao}


def auditar_fila(fila):
    """Aplica as regras de mensageria a uma fila normalizada."""
    nome = fila["nome"]
    achados = []

    if not fila["dlq"]:
        achados.append(_achado(
            "F01", "alta", nome, "Sem DLQ (fila de mortos)",
            "nenhuma dead-letter queue configurada",
            "Configure uma DLQ e um alarme sobre ela; mensagem venenosa "
            "precisa de destino, não de descarte silencioso."))
    max_t = fila["max_tentativas"]
    if max_t is None:
        achados.append(_achado(
            "F02", "alta", nome, "Retry sem limite declarado",
            "max_tentativas ausente na configuração",
            "Declare um teto de tentativas (ex.: 5) e mande o excedente "
            "para a DLQ."))
    elif max_t == float("inf"):
        achados.append(_achado(
            "F02", "alta", nome, "Retry ilimitado",
            "max_tentativas = ilimitado",
            "Retry infinito transforma falha permanente em laço eterno; "
            "limite e desvie para a DLQ."))
    elif max_t == 0:
        achados.append(_achado(
            "F02", "media", nome, "Sem retry",
            "max_tentativas = 0",
            "Falha transitória vira perda imediata; permita algumas "
            "tentativas com backoff antes da DLQ."))
    elif max_t > 10:
        achados.append(_achado(
            "F02", "media", nome, "Retry excessivo",
            f"max_tentativas = {max_t}",
            "Mais de 10 tentativas costuma só adiar a DLQ e segurar a "
            "fila; reduza e investigue a causa."))

    tipo = (fila["backoff_tipo"] or "").lower()
    base = fila["backoff_base_s"]
    sem_backoff = tipo in ("", "nenhum", "none", "sem", "imediato",
                           "immediate", "zero") or base == 0
    if max_t not in (0,) and sem_backoff:
        achados.append(_achado(
            "F03", "alta", nome, "Retry sem backoff",
            "tentativas repetem sem espera entre elas",
            "Use backoff exponencial (ex.: base 1s, teto 60s) para não "
            "martelar o serviço que já está falhando."))
    elif tipo in ("fixo", "fixed", "constante", "constant"):
        if base is not None and base < 1:
            achados.append(_achado(
                "F03", "media", nome, "Backoff fixo curto demais",
                f"espera fixa de {base:g}s entre tentativas",
                "Espera fixa menor que 1s quase não alivia; prefira "
                "exponencial com teto."))
        else:
            achados.append(_achado(
                "F03", "baixa", nome, "Backoff fixo",
                f"espera fixa de {base:g}s" if base is not None
                else "espera fixa sem base declarada",
                "Backoff exponencial espaça melhor falhas longas."))
    if not sem_backoff and fila["jitter"] is not True:
        achados.append(_achado(
            "F04", "baixa", nome, "Backoff sem jitter",
            "jitter não declarado",
            "Jitter evita que todos os consumidores voltem no mesmo "
            "instante (thundering herd)."))

    if fila["ack"] == "automatico":
        achados.append(_achado(
            "F05", "alta", nome, "Ack automático / sem ack",
            "a mensagem é confirmada antes (ou sem) processar",
            "Confirme (ack) só depois de processar e persistir; se o "
            "consumidor cair no meio, a mensagem precisa voltar."))
    elif fila["ack"] is None:
        achados.append(_achado(
            "F05", "media", nome, "Modo de ack não declarado",
            "configuração não diz como o consumidor confirma",
            "Declare ack manual explícito para o comportamento não "
            "depender do padrão da biblioteca."))

    if fila["idempotente"] is False:
        achados.append(_achado(
            "F06", "alta", nome, "Sem idempotência",
            "reentrega processa o efeito colateral de novo",
            "Guarde a chave da mensagem (ex.: id do pedido) e ignore "
            "repetidas; entrega pelo-menos-uma-vez é o normal."))
    elif fila["idempotente"] is None:
        achados.append(_achado(
            "F06", "media", nome, "Idempotência não declarada",
            "nada na configuração indica deduplicação",
            "Declare a chave de idempotência e onde ela é conferida."))

    if fila["ttl_s"] is None:
        achados.append(_achado(
            "F07", "baixa", nome, "Sem TTL / retenção declarados",
            "mensagem esquecida pode viver para sempre na fila",
            "Declare TTL ou retenção compatível com o valor da mensagem."))
    vis, proc = fila["visibilidade_s"], fila["processamento_s"]
    if vis is not None and proc is not None and vis < proc:
        achados.append(_achado(
            "F08", "alta", nome, "Visibilidade menor que o processamento",
            f"visibility timeout {vis:g}s < processamento {proc:g}s",
            "A mensagem reaparece enquanto ainda é processada e é "
            "entregue a outro consumidor; aumente o timeout ou renove."))
    if fila["prefetch"] == 0:
        achados.append(_achado(
            "F09", "media", nome, "Prefetch ilimitado",
            "prefetch = 0 (sem teto de mensagens em voo)",
            "Limite o prefetch para um consumidor lento não sequestrar "
            "a fila inteira."))
    conc = fila["concorrencia"]
    if conc is None and fila["consumidores"]:
        valores = [c["concorrencia"] for c in fila["consumidores"]
                   if c["concorrencia"]]
        conc = max(valores) if valores else None
    if fila["ordenacao_exigida"] and conc and conc > 1:
        achados.append(_achado(
            "F10", "media", nome, "Ordem exigida com concorrência",
            f"ordenação exigida, mas concorrência = {conc}",
            "Consumidores em paralelo quebram a ordem; serialize por "
            "chave de partição ou aceite fora de ordem."))
    return achados


def nota_fila(achados):
    return max(0, 100 - sum(DESCONTO[a["severidade"]] for a in achados))


def carimbo(nota):
    if nota >= 90:
        return "ENTREGUE"
    if nota >= 60:
        return "RETIDA"
    return "DEVOLVIDA"


# --------------------------------------------------------------------- logs

PADROES_LOG = [
    ("reentregas", re.compile(r"redeliver|reentrega|re-?entregue|"
                              r"delivery[_ ]?attempt|tentativa\s+\d+", re.I)),
    ("duplicadas", re.compile(r"duplicad|duplicate|dedup|ja processad|"
                              r"já processad|idempot", re.I)),
    ("venenosas", re.compile(r"poison|venenos|mensagem morta|dead.?letter|"
                             r"\bdlq\b", re.I)),
    ("descartadas", re.compile(r"descartad|dropped|expirad|expired|"
                               r"ttl expir|perdid|lost message", re.I)),
    ("nacks", re.compile(r"\bnack\b|rejeitad|rejected|basic_reject", re.I)),
    ("ack_timeout", re.compile(r"ack (timeout|deadline)|visibility timeout|"
                               r"tempo de visibilidade", re.I)),
]
RE_FILA_LOG = re.compile(r"(?:fila|queue|topico|topic)[=:\s]+([\w.\-]+)", re.I)


def analisar_log(texto):
    """Conta eventos de mensageria num log, no total e por fila citada."""
    totais = {chave: 0 for chave, _ in PADROES_LOG}
    por_fila = {}
    linhas = 0
    for linha in texto.splitlines():
        if not linha.strip():
            continue
        linhas += 1
        m = RE_FILA_LOG.search(linha)
        nome = m.group(1) if m else None
        for chave, padrao in PADROES_LOG:
            if padrao.search(linha):
                totais[chave] += 1
                if nome:
                    por_fila.setdefault(nome, {c: 0 for c, _ in PADROES_LOG})
                    por_fila[nome][chave] += 1
    return {"linhas": linhas, "totais": totais, "por_fila": por_fila}


def achados_de_log(eventos, nomes_filas):
    achados = []
    fontes = [(None, eventos["totais"])] + sorted(eventos["por_fila"].items())
    # Achados por fila só quando a fila é conhecida; o total vira achado
    # geral apenas se nenhuma fila foi citada nos logs.
    if eventos["por_fila"]:
        fontes = sorted(eventos["por_fila"].items())
    for nome, contagem in fontes:
        rotulo = nome or "(log sem fila citada)"
        if contagem["reentregas"] >= 100:
            achados.append(_achado(
                "L01", "alta", rotulo, "Reentregas em massa no log",
                f"{contagem['reentregas']} linhas de reentrega",
                "Procure a mensagem ou o consumidor que falha sempre; "
                "reentrega em massa costuma ser veneno sem DLQ."))
        elif contagem["reentregas"] >= 10:
            achados.append(_achado(
                "L01", "media", rotulo, "Muitas reentregas no log",
                f"{contagem['reentregas']} linhas de reentrega",
                "Confira backoff e limite de tentativas desta fila."))
        if contagem["duplicadas"] >= 10:
            achados.append(_achado(
                "L02", "media", rotulo, "Duplicadas detectadas no log",
                f"{contagem['duplicadas']} linhas de duplicidade",
                "Duplicada frequente pede chave de idempotência "
                "conferida antes do efeito colateral."))
        if contagem["venenosas"] >= 1:
            achados.append(_achado(
                "L03", "alta", rotulo, "Mensagem venenosa / DLQ no log",
                f"{contagem['venenosas']} linhas de poison/DLQ",
                "Inspecione a DLQ, corrija a causa e só então reprocesse "
                "com limite."))
        if contagem["descartadas"] >= 1:
            achados.append(_achado(
                "L04", "alta", rotulo, "Mensagens descartadas/expiradas",
                f"{contagem['descartadas']} linhas de descarte/expiração",
                "Descarte sem DLQ é perda silenciosa; desvie e alarme."))
        if contagem["ack_timeout"] >= 10:
            achados.append(_achado(
                "L05", "media", rotulo, "Timeouts de ack/visibilidade",
                f"{contagem['ack_timeout']} linhas de timeout",
                "Processamento mais lento que a visibilidade gera "
                "duplicadas; ajuste timeout ou renove o lease."))
    return achados


# ------------------------------------------------------------------- código

PADROES_CODIGO = [
    ("C01", "alta", "Ack automático no código",
     re.compile(r"auto[_-]?ack\s*[:=]\s*(true|True|1)|noAck\s*:\s*true|"
                r"ackMode\s*[:=]\s*['\"]auto|basic_consume\([^)]*auto_ack\s*=\s*True"),
     "Troque para ack manual depois de processar."),
    ("C02", "media", "Retry em laço sem espera aparente",
     re.compile(r"while\s+True\s*:.*retry|for\s*\(;;\)\s*\{[^}]*retry|"
                r"retry\s*\(\s*\)\s*;?\s*//\s*sem"),
     "Laço de retry precisa de teto e backoff com jitter."),
    ("C03", "media", "Publicação sem id de mensagem aparente",
     re.compile(r"\.(publish|basic_publish|send|produce)\s*\((?![^)]*"
                r"(message[_-]?id|idempotency|dedup|\bkey\s*=))[^)]*\)"),
     "Publique com id estável para o consumidor deduplicar."),
    ("C04", "baixa", "Sleep fixo como backoff",
     re.compile(r"(sleep|setTimeout|time\.sleep)\s*\(\s*\d+\s*\)\s*#?\s*"
                r"(retry|backoff|tentativa)", re.I),
     "Prefira backoff exponencial com jitter a sleep fixo."),
]


def analisar_codigo(texto, origem):
    achados = []
    for numero, linha in enumerate(texto.splitlines(), 1):
        despida = linha.strip()
        if despida.startswith(("#", "//", "*")):
            continue
        for codigo, sev, titulo, padrao, recomendacao in PADROES_CODIGO:
            if padrao.search(linha):
                achados.append(_achado(
                    codigo, sev, origem, titulo,
                    f"{origem}:{numero}: {despida[:90]}", recomendacao))
    return achados


# ------------------------------------------------------------------ parsers

def filas_de_json(texto, origem=""):
    dados = json.loads(texto)
    if isinstance(dados, list):
        brutas = dados
    elif isinstance(dados, dict):
        brutas = _pegar(dados, "filas", "queues", "topicos", "topics",
                        "subscriptions", "assinaturas", padrao=None)
        if brutas is None:
            brutas = [dados]
    else:
        raise ValueError("JSON precisa ser lista ou objeto de filas")
    if isinstance(brutas, dict):
        brutas = [{"nome": k, **(v if isinstance(v, dict) else {})}
                  for k, v in brutas.items()]
    filas = [normalizar_fila(b, origem) for b in brutas]
    return [f for f in filas if f]


def _escalar_yaml(texto):
    texto = texto.strip().strip("'\"")
    if texto in ("", "~", "null", "None"):
        return None
    if texto.lower() in ("true", "false"):
        return texto.lower() == "true"
    try:
        return int(texto)
    except ValueError:
        pass
    try:
        return float(texto.replace(",", "."))
    except ValueError:
        return texto


def parse_yaml_simples(texto):
    """YAML enxuto: mapas, listas e escalares por indentação.

    Não cobre âncoras, multilinha nem fluxo complexo — limitação
    documentada; para isso, exporte a config em JSON.
    """
    linhas = []
    for bruta in texto.splitlines():
        sem_comentario = re.sub(r"\s+#.*$", "", bruta)
        if not sem_comentario.strip() or sem_comentario.strip() == "---":
            continue
        indent = len(sem_comentario) - len(sem_comentario.lstrip(" "))
        linhas.append((indent, sem_comentario.strip()))
    if not linhas:
        return None

    def bloco(i, indent):
        if linhas[i][1].startswith("- "):
            itens = []
            while i < len(linhas) and linhas[i][0] == indent \
                    and linhas[i][1].startswith("- "):
                resto = linhas[i][1][2:].strip()
                if ":" in resto and not resto.startswith(("'", '"')):
                    # item-mapa: reescreve como linha no nível do conteúdo
                    linhas[i] = (indent + 2, resto)
                    item, i = bloco(i, indent + 2)
                    itens.append(item)
                elif resto:
                    itens.append(_escalar_yaml(resto))
                    i += 1
                else:
                    i += 1
                    if i < len(linhas) and linhas[i][0] > indent:
                        item, i = bloco(i, linhas[i][0])
                        itens.append(item)
                    else:
                        itens.append(None)
            return itens, i
        mapa = {}
        while i < len(linhas) and linhas[i][0] == indent \
                and not linhas[i][1].startswith("- "):
            chave, _, valor = linhas[i][1].partition(":")
            chave, valor = chave.strip().strip("'\""), valor.strip()
            i += 1
            if valor:
                if valor.startswith("[") and valor.endswith("]"):
                    mapa[chave] = [_escalar_yaml(v) for v in
                                   valor[1:-1].split(",") if v.strip()]
                else:
                    mapa[chave] = _escalar_yaml(valor)
            elif i < len(linhas) and linhas[i][0] > indent:
                mapa[chave], i = bloco(i, linhas[i][0])
            else:
                mapa[chave] = None
        return mapa, i

    resultado, _ = bloco(0, linhas[0][0])
    return resultado


def filas_de_yaml(texto, origem=""):
    dados = parse_yaml_simples(texto)
    if isinstance(dados, list):
        brutas = dados
    elif isinstance(dados, dict):
        brutas = _pegar(dados, "filas", "queues", "topicos", "topics",
                        padrao=None)
        if brutas is None:
            brutas = [dados]
    else:
        raise ValueError("YAML sem filas reconhecíveis")
    if isinstance(brutas, dict):
        brutas = [{"nome": k, **(v if isinstance(v, dict) else {})}
                  for k, v in brutas.items()]
    filas = [normalizar_fila(b, origem) for b in brutas]
    return [f for f in filas if f]


def filas_de_ini(texto, origem=""):
    """INI/.env/properties: seções [fila:nome] ou chaves soltas (1 fila)."""
    secoes, atual = {}, None
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha or linha.startswith(("#", ";")):
            continue
        m = re.match(r"^\[(.+)\]$", linha)
        if m:
            atual = m.group(1).strip()
            secoes.setdefault(atual, {})
            continue
        if "=" in linha or ":" in linha:
            sep = "=" if "=" in linha else ":"
            chave, _, valor = linha.partition(sep)
            chave = chave.strip().lower().replace("-", "_")
            if atual is None:
                atual = "__geral__"
                secoes.setdefault(atual, {})
            secoes[atual][chave] = valor.strip().strip("'\"")
    filas = []
    for secao, valores in secoes.items():
        nome = valores.get("nome") or valores.get("name") or valores.get("fila")
        if not nome and secao != "__geral__":
            nome = re.sub(r"^(fila|queue|topico|topic)[:.\s]+", "", secao,
                          flags=re.I)
        if not nome:
            continue
        # Chaves pontuadas viram aninhamento: retry.max, backoff.tipo...
        aninhado = {"nome": nome}
        for chave, valor in valores.items():
            partes = chave.split(".")
            alvo = aninhado
            for parte in partes[:-1]:
                alvo = alvo.setdefault(parte, {})
            alvo[partes[-1]] = valor
        fila = normalizar_fila(aninhado, origem)
        if fila:
            filas.append(fila)
    return filas


# ---------------------------------------------------------------- relatório

def montar_relatorio(filas, eventos_log=None, achados_extra=None,
                     origem="", erros=None, arquivos=0):
    eventos_log = eventos_log or {"linhas": 0,
                                  "totais": {c: 0 for c, _ in PADROES_LOG},
                                  "por_fila": {}}
    achados_extra = list(achados_extra or [])
    por_fila, todos = [], []
    for fila in sorted(filas, key=lambda f: f["nome"]):
        achados = auditar_fila(fila)
        nota = nota_fila(achados)
        publica = {k: v for k, v in fila.items() if k != "consumidores"}
        publica["consumidores"] = fila["consumidores"]
        if publica["max_tentativas"] == float("inf"):
            publica["max_tentativas"] = "ilimitado"
        publica["nota"] = nota
        publica["carimbo"] = carimbo(nota)
        publica["achados"] = [a["codigo"] for a in achados]
        por_fila.append(publica)
        todos.extend(achados)
    todos.extend(achados_de_log(eventos_log, [f["nome"] for f in filas]))
    todos.extend(achados_extra)
    ordem = {"alta": 0, "media": 1, "baixa": 2}
    todos.sort(key=lambda a: (ordem[a["severidade"]], a["fila"], a["codigo"]))
    contagem = {s: sum(1 for a in todos if a["severidade"] == s)
                for s in SEVERIDADES}
    notas = [f["nota"] for f in por_fila]
    resumo = {
        "filas": len(por_fila),
        "achados": len(todos),
        "por_severidade": contagem,
        "nota_media": round(sum(notas) / len(notas), 1) if notas else 0,
        "sem_dlq": sum(1 for f in por_fila if not f["dlq"]),
        "sem_backoff": sum(1 for a in todos if a["codigo"] == "F03"
                           and a["severidade"] == "alta"),
        "ack_automatico": sum(1 for f in por_fila
                              if f["ack"] == "automatico"),
        "sem_idempotencia": sum(1 for f in por_fila
                                if f["idempotente"] is False),
        "entregues": sum(1 for f in por_fila if f["carimbo"] == "ENTREGUE"),
        "retidas": sum(1 for f in por_fila if f["carimbo"] == "RETIDA"),
        "devolvidas": sum(1 for f in por_fila
                          if f["carimbo"] == "DEVOLVIDA"),
        "arquivos_lidos": arquivos,
        "linhas_log": eventos_log["linhas"],
        "eventos_log": eventos_log["totais"],
    }
    return {"servico": "ARA 442 Fila", "versao": VERSAO, "origem": origem,
            "resumo": resumo, "filas": por_fila, "achados": todos,
            "erros": erros or []}


def analisar_texto(texto, nome="colado.json"):
    """Audita um conteúdo colado, adivinhando o formato pelo nome/conteúdo."""
    extensao = Path(nome).suffix.lower()
    despido = texto.lstrip()
    if extensao == ".json" or despido.startswith(("{", "[")):
        return montar_relatorio(filas_de_json(texto, nome), origem=nome,
                                arquivos=1)
    if extensao in (".yaml", ".yml"):
        return montar_relatorio(filas_de_yaml(texto, nome), origem=nome,
                                arquivos=1)
    if extensao in EXTENSOES_LOG:
        return montar_relatorio([], eventos_log=analisar_log(texto),
                                origem=nome, arquivos=1)
    if extensao in EXTENSOES_CODIGO:
        return montar_relatorio([], achados_extra=analisar_codigo(texto, nome),
                                origem=nome, arquivos=1)
    filas = filas_de_ini(texto, nome)
    if filas:
        return montar_relatorio(filas, origem=nome, arquivos=1)
    return montar_relatorio(filas_de_yaml(texto, nome), origem=nome,
                            arquivos=1)


def escanear(caminho):
    """Lê um arquivo ou pasta local (recursivo) e audita o conjunto."""
    raiz = Path(caminho).expanduser()
    if not raiz.exists():
        raise FileNotFoundError(f"caminho não encontrado: {caminho}")
    candidatos = [raiz] if raiz.is_file() else sorted(
        p for p in raiz.rglob("*") if p.is_file()
        and not (set(p.relative_to(raiz).parts) & PASTAS_IGNORADAS))
    filas, erros, extras = [], [], []
    eventos = {"linhas": 0, "totais": {c: 0 for c, _ in PADROES_LOG},
               "por_fila": {}}
    lidos = 0
    for arquivo in candidatos:
        ext = arquivo.suffix.lower()
        if arquivo.name == ".env":
            ext = ".env"
        if ext not in EXTENSOES_CONFIG | EXTENSOES_LOG | EXTENSOES_CODIGO:
            continue
        try:
            if arquivo.stat().st_size > TAMANHO_MAXIMO:
                erros.append(f"{arquivo}: ignorado (maior que 2 MB)")
                continue
            texto = arquivo.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeDecodeError) as exc:
            erros.append(f"{arquivo}: {exc}")
            continue
        rel = str(arquivo if raiz.is_file() else arquivo.relative_to(raiz))
        try:
            if ext == ".json":
                filas.extend(filas_de_json(texto, rel))
            elif ext in (".yaml", ".yml"):
                filas.extend(filas_de_yaml(texto, rel))
            elif ext in EXTENSOES_LOG:
                parcial = analisar_log(texto)
                eventos["linhas"] += parcial["linhas"]
                for chave, valor in parcial["totais"].items():
                    eventos["totais"][chave] += valor
                for nome, contagem in parcial["por_fila"].items():
                    destino = eventos["por_fila"].setdefault(
                        nome, {c: 0 for c, _ in PADROES_LOG})
                    for chave, valor in contagem.items():
                        destino[chave] += valor
            elif ext in EXTENSOES_CODIGO:
                extras.extend(analisar_codigo(texto, rel))
            else:
                filas.extend(filas_de_ini(texto, rel))
            lidos += 1
        except (ValueError, json.JSONDecodeError) as exc:
            erros.append(f"{rel}: {exc}")
    # Mesma fila declarada em vários arquivos: a última declaração vence,
    # mas a origem registra todas para conferência.
    unicas = {}
    for fila in filas:
        if fila["nome"] in unicas:
            fila["origem"] = unicas[fila["nome"]]["origem"] + ", " + fila["origem"]
        unicas[fila["nome"]] = fila
    return montar_relatorio(list(unicas.values()), eventos_log=eventos,
                            achados_extra=extras, origem=str(raiz),
                            erros=erros, arquivos=lidos)


# ------------------------------------------------------------------- exemplo

def exemplo():
    """Exemplo determinístico embutido (valores-âncora do README)."""
    brutas = [
        {"nome": "pedidos.criados", "dlq": "pedidos.criados.dlq",
         "retry": {"max": 5, "backoff": {"tipo": "exponencial",
                                          "base_s": 1, "jitter": True}},
         "ack": "manual", "idempotente": True,
         "chave_idempotencia": "pedido_id", "ttl_s": 86400,
         "visibilidade_s": 120, "processamento_s": 8, "prefetch": 10,
         "consumidores": [{"nome": "pedidos-worker", "ack": "manual",
                           "idempotente": True, "concorrencia": 4}]},
        {"nome": "pagamentos.webhook",
         "retry": {"max": "ilimitado"},
         "ack": "automatico", "idempotente": False},
        {"nome": "emails.envio", "dlq": "emails.envio.dlq",
         "retry": {"max": 3, "backoff": {"tipo": "fixo", "base_s": 0}},
         "ack": "manual", "idempotente": False, "ttl_s": 3600,
         "prefetch": 50},
        {"nome": "relatorios.geracao", "dlq": "relatorios.dlq",
         "retry": {"max": 10, "backoff": {"tipo": "exponencial",
                                           "base_s": 5, "jitter": False}},
         "ack": "manual", "idempotente": True,
         "chave_idempotencia": "relatorio_id", "prefetch": 0,
         "visibilidade_s": 30, "processamento_s": 90},
        {"nome": "notificacoes.push",
         "retry": {"max": 5, "backoff": {"tipo": "exponencial",
                                          "base_s": 2, "jitter": True}},
         "ack": "manual", "idempotente": True,
         "chave_idempotencia": "notificacao_id", "ttl_s": 7200,
         "prefetch": 100, "ordenacao_exigida": True, "concorrencia": 8},
        {"nome": "auditoria.eventos", "dlq": "auditoria.dlq",
         "retry": {"max": 0}, "ack": "manual", "idempotente": True,
         "chave_idempotencia": "evento_id", "ttl_s": 604800,
         "prefetch": 20},
    ]
    filas = [normalizar_fila(b, "exemplo embutido") for b in brutas]
    log = "\n".join(
        ["2026-12-14T09:00:00Z WARN fila=pagamentos.webhook redelivery "
         "attempt=7"] * 124
        + ["2026-12-14T09:01:00Z WARN fila=pagamentos.webhook duplicate "
           "message ignorada"] * 18
        + ["2026-12-14T09:02:00Z ERROR fila=pagamentos.webhook poison "
           "message sem destino"] * 3
        + ["2026-12-14T09:03:00Z INFO fila=pedidos.criados entregue"] * 40)
    return montar_relatorio(filas, eventos_log=analisar_log(log),
                            origem="exemplo embutido", arquivos=2)


def relatorio_texto(rel):
    r = rel["resumo"]
    linhas = [
        "ARA 442 Fila — Nenhuma mensagem fica sem destino",
        f"Origem: {rel['origem']}",
        f"Filas: {r['filas']}  Achados: {r['achados']} "
        f"(alta {r['por_severidade']['alta']}, "
        f"média {r['por_severidade']['media']}, "
        f"baixa {r['por_severidade']['baixa']})  "
        f"Nota média: {str(r['nota_media']).replace('.', ',')}",
        f"Sem DLQ: {r['sem_dlq']}  Sem backoff: {r['sem_backoff']}  "
        f"Ack automático: {r['ack_automatico']}  "
        f"Sem idempotência: {r['sem_idempotencia']}",
        f"Carimbos: ENTREGUE {r['entregues']}  RETIDA {r['retidas']}  "
        f"DEVOLVIDA {r['devolvidas']}",
        "",
        "Guichês (filas):",
    ]
    for fila in rel["filas"]:
        linhas.append(
            f"  [{fila['carimbo']:<9}] {fila['nome']:<22} nota "
            f"{fila['nota']:>3}  dlq={fila['dlq'] or '—'}  "
            f"tentativas={fila['max_tentativas']}  ack={fila['ack']}  "
            f"idempotente={fila['idempotente']}")
    linhas += ["", "Correspondência retida (achados):"]
    if not rel["achados"]:
        linhas.append("  nenhuma — agência em ordem.")
    for a in rel["achados"]:
        linhas.append(f"  [{a['severidade'].upper():<5}] {a['codigo']} "
                      f"{a['fila']}: {a['titulo']} — {a['evidencia']}")
        linhas.append(f"          → {a['recomendacao']}")
    if r["linhas_log"]:
        ev = r["eventos_log"]
        linhas += ["", f"Log: {r['linhas_log']} linhas; reentregas "
                   f"{ev['reentregas']}, duplicadas {ev['duplicadas']}, "
                   f"venenosas {ev['venenosas']}, descartadas "
                   f"{ev['descartadas']}, nacks {ev['nacks']}, "
                   f"ack timeout {ev['ack_timeout']}."]
    for erro in rel["erros"]:
        linhas.append(f"  [erro] {erro}")
    return "\n".join(linhas)
