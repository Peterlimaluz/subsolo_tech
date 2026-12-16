import argparse
import math
import os
import shutil
from datetime import datetime
from dotenv import load_dotenv

from src.config_loader import carregar_config
from src.database import (
    contar_uploads_hoje,
    listar_titulos_recentes,
    registrar_clipes_usados,
    registrar_roteiro_usado,
    registrar_upload,
    roteiro_ja_usado,
)
from src.capturador_midia import capturar_clipes
from src.gerador_roteiro import gerar_roteiro_automatico
from src.legendador import _obter_duracao_audio, gerar_narracao_e_legenda
from src.transformador_video import montar_video_unico
from src.analisador_video import analisar_video
from src.youtube_uploader import fazer_upload_youtube

load_dotenv()

TEMP_DIR = "temp"


def limpar_pasta_temp():
    if not os.path.exists(TEMP_DIR):
        return
    for nome in os.listdir(TEMP_DIR):
        caminho = os.path.join(TEMP_DIR, nome)
        try:
            if os.path.isfile(caminho) or os.path.islink(caminho):
                os.unlink(caminho)
            elif os.path.isdir(caminho):
                shutil.rmtree(caminho)
        except Exception as e:
            print(f"[AVISO] Não foi possível remover {caminho}: {e}")


def _selecionar_roteiro_local(cfg: dict, formato: str) -> tuple[str | None, str | None, str | None]:
    """Procura um roteiro .txt ainda não usado em content/roteiros/."""
    pasta = cfg.get("narracao", {}).get("pasta_roteiros", "")
    if not pasta or not os.path.isdir(pasta):
        return None, None, None

    prefixo = "short" if formato == "shorts" else "longo"
    arquivos = sorted(f for f in os.listdir(pasta) if f.lower().endswith(".txt"))

    candidatos = [f for f in arquivos if prefixo in f.lower()] or arquivos
    for nome in candidatos:
        if roteiro_ja_usado(nome):
            continue
        caminho = os.path.join(pasta, nome)
        with open(caminho, "r", encoding="utf-8") as f:
            linhas = [l.strip() for l in f.readlines() if l.strip()]
        if len(linhas) >= 2:
            return nome, linhas[0], " ".join(linhas[1:])

    return None, None, None


def _decidir_proximo_formato(cfg: dict, modo: str) -> str | None:
    limites = cfg["limites"]
    longos_hoje = contar_uploads_hoje(formato="longo")
    shorts_hoje = contar_uploads_hoje(formato="shorts")

    max_longos = int(limites.get("max_longos_dia", 1))
    max_shorts = int(limites.get("max_shorts_dia", 2))

    print(f"[COTA HOJE] Longos: {longos_hoje}/{max_longos} | Shorts: {shorts_hoje}/{max_shorts}")

    if modo == "longo":
        return "longo" if longos_hoje < max_longos else None
    if modo == "short":
        return "shorts" if shorts_hoje < max_shorts else None

    if longos_hoje < max_longos:
        return "longo"
    if shorts_hoje < max_shorts:
        return "shorts"
    return None


def executar_agente(modo: str = "auto", dry_run: bool = False):
    cfg = carregar_config()
    canal_nome = cfg["canal"]["nome"]
    print(f"[INÍCIO] Canal: {canal_nome} | Nicho: {cfg['canal']['nicho']} | Modo: {modo}")

    formato = _decidir_proximo_formato(cfg, modo)
    if not formato:
        print("[LIMITE] Meta diária já atingida para o formato solicitado. Encerrando.")
        return

    try:
        # 1. Obtém roteiro: primeiro tenta .txt local; se acabou, gera automaticamente via Gemini API
        nome_roteiro, titulo, texto_narracao = _selecionar_roteiro_local(cfg, formato)
        if not texto_narracao:
            print(" -> Sem roteiro .txt pendente; gerando roteiro e título únicos via Gemini API...")
            titulos_recentes = listar_titulos_recentes(limite=20)
            titulo, texto_narracao = gerar_roteiro_automatico(
                cfg, formato=formato, titulos_ja_usados=titulos_recentes
            )

        # Trava de segurança: nunca sobe vídeo mudo, sem legenda e com título repetido
        if not texto_narracao or not titulo:
            print(
                "[BLOQUEADO] Nenhum roteiro disponível (nem .txt novo em content/roteiros/ "
                "nem GEMINI_API_KEY configurada). Upload cancelado para evitar vídeo mudo/repetido."
            )
            return

        print(f" -> Título definido: {titulo}")

        # 2. Gera narração e legenda .ass PRIMEIRO para saber a duração exata do áudio
        os.makedirs(TEMP_DIR, exist_ok=True)
        audio_tmp = os.path.join(TEMP_DIR, "narracao.mp3")
        ass_tmp = os.path.join(TEMP_DIR, "legenda.ass")
        voz = cfg.get("narracao", {}).get("voz_edge_tts", "pt-BR-AntonioNeural")
        print(f" -> Gerando narração ({voz}) e legenda sincronizada...")
        caminho_narracao, caminho_legenda = gerar_narracao_e_legenda(
            texto=texto_narracao,
            caminho_audio=audio_tmp,
            caminho_ass=ass_tmp,
            cfg=cfg,
            formato=formato,
        )
        if not caminho_narracao:
            print("[ERRO] Falha ao gerar áudio da narração. Upload cancelado.")
            return

        duracao_audio = _obter_duracao_audio(caminho_narracao)
        edicao = cfg["edicao"]
        duracao_corte = float(
            edicao["duracao_corte_short_seg"]
            if formato == "shorts"
            else edicao["duracao_corte_longo_seg"]
        )
        # Calcula clipes exatos para cobrir toda a narração sem cortar a fala no final
        qtd_clipes_necessarios = max(4, math.ceil(duracao_audio / duracao_corte) + 1)
        print(f" -> Duração da narração: {duracao_audio:.1f}s | Clipes necessários: {qtd_clipes_necessarios}")

        # 3. Captura clipes livres de direitos suficientes para a duração real do áudio
        clipes = capturar_clipes(cfg, formato=formato, qtd_desejada=qtd_clipes_necessarios)
        if not clipes:
            print("[ERRO] Nenhum clipe encontrado. Verifique PIXABAY_API_KEY / PEXELS_API_KEY.")
            return

        # 4. Montagem, transformação única e queima de legendas com FFmpeg
        producao_id = f"{formato}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        saida_final = os.path.join(TEMP_DIR, f"{producao_id}.mp4")
        print(f" -> Montando vídeo único ({formato.upper()}) com {len(clipes)} clipes...")
        montar_video_unico(
            clipes=clipes,
            caminho_final=saida_final,
            cfg=cfg,
            formato=formato,
            caminho_narracao=caminho_narracao,
            caminho_legenda=caminho_legenda,
        )

        info_video = analisar_video(saida_final)
        print(
            f" -> Vídeo pronto: {info_video['duracao']}s "
            f"({info_video['largura']}x{info_video['altura']}) | "
            f"Formato detectado: {info_video['formato'].upper()}"
        )

        # 5. Metadados dinâmicos do nicho
        meta_cfg = cfg["metadados"]
        descricao = f"{titulo}\n\n{meta_cfg.get('descricao_rodape', '')}".strip()
        tags = list(meta_cfg.get("tags_base", []))

        if dry_run:
            print(f"[DRY-RUN] Vídeo gerado em {saida_final}. Upload no YouTube ignorado.")
            return

        # 6. Upload no YouTube
        yt_id = fazer_upload_youtube(
            caminho_arquivo=saida_final,
            titulo=titulo,
            descricao=descricao,
            tags=tags,
            eh_short=info_video["eh_short"],
            cfg=cfg,
        )

        clipes_ids = [f"{c['fonte']}_{c['id']}" for c in clipes]
        if yt_id:
            registrar_clipes_usados(clipes)
            if nome_roteiro:
                registrar_roteiro_usado(nome_roteiro)
            registrar_upload(
                producao_id=producao_id,
                formato=formato,
                titulo=titulo,
                status="postado",
                youtube_id=yt_id,
                clipes_ids=clipes_ids,
            )
        else:
            registrar_upload(
                producao_id=producao_id,
                formato=formato,
                titulo=titulo,
                status="erro_upload",
                clipes_ids=clipes_ids,
            )

    finally:
        if not dry_run:
            limpar_pasta_temp()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Agente autônomo de canal dark para YouTube")
    parser.add_argument("--modo", choices=["auto", "longo", "short"], default="auto")
    parser.add_argument("--dry-run", action="store_true", help="Gera o vídeo local sem subir ao YouTube")
    args = parser.parse_args()
    executar_agente(modo=args.modo, dry_run=args.dry_run)
