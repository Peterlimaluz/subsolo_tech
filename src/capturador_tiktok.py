import json
import os
import random
import subprocess
from src.database import (
    frase_similar_ja_usada,
    registrar_tiktok_ignorado,
    tiktok_id_ja_processado,
)

TEMP_TIKTOK_DIR = os.path.join("temp", "tiktok_oficial")


def _ordenar_entradas(entries: list[dict], ordem: str = "mais_antigos_primeiro") -> list[dict]:
    """
    Ordena a lista do perfil do TikTok:
    - 'mais_antigos_primeiro': do vídeo mais antigo para o mais novo.
    - Se o TikTok não retornar timestamp em todas as entradas, inverte a lista (pois o perfil vem do mais novo ao mais antigo).
    """
    if ordem != "mais_antigos_primeiro":
        return list(entries)

    com_ts = [e for e in entries if e.get("timestamp") or e.get("upload_date")]
    if len(com_ts) == len(entries) and entries:
        return sorted(
            entries,
            key=lambda e: (int(e.get("timestamp") or 0), str(e.get("upload_date") or "")),
        )
    return list(reversed(entries))


def listar_videos_perfil_oficial(perfil_url: str, ordem: str = "mais_antigos_primeiro") -> list[dict]:
    """Lista os vídeos públicos exclusivamente do perfil oficial configurado via yt-dlp."""
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
        perfil_url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0 or not res.stdout.strip():
        print(f"    [ERRO yt-dlp] Falha ao listar {perfil_url}: {res.stderr[:300]}")
        return []

    dados = json.loads(res.stdout)
    entries = [e for e in (dados.get("entries") or []) if isinstance(e, dict) and e.get("id")]
    ordenadas = _ordenar_entradas(entries, ordem=ordem)
    print(f"    [OK] {len(ordenadas)} publicações encontradas em {perfil_url} (ordem: {ordem}).")
    return ordenadas


def _inspecionar_video(caminho: str) -> dict | None:
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", caminho,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not res.stdout.strip():
        return None
    dados = json.loads(res.stdout)
    vstream = next((s for s in dados.get("streams", []) if s.get("codec_type") == "video"), None)
    if not vstream:
        return None
    return {
        "largura": int(vstream.get("width") or 0),
        "altura": int(vstream.get("altura") or vstream.get("height") or 0),
        "duracao": float(dados.get("format", {}).get("duration") or 0.0),
    }


def _escolher_musica_alternativa(pasta: str) -> str | None:
    if not pasta or not os.path.isdir(pasta):
        return None
    arquivos = [
        os.path.join(pasta, f)
        for f in os.listdir(pasta)
        if f.lower().endswith((".mp3", ".wav", ".m4a"))
    ]
    return random.choice(arquivos) if arquivos else None


def preparar_video_para_shorts(
    caminho_entrada: str,
    caminho_saida: str,
    cfg: dict,
) -> str | None:
    """
    Limpa metadados do TikTok, garante formato vertical 1080x1920 H.264/AAC (máx. 59s)
    e opcionalmente troca o áudio por uma trilha livre de assets/musicas/.
    """
    tk_cfg = cfg.get("tiktok_oficial", {})
    max_dur = float(tk_cfg.get("duracao_max_short_seg", 59))
    manter_audio = bool(tk_cfg.get("manter_audio_original", True))
    trilha_alt = None if manter_audio else _escolher_musica_alternativa(
        tk_cfg.get("pasta_musicas_alternativas", "assets/musicas")
    )

    vf = (
        "scale=1080:1920:force_original_aspect_ratio=decrease,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,"
        "fps=30,format=yuv420p"
    )

    cmd = ["ffmpeg", "-y", "-i", caminho_entrada]
    if trilha_alt:
        vol = float(tk_cfg.get("volume_musica_alternativa", 0.35))
        cmd.extend([
            "-stream_loop", "-1", "-i", trilha_alt,
            "-t", str(max_dur),
            "-vf", vf,
            "-filter_complex", f"[1:a]volume={vol}[aout]",
            "-map", "0:v:0",
            "-map", "[aout]",
            "-shortest",
        ])
    else:
        cmd.extend([
            "-t", str(max_dur),
            "-vf", vf,
            "-map", "0:v:0",
            "-map", "0:a?",
        ])

    cmd.extend([
        "-map_metadata", "-1",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        caminho_saida,
    ])

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(caminho_saida):
        print(f"    [ERRO FFmpeg] Falha ao preparar vídeo: {res.stderr[-300:]}")
        return None
    return caminho_saida


def capturar_proximo_video_oficial(cfg: dict) -> dict | None:
    """
    Percorre o perfil oficial @senhoraintuicao (dos mais antigos para os mais novos),
    pula IDs já usados e frases duplicadas, baixa o primeiro vídeo MP4 válido sem marca d'água
    e retorna um dicionário pronto para geração de metadados e upload.
    """
    tk_cfg = cfg["tiktok_oficial"]
    perfil_url = tk_cfg["perfil_url"]
    ordem = tk_cfg.get("ordem_captura", "mais_antigos_primeiro")
    dur_min = float(tk_cfg.get("duracao_min_seg", 4))
    limiar = float(tk_cfg.get("limiar_similaridade_frase", 0.72))

    os.makedirs(TEMP_TIKTOK_DIR, exist_ok=True)
    entradas = listar_videos_perfil_oficial(perfil_url, ordem=ordem)
    if not entradas:
        return None

    for item in entradas:
        tid = str(item.get("id", "")).strip()
        if not tid or tiktok_id_ja_processado(tid):
            continue

        url_video = item.get("webpage_url") or item.get("url") or f"{perfil_url.rstrip('/')}/video/{tid}"
        legenda_previa = (item.get("description") or item.get("title") or "").strip()

        # Checagem prévia anti-repetição de frase (antes mesmo de baixar)
        if legenda_previa:
            dup, anterior = frase_similar_ja_usada(legenda_previa, limiar=limiar)
            if dup:
                ant_txt = anterior or ""
                print(f"    [PULADO] ID {tid} repete frase já usada ('{ant_txt[:55]}...').")
                registrar_tiktok_ignorado(tid, f"frase_duplicada: {ant_txt[:80]}")
                continue

        print(f" -> Testando vídeo oficial mais antigo disponível: ID {tid} ({url_video})")
        template_saida = os.path.join(TEMP_TIKTOK_DIR, f"{tid}.%(ext)s")
        info_json = os.path.join(TEMP_TIKTOK_DIR, f"{tid}.info.json")

        cmd_dl = [
            "yt-dlp",
            "--no-warnings",
            "--write-info-json",
            "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
            "--merge-output-format", "mp4",
            "-o", template_saida,
            url_video,
        ]
        res_dl = subprocess.run(cmd_dl, capture_output=True, text=True, timeout=180)
        caminho_mp4 = os.path.join(TEMP_TIKTOK_DIR, f"{tid}.mp4")

        if res_dl.returncode != 0 or not os.path.exists(caminho_mp4):
            print(f"    [PULADO] ID {tid} não é vídeo MP4 compatível (provável post de fotos/carrossel).")
            registrar_tiktok_ignorado(tid, "nao_e_video_mp4_ou_erro_download")
            continue

        meta = _inspecionar_video(caminho_mp4)
        if not meta or meta["largura"] <= 0 or meta["altura"] <= 0 or meta["duracao"] < dur_min:
            print(f"    [PULADO] ID {tid} inválido ou curto demais ({meta}).")
            registrar_tiktok_ignorado(tid, "video_invalido_ou_curto")
            continue

        # Lê legenda completa do .info.json baixado para checagem definitiva de frase duplicada
        legenda_completa = legenda_previa
        if os.path.exists(info_json):
            try:
                with open(info_json, "r", encoding="utf-8") as f:
                    ij = json.load(f)
                legenda_completa = (ij.get("description") or ij.get("title") or legenda_previa).strip()
            except Exception:
                pass

        dup2, anterior2 = frase_similar_ja_usada(legenda_completa, limiar=limiar)
        if dup2:
            ant2_txt = anterior2 or ""
            print(f"    [PULADO] ID {tid} tem legenda duplicada após inspeção ('{ant2_txt[:55]}...').")
            registrar_tiktok_ignorado(tid, f"frase_duplicada: {ant2_txt[:80]}")
            continue

        return {
            "tiktok_id": tid,
            "url_tiktok": url_video,
            "caminho_bruto": caminho_mp4,
            "legenda_original": legenda_completa,
            "duracao": meta["duracao"],
        }

    print("    [INFO] Todos os vídeos disponíveis do perfil oficial já foram processados.")
    return None