"""
Recriador de Shorts Limpos (Zero Content ID) — Exclusivo para SENHORA INTUIÇÃO.

Fluxo:
1. Recebe o vídeo baixado do TikTok da @senhoraintuicao (usado APENAS para leitura visual).
2. Extrai 3 frames (20%, 50%, 80%) e usa Gemini Vision para ler EXATAMENTE a frase/reflexão
   que está na tela (com fallback para a legenda do TikTok).
3. DESCARTE TOTAL do vídeo e do áudio comercial do TikTok (0% de risco de Conteúdo Reivindicado).
4. Reconstrói um Short 100% novo e autoral (1080x1920):
   - Fundo visual limpo (Supabase bucket `senhora_intuicao` -> fallback Pexels/Pixabay -> fallback editorial).
   - Tipografia serif editorial vinho/dourado com a frase exata da Senhora Intuição.
   - Áudio 100% livre de direitos: voz suave `pt-BR-FranciscaNeural` (opcional) + trilha livre de `assets/musicas/`.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import random
import re
import subprocess
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont

GEMINI_MODELOS_VISION = (
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-2.0-flash",
)


def _obter_duracao(caminho: Path) -> float:
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(caminho),
            ],
            capture_output=True, text=True, check=True,
        )
        return max(0.0, float((res.stdout or "").strip() or 0.0))
    except Exception:
        return 0.0


def _extrair_frames_tiktok(video_path: Path, pasta_frames: Path) -> list[Path]:
    pasta_frames.mkdir(parents=True, exist_ok=True)
    dur = _obter_duracao(video_path) or 12.0
    pontos = [max(0.5, dur * 0.2), max(1.0, dur * 0.5), max(1.5, dur * 0.8)]
    frames: list[Path] = []
    for idx, ts in enumerate(pontos, start=1):
        dest = pasta_frames / f"tiktok_frame_{idx}.jpg"
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-ss", f"{ts:.2f}",
                    "-i", str(video_path),
                    "-vframes", "1", "-q:v", "3",
                    str(dest),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if dest.exists() and dest.stat().st_size > 2000:
                frames.append(dest)
        except Exception:
            continue
    return frames


def extrair_frases_tiktok_vision(
    video_tiktok_path: str | Path,
    legenda_tiktok: str = "",
    pasta_temp: str | Path = "temp/recriador_limpo",
) -> dict[str, Any]:
    """
    Lê os frames reais do vídeo do TikTok via Gemini Vision e retorna:
    - frase_principal: texto exato que aparece no vídeo (para ir na tela e na narração)
    - titulo: título fiel e chamativo para o YouTube Shorts (<= 68 chars)
    - descricao: descrição acolhedora com hashtags do nicho
    - categoria_visual: pasta sugerida do Supabase (`01_solitude_reflection` .. `05_minimalist_luxury`)
    """
    pasta = Path(pasta_temp)
    frames = _extrair_frames_tiktok(Path(video_tiktok_path), pasta / "frames")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if api_key and frames:
        parts: list[dict[str, Any]] = [
            {
                "text": (
                    "Você está analisando frames de um vídeo do perfil feminino 'Senhora Intuição'.\n"
                    f"Legenda original do post (se houver): {legenda_tiktok[:300]}\n\n"
                    "TAREFA:\n"
                    "1. Transcreva EXATAMENTE a frase/texto principal que aparece escrito na tela (corrija apenas erros óbvios de OCR, sem inventar outra história).\n"
                    "2. Crie um título fiel e chamativo para YouTube Shorts (máximo 65 caracteres, sem aspas).\n"
                    "3. Crie uma descrição curta (2 frases acolhedoras para público feminino + 4 hashtags: #shorts #senhoraintuicao #autocuidado #maturidadeemocional).\n"
                    "4. Escolha a categoria visual mais adequada entre: "
                    "'01_solitude_reflection', '02_wine_evening', '03_nature_calm', '04_city_night_aesthetic', '05_minimalist_luxury'.\n\n"
                    "Responda APENAS com JSON válido:\n"
                    '{"frase_principal": "...", "titulo": "...", "descricao": "...", "categoria_visual": "01_solitude_reflection"}'
                )
            }
        ]
        for fr in frames[:3]:
            b64 = base64.b64encode(fr.read_bytes()).decode("ascii")
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

        for modelo in GEMINI_MODELOS_VISION:
            try:
                resp = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                    params={"key": api_key},
                    json={
                        "contents": [{"parts": parts}],
                        "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"},
                    },
                    timeout=45,
                )
                if resp.status_code != 200:
                    continue
                raw = str(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
                parsed = json.loads(limpo)
                if isinstance(parsed, dict) and str(parsed.get("frase_principal", "")).strip():
                    return {
                        "frase_principal": str(parsed["frase_principal"]).strip(),
                        "titulo": str(parsed.get("titulo", "")).strip()[:68] or "A Intuição Nunca Erra #Shorts",
                        "descricao": str(parsed.get("descricao", "")).strip(),
                        "categoria_visual": str(parsed.get("categoria_visual", "01_solitude_reflection")).strip(),
                    }
            except Exception:
                continue

    # Fallback limpo usando a legenda original do TikTok (sem hashtags)
    frase_fb = re.sub(r"#\w+", "", legenda_tiktok or "").strip()
    if len(frase_fb) < 12:
        frase_fb = "Quando uma mulher aprende a ouvir a própria intuição, ela para de aceitar menos do que merece."
    titulo_fb = (frase_fb[:58].rstrip(".,;: ") + " #Shorts") if len(frase_fb) > 58 else f"{frase_fb} #Shorts"
    return {
        "frase_principal": frase_fb,
        "titulo": titulo_fb,
        "descricao": f"{frase_fb}\n\n#shorts #senhoraintuicao #autocuidado #maturidadeemocional",
        "categoria_visual": "01_solitude_reflection",
    }


def _carregar_fonte_serif(tamanho: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for fpath in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if os.path.exists(fpath):
            return ImageFont.truetype(fpath, tamanho)
    return ImageFont.load_default()


def _quebrar_texto(draw: ImageDraw.ImageDraw, texto: str, fonte: Any, max_w: int) -> list[str]:
    palavras = (texto or "").split()
    linhas: list[str] = []
    atual = ""
    for p in palavras:
        teste = f"{atual} {p}".strip()
        if draw.textbbox((0, 0), teste, font=fonte)[2] <= max_w:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas or [""]


def renderizar_overlay_editorial_frase(
    frase: str,
    destino_png: Path,
    largura: int = 1080,
    altura: int = 1920,
) -> Path:
    """Cria overlay PNG transparente 1080x1920 com tipografia serif editorial vinho/dourado."""
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    tam_fonte = 56 if len(frase) <= 110 else (48 if len(frase) <= 180 else 42)
    fonte = _carregar_fonte_serif(tam_fonte)
    fonte_assinatura = _carregar_fonte_serif(30)

    max_w = int(largura * 0.80)
    linhas = _quebrar_texto(draw, frase.strip(), fonte, max_w)[:8]
    espaco_linha = int(tam_fonte * 1.38)
    bloco_h = len(linhas) * espaco_linha

    # Cartão translúcido editorial centralizado (legível sobre qualquer vídeo de fundo)
    pad_x, pad_y = 54, 56
    box_w = max_w + pad_x * 2
    box_h = bloco_h + pad_y * 2 + 54
    x0 = (largura - box_w) // 2
    y0 = (altura - box_h) // 2 - 40
    draw.rounded_rectangle(
        [x0, y0, x0 + box_w, y0 + box_h],
        radius=28,
        fill=(18, 9, 14, 165),
        outline=(212, 175, 55, 210),
        width=3,
    )

    # Filete dourado superior
    cx = largura // 2
    draw.rectangle([cx - 90, y0 + 26, cx + 90, y0 + 30], fill=(212, 175, 55, 235))

    y = y0 + pad_y
    for ln in linhas:
        bb = draw.textbbox((0, 0), ln, font=fonte)
        tw = bb[2] - bb[0]
        tx = (largura - tw) // 2
        draw.text((tx + 2, y + 3), ln, font=fonte, fill=(0, 0, 0, 210))
        draw.text((tx, y), ln, font=fonte, fill=(250, 245, 240, 255))
        y += espaco_linha

    # Assinatura discreta da marca
    assinatura = "SENHORA INTUIÇÃO"
    bb_a = draw.textbbox((0, 0), assinatura, font=fonte_assinatura)
    draw.text(
        ((largura - (bb_a[2] - bb_a[0])) // 2, y0 + box_h - 52),
        assinatura,
        font=fonte_assinatura,
        fill=(212, 175, 55, 235),
    )

    destino_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(destino_png), "PNG")
    return destino_png


def _gerar_voz_francisca(texto: str, destino_mp3: Path) -> Path | None:
    try:
        import edge_tts

        async def _run() -> None:
            com = edge_tts.Communicate(
                text=texto,
                voice="pt-BR-FranciscaNeural",
                rate="-6%",
                pitch="-2Hz",
            )
            await com.save(str(destino_mp3))

        asyncio.run(_run())
        return destino_mp3 if destino_mp3.exists() and destino_mp3.stat().st_size > 1000 else None
    except Exception as exc:
        print(f"    [AVISO] Narração edge-tts indisponível ({exc}); seguindo só com trilha livre.")
        return None


def _escolher_trilha_livre(pasta_musicas: Path) -> Path | None:
    if not pasta_musicas.is_dir():
        return None
    arquivos = [
        p for p in pasta_musicas.iterdir()
        if p.is_file() and p.suffix.lower() in (".mp3", ".wav", ".m4a", ".aac")
    ]
    return random.choice(arquivos) if arquivos else None


def _selecionar_video_fundo_limpo(
    cfg: dict[str, Any],
    pasta_temp: Path,
    categoria_visual: str = "01_solitude_reflection",
) -> Path | None:
    """
    Busca fundo 100% livre de reivindicação:
    1) Bucket Supabase `senhora_intuicao` (via src.capturador_supabase)
    2) Pexels/Pixabay limpo (via src.capturador_midia)
    """
    try:
        from src.capturador_supabase import selecionar_e_baixar_clipes_episodio

        clipes_sb = selecionar_e_baixar_clipes_episodio(
            sequencia_humores=[categoria_visual],
            pasta_destino=str(pasta_temp / "supabase_bg"),
        )
        if isinstance(clipes_sb, list) and clipes_sb:
            primeiro = clipes_sb[0]
            cam = primeiro.get("caminho_local") if isinstance(primeiro, dict) else str(primeiro)
            if cam and Path(str(cam)).exists():
                return Path(str(cam))
    except Exception:
        pass

    try:
        from src.capturador_midia import capturar_clipes

        clipes = capturar_clipes(cfg, formato="shorts", qtd_desejada=1)
        if isinstance(clipes, list) and clipes:
            primeiro = clipes[0]
            if isinstance(primeiro, dict) and primeiro.get("caminho_local"):
                p = Path(str(primeiro["caminho_local"]))
                if p.exists():
                    return p
    except Exception:
        pass

    return None


def _gerar_fundo_editorial_fallback(destino_mp4: Path, duracao: float) -> Path:
    """Fallback visual editorial vinho/noir caso Supabase e Pexels estejam offline."""
    img = Image.new("RGB", (1080, 1920), (24, 10, 18))
    draw = ImageDraw.Draw(img)
    for y in range(1920):
        r = int(28 + 18 * (y / 1920))
        g = int(10 + 6 * (y / 1920))
        b = int(18 + 14 * (y / 1920))
        draw.line([(0, y), (1080, y)], fill=(r, g, b))
    png = destino_mp4.with_suffix(".png")
    img.save(str(png), "PNG")
    subprocess.run(
        [
            "ffmpeg", "-y", "-loop", "1", "-i", str(png),
            "-t", f"{duracao:.2f}",
            "-vf", "fps=30,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            str(destino_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return destino_mp4


def recriar_short_limpo_de_tiktok(
    video_tiktok_path: str | Path,
    caminho_saida_mp4: str | Path,
    cfg: dict[str, Any],
    legenda_tiktok: str = "",
    narrar_frase: bool = True,
    video_fundo_override: str | Path | None = None,
) -> dict[str, Any]:
    """
    Função principal para plugar no `main.py` da Senhora Intuição:
    - Lê a frase do vídeo do TikTok via Gemini Vision.
    - Descarta 100% do vídeo e áudio originais do TikTok.
    - Monta um Short 100% novo (1080x1920) com fundo limpo + frase editorial + áudio livre de Content ID.
    """
    pasta_temp = Path("temp") / "recriador_limpo"
    pasta_temp.mkdir(parents=True, exist_ok=True)
    saida = Path(caminho_saida_mp4)
    saida.parent.mkdir(parents=True, exist_ok=True)

    meta = extrair_frases_tiktok_vision(video_tiktok_path, legenda_tiktok=legenda_tiktok, pasta_temp=pasta_temp)
    frase = str(meta["frase_principal"])

    # 1. Áudio 100% livre de direitos (voz Francisca + trilha livre local)
    voz_path = _gerar_voz_francisca(frase, pasta_temp / "voz_francisca.mp3") if narrar_frase else None
    dur_voz = _obter_duracao(voz_path) if voz_path else 0.0
    min_short = float(cfg.get("tiktok_oficial", {}).get("duracao_min_recriado_seg", 18.0))
    duracao_final = min(55.0, max(min_short, dur_voz + 2.4 if dur_voz > 0 else min_short))

    edicao = cfg.get("edicao", {}) if isinstance(cfg.get("edicao"), dict) else {}
    pasta_musicas = Path(str(edicao.get("pasta_musicas", "assets/musicas")))
    trilha_path = _escolher_trilha_livre(pasta_musicas)

    # 2. Fundo visual 100% limpo (zero bytes do TikTok!)
    fundo_path: Path | None = Path(video_fundo_override) if video_fundo_override else None
    if not fundo_path or not fundo_path.exists():
        fundo_path = _selecionar_video_fundo_limpo(cfg, pasta_temp, str(meta["categoria_visual"]))
    if not fundo_path or not fundo_path.exists():
        fundo_path = _gerar_fundo_editorial_fallback(pasta_temp / "fundo_editorial.mp4", duracao_final)

    # 3. Overlay PNG editorial com a frase exata
    overlay_png = renderizar_overlay_editorial_frase(frase, pasta_temp / "overlay_frase.png")

    # 4. Montagem FFmpeg 100% limpa (-map_metadata -1, descarta áudio do vídeo de fundo)
    cmd: list[str] = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", str(fundo_path),
        "-loop", "1", "-i", str(overlay_png),
    ]
    filtros = [
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        "eq=contrast=1.08:brightness=-0.06:saturation=0.90,vignette=PI/4,fps=30[bg]",
        "[bg][1:v]overlay=0:0:shortest=1[vout]",
    ]

    if voz_path and trilha_path:
        cmd.extend(["-i", str(voz_path), "-stream_loop", "-1", "-i", str(trilha_path)])
        filtros.append("[2:a]volume=1.0[v];[3:a]volume=0.13[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[aout]")
        mapa_audio = "[aout]"
    elif voz_path:
        cmd.extend(["-i", str(voz_path)])
        mapa_audio = "2:a"
    elif trilha_path:
        cmd.extend(["-stream_loop", "-1", "-i", str(trilha_path)])
        filtros.append("[2:a]volume=0.38[aout]")
        mapa_audio = "[aout]"
    else:
        cmd.extend(["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
        mapa_audio = "2:a"

    cmd.extend([
        "-filter_complex", ";".join(filtros),
        "-map", "[vout]",
        "-map", mapa_audio,
        "-t", f"{duracao_final:.2f}",
        "-map_metadata", "-1",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(saida),
    ])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return {
        "caminho_video": str(saida),
        "titulo": meta["titulo"],
        "descricao": meta["descricao"],
        "frase_extraida": frase,
        "duracao": round(_obter_duracao(saida), 2),
        "origem_fundo": str(fundo_path.name),
    }
