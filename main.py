"""
Senhora Intuição — Agente Unificado v4 (1 Vídeo Longo v3 Editorial + 2 Shorts Limpos por dia).

Escopo exclusivo do repositório `app_youtube_senhoraIntuicao`:
- Não altera nada no Instagram ou TikTok oficial.
- Modo `auto`: publica 1 Longo (v3 Editorial) se ainda não saiu hoje; depois até 2 Shorts limpos/dia.
- Longos: `gerador_roteiro_feminino` -> `legendador` (karaokê palavra por palavra, voz Francisca)
          -> B-roll limpo (`capturador_supabase` + fallback `capturador_midia`)
          -> `transformador_video` (anti-corte 16:9) -> `gerador_thumb_editorial` (vinho/dourado).
- Shorts: `capturador_tiktok` -> `recriador_tiktok_limpo` (>= 18s, zero áudio/vídeo original do TikTok,
          eliminando avisos de "Possível limitação") -> metadados variados.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from src.analisador_video import analisar_video
from src.config_loader import carregar_config
from src.database import (
    carregar_historico,
    contar_uploads_hoje,
    descricao_ja_usada,
    listar_titulos_recentes,
    registrar_upload_tiktok,
    salvar_historico,
    titulo_ja_usado,
)
from src.youtube_uploader import fazer_upload_youtube

load_dotenv()

TEMP_DIR = Path("temp")


def limpar_pasta_temp() -> None:
    if not TEMP_DIR.exists():
        return
    for item in TEMP_DIR.iterdir():
        try:
            if item.is_file() or item.is_symlink():
                item.unlink()
            elif item.is_dir():
                shutil.rmtree(item)
        except Exception as e:
            print(f"[AVISO] Não foi possível remover {item}: {e}")


def decidir_proximo_formato(cfg: dict[str, Any], modo: str) -> str | None:
    limites = cfg.get("limites", {}) if isinstance(cfg.get("limites"), dict) else {}
    max_longos = int(limites.get("max_longos_dia", 1))
    max_shorts = int(limites.get("max_shorts_dia", 2))

    longos_hoje = contar_uploads_hoje(formato="longo")
    shorts_hoje = contar_uploads_hoje(formato="shorts")

    print(f"[COTA HOJE] Longos: {longos_hoje}/{max_longos} | Shorts: {shorts_hoje}/{max_shorts}")

    if modo == "longo":
        return "longo" if longos_hoje < max_longos else None
    if modo == "short":
        return "shorts" if shorts_hoje < max_shorts else None

    # Modo auto: garante primeiro o Longo diário, depois completa os 2 Shorts do dia
    if longos_hoje < max_longos:
        return "longo"
    if shorts_hoje < max_shorts:
        return "shorts"
    return None


def registrar_upload_longo(
    producao_id: str,
    titulo: str,
    descricao_unica: str,
    status: str,
    youtube_id: str | None = None,
) -> None:
    dados = carregar_historico()
    agora = datetime.now().isoformat()
    uploads = dados.setdefault("uploads", {})
    uploads[producao_id] = {
        "formato": "longo",
        "titulo": titulo,
        "descricao_unica": descricao_unica,
        "status": status,
        "youtube_id": youtube_id,
        "url_youtube": f"https://youtu.be/{youtube_id}" if youtube_id else None,
        "atualizado_em": agora,
    }
    salvar_historico(dados)


def _extrair_frame_thumb(caminho_video: str, destino_jpg: Path) -> Path | None:
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        "1.5",
        "-i",
        caminho_video,
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(destino_jpg),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode == 0 and destino_jpg.exists():
        return destino_jpg
    return None


def _capturar_clipes_longo(cfg: dict[str, Any], qtd_necessaria: int, pastas: list[str]) -> list[dict[str, Any]]:
    clipes: list[dict[str, Any]] = []
    pasta_sb = TEMP_DIR / "supabase_longo"
    pasta_sb.mkdir(parents=True, exist_ok=True)

    # 1) Tenta bucket Supabase `senhora_intuicao`
    try:
        from src.capturador_supabase import selecionar_e_baixar_clipes_episodio

        sb_cfg = cfg.get("supabase", {}) if isinstance(cfg.get("supabase"), dict) else {}
        bucket_sb = os.getenv("SUPABASE_BUCKET", "").strip() or str(sb_cfg.get("bucket", "senhora_intuicao"))
        cooldown_sb = int(sb_cfg.get("cooldown_dias", 10))
        pastas_cfg = sb_cfg.get("pastas", [])
        seq_base = list(pastas) if pastas else (list(pastas_cfg) if isinstance(pastas_cfg, list) and pastas_cfg else ["01_solitude_reflection", "02_calm_rituals", "03_rain_dusk_depth", "04_freedom_peace", "05_minimalist_luxury"])

        brutos = selecionar_e_baixar_clipes_episodio(
            sequencia_humores=seq_base,
            bucket=bucket_sb,
            pasta_destino=str(pasta_sb),
            dias_quarentena=cooldown_sb,
        )
        if isinstance(brutos, list):
            for idx, item in enumerate(brutos):
                if isinstance(item, dict):
                    cam = str(item.get("caminho_local", ""))
                    if cam and Path(cam).exists():
                        clipes.append(
                            {
                                "fonte": "supabase",
                                "id": str(item.get("id", item.get("arquivo", item.get("nome", f"sb_{idx}")))),
                                "caminho_local": cam,
                            }
                        )
    except Exception as e:
        print(f"[AVISO] Captura Supabase indisponível ({e}). Tentando fallback Pexels/Pixabay...")

    # 2) Fallback: Pexels/Pixabay se Supabase não atingiu a quantidade
    if len(clipes) < 4:
        try:
            from src.capturador_midia import capturar_clipes

            extras = capturar_clipes(cfg, formato="longo", qtd_desejada=max(6, qtd_necessaria - len(clipes)))
            if isinstance(extras, list):
                clipes.extend(extras)
        except Exception as e:
            print(f"[AVISO] Fallback de captura de mídia falhou: {e}")

    return clipes


def executar_longo_v3(cfg: dict[str, Any], dry_run: bool = False) -> None:
    from src.gerador_roteiro_feminino import gerar_roteiro_longo_feminino
    from src.gerador_thumb_editorial import gerar_thumbnail_editorial_senhora
    from src.legendador import _obter_duracao_audio, gerar_narracao_e_legenda
    from src.transformador_video import montar_video_unico

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    titulos_recentes = listar_titulos_recentes(limite=40)

    roteiro = gerar_roteiro_longo_feminino(cfg, titulos_recentes=titulos_recentes, permitir_api=True)
    titulo = str(roteiro.get("titulo", "")).strip()
    texto_thumb = str(roteiro.get("texto_thumb", "CUIDE DE SI")).strip()
    subtitulo_thumb = str(roteiro.get("subtitulo_thumb", "")).strip()
    capitulos = roteiro.get("capitulos", [])

    if not titulo or not isinstance(capitulos, list) or not capitulos:
        print("[ERRO] Roteiro longo vazio. Upload cancelado.")
        return

    textos_cap: list[str] = []
    pastas_sb: list[str] = []
    for cap in capitulos:
        if isinstance(cap, dict):
            n = str(cap.get("narracao", "")).strip()
            p = str(cap.get("pasta_supabase", "")).strip()
            if n:
                textos_cap.append(n)
            if p and p not in pastas_sb:
                pastas_sb.append(p)

    texto_narracao = "\n\n".join(textos_cap).strip()
    if len(texto_narracao.split()) < 250:
        print("[ERRO] Narração longa curta demais. Upload cancelado.")
        return

    print(f"[LONGO v3] Título: {titulo} | Palavras: {len(texto_narracao.split())} | Capítulos: {len(textos_cap)}")

    audio_tmp = str(TEMP_DIR / "narracao_longo.mp3")
    ass_tmp = str(TEMP_DIR / "legenda_longo.ass")
    caminho_narracao, caminho_legenda = gerar_narracao_e_legenda(
        texto=texto_narracao,
        caminho_audio=audio_tmp,
        caminho_ass=ass_tmp,
        cfg=cfg,
        formato="longo",
    )
    if not caminho_narracao:
        print("[ERRO] Falha ao gerar áudio do vídeo longo.")
        return

    duracao_audio = _obter_duracao_audio(caminho_narracao)
    edicao = cfg.get("edicao", {}) if isinstance(cfg.get("edicao"), dict) else {}
    duracao_corte = float(edicao.get("duracao_corte_longo_seg", 6.0))
    qtd_clipes = max(8, min(30, math.ceil(duracao_audio / max(3.0, duracao_corte)) + 1))

    print(f" -> Duração da narração: {duracao_audio:.1f}s | Buscando {qtd_clipes} clipes limpos...")
    clipes = _capturar_clipes_longo(cfg, qtd_clipes, pastas_sb)
    if not clipes:
        print("[ERRO] Nenhum clipe disponível para o vídeo longo.")
        return

    producao_id = f"longo_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    saida_final = str(TEMP_DIR / f"{producao_id}.mp4")
    montar_video_unico(
        clipes=clipes,
        caminho_final=saida_final,
        cfg=cfg,
        formato="longo",
        caminho_narracao=caminho_narracao,
        caminho_legenda=caminho_legenda,
    )

    info = analisar_video(saida_final)
    print(f" -> Vídeo longo pronto: {info['duracao']}s ({info['largura']}x{info['altura']})")

    # Thumbnail editorial vinho/dourado (sem corte "POR QUE A")
    frame_base = _extrair_frame_thumb(str(clipes[0]["caminho_local"]), TEMP_DIR / "thumb_base.jpg")
    thumb_cfg = cfg.get("thumbnail", {}) if isinstance(cfg.get("thumbnail"), dict) else {}
    thumb_path = gerar_thumbnail_editorial_senhora(
        imagem_base=frame_base,
        destino_jpg=TEMP_DIR / f"{producao_id}_thumb.jpg",
        texto_curto=texto_thumb,
        subtitulo_discreto=subtitulo_thumb,
        selo=str(thumb_cfg.get("selo", "SENHORA INTUIÇÃO")),
        cor_destaque_hex=str(thumb_cfg.get("cor_destaque", "#D4AF77")),
        cor_vinho_hex=str(thumb_cfg.get("cor_vinho", "#8E1F38")),
    )

    meta_cfg = cfg.get("metadados", {}) if isinstance(cfg.get("metadados"), dict) else {}
    rodape = str(meta_cfg.get("descricao_rodape", "")).strip()
    descricao_unica = f"{titulo}\n\n{subtitulo_thumb}".strip()
    descricao_final = f"{descricao_unica}\n\n{rodape}".strip()
    tags = list(meta_cfg.get("tags_base", []))

    if dry_run:
        print(f"[DRY-RUN] Longo pronto em {saida_final} | Thumb: {thumb_path}. Upload ignorado.")
        return

    yt_id = fazer_upload_youtube(
        caminho_arquivo=saida_final,
        titulo=titulo,
        descricao=descricao_final,
        tags=tags,
        eh_short=False,
        cfg=cfg,
        caminho_thumb=str(thumb_path) if thumb_path else None,
    )
    registrar_upload_longo(
        producao_id=producao_id,
        titulo=titulo,
        descricao_unica=descricao_unica,
        status="postado" if yt_id else "erro_upload",
        youtube_id=yt_id,
    )


def executar_short_limpo(cfg: dict[str, Any], dry_run: bool = False) -> None:
    from src.capturador_tiktok import capturar_proximo_video_oficial, preparar_video_para_shorts
    from src.gerador_metadados import gerar_titulo_e_descricao_unicos

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    tk_env = os.getenv("TIKTOK_PROFILE_URL", "").strip()
    if tk_env and isinstance(cfg.get("tiktok_oficial"), dict):
        cfg["tiktok_oficial"]["perfil_url"] = tk_env
    video = capturar_proximo_video_oficial(cfg)
    if not video:
        print("[AVISO] Nenhum vídeo inédito do TikTok disponível no momento.")
        return

    tid = str(video["tiktok_id"])
    legenda_original = str(video.get("legenda_original", ""))
    titulos_recentes = listar_titulos_recentes(limite=40)

    saida_final = str(TEMP_DIR / f"senhora_intuicao_{tid}.mp4")
    usar_recriador = bool(cfg.get("tiktok_oficial", {}).get("usar_recriador_limpo", True))

    frase_base = legenda_original
    pronto: str | None = None

    if usar_recriador:
        try:
            from src.recriador_tiktok_limpo import recriar_short_limpo_de_tiktok

            print(f" -> Recriando Short limpo (zero Content ID, >=18s) a partir de {tid}...")
            res = recriar_short_limpo_de_tiktok(
                video_tiktok_path=video["caminho_bruto"],
                caminho_saida_mp4=saida_final,
                cfg=cfg,
                legenda_tiktok=legenda_original,
                narrar_frase=True,
            )
            if isinstance(res, dict) and res.get("caminho_saida") and Path(str(res["caminho_saida"])).exists():
                pronto = str(res["caminho_saida"])
                frase_base = str(res.get("frase_principal", legenda_original) or legenda_original)
        except Exception as e:
            print(f"[AVISO] Recriador limpo falhou ({e}). Usando preparação padrão...")

    if not pronto:
        pronto = preparar_video_para_shorts(video["caminho_bruto"], saida_final, cfg)
    if not pronto:
        print("[ERRO] Não foi possível preparar o Short.")
        return

    titulo = None
    descricao_unica = None
    for _ in range(3):
        t_cand, d_cand = gerar_titulo_e_descricao_unicos(frase_base, titulos_recentes)
        if t_cand and d_cand and not titulo_ja_usado(t_cand) and not descricao_ja_usada(d_cand):
            titulo, descricao_unica = t_cand, d_cand
            break
        if t_cand:
            titulos_recentes.append(t_cand)

    if not titulo or not descricao_unica:
        print("[BLOQUEADO] Não foi possível gerar título/descrição únicos para o Short.")
        return

    info = analisar_video(pronto)
    print(f" -> Short pronto: {info['duracao']}s ({info['largura']}x{info['altura']}) | Título: {titulo}")

    meta_cfg = cfg.get("metadados", {}) if isinstance(cfg.get("metadados"), dict) else {}
    rodape = str(meta_cfg.get("descricao_rodape", "")).strip()
    descricao_final = f"{descricao_unica}\n\n{rodape}".strip()
    tags = list(meta_cfg.get("tags_base", []))

    if dry_run:
        print(f"[DRY-RUN] Short pronto em {pronto}. Upload ignorado.")
        return

    yt_id = fazer_upload_youtube(
        caminho_arquivo=pronto,
        titulo=titulo,
        descricao=descricao_final,
        tags=tags,
        eh_short=True,
        cfg=cfg,
    )
    registrar_upload_tiktok(
        tiktok_id=tid,
        url_tiktok=str(video.get("url_tiktok", "")),
        frase_original=frase_base,
        titulo=titulo,
        descricao_unica=descricao_unica,
        status="postado" if yt_id else "erro_upload",
        youtube_id=yt_id,
    )


def executar_agente(modo: str = "auto", dry_run: bool = False) -> None:
    cfg = carregar_config()
    print(f"[INÍCIO v4] {cfg['canal']['nome']} | Modo: {modo} (Meta: 1 Longo + 2 Shorts/dia)")

    formato = decidir_proximo_formato(cfg, modo)
    if not formato:
        print("[LIMITE] Meta diária já atingida (1 Longo e 2 Shorts). Encerrando.")
        return

    try:
        if formato == "longo":
            executar_longo_v3(cfg, dry_run=dry_run)
        else:
            executar_short_limpo(cfg, dry_run=dry_run)
    finally:
        if not dry_run:
            limpar_pasta_temp()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Agente Unificado Senhora Intuição v4")
    parser.add_argument("--modo", choices=["auto", "longo", "short"], default="auto")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    executar_agente(modo=args.modo, dry_run=args.dry_run)