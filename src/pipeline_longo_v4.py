from __future__ import annotations

import importlib
import json
import random
import subprocess
from pathlib import Path
from typing import Any

from src.gerador_historia_longa_v4 import gerar_historia_documental_v4
from src.gerador_thumb_universal_v4 import gerar_capa_universal_v4
from src.narrador_expressivo import (
    concatenar_audios_mp3,
    narrar_ato_expressivo,
    obter_duracao_audio,
)


def _as_dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _formatar_ts(seg: float) -> str:
    total = max(int(seg), 0)
    m, s = divmod(total, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _normalizar_clipe_1080p(entrada: Path, saida: Path, duracao_seg: float, fps: int = 30) -> Path:
    """Ajusta qualquer clipe ou imagem para 1920x1080 30fps, sem acelerar a velocidade (1.0x)."""
    saida.parent.mkdir(parents=True, exist_ok=True)
    eh_imagem = entrada.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    if eh_imagem:
        frames = max(int(round(duracao_seg * fps)), fps)
        vf = (
            "scale=3840:-2:flags=lanczos,"
            "crop='min(iw,ih*16/9)':'min(ih,iw*9/16)',"
            f"zoompan=z='1.0+0.08*(0.5-0.5*cos(PI*on/{frames}))':"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s=1920x1080:fps={fps},"
            "eq=contrast=1.08:brightness=-0.02:saturation=1.04,format=yuv420p"
        )
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-t", f"{duracao_seg:.2f}", "-i", str(entrada),
            "-vf", vf, "-t", f"{duracao_seg:.2f}", "-r", str(fps),
            "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-an",
            "-pix_fmt", "yuv420p", str(saida),
        ]
    else:
        vf = (
            "scale=1920:1080:force_original_aspect_ratio=increase,"
            "crop=1920:1080,setsar=1,"
            "eq=contrast=1.08:brightness=-0.02:saturation=1.04,format=yuv420p"
        )
        cmd = [
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(entrada),
            "-t", f"{duracao_seg:.2f}", "-vf", vf, "-r", str(fps),
            "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-an",
            "-pix_fmt", "yuv420p", str(saida),
        ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return saida


def _criar_clipe_placeholder_teste(destino_mp4: Path, duracao_seg: float, cor_hex: str = "0x101826") -> Path:
    destino_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"color=c={cor_hex}:s=1920x1080:r=30:d={duracao_seg:.2f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            str(destino_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return destino_mp4


def _concatenar_videos(clipes: list[Path], saida_mp4: Path) -> Path:
    saida_mp4.parent.mkdir(parents=True, exist_ok=True)
    if len(clipes) == 1:
        saida_mp4.write_bytes(clipes[0].read_bytes())
        return saida_mp4
    lista = saida_mp4.with_suffix(".concat.txt")
    lista.write_text("\n".join(f"file '{c.resolve()}'" for c in clipes), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy", str(saida_mp4)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    lista.unlink(missing_ok=True)
    return saida_mp4


def _escolher_musica(pasta: Path) -> Path | None:
    if not pasta.exists() or not pasta.is_dir():
        return None
    candidatas = [p for p in pasta.iterdir() if p.is_file() and p.suffix.lower() in {".mp3", ".m4a", ".wav", ".ogg"}]
    return random.choice(candidatas) if candidatas else None


def _mixar_final(video_mudo: Path, audio_voz: Path, musica: Path | None, saida: Path, vol_musica: float = 0.12) -> Path:
    saida.parent.mkdir(parents=True, exist_ok=True)
    if musica:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_mudo),
            "-i", str(audio_voz),
            "-stream_loop", "-1", "-i", str(musica),
            "-filter_complex",
            f"[1:a]volume=1.0[v];[2:a]volume={vol_musica:.2f}[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(saida),
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_mudo),
            "-i", str(audio_voz),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(saida),
        ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return saida


def _capturar_cenas_ato(
    queries_ato: list[str],
    cfg_canal: dict[str, Any],
    preset: dict[str, Any],
    pasta_midia: Path,
    teste_offline: bool,
) -> list[Path]:
    """Busca até 3 cenas literais para o ato sem alterar o config dos Shorts."""
    if teste_offline:
        return []
    try:
        mod = importlib.import_module("src.capturador_midia")
        capturar = getattr(mod, "capturar_clipes", None)
        if callable(capturar):
            cfg_clone = json.loads(json.dumps(cfg_canal))
            cap = _as_dict(cfg_clone.get("captura"))
            cap["queries_longo"] = queries_ato or cap.get("queries_longo", ["cinematic dark"])
            bloq_atual = list(cap.get("tags_bloqueadas_extras", []))
            bloq_v4 = list(preset.get("termos_bloqueados_visuais", []))
            cap["tags_bloqueadas_extras"] = sorted({str(x) for x in (bloq_atual + bloq_v4)})
            cfg_clone["captura"] = cap
            resultados = capturar(cfg_clone, formato="longo", qtd_desejada=3)
            lista_res = resultados if isinstance(resultados, list) else []
            caminhos = [Path(str(r["caminho_local"])) for r in lista_res if isinstance(r, dict) and r.get("caminho_local")]
            return [p for p in caminhos if p.exists()]
    except Exception as exc:
        print(f"    [AVISO v4] Falha ao capturar cenas do ato via capturador_midia: {exc}")
    return []


def executar_video_longo_v4(
    cfg_canal: dict[str, Any],
    preset_path: Path = Path("config/preset_longo_v4.json"),
    pasta_saida: Path = Path("temp/longo_v4"),
    teste_offline: bool = False,
    publicar: bool = True,
) -> dict[str, Any]:
    """Executa exclusivamente o pipeline de vídeo longo v4 (Shorts permanecem 100% intocados)."""
    preset = _as_dict(json.loads(preset_path.read_text(encoding="utf-8")))
    canal_chave = str(preset.get("canal_chave", "canal"))
    selo = str(preset.get("selo", canal_chave.upper()))
    voz = str(preset.get("voz", "pt-BR-AntonioNeural"))
    rate_base = str(preset.get("rate_base", "-9%"))
    pitch_base = str(preset.get("pitch_base", "-3Hz"))
    usar_serif = bool(preset.get("usar_serif_capa", False))

    titulos_recentes: list[str] = []
    try:
        db = importlib.import_module("src.database")
        listar = getattr(db, "listar_titulos_recentes", None)
        if callable(listar):
            raw_titulos = listar(30)
            if isinstance(raw_titulos, list):
                titulos_recentes = [str(t) for t in raw_titulos]
    except Exception:
        pass

    historia = None if teste_offline else gerar_historia_documental_v4(
        canal_chave=canal_chave,
        preset_canal=preset,
        titulos_recentes=titulos_recentes,
    )
    if not historia:
        historia = {
            "titulo": f"{selo.title()}: A História Real Que Poucos Conhecem",
            "texto_capa": "HISTÓRIA REAL",
            "subtitulo_capa": "Documentário completo em 5 atos",
            "descricao": f"Documentário completo do canal {selo.title()}.",
            "atos": [
                {"titulo": "O momento decisivo", "emocao": "gancho", "queries_visuais": ["cinematic dark"], "narracao": "Ato 1 de teste do Motor Universal de Vídeos Longos v4."},
                {"titulo": "Os bastidores reais", "emocao": "investigacao", "queries_visuais": ["archive footage"], "narracao": "Ato 2 de teste com cadência mais pausada e interpretação."},
                {"titulo": "A virada", "emocao": "climax", "queries_visuais": ["dramatic lighting"], "narracao": "Ato 3 de teste com silêncios reais entre frases."},
            ],
        }

    pasta_saida.mkdir(parents=True, exist_ok=True)
    pasta_audios = pasta_saida / "audios"
    pasta_clipes = pasta_saida / "clipes"
    pasta_midia = pasta_saida / "midia"
    pasta_audios.mkdir(parents=True, exist_ok=True)
    pasta_clipes.mkdir(parents=True, exist_ok=True)
    pasta_midia.mkdir(parents=True, exist_ok=True)

    audios_atos: list[Path] = []
    clipes_video: list[Path] = []
    capitulos_ts: list[str] = ["Capítulos:"]
    cursor_tempo = 0.0
    primeiro_frame_capa: Path | None = None

    raw_atos = historia.get("atos")
    atos = [a for a in raw_atos if isinstance(a, dict)] if isinstance(raw_atos, list) else []

    for idx, ato in enumerate(atos):
        titulo_ato = str(ato.get("titulo", f"Parte {idx+1}"))
        emocao = str(ato.get("emocao", "investigacao"))
        narracao = str(ato.get("narracao", ""))
        raw_q = ato.get("queries_visuais")
        queries = [str(q) for q in raw_q] if isinstance(raw_q, list) else []

        audio_ato = pasta_audios / f"ato_{idx+1:02d}.mp3"
        dur_ato = narrar_ato_expressivo(
            texto=narracao,
            saida_mp3=audio_ato,
            emocao=emocao,
            voz=voz,
            rate_base=rate_base,
            pitch_base=pitch_base,
            modo_teste_silencio=teste_offline,
        )
        audios_atos.append(audio_ato)
        capitulos_ts.append(f"{_formatar_ts(cursor_tempo)} - {titulo_ato}")
        cursor_tempo += dur_ato

        cenas_raw = _capturar_cenas_ato(queries, cfg_canal, preset, pasta_midia, teste_offline)
        if cenas_raw:
            dur_cada = dur_ato / len(cenas_raw)
            for j, cena in enumerate(cenas_raw):
                out_c = pasta_clipes / f"ato_{idx+1:02d}_cena_{j+1:02d}.mp4"
                _normalizar_clipe_1080p(cena, out_c, dur_cada)
                clipes_video.append(out_c)
                if primeiro_frame_capa is None and cena.suffix.lower() in {".jpg", ".jpeg", ".png"}:
                    primeiro_frame_capa = cena
        else:
            out_c = pasta_clipes / f"ato_{idx+1:02d}_base.mp4"
            _criar_clipe_placeholder_teste(out_c, dur_ato)
            clipes_video.append(out_c)

    voz_total = pasta_saida / "voz_completa.mp3"
    concatenar_audios_mp3(audios_atos, voz_total)
    video_mudo = pasta_saida / "video_mudo.mp4"
    _concatenar_videos(clipes_video, video_mudo)

    pasta_musicas = Path(str(_as_dict(cfg_canal.get("edicao")).get("pasta_musicas", "assets/musicas")))
    musica = None if teste_offline else _escolher_musica(pasta_musicas)
    video_final = pasta_saida / f"{canal_chave}_longo_v4.mp4"
    _mixar_final(video_mudo, voz_total, musica, video_final, vol_musica=0.12)

    capa_final = pasta_saida / f"{canal_chave}_capa_v4.jpg"
    gerar_capa_universal_v4(
        imagem_base=primeiro_frame_capa,
        destino_jpg=capa_final,
        texto_capa=str(historia.get("texto_capa", "HISTÓRIA REAL")),
        selo_canal=selo,
        cor_destaque_hex=str(preset.get("cor_destaque", "#F5C451")),
        cor_badge_hex=str(preset.get("cor_badge", "#14532D")),
        subtitulo=str(historia.get("subtitulo_capa", "")),
        usar_serif=usar_serif,
    )

    titulo = str(historia.get("titulo", selo))
    rodape = str(_as_dict(cfg_canal.get("metadados")).get("descricao_rodape", ""))
    descricao = "\n\n".join(p for p in [str(historia.get("descricao", "")), "\n".join(capitulos_ts), rodape] if p.strip())
    raw_tags = _as_dict(cfg_canal.get("metadados")).get("tags_base")
    tags = [str(t) for t in raw_tags] if isinstance(raw_tags, list) else [canal_chave.replace("_", " ")]

    youtube_id: str | None = None
    if publicar and not teste_offline:
        try:
            up_mod = importlib.import_module("src.youtube_uploader")
            fazer_upload = getattr(up_mod, "fazer_upload_youtube", None)
            if callable(fazer_upload):
                yt = fazer_upload(
                    caminho_arquivo=str(video_final),
                    titulo=titulo,
                    descricao=descricao,
                    tags=tags,
                    eh_short=False,
                    cfg=cfg_canal,
                    caminho_thumb=str(capa_final),
                )
                youtube_id = str(yt) if yt else None
        except Exception as exc:
            print(f"    [AVISO v4] Erro no upload YouTube: {exc}")

    return {
        "canal": canal_chave,
        "titulo": titulo,
        "texto_capa": historia.get("texto_capa"),
        "video_final": str(video_final),
        "capa_final": str(capa_final),
        "duracao_seg": round(obter_duracao_audio(voz_total), 2),
        "qtd_atos": len(atos),
        "youtube_id": youtube_id,
    }
