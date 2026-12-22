from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PALAVRAS_FINAIS_PROIBIDAS = {
    "A", "O", "AS", "OS", "E", "DE", "DA", "DO", "DAS", "DOS",
    "EM", "NO", "NA", "POR", "PARA", "COM", "QUE", "SE", "UM", "UMA",
}

FONTES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
FONTES_SERIF = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "C:/Windows/Fonts/georgiab.ttf",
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


def _hex_rgb(hex_cor: str, padrao: tuple[int, int, int]) -> tuple[int, int, int]:
    limpo = hex_cor.lstrip("#")
    if len(limpo) != 6:
        return padrao
    try:
        return (int(limpo[0:2], 16), int(limpo[2:4], 16), int(limpo[4:6], 16))
    except ValueError:
        return padrao


def sanitizar_texto_capa(texto: str, fallback: str = "A VERDADE REAL") -> str:
    """Impede capas cortadas como 'POR QUE A' e garante 2 a 3 palavras de alto impacto."""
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


def gerar_capa_universal_v4(
    imagem_base: Path | None,
    destino_jpg: Path,
    texto_capa: str,
    selo_canal: str,
    cor_destaque_hex: str = "#F5C451",
    cor_badge_hex: str = "#14532D",
    subtitulo: str = "",
    usar_serif: bool = False,
) -> Path:
    """Gera capa 1280x720 de alto CTR para qualquer um dos 7 canais da rede."""
    destino_jpg.parent.mkdir(parents=True, exist_ok=True)
    tw, th = 1280, 720
    cor_dest = _hex_rgb(cor_destaque_hex, (245, 196, 81))
    cor_badge = _hex_rgb(cor_badge_hex, (20, 83, 45))

    if imagem_base and imagem_base.exists():
        base = Image.open(imagem_base).convert("RGBA")
        ratio_src = base.width / max(base.height, 1)
        ratio_dst = tw / th
        if ratio_src > ratio_dst:
            nl = int(base.height * ratio_dst)
            esq = (base.width - nl) // 2
            base = base.crop((esq, 0, esq + nl, base.height))
        else:
            na = int(base.width / ratio_dst)
            topo = (base.height - na) // 2
            base = base.crop((0, topo, base.width, topo + na))
        base = base.resize((tw, th), Image.Resampling.LANCZOS)
    else:
        base = Image.new("RGBA", (tw, th), (10, 12, 16, 255))
        d_bg = ImageDraw.Draw(base, "RGBA")
        d_bg.ellipse((int(tw * 0.40), -120, int(tw * 1.12), int(th * 1.15)), fill=(*cor_badge, 155))
        d_bg.ellipse((int(tw * 0.58), 110, int(tw * 0.98), int(th * 0.88)), fill=(*cor_dest, 70))
        base = base.filter(ImageFilter.GaussianBlur(radius=62))

    # Vinheta lateral esquerda forte para destacar a manchete no celular
    overlay = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay, "RGBA")
    for x in range(int(tw * 0.78)):
        t = 1.0 - (x / (tw * 0.78))
        alpha = int(238 * (t ** 1.25))
        od.line([(x, 0), (x, th)], fill=(7, 9, 13, alpha))
    base = Image.alpha_composite(base, overlay)

    draw = ImageDraw.Draw(base, "RGBA")

    # Selo no topo esquerdo
    f_selo = _carregar_fonte(FONTES_BOLD, 22)
    sb = draw.textbbox((0, 0), selo_canal.upper(), font=f_selo)
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    draw.rounded_rectangle(
        (60, 56, 60 + sw + 34, 56 + sh + 18),
        radius=8,
        fill=(*cor_badge, 235),
        outline=(*cor_dest, 230),
        width=2,
    )
    draw.text((77, 64), selo_canal.upper(), font=f_selo, fill=(255, 255, 255, 255))

    # Manchete gigante sanitizada
    limpo = sanitizar_texto_capa(texto_capa)
    palavras = limpo.split()
    linhas = [f"{palavras[0]} {palavras[1]}", palavras[2]] if len(palavras) == 3 else palavras

    f_titulo = _carregar_fonte(FONTES_SERIF if usar_serif else FONTES_BOLD, 96)
    y = 215 if len(linhas) == 2 else 270
    for idx, linha in enumerate(linhas):
        cor = (*cor_dest, 255) if idx == len(linhas) - 1 else (255, 255, 255, 255)
        draw.text((64, y + 6), linha, font=f_titulo, fill=(0, 0, 0, 215))
        draw.text((60, y), linha, font=f_titulo, fill=cor)
        y += 112

    draw.rounded_rectangle((60, y + 14, 280, y + 23), radius=4, fill=(*cor_dest, 255))

    if subtitulo.strip():
        f_sub = _carregar_fonte(FONTES_BOLD, 26)
        draw.text((60, y + 44), subtitulo.strip()[:48], font=f_sub, fill=(230, 234, 242, 235))

    base.convert("RGB").save(destino_jpg, "JPEG", quality=93, optimize=True)
    return destino_jpg
