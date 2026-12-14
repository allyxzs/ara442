"""Agência de correios antiga do ARA 442 Fila (127.0.0.1:4420).

Servidor da biblioteca padrão, só em loopback. A página é um objeto:
letreiro da agência, painel de chamada com senha de papel, guichês
numerados com grade de madeira, sacos de malote, envelopes e carimbos.
Fontes do sistema, sem CDN, sem recurso externo.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from fila import PORTA, VERSAO, analisar_texto, escanear, exemplo

RAIZ = Path(__file__).resolve().parent.parent

PAGINA = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ARA 442 Fila — Agência de Correios</title>
<style>
  * { box-sizing: border-box; }
  body { margin:0; padding:26px 14px 44px; color:#2b2118;
    font-family: Georgia, "Times New Roman", serif;
    background:
      repeating-linear-gradient(90deg, rgba(0,0,0,.05) 0 2px, transparent 2px 92px),
      linear-gradient(#6d5136, #543d27 55%, #46311e); }
  .agencia { max-width:1060px; margin:0 auto; background:#f3e9d2;
    border:3px solid #3c2a18; box-shadow:0 18px 44px rgba(0,0,0,.55),
      inset 0 0 0 6px #e9dcbc, inset 0 0 0 8px #b49b62; padding:0 0 26px; }
  /* ---------- letreiro ---------- */
  .letreiro { background:linear-gradient(#27407c,#1c2f5e); color:#f6e7bd;
    text-align:center; padding:20px 16px 15px; border-bottom:6px double #c9a94e;
    position:relative; }
  .letreiro .brasao { width:58px; height:58px; margin:0 auto 4px; display:block; }
  .letreiro h1 { margin:2px 0 0; font-size:clamp(27px,4.6vw,42px);
    letter-spacing:.14em; font-weight:700; text-transform:uppercase; }
  .letreiro .slogan { margin:5px 0 2px; font-style:italic; font-size:16.5px;
    color:#e8d49a; }
  .letreiro .placa { display:inline-block; margin-top:8px; padding:3px 14px;
    border:1.5px solid #c9a94e; border-radius:2px; font-size:12px;
    letter-spacing:.22em; text-transform:uppercase;
    font-family:"Courier New",monospace; }
  /* ---------- painel de chamada ---------- */
  .painel { margin:20px 26px 0; background:#191512; border:5px solid #4a3520;
    outline:2px solid #8a6d3b; color:#ffb63d; display:flex; flex-wrap:wrap;
    align-items:center; justify-content:space-between; gap:8px 26px;
    padding:13px 24px; font-family:"Courier New",monospace;
    box-shadow:inset 0 0 34px rgba(0,0,0,.9); }
  .painel .rotulo { font-size:12px; letter-spacing:.34em; color:#c98a2d;
    text-transform:uppercase; }
  .painel .senha { font-size:clamp(30px,5vw,46px); font-weight:700;
    letter-spacing:.12em; text-shadow:0 0 13px rgba(255,166,0,.75); }
  .painel .guiche-chamado { font-size:clamp(19px,3vw,27px); font-weight:700;
    letter-spacing:.1em; text-shadow:0 0 10px rgba(255,166,0,.6); }
  .painel .resumo { width:100%; color:#e8c98a; font-size:13.5px;
    border-top:1px dashed #6b4d1e; padding-top:8px; letter-spacing:.04em; }
  /* ---------- balcão / comandos ---------- */
  .balcao { margin:20px 26px 0; background:linear-gradient(#8a643c,#75522e);
    border:2.5px solid #4a3520; padding:16px 18px 14px; color:#f7ecd2;
    box-shadow:inset 0 2px 0 rgba(255,235,190,.35), inset 0 -9px 16px rgba(0,0,0,.35); }
  .balcao h2 { margin:0 0 10px; font-size:14px; letter-spacing:.3em;
    text-transform:uppercase; color:#f0d99b; font-weight:700; }
  .balcao .linha { display:flex; flex-wrap:wrap; gap:9px; }
  .balcao input[type=text] { flex:1 1 300px; padding:10px 12px; font-size:15px;
    font-family:"Courier New",monospace; background:#fdf6df; color:#2b2118;
    border:2px inset #b49b62; }
  .balcao textarea { width:100%; min-height:86px; margin-top:9px; padding:10px 12px;
    font-family:"Courier New",monospace; font-size:13px; background:#fdf6df;
    color:#2b2118; border:2px inset #b49b62; resize:vertical; }
  button { cursor:pointer; font-family:Georgia,serif; font-weight:700;
    letter-spacing:.06em; padding:10px 18px; font-size:14.5px;
    background:linear-gradient(#f2c94c,#d9a521); color:#33240a;
    border:2px solid #7a5c14; border-radius:3px;
    box-shadow:0 3px 0 #7a5c14, inset 0 1px 0 #fff3c4; }
  button:active { transform:translateY(2px); box-shadow:0 1px 0 #7a5c14; }
  button.secundario { background:linear-gradient(#fdf6df,#e9dcbc);
    border-color:#8a6d3b; box-shadow:0 3px 0 #8a6d3b; }
  .balcao .nota { margin:10px 0 0; font-size:13px; font-style:italic;
    color:#efdcb2; }
  #erro { display:none; margin:14px 26px 0; padding:11px 15px; background:#f8e3dd;
    border:2px dashed #a4262c; color:#7c1a20; font-family:"Courier New",monospace;
    font-size:14px; }
  /* ---------- guichês ---------- */
  .secao { margin:26px 26px 0; }
  .secao > h2 { margin:0 0 4px; font-size:15px; letter-spacing:.3em;
    text-transform:uppercase; color:#5b4a2a; border-bottom:2.5px solid #8a6d3b;
    padding-bottom:7px; }
  .secao > p { margin:7px 0 14px; font-style:italic; color:#6b5836; font-size:14.5px; }
  .guiches { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr));
    gap:17px; }
  .guiche { background:linear-gradient(#fdf8e7,#f6ecd2); border:2.5px solid #6d5136;
    position:relative; box-shadow:3px 4px 0 rgba(74,53,32,.35); }
  .guiche .grade { height:52px; position:relative; overflow:hidden;
    background:
      repeating-linear-gradient(90deg, #5d4126 0 7px, #2e2013 7px 10px, transparent 10px 34px),
      linear-gradient(#3a2a17,#241809);
    border-bottom:5px solid #6d5136; }
  .guiche .numero { position:absolute; top:6px; left:50%; transform:translateX(-50%);
    background:#f2c94c; color:#33240a; font-weight:700; font-size:21px;
    width:40px; height:40px; line-height:38px; text-align:center;
    border:2.5px solid #7a5c14; border-radius:50%; z-index:2;
    box-shadow:0 2px 5px rgba(0,0,0,.5); }
  .guiche .corpo { padding:13px 16px 15px; }
  .guiche h3 { margin:0 0 2px; font-family:"Courier New",monospace; font-size:16.5px;
    word-break:break-all; }
  .guiche .dlq { font-size:13px; color:#6b5836; font-style:italic; margin-bottom:10px; }
  .ficha { width:100%; border-collapse:collapse; font-size:13.5px;
    font-family:"Courier New",monospace; }
  .ficha td { padding:3.5px 2px; border-bottom:1px dotted #c9b586; }
  .ficha td:first-child { color:#6b5836; width:52%; }
  .ficha td:last-child { text-align:right; font-weight:700; }
  .medidor { height:13px; background:#e7d9b8; border:1.5px solid #8a6d3b;
    margin:12px 0 5px; position:relative; }
  .medidor i { display:block; height:100%; }
  .nota-linha { display:flex; justify-content:space-between; align-items:center;
    font-family:"Courier New",monospace; font-size:13px; }
  .carimbo { display:inline-block; padding:3px 11px 2px; font-weight:700;
    letter-spacing:.2em; font-size:13.5px; border:2.8px solid currentColor;
    border-radius:3px; transform:rotate(-4deg); text-transform:uppercase;
    opacity:.88; font-family:"Courier New",monospace;
    mask-image:radial-gradient(circle at 30% 40%, #000 88%, transparent 100%); }
  .carimbo.ENTREGUE { color:#2e6b34; } .carimbo.RETIDA { color:#b07d10; }
  .carimbo.DEVOLVIDA { color:#a4262c; }
  /* ---------- correspondência retida ---------- */
  .malote { display:flex; align-items:flex-end; gap:16px; margin-bottom:13px; }
  .saco { width:74px; height:82px; flex:0 0 auto; position:relative;
    background:radial-gradient(ellipse at 50% 78%, #a68b5b, #7d653d 72%);
    border-radius:46% 46% 42% 42%/58% 58% 34% 34%; border:2px solid #5d4a2c; }
  .saco::before { content:""; position:absolute; top:-13px; left:50%;
    transform:translateX(-50%); width:34px; height:20px; background:#8a7148;
    border:2px solid #5d4a2c; border-radius:6px 6px 2px 2px; }
  .saco::after { content:"MALOTE"; position:absolute; top:38px; left:0; right:0;
    text-align:center; font-size:10.5px; letter-spacing:.24em; color:#3c2f1c;
    font-family:"Courier New",monospace; font-weight:700; }
  .envelopes { display:grid; grid-template-columns:repeat(auto-fill,minmax(315px,1fr));
    gap:16px; }
  .envelope { background:linear-gradient(#fffdf4,#faf1d8); border:1.8px solid #b49b62;
    padding:15px 17px 13px; position:relative; overflow:hidden;
    box-shadow:2px 3px 0 rgba(74,53,32,.28); }
  .envelope::before { content:""; position:absolute; inset:0 0 auto 0; height:34px;
    background:linear-gradient(160deg, transparent 49.4%, #d9c48f 49.6%, transparent 50.4%),
               linear-gradient(-160deg, transparent 49.4%, #d9c48f 49.6%, transparent 50.4%);
    opacity:.75; pointer-events:none; }
  .envelope .selo { position:absolute; top:9px; right:10px; width:44px; height:52px;
    background:#27407c; color:#f6e7bd; text-align:center; font-size:9px;
    letter-spacing:.08em; padding-top:5px; font-family:"Courier New",monospace;
    border:2.5px dashed #f3e9d2; outline:1.5px solid #27407c; transform:rotate(2deg); }
  .envelope .selo b { display:block; font-size:16px; margin-top:2px; }
  .envelope .codigo { font-family:"Courier New",monospace; font-size:12px;
    letter-spacing:.18em; color:#8a6d3b; }
  .envelope h3 { margin:3px 52px 5px 0; font-size:17px; }
  .envelope .destino { font-family:"Courier New",monospace; font-size:13px;
    color:#27407c; margin-bottom:7px; word-break:break-all; }
  .envelope p { margin:0 0 6px; font-size:14px; line-height:1.45; }
  .envelope .evidencia { font-family:"Courier New",monospace; font-size:12.5px;
    background:#f3e9d2; border-left:3.5px solid #b49b62; padding:6px 9px;
    word-break:break-word; }
  .envelope .rodape { display:flex; justify-content:space-between; align-items:center;
    margin-top:10px; }
  .sev { font-family:"Courier New",monospace; font-size:11.5px; font-weight:700;
    letter-spacing:.16em; text-transform:uppercase; }
  .sev.alta { color:#a4262c; } .sev.media { color:#b07d10; } .sev.baixa { color:#5b7a4a; }
  .mini-carimbo { font-family:"Courier New",monospace; font-weight:700; font-size:11px;
    letter-spacing:.18em; border:2.2px solid currentColor; border-radius:3px;
    padding:2px 8px; transform:rotate(-5deg); text-transform:uppercase; opacity:.85; }
  .mini-carimbo.alta { color:#a4262c; } .mini-carimbo.media { color:#b07d10; }
  .mini-carimbo.baixa { color:#5b7a4a; }
  .vazio { font-style:italic; color:#6b5836; padding:16px; border:1.8px dashed #b49b62;
    text-align:center; background:#fdf8e7; }
  footer { margin:30px 26px 0; padding-top:13px; border-top:2.5px double #8a6d3b;
    font-size:13px; color:#6b5836; font-style:italic; text-align:center;
    line-height:1.55; }
  @media (max-width:640px){ .painel,.balcao,.secao,footer{margin-left:14px;margin-right:14px} }
</style>
</head>
<body>
<main class="agencia">
  <header class="letreiro">
    <svg class="brasao" viewBox="0 0 64 64" aria-hidden="true">
      <rect x="4" y="16" width="56" height="36" rx="3" fill="#f6e7bd"/>
      <path d="M4 19 L32 40 L60 19" fill="none" stroke="#27407c" stroke-width="3.5"/>
      <circle cx="50" cy="12" r="9" fill="#a4262c"/>
      <text x="50" y="16.5" text-anchor="middle" font-size="10" fill="#fff"
        font-family="Courier New" font-weight="bold">442</text>
    </svg>
    <h1>Agência ARA 442 · Fila</h1>
    <p class="slogan">Nenhuma mensagem fica sem destino</p>
    <span class="placa">auditoria local de filas · sem conectar em broker</span>
  </header>

  <section class="painel" aria-live="polite">
    <div><div class="rotulo">Senha</div><div class="senha" id="senha">A442</div></div>
    <div><div class="rotulo">Guichê chamado</div>
      <div class="guiche-chamado" id="chamado">—</div></div>
    <div class="resumo" id="resumo">carregando o malote do exemplo…</div>
  </section>

  <section class="balcao">
    <h2>Balcão de postagem — aponte a correspondência</h2>
    <div class="linha">
      <input type="text" id="caminho" placeholder="/caminho/local/para/configs-e-logs"
        aria-label="Caminho local de arquivo ou pasta">
      <button id="btn-scan">Carimbar e auditar</button>
      <button id="btn-demo" class="secundario">Exemplo da agência</button>
    </div>
    <textarea id="colado" aria-label="Configuração ou log colado"
      placeholder='…ou cole aqui uma configuração: {"filas":[{"nome":"pedidos","dlq":null,"ack":"automatico"}]}'></textarea>
    <p class="nota">Só arquivos locais são lidos (JSON, YAML simples, INI/.env,
      logs e código). Nada sai desta máquina e nenhum broker é contatado.</p>
  </section>

  <div id="erro" role="alert"></div>

  <section class="secao">
    <h2>Guichês numerados</h2>
    <p>Cada fila é um guichê: a ficha datilografada mostra DLQ, tentativas,
      backoff, ack e idempotência; o carimbo diz se a correspondência sai.</p>
    <div class="guiches" id="guiches"></div>
  </section>

  <section class="secao">
    <h2>Correspondência retida</h2>
    <div class="malote"><div class="saco" aria-hidden="true"></div>
      <p style="margin:0">Cada achado é um envelope retido no malote, com selo,
        evidência e a providência recomendada no verso.</p></div>
    <div class="envelopes" id="envelopes"></div>
  </section>

  <footer>ARA 442 Fila · roda só em 127.0.0.1:4420 · lê arquivos, nunca
    conecta em broker · heurística de configuração e log — confira a
    evidência de cada envelope antes de mudar produção.</footer>
</main>
<script>
"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "—").replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const simNao = v => v === true ? "sim" : v === false ? "não" : "não declarado";
const corNota = n => n >= 90 ? "#2e6b34" : n >= 60 ? "#b07d10" : "#a4262c";
let senhaAtual = 442;

function mostrarErro(msg){ const e=$("erro"); e.textContent=msg;
  e.style.display = msg ? "block" : "none"; }

function renderizar(rel){
  mostrarErro("");
  const r = rel.resumo;
  senhaAtual += 1;
  $("senha").textContent = "A" + senhaAtual;
  const pior = rel.filas.slice().sort((a,b)=>a.nota-b.nota)[0];
  $("chamado").textContent = pior
    ? "GUICHÊ " + (rel.filas.indexOf(pior)+1) + " · " + pior.nome : "—";
  $("resumo").textContent =
    r.filas + " filas · " + r.achados + " achados (alta " +
    r.por_severidade.alta + ", média " + r.por_severidade.media + ", baixa " +
    r.por_severidade.baixa + ") · nota média " +
    String(r.nota_media).replace(".",",") + " · " + r.sem_dlq + " sem DLQ · " +
    r.sem_backoff + " sem backoff · " + r.ack_automatico + " ack automático · " +
    r.sem_idempotencia + " sem idempotência · origem: " + rel.origem;
  $("guiches").innerHTML = rel.filas.length ? rel.filas.map((f,i) => `
    <article class="guiche">
      <div class="grade"><div class="numero">${i+1}</div></div>
      <div class="corpo">
        <h3>${esc(f.nome)}</h3>
        <div class="dlq">destino dos mortos: ${esc(f.dlq || "nenhum — sem DLQ")}</div>
        <table class="ficha">
          <tr><td>tentativas</td><td>${esc(f.max_tentativas ?? "sem limite declarado")}</td></tr>
          <tr><td>backoff</td><td>${esc(f.backoff_tipo || "nenhum")}${f.backoff_base_s!=null ? " · base "+f.backoff_base_s+"s" : ""}</td></tr>
          <tr><td>jitter</td><td>${simNao(f.jitter)}</td></tr>
          <tr><td>ack</td><td>${esc(f.ack || "não declarado")}</td></tr>
          <tr><td>idempotência</td><td>${simNao(f.idempotente)}${f.chave_idempotencia ? " · "+esc(f.chave_idempotencia) : ""}</td></tr>
          <tr><td>TTL</td><td>${f.ttl_s!=null ? f.ttl_s+"s" : "não declarado"}</td></tr>
          <tr><td>prefetch</td><td>${esc(f.prefetch ?? "não declarado")}</td></tr>
          <tr><td>achados</td><td>${esc(f.achados.join(", ") || "nenhum")}</td></tr>
        </table>
        <div class="medidor"><i style="width:${f.nota}%;background:${corNota(f.nota)}"></i></div>
        <div class="nota-linha"><span>nota ${f.nota}/100</span>
          <span class="carimbo ${f.carimbo}">${f.carimbo}</span></div>
      </div>
    </article>`).join("")
    : '<div class="vazio">Nenhum guichê aberto: nenhuma fila reconhecida no material postado.</div>';
  $("envelopes").innerHTML = rel.achados.length ? rel.achados.map(a => `
    <article class="envelope">
      <div class="selo">ARA<b>442</b>${esc(a.codigo)}</div>
      <div class="codigo">ENVELOPE ${esc(a.codigo)} · RETIDO NA AGÊNCIA</div>
      <h3>${esc(a.titulo)}</h3>
      <div class="destino">destinatário: ${esc(a.fila)}</div>
      <p class="evidencia">${esc(a.evidencia)}</p>
      <p>${esc(a.recomendacao)}</p>
      <div class="rodape"><span class="sev ${a.severidade}">severidade ${esc(a.severidade)}</span>
        <span class="mini-carimbo ${a.severidade}">retida</span></div>
    </article>`).join("")
    : '<div class="vazio">Malote vazio: nenhuma correspondência retida. Agência em ordem.</div>';
  if (rel.erros && rel.erros.length)
    mostrarErro("Arquivos com problema (ignorados): " + rel.erros.join(" · "));
}

async function pedir(url, opcoes){
  const resp = await fetch(url, opcoes);
  const dados = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(dados.erro || ("HTTP " + resp.status));
  return dados;
}
async function demo(){ try { renderizar(await pedir("/api/demo")); }
  catch(e){ mostrarErro(e.message); } }
async function scan(){
  const caminho = $("caminho").value.trim();
  const colado = $("colado").value.trim();
  const corpo = colado ? {conteudo: colado, nome: "colado.json"}
                       : {caminho};
  if (!colado && !caminho){ mostrarErro("Informe um caminho local ou cole uma configuração."); return; }
  try { renderizar(await pedir("/api/scan", {method:"POST",
    headers:{"Content-Type":"application/json"}, body:JSON.stringify(corpo)})); }
  catch(e){ mostrarErro(e.message); }
}
$("btn-demo").addEventListener("click", demo);
$("btn-scan").addEventListener("click", scan);
$("caminho").addEventListener("keydown", e => { if (e.key === "Enter") scan(); });
demo();
</script>
</body>
</html>
"""


class Manipulador(BaseHTTPRequestHandler):
    server_version = f"ARA442/{VERSAO}"

    def log_message(self, formato, *args):  # silêncio no terminal
        pass

    def _json(self, status, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _html(self, status, texto):
        corpo = texto.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        rota = urlparse(self.path).path
        if rota == "/":
            self._html(200, PAGINA)
        elif rota == "/api/demo":
            self._json(200, exemplo())
        elif rota == "/api/saude":
            self._json(200, {"ok": True, "servico": "ARA 442 Fila",
                             "versao": VERSAO, "porta": PORTA,
                             "broker": "nunca conecta"})
        elif rota == "/api/scan":
            self._json(405, {"erro": "use POST /api/scan"})
        else:
            self._json(404, {"erro": f"rota não encontrada: {rota}"})

    def do_POST(self):
        rota = urlparse(self.path).path
        if rota in ("/", "/api/demo", "/api/saude"):
            self._json(405, {"erro": f"{rota} só aceita GET"})
            return
        if rota != "/api/scan":
            self._json(404, {"erro": f"rota não encontrada: {rota}"})
            return
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            tamanho = 0
        if tamanho <= 0 or tamanho > 5_000_000:
            self._json(400, {"erro": "corpo JSON ausente ou grande demais"})
            return
        try:
            dados = json.loads(self.rfile.read(tamanho).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._json(400, {"erro": "JSON inválido no corpo"})
            return
        if not isinstance(dados, dict):
            self._json(400, {"erro": "corpo precisa ser um objeto JSON"})
            return
        try:
            if dados.get("conteudo"):
                nome = str(dados.get("nome") or "colado.json")
                rel = analisar_texto(str(dados["conteudo"]), nome)
            elif dados.get("caminho"):
                rel = escanear(str(dados["caminho"]))
            else:
                self._json(400, {"erro": "informe 'caminho' ou 'conteudo'"})
                return
        except FileNotFoundError as exc:
            self._json(400, {"erro": str(exc)})
            return
        except ValueError as exc:
            self._json(400, {"erro": f"conteúdo ilegível: {exc}"})
            return
        self._json(200, rel)

    def do_PUT(self):
        self._json(405, {"erro": "método não permitido"})

    do_DELETE = do_PUT
    do_PATCH = do_PUT


def servir(porta=PORTA):
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Manipulador)
    print(f"ARA 442 Fila — agência aberta em http://127.0.0.1:{porta} "
          "(Ctrl+C fecha o guichê)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0
