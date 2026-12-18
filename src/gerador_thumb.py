import os
import subprocess
import textwrap
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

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
    padrao: tuple[int, int, int] = (255, 200, 40),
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
        "ffmpeg", "-y", "-ss", "1.5", "-i", caminho_video,
        "-frames:v", "1", "-q:v", "2", destino_jpg,
    ]
    res = subprocess.run(cmd, capture_output=True)
    return res.returncode == 0 and os.path.exists(destino_jpg)


def gerar_thumbnail_longo(
    caminho_clipe_base: str,
    texto_thumb: str,
    caminho_saida: str,
    cfg: dict,
) -> str | None:
    """
    Gera thumbnail 1280x720 de alto contraste para vídeos longos:
    - Frame limpo (sem legenda) do primeiro clipe em 16:9
    - Escurecimento cinematográfico com gradiente lateral
    - Texto curto (2-4 palavras) em caixa alta com contorno forte e barra de destaque
    """
    tmp_frame = caminho_saida + ".frame.jpg"
    if not _extrair_frame_limpo(caminho_clipe_base, tmp_frame):
        return None

    try:
        img = Image.open(tmp_frame).convert("RGB")
        # Crop central exato para 16:9 (1280x720)
        alvo_w, alvo_h = 1280, 720
        ratio_src = img.width / img.height
        ratio_dst = alvo_w / alvo_h
        if ratio_src > ratio_dst:
            novo_w = int(img.height * ratio_dst)
            x0 = (img.width - novo_w) // 2
            img = img.crop((x0, 0, x0 + novo_w, img.height))
        else:
            novo_h = int(img.width / ratio_dst)
            y0 = (img.height - novo_h) // 2
            img = img.crop((0, y0, img.width, y0 + novo_h))

        img = img.resize((alvo_w, alvo_h), Image.Resampling.LANCZOS)
        img = ImageEnhance.Contrast(img).enhance(1.18)
        img = ImageEnhance.Brightness(img).enhance(0.72)

        # Gradiente escuro na metade esquerda/inferior para leitura instantânea no celular
        overlay = Image.new("RGBA", (alvo_w, alvo_h), (0, 0, 0, 0))
        draw_ov = ImageDraw.Draw(overlay)
        for y in range(alvo_h):
            alpha = int(165 * (y / alvo_h) ** 1.35) + 45
            draw_ov.line([(0, y), (alvo_w, y)], fill=(0, 0, 0, min(alpha, 215)))

        img = Image.alpha_composite(img.convert("RGBA"), overlay)
        draw = ImageDraw.Draw(img)

        thumb_cfg = cfg.get("thumbnail", {})
        cor_destaque = _hex_para_rgb(thumb_cfg.get("cor_destaque", "#FFD23F"))
        selo = thumb_cfg.get("selo", cfg["canal"]["nome"]).upper()

        # Quebra o texto em no máximo 2 linhas grandes
        frase = (texto_thumb or "").strip().upper()
        linhas = textwrap.wrap(frase, width=14)[:2] or [cfg["canal"]["nome"].upper()]

        fonte_grande = _carregar_fonte(118 if len(linhas) == 1 else 104)
        fonte_selo = _carregar_fonte(34)

        # Barra superior discreta com o selo do canal
        bbox_selo = draw.textbbox((0, 0), selo, font=fonte_selo)
        sw = bbox_selo[2] - bbox_selo[0]
        sh = bbox_selo[3] - bbox_selo[1]
        pad_x, pad_y = 22, 12
        draw.rounded_rectangle(
            [70, 62, 70 + sw + pad_x * 2, 62 + sh + pad_y * 2],
            radius=10,
            fill=(*cor_destaque, 240),
        )
        draw.text((70 + pad_x, 62 + pad_y - 2), selo, font=fonte_selo, fill=(15, 15, 15, 255))

        # Texto principal centralizado verticalmente na parte inferior
        y_cursor = 340 if len(linhas) == 2 else 410
        for idx, linha in enumerate(linhas):
            cor_txt = (255, 255, 255, 255) if idx == 0 else (*cor_destaque, 255)
            # Sombra projetada + contorno espesso
            draw.text((78, y_cursor + 8), linha, font=fonte_grande, fill=(0, 0, 0, 220))
            draw.text(
                (70, y_cursor),
                linha,
                font=fonte_grande,
                fill=cor_txt,
                stroke_width=8,
                stroke_fill=(0, 0, 0, 255),
            )
            y_cursor += 126

        # Barra de acento na base esquerda
        draw.rectangle([70, 648, 390, 660], fill=(*cor_destaque, 255))

        os.makedirs(os.path.dirname(caminho_saida) or ".", exist_ok=True)
        img.convert("RGB").save(caminho_saida, "JPEG", quality=90, optimize=True)
        return caminho_saida
    except Exception as e:
        print(f"    [AVISO] Não foi possível gerar thumbnail automática: {e}")
        return None
    finally:
        if os.path.exists(tmp_frame):
            try:
                os.remove(tmp_frame)
            except OSError:
                pass
