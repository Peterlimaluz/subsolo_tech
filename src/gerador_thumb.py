"""
Subsolo Tech v5 — Gerador de Thumbnail High-CTR (1280x720).

Visual Cyber-Editorial inspirado nos canais tech de maior CTR no Brasil:
- Frame limpo do B-roll em 16:9 com grade HUD sutil e contraste cinematográfico
- Gradiente lateral escuro para leitura instantânea no celular
- Selo superior em pílula ciano/amarelo + barra vertical neon
- Tipografia gigante (2-4 palavras) alternando Branco Puro + Amarelo Alerta (#FFD400) / Ciano (#00E5FF) com contorno preto grosso
"""

from __future__ import annotations

import os
import subprocess
import textwrap
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

FONT_CANDIDATOS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def _carregar_fonte(tamanho: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for caminho in FONT_CANDIDATOS:
        if os.path.exists(caminho):
            return ImageFont.truetype(caminho, tamanho)
    return ImageFont.load_default()


def _hex_para_rgb(
    cor_hex: str,
    padrao: tuple[int, int, int] = (0, 229, 255),
) -> tuple[int, int, int]:
    cor = (cor_hex or "").strip().lstrip("#")
    if len(cor) == 6:
        try:
            return (int(cor[0:2], 16), int(cor[2:4], 16), int(cor[4:6], 16))
        except ValueError:
            pass
    return padrao


def _extrair_frame_limpo(caminho_video: str, destino_jpg: str) -> bool:
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        "1.2",
        "-i",
        caminho_video,
        "-frames:v",
        "1",
        "-q:v",
        "2",
        destino_jpg,
    ]
    res = subprocess.run(cmd, capture_output=True)
    return res.returncode == 0 and os.path.exists(destino_jpg)


def _recortar_16_9(img: Image.Image, largura: int = 1280, altura: int = 720) -> Image.Image:
    w, h = img.size
    alvo_ratio = largura / altura
    atual_ratio = w / max(1, h)
    if atual_ratio > alvo_ratio:
        novo_w = int(h * alvo_ratio)
        x0 = (w - novo_w) // 2
        img = img.crop((x0, 0, x0 + novo_w, h))
    else:
        novo_h = int(w / alvo_ratio)
        y0 = (h - novo_h) // 2
        img = img.crop((0, y0, w, y0 + novo_h))
    return img.resize((largura, altura), Image.Resampling.LANCZOS)


def gerar_thumbnail_longo(
    caminho_clipe_base: str,
    texto_thumb: str,
    caminho_saida: str,
    cfg: dict[str, Any],
) -> str | None:
    tmp_frame = caminho_saida + ".frame.jpg"
    if not _extrair_frame_limpo(caminho_clipe_base, tmp_frame):
        return None

    try:
        W, H = 1280, 720
        base = Image.open(tmp_frame).convert("RGB")
        base = _recortar_16_9(base, W, H)
        base = ImageEnhance.Contrast(base).enhance(1.25)
        base = ImageEnhance.Color(base).enhance(1.15)
        base = ImageEnhance.Brightness(base).enhance(0.88)

        img = base.convert("RGBA")

        thumb_cfg = cfg.get("thumbnail", {})
        cor_ciano = _hex_para_rgb(str(thumb_cfg.get("cor_destaque", "#00E5FF")), (0, 229, 255))
        cor_alerta = _hex_para_rgb(str(thumb_cfg.get("cor_alerta", "#FFD400")), (255, 212, 0))
        selo = str(thumb_cfg.get("selo", "SUBSOLO TECH")).strip().upper() or "SUBSOLO TECH"

        # Gradiente escuro lateral esquerdo (garante leitura máxima no mobile)
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        for x in range(W):
            t = max(0.0, 1.0 - (x / (W * 0.88)))
            alpha = int(235 * (t ** 1.25))
            odraw.line([(x, 0), (x, H)], fill=(5, 11, 22, alpha))

        # Grade tech sutil no canto inferior direito
        for gx in range(740, W, 64):
            odraw.line([(gx, 0), (gx, H)], fill=(cor_ciano[0], cor_ciano[1], cor_ciano[2], 20), width=1)
        for gy in range(0, H, 64):
            odraw.line([(740, gy), (W, gy)], fill=(cor_ciano[0], cor_ciano[1], cor_ciano[2], 20), width=1)

        # Moldura cyber superior/inferior discreta
        odraw.rectangle([(0, 0), (W, 8)], fill=(cor_ciano[0], cor_ciano[1], cor_ciano[2], 220))
        odraw.rectangle([(0, H - 8), (W, H)], fill=(cor_alerta[0], cor_alerta[1], cor_alerta[2], 220))

        img = Image.alpha_composite(img, overlay)
        draw = ImageDraw.Draw(img)

        # Pílula de selo no topo esquerdo
        fonte_selo = _carregar_fonte(30)
        selo_bbox = draw.textbbox((0, 0), selo, font=fonte_selo)
        selo_w = (selo_bbox[2] - selo_bbox[0]) + 44
        selo_h = 52
        draw.rounded_rectangle(
            [(58, 56), (58 + selo_w, 56 + selo_h)],
            radius=12,
            fill=(cor_ciano[0], cor_ciano[1], cor_ciano[2], 245),
        )
        draw.text((80, 65), selo, font=fonte_selo, fill=(6, 12, 22, 255))

        # Quebra inteligente da manchete em 2 a 3 linhas de alto impacto
        manchete = " ".join((texto_thumb or "TECNOLOGIA REAL").upper().split())
        linhas = textwrap.wrap(manchete, width=11)[:3]
        if not linhas:
            linhas = ["SUBSOLO", "TECH"]

        # Ajusta fonte dinamicamente para caber em 780px de largura
        tam_fonte = 122 if len(linhas) <= 2 else 104
        fonte_titulo = _carregar_fonte(tam_fonte)
        while tam_fonte > 64:
            fonte_titulo = _carregar_fonte(tam_fonte)
            larg_max = max(
                draw.textbbox((0, 0), ln, font=fonte_titulo)[2]
                - draw.textbbox((0, 0), ln, font=fonte_titulo)[0]
                for ln in linhas
            )
            if larg_max <= 800:
                break
            tam_fonte -= 6

        altura_linha = int(tam_fonte * 1.16)
        bloco_h = altura_linha * len(linhas)
        y_inicio = max(165, (H - bloco_h) // 2 + 25)

        # Barra vertical neon ao lado do título
        draw.rounded_rectangle(
            [(58, y_inicio + 6), (72, y_inicio + bloco_h - 6)],
            radius=6,
            fill=(cor_alerta[0], cor_alerta[1], cor_alerta[2], 255),
        )

        # Desenha linhas com sombra + contorno preto grosso + cor alternada (Branco / Amarelo / Ciano)
        cores_linhas = [
            (255, 255, 255, 255),
            (cor_alerta[0], cor_alerta[1], cor_alerta[2], 255),
            (cor_ciano[0], cor_ciano[1], cor_ciano[2], 255),
        ]
        for idx, linha in enumerate(linhas):
            y = y_inicio + idx * altura_linha
            cor_txt = cores_linhas[idx % len(cores_linhas)]
            draw.text(
                (100 + 6, y + 6),
                linha,
                font=fonte_titulo,
                fill=(0, 0, 0, 210),
            )
            draw.text(
                (100, y),
                linha,
                font=fonte_titulo,
                fill=cor_txt,
                stroke_width=8,
                stroke_fill=(0, 0, 0, 255),
            )

        os.makedirs(os.path.dirname(caminho_saida) or ".", exist_ok=True)
        img.convert("RGB").save(caminho_saida, "JPEG", quality=94)
        return caminho_saida
    finally:
        if os.path.exists(tmp_frame):
            try:
                os.remove(tmp_frame)
            except OSError:
                pass
