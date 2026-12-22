import os
import random
import subprocess
from typing import Any

from src.analisador_video import analisar_video

TEMP_BUILD_DIR = os.path.join("temp", "build")


def _obter_duracao_midia(caminho: str) -> float:
    """Retorna a duração real (em segundos) de qualquer arquivo de áudio ou vídeo via ffprobe."""
    if not caminho or not os.path.exists(caminho):
        return 0.0
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                caminho,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return max(0.0, float((res.stdout or "").strip() or 0.0))
    except Exception:
        return 0.0


def _escolher_trilha_audio(pasta_musicas: str) -> str | None:
    if not pasta_musicas or not os.path.isdir(pasta_musicas):
        return None
    arquivos = [
        os.path.join(pasta_musicas, f)
        for f in os.listdir(pasta_musicas)
        if f.lower().endswith((".mp3", ".wav", ".m4a", ".aac"))
    ]
    return random.choice(arquivos) if arquivos else None


def _escapar_caminho_ffmpeg(caminho: str) -> str:
    """Escapa barras e dois-pontos para uso seguro no filtro ass= do FFmpeg."""
    abs_path = os.path.abspath(caminho).replace("\\", "/")
    abs_path = abs_path.replace(":", "\\:").replace("'", "\\'")
    return abs_path


def _preparar_clipe_unico(
    caminho_entrada: str,
    caminho_saida: str,
    duracao_corte: float,
    largura: int,
    altura: int,
    fps: int,
    filtro_cor: str,
    aplicar_vinheta: bool,
    fator_velocidade: float,
    marca_dagua: str | None = None,
) -> float:
    """
    Transforma cada clipe individualmente e retorna a duração real gerada (em segundos):
    - escolhe um ponto de início aleatório válido dentro do clipe original
    - padroniza resolução (16:9 ou 9:16), FPS e espaço de cor
    - aplica grade de cor do canal, vinheta opcional e ajuste leve de ritmo
    - remove áudio original e metadados de origem
    """
    info = analisar_video(caminho_entrada)
    duracao_orig = float(info.get("duracao", 0.0))
    duracao_fonte_necessaria = duracao_corte * fator_velocidade

    max_inicio = max(0.0, duracao_orig - duracao_fonte_necessaria - 0.2)
    inicio_seg = round(random.uniform(0.0, max_inicio), 2) if max_inicio > 0.3 else 0.0

    filtros = [
        f"scale={largura}:{altura}:force_original_aspect_ratio=increase",
        f"crop={largura}:{altura}",
        f"setpts=PTS/{fator_velocidade}",
        f"fps={fps}",
    ]
    if filtro_cor:
        filtros.append(filtro_cor)
    if aplicar_vinheta:
        filtros.append("vignette=PI/5")

    cadeia_base = ",".join(filtros)

    cmd = ["ffmpeg", "-y", "-ss", str(inicio_seg), "-i", caminho_entrada]

    if marca_dagua and os.path.exists(marca_dagua):
        cmd.extend(["-i", marca_dagua])
        filter_complex = (
            f"[0:v]{cadeia_base}[bg];"
            f"[1:v]scale={int(largura * 0.14)}:-1,format=rgba,colorchannelmixer=aa=0.55[wm];"
            f"[bg][wm]overlay=W-w-36:H-h-36[vout]"
        )
        cmd.extend(["-filter_complex", filter_complex, "-map", "[vout]"])
    else:
        cmd.extend(["-vf", cadeia_base])

    cmd.extend([
        "-t", str(duracao_corte),
        "-an",
        "-map_metadata", "-1",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        caminho_saida,
    ])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return _obter_duracao_midia(caminho_saida)


def montar_video_unico(
    clipes: list[dict[str, Any]],
    caminho_final: str,
    cfg: dict[str, Any],
    formato: str = "shorts",
    caminho_narracao: str | None = None,
    caminho_legenda: str | None = None,
) -> str:
    """
    Constrói um vídeo composto e único a partir de múltiplos clipes licenciados,
    adicionando identidade visual do canal, narração original, trilha livre e legenda .ass.

    Proteções anti-corte:
    - Mede a duração real da narração e de cada segmento gerado.
    - Se a soma dos clipes for menor que a narração, recicla os segmentos já prontos
      (sem repetir o mesmo clipe em sequência) até cobrir 100% da fala + 0.8s de folga.
    - Valida o MP4 final contra a duração da narração e aborta se houver corte prematuro.
    """
    if not clipes:
        raise ValueError("Nenhum clipe disponível para montagem.")

    os.makedirs(TEMP_BUILD_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(caminho_final) or ".", exist_ok=True)

    edicao = cfg.get("edicao", {}) if isinstance(cfg.get("edicao"), dict) else {}
    eh_short = formato == "shorts"
    largura, altura = (1080, 1920) if eh_short else (1920, 1080)
    fps = int(edicao.get("fps", 30))
    duracao_corte = float(
        edicao.get("duracao_corte_short_seg", 4.0)
        if eh_short
        else edicao.get("duracao_corte_longo_seg", 6.0)
    )
    filtro_cor = str(edicao.get("filtro_cor", ""))
    aplicar_vinheta = bool(edicao.get("aplicar_vinheta", True))
    fator_velocidade = float(edicao.get("fator_velocidade", 1.03))
    marca_dagua_raw = edicao.get("marca_dagua")
    marca_dagua = str(marca_dagua_raw) if marca_dagua_raw else None

    tem_voz = bool(caminho_narracao and os.path.exists(caminho_narracao))
    duracao_audio = _obter_duracao_midia(caminho_narracao) if (tem_voz and caminho_narracao) else 0.0

    # 1. Transforma cada clipe individualmente e mede sua duração real
    segmentos_validos: list[tuple[str, float]] = []
    for idx, clipe in enumerate(clipes):
        caminho_entrada = str(clipe.get("caminho_local", "")) if isinstance(clipe, dict) else ""
        if not caminho_entrada or not os.path.exists(caminho_entrada):
            continue
        seg_path = os.path.join(TEMP_BUILD_DIR, f"seg_{idx:03d}.mp4")
        try:
            dur_seg = _preparar_clipe_unico(
                caminho_entrada=caminho_entrada,
                caminho_saida=seg_path,
                duracao_corte=duracao_corte,
                largura=largura,
                altura=altura,
                fps=fps,
                filtro_cor=filtro_cor,
                aplicar_vinheta=aplicar_vinheta,
                fator_velocidade=fator_velocidade,
                marca_dagua=marca_dagua,
            )
            if dur_seg >= 0.4:
                segmentos_validos.append((seg_path, dur_seg))
        except Exception as exc:
            print(f" [AVISO] Clipe ignorado por falha no FFmpeg ({caminho_entrada}): {exc}")

    if not segmentos_validos:
        raise RuntimeError("Nenhum segmento de vídeo válido foi gerado para a montagem.")

    # 2. Garante que a linha do tempo de vídeo cubra 100% da narração (+ 0.8s de folga)
    sequencia_final: list[tuple[str, float]] = list(segmentos_validos)
    duracao_video_total = sum(d for _, d in sequencia_final)
    alvo_minimo_video = (duracao_audio + 0.8) if duracao_audio > 0 else duracao_video_total

    if duracao_audio > 0 and duracao_video_total < alvo_minimo_video:
        print(
            f" [PROTEÇÃO ANTI-CORTE] Clipes somaram {duracao_video_total:.1f}s para "
            f"narração de {duracao_audio:.1f}s. Estendendo sequência visual automaticamente..."
        )
        ciclo = list(segmentos_validos)
        seguranca_iter = 0
        while duracao_video_total < alvo_minimo_video and seguranca_iter < 200:
            seguranca_iter += 1
            for seg_path, dur_seg in ciclo:
                if len(ciclo) > 1 and sequencia_final and sequencia_final[-1][0] == seg_path:
                    continue
                sequencia_final.append((seg_path, dur_seg))
                duracao_video_total += dur_seg
                if duracao_video_total >= alvo_minimo_video:
                    break

    # 3. Concatena os segmentos sem recodificar vídeo
    lista_concat = os.path.join(TEMP_BUILD_DIR, "concat_list.txt")
    with open(lista_concat, "w", encoding="utf-8") as f:
        for seg_path, _ in sequencia_final:
            caminho_esc = os.path.abspath(seg_path).replace("'", "'\\''")
            f.write(f"file '{caminho_esc}'\n")

    video_mudo = os.path.join(TEMP_BUILD_DIR, "video_mudo.mp4")
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", lista_concat,
            "-c", "copy",
            video_mudo,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # 4. Mixa áudio (narração + trilha) e queima legenda .ass sincronizada (se houver)
    trilha = _escolher_trilha_audio(str(edicao.get("pasta_musicas", "")))
    tem_legenda = bool(caminho_legenda and os.path.exists(caminho_legenda))

    cmd = ["ffmpeg", "-y", "-i", video_mudo]
    filtros_complexos: list[str] = []

    if tem_legenda and caminho_legenda:
        ass_escapado = _escapar_caminho_ffmpeg(caminho_legenda)
        filtros_complexos.append(f"[0:v]ass='{ass_escapado}'[vout]")
        mapa_video = "[vout]"
        codec_video = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
    else:
        mapa_video = "0:v"
        codec_video = ["-c:v", "copy"]

    if tem_voz and caminho_narracao and trilha:
        vol_mus = float(edicao.get("volume_musica_com_voz", 0.14))
        cmd.extend(["-i", caminho_narracao, "-stream_loop", "-1", "-i", trilha])
        filtros_complexos.append(
            f"[1:a]volume=1.0[voz];[2:a]volume={vol_mus}[mus];"
            f"[voz][mus]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        mapa_audio = "[aout]"
    elif tem_voz and caminho_narracao:
        cmd.extend(["-i", caminho_narracao])
        mapa_audio = "1:a"
    elif trilha:
        vol_mus = float(edicao.get("volume_musica_sem_voz", 0.45))
        cmd.extend(["-stream_loop", "-1", "-i", trilha])
        filtros_complexos.append(f"[1:a]volume={vol_mus}[aout]")
        mapa_audio = "[aout]"
    else:
        cmd.extend(["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"])
        mapa_audio = "1:a"

    if filtros_complexos:
        cmd.extend(["-filter_complex", ";".join(filtros_complexos)])

    cmd.extend([
        "-map", mapa_video,
        "-map", mapa_audio,
        *codec_video,
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        caminho_final,
    ])

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 5. Trava de integridade pós-render: nunca permite publicar vídeo cortado no meio da fala
    if tem_voz and duracao_audio > 0:
        duracao_final = _obter_duracao_midia(caminho_final)
        if duracao_final < (duracao_audio - 1.5):
            raise RuntimeError(
                f"Upload bloqueado: vídeo final ficou com {duracao_final:.1f}s, "
                f"menor que a narração ({duracao_audio:.1f}s)."
            )

    return caminho_final