"""Gráfico SVG determinístico do ARA 442 Fila (gerado pelo código)."""

from xml.sax.saxutils import escape

from fila import exemplo

CORES = {"ENTREGUE": "#2e6b34", "RETIDA": "#b07d10", "DEVOLVIDA": "#a4262c"}


def gerar_svg(rel=None):
    rel = rel or exemplo()
    filas = sorted(rel["filas"], key=lambda f: (-f["nota"], f["nome"]))
    largura, altura = 820, 460
    esquerda, direita, topo, base = 210, 760, 92, 392
    passo = (base - topo) / max(len(filas), 1)
    partes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" '
        f'height="{altura}" viewBox="0 0 {largura} {altura}" '
        f'font-family="Georgia, \'Times New Roman\', serif">',
        f'<rect width="{largura}" height="{altura}" fill="#f3e9d2"/>',
        f'<rect x="14" y="14" width="{largura - 28}" height="{altura - 28}" '
        'fill="none" stroke="#8a6d3b" stroke-width="2"/>',
        f'<rect x="22" y="22" width="{largura - 44}" height="{altura - 44}" '
        'fill="none" stroke="#8a6d3b" stroke-width="0.7"/>',
        '<text x="410" y="52" text-anchor="middle" font-size="25" '
        'font-weight="bold" fill="#21356b" letter-spacing="2">'
        'AGÊNCIA ARA 442 — FILA</text>',
        '<text x="410" y="74" text-anchor="middle" font-size="13.5" '
        'fill="#5b4a2a" font-style="italic">nota de cada guichê no '
        'exemplo embutido · carimbo conforme a nota</text>',
    ]
    for nota in (0, 25, 50, 75, 100):
        x = esquerda + (direita - esquerda) * nota / 100
        partes.append(
            f'<line x1="{x:.1f}" y1="{topo - 6}" x2="{x:.1f}" y2="{base}" '
            'stroke="#c9b586" stroke-width="0.8" stroke-dasharray="3 4"/>')
        partes.append(
            f'<text x="{x:.1f}" y="{base + 20}" text-anchor="middle" '
            f'font-size="11.5" fill="#5b4a2a">{nota}</text>')
    for i, fila in enumerate(filas):
        y = topo + i * passo + passo * 0.18
        h = passo * 0.56
        w = max(3.0, (direita - esquerda) * fila["nota"] / 100)
        cor = CORES[fila["carimbo"]]
        partes.append(
            f'<text x="{esquerda - 12}" y="{y + h / 2 + 4:.1f}" '
            f'text-anchor="end" font-size="13" fill="#2b2118" '
            f'font-family="\'Courier New\', monospace">'
            f'{escape(fila["nome"])}</text>')
        partes.append(
            f'<rect x="{esquerda}" y="{y:.1f}" width="{direita - esquerda}" '
            f'height="{h:.1f}" fill="#e7d9b8" stroke="#b49b62"/>')
        partes.append(
            f'<rect x="{esquerda}" y="{y:.1f}" width="{w:.1f}" '
            f'height="{h:.1f}" fill="{cor}"/>')
        # picote de selo na ponta da barra
        partes.append(
            f'<circle cx="{esquerda + w:.1f}" cy="{y + h / 2:.1f}" r="4" '
            f'fill="#f3e9d2" stroke="{cor}" stroke-width="1.4"/>')
        partes.append(
            f'<text x="{min(esquerda + w + 12, direita - 118):.1f}" '
            f'y="{y + h / 2 + 4:.1f}" font-size="12.5" font-weight="bold" '
            f'fill="{cor}" letter-spacing="1">{fila["nota"]} · '
            f'{fila["carimbo"]}</text>')
    r = rel["resumo"]
    partes.append(
        f'<text x="410" y="{altura - 26}" text-anchor="middle" '
        f'font-size="12.5" fill="#5b4a2a">{r["filas"]} filas · '
        f'{r["achados"]} achados · nota média '
        f'{str(r["nota_media"]).replace(".", ",")} · '
        f'{r["sem_dlq"]} sem DLQ · gerado por ./bin/ara442 grafico</text>')
    partes.append("</svg>")
    return "\n".join(partes) + "\n"
