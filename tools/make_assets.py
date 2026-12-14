#!/usr/bin/env python3
"""Gera assets/print.png e assets/demo.gif (820x460) com PIL.

Desenha a agência de correios antiga: letreiro azul, painel de chamada
com senha, guichês numerados com grade, balcão de madeira, envelopes,
saco de malote e o carimbo RETIDA caindo sobre o envelope.
Uso: python3 tools/make_assets.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
FONTES = "/usr/share/fonts/truetype/dejavu"
W, H = 820, 460

CREME = (243, 233, 210)
PAPEL = (253, 248, 231)
AZUL = (33, 53, 107)
AZUL_ESCURO = (24, 40, 84)
OURO = (201, 169, 78)
AMARELO = (242, 201, 76)
MADEIRA = (109, 81, 54)
MADEIRA_ESCURA = (62, 42, 24)
TINTA = (43, 33, 24)
VERMELHO = (164, 38, 44)
VERDE = (46, 107, 52)
AMBAR = (255, 182, 61)


def fonte(nome, tamanho):
    return ImageFont.truetype(f"{FONTES}/{nome}", tamanho)


SERIF_B = lambda t: fonte("DejaVuSerif-Bold.ttf", t)      # noqa: E731
SERIF = lambda t: fonte("DejaVuSerif.ttf", t)             # noqa: E731
MONO_B = lambda t: fonte("DejaVuSansMono-Bold.ttf", t)    # noqa: E731
MONO = lambda t: fonte("DejaVuSansMono.ttf", t)           # noqa: E731


def envelope(d, x, y, w, h, selo="442", destino="pagamentos.webhook"):
    d.rectangle([x, y, x + w, y + h], fill=PAPEL, outline=(180, 155, 98),
                width=2)
    d.line([x, y, x + w // 2, y + h // 2], fill=(217, 196, 143), width=2)
    d.line([x + w, y, x + w // 2, y + h // 2], fill=(217, 196, 143), width=2)
    # selo picotado
    sx, sy = x + w - 52, y + 8
    d.rectangle([sx, sy, sx + 42, sy + 50], fill=AZUL)
    for px in range(sx, sx + 43, 7):
        d.ellipse([px - 2, sy - 3, px + 3, sy + 2], fill=CREME)
        d.ellipse([px - 2, sy + 48, px + 3, sy + 53], fill=CREME)
    d.text((sx + 21, sy + 8), "ARA", font=MONO(10), fill=CREME, anchor="ma")
    d.text((sx + 21, sy + 22), selo, font=MONO_B(17), fill=AMARELO,
           anchor="ma")
    d.text((x + 14, y + h - 42), destino, font=MONO(13), fill=AZUL)
    d.line([x + 14, y + h - 18, x + w - 70, y + h - 18],
           fill=(201, 181, 134), width=2)


def carimbo(base, x, y, texto, cor, angulo=-8, escala=1.0):
    w, h = int(190 * escala), int(54 * escala)
    camada = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    d.rounded_rectangle([6, 6, w + 9, h + 9], radius=7,
                        outline=cor + (225,), width=5)
    d.text(((w + 16) / 2, (h + 16) / 2), texto,
           font=MONO_B(int(27 * escala)), fill=cor + (225,), anchor="mm")
    camada = camada.rotate(angulo, expand=True, resample=Image.BICUBIC)
    base.paste(camada, (x, y), camada)


def guiche(d, x, y, numero, nome, nota, cor):
    w, h = 228, 178
    d.rectangle([x, y, x + w, y + h], fill=PAPEL, outline=MADEIRA, width=3)
    d.rectangle([x, y, x + w, y + 56], fill=(36, 24, 9))
    for bx in range(x + 12, x + w - 8, 30):
        d.rectangle([bx, y + 4, bx + 7, y + 52], fill=MADEIRA)
    d.ellipse([x + w // 2 - 21, y + 7, x + w // 2 + 21, y + 49],
              fill=AMARELO, outline=(122, 92, 20), width=3)
    d.text((x + w // 2, y + 28), str(numero), font=SERIF_B(24),
           fill=(51, 36, 10), anchor="mm")
    d.rectangle([x, y + 56, x + w, y + 62], fill=MADEIRA)
    d.text((x + 14, y + 72), nome, font=MONO_B(14.5), fill=TINTA)
    d.rectangle([x + 14, y + 112, x + w - 14, y + 126],
                fill=(231, 217, 184), outline=(138, 109, 59), width=2)
    d.rectangle([x + 14, y + 112, x + 14 + (w - 28) * nota / 100, y + 126],
                fill=cor)
    d.text((x + 14, y + 136), f"nota {nota}/100", font=MONO(13), fill=TINTA)


def quadro(passo):
    """passo 0..11: senha avança, envelope desliza, carimbo cai."""
    img = Image.new("RGB", (W, H), CREME)
    d = ImageDraw.Draw(img)
    # parede e moldura
    for x in range(0, W, 92):
        d.line([x, 0, x, H], fill=(233, 220, 188), width=2)
    d.rectangle([8, 8, W - 9, H - 9], outline=MADEIRA_ESCURA, width=4)
    d.rectangle([16, 16, W - 17, H - 17], outline=(180, 155, 98), width=1)
    # letreiro
    d.rectangle([16, 16, W - 17, 96], fill=AZUL)
    d.rectangle([16, 92, W - 17, 96], fill=OURO)
    envelope(d, 42, 30, 86, 52, destino="")
    d.text((W // 2 + 30, 34), "AGÊNCIA ARA 442 · FILA", font=SERIF_B(31),
           fill=(246, 231, 189), anchor="ma")
    d.text((W // 2 + 30, 70), "Nenhuma mensagem fica sem destino",
           font=SERIF(16), fill=(232, 212, 154), anchor="ma")
    # painel de chamada
    d.rectangle([36, 112, 470, 176], fill=(25, 21, 18),
                outline=MADEIRA_ESCURA, width=5)
    d.text((56, 120), "SENHA", font=MONO(11), fill=(201, 138, 45))
    senha = 442 + min(passo, 3)
    d.text((56, 134), f"A{senha}", font=MONO_B(34), fill=AMBAR)
    d.text((218, 120), "GUICHÊ CHAMADO", font=MONO(11), fill=(201, 138, 45))
    d.text((218, 136), "4 · pagamentos", font=MONO_B(23), fill=AMBAR)
    # senha de papel
    sx = 512
    d.rectangle([sx, 112, sx + 118, 176], fill=(255, 252, 240),
                outline=(180, 155, 98), width=2)
    for px in range(sx + 4, sx + 116, 10):
        d.ellipse([px, 108, px + 6, 116], fill=CREME)
    d.text((sx + 59, 122), "SENHA", font=MONO(11), fill=(107, 88, 54),
           anchor="ma")
    d.text((sx + 59, 138), f"A{senha}", font=MONO_B(27), fill=TINTA,
           anchor="ma")
    # saco de malote
    mx, my = 678, 118
    d.ellipse([mx, my + 18, mx + 104, my + 86], fill=(141, 116, 76),
              outline=(93, 74, 44), width=3)
    d.rectangle([mx + 32, my, mx + 72, my + 26], fill=(138, 113, 72),
                outline=(93, 74, 44), width=3)
    d.text((mx + 52, my + 52), "MALOTE", font=MONO_B(13),
           fill=(60, 47, 28), anchor="mm")
    # guichês
    guiche(d, 36, 192, 5, "pedidos.criados", 100, VERDE)
    guiche(d, 282, 192, 3, "notificacoes.push", 63, (176, 125, 16))
    # envelope retido deslizando para o terceiro guichê
    deslize = min(max(passo - 2, 0), 5) / 5
    ex = int(528 + 0 * deslize)
    guiche(d, ex, 192, 4, "pagamentos.webhook", 0, VERMELHO)
    env_x = int(36 + deslize * 492)
    envelope(d, env_x, 374, 252, 60)
    if passo >= 8:
        queda = min((passo - 7) / 2, 1)
        carimbo(img, 562, int(356 + queda * 24), "DEVOLVIDA", VERMELHO,
                escala=0.55 + 0.17 * queda)
        d = ImageDraw.Draw(img)
    if passo >= 10:
        carimbo(img, 118, 324, "ENTREGUE", VERDE, angulo=-6, escala=0.66)
        d = ImageDraw.Draw(img)
    # balcão
    d.rectangle([16, 436, W - 17, H - 9], fill=MADEIRA)
    d.line([16, 436, W - 17, 436], fill=(160, 122, 76), width=3)
    d.text((W // 2, 438), "6 filas · 18 achados · nota média 59,0 · "
           "2 sem DLQ · 2 sem backoff", font=MONO(12.5),
           fill=(247, 236, 210), anchor="ma")
    return img


def main():
    assets = RAIZ / "assets"
    assets.mkdir(exist_ok=True)
    quadro(11).save(assets / "print.png")
    quadros = [quadro(p) for p in range(12)]
    quadros += [quadro(11)] * 4
    quadros[0].save(assets / "demo.gif", save_all=True,
                    append_images=quadros[1:], duration=420, loop=0,
                    optimize=True)
    print("assets/print.png e assets/demo.gif gravados (820x460)")


if __name__ == "__main__":
    main()
