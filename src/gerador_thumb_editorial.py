from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PALAVRAS_FINAIS_PROIBIDAS = {
    "A", "O", "AS", "OS", "E", "DE", "DA", "DO", "DAS", "DOS",
    "EM", "NO", "NA", "POR", "PARA", "COM", "QUE", "SE", "UM", "UMA",
}

FONTES_SERIF = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "C:/Windows/Fonts/georgiab.ttf",
]
FONTES_SANS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def _carregar_fonte(caminhos: Iterable[str], tamanho: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for c in caminhos:
        p = Path(c)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), tamanho)
            except OSError:
                continue
    return ImageFont.load_default()


def sanitizar_texto_thumb_editorial(texto: str, fallback: str = "NÃO SE ANULE") -> str:
    """
    Garante 2 a 4 palavras de impacto emocional e IMPEDE cortes quebrados como 'POR QUE A'.
    """
    pontuacao = ".,;:!?" + chr(34) + chr(39)
    palavras = [p.strip(pontuacao) for p in texto.upper().split() if p.strip(pontuacao)]
    palavras = palavras[:4]
    while palavras and palavras[-1] in PALAVRAS_FINAIS_PROIBIDAS:
        palavras.pop()
    while len(palavras) > 1 and palavras[0] in {"POR", "QUE", "QUANDO", "COMO"} and len(palavras) <= 2:
        palavras.pop(0)
    if len(palavras) < 2:
        return fallback
    return " ".join(palavras[:3])


def _hex_para_rgb(hex_cor: str, padrao: tuple[int, int, int]) -> tuple[int, int, int]:
    limpo = hex_cor.lstrip("#")
    if len(limpo) != 6:
        return padrao
    try:
        return (int(limpo[0:2], 16), int(limpo[2:4], 16), int(limpo[4:6], 16))
    except ValueError:
        return padrao


def criar_fundo_editorial_vinho_padrao(destino: Path, largura: int = 1280, altura: int = 720) -> Path:
    """Fundo editorial vinho/dourado suave para testes ou quando não há frame base."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (largura, altura), (14, 8, 12, 255))
    draw = ImageDraw.Draw(img, "RGBA")
    draw.ellipse((int(largura * 0.42), -140, int(largura * 1.12), int(altura * 1.15)), fill=(122, 24, 48, 130))
    draw.ellipse((int(largura * 0.56), 90, int(largura * 0.98), int(altura * 0.90)), fill=(212, 175, 119, 65))
    img = img.filter(ImageFilter.GaussianBlur(radius=65))
    img.convert("RGB").save(destino, "JPEG", quality=93)
    return destino


def gerar_thumbnail_editorial_senhora(
    imagem_base: Path | None,
    destino_jpg: Path,
    texto_curto: str,
    subtitulo_discreto: str = "",
    selo: str = "SENHORA INTUIÇÃO",
    cor_destaque_hex: str = "#D4AF77",
    cor_vinho_hex: str = "#8E1F38",
) -> Path:
    """Gera thumbnail 1280x720 vinho/dourado fiel ao banner do canal Senhora Intuição."""
    destino_jpg.parent.mkdir(parents=True, exist_ok=True)
    tw, th = 1280, 720

    if imagem_base and imagem_base.exists():
        base = Image.open(imagem_base).convert("RGBA")
        ratio_src = base.width / max(base.height, 1)
        ratio_dst = tw / th
        if ratio_src > ratio_dst:
            nova_larg = int(base.height * ratio_dst)
            esq = (base.width - nova_larg) // 2
            base = base.crop((esq, 0, esq + nova_larg, base.height))
        else:
            nova_alt = int(base.width / ratio_dst)
            topo = (base.height - nova_alt) // 2
            base = base.crop((0, topo, base.width, topo + nova_alt))
        base = base.resize((tw, th), Image.Resampling.LANCZOS)
    else:
        tmp_bg = destino_jpg.with_suffix(".bg.jpg")
        criar_fundo_editorial_vinho_padrao(tmp_bg, tw, th)
        base = Image.open(tmp_bg).convert("RGBA")
        tmp_bg.unlink(missing_ok=True)

    cor_ouro = _hex_para_rgb(cor_destaque_hex, (212, 175, 119))
    cor_vinho = _hex_para_rgb(cor_vinho_hex, (142, 31, 56))

    # Gradiente escuro vinho-carvão à esquerda para leitura instantânea no celular
    overlay = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay, "RGBA")
    for x in range(int(tw * 0.78)):
        t = 1.0 - (x / (tw * 0.78))
        alpha = int(238 * (t ** 1.25))
        od.line([(x, 0), (x, th)], fill=(12, 7, 11, alpha))
    base = Image.alpha_composite(base, overlay)

    draw = ImageDraw.Draw(base, "RGBA")

    # Selo vinho + borda dourada
    f_selo = _carregar_fonte(FONTES_SANS, 22)
    sb = draw.textbbox((0, 0), selo.upper(), font=f_selo)
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    draw.rounded_rectangle(
        (64, 58, 64 + sw + 34, 58 + sh + 18),
        radius=8,
        fill=(*cor_vinho, 235),
        outline=(*cor_ouro, 220),
        width=2,
    )
    draw.text((81, 66), selo.upper(), font=f_selo, fill=(252, 245, 236, 255))

    # Manchete limpa (nunca corta em 'POR QUE A')
    texto_limpo = sanitizar_texto_thumb_editorial(texto_curto)
    palavras = texto_limpo.split()
    if len(palavras) == 3:
        linhas = [f"{palavras[0]} {palavras[1]}", palavras[2]]
    else:
        linhas = palavras

    f_titulo = _carregar_fonte(FONTES_SERIF, 102)
    y = 215 if len(linhas) == 2 else 270
    for idx, linha in enumerate(linhas):
        cor = (*cor_ouro, 255) if idx == len(linhas) - 1 else (250, 244, 238, 255)
        draw.text((66, y + 6), linha, font=f_titulo, fill=(0, 0, 0, 210))
        draw.text((64, y), linha, font=f_titulo, fill=cor)
        y += 118

    # Linha dourada editorial
    draw.rounded_rectangle((64, y + 14, 290, y + 22), radius=4, fill=(*cor_ouro, 255))

    if subtitulo_discreto.strip():
        f_sub = _carregar_fonte(FONTES_SANS, 26)
        draw.text((64, y + 44), subtitulo_discreto.strip()[:46], font=f_sub, fill=(225, 214, 204, 230))

    base.convert("RGB").save(destino_jpg, "JPEG", quality=93, optimize=True)
    return destino_jpg
