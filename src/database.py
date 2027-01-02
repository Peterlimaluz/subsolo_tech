import json
import os
import re
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher

DB_PATH = os.path.join("data", "historico.json")


def normalizar_texto(texto: str) -> str:
    """Remove hashtags, emojis, pontuação e acentos para comparação anti-duplicidade."""
    t = (texto or "").lower()
    t = re.sub(r"#\S+", " ", t)
    t = re.sub(r"@\S+", " ", t)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return t


def _estrutura_inicial() -> dict:
    return {
        "uploads": {},
        "tiktok_ids_usados": {},
        "tiktok_ids_ignorados": {},
        "frases_usadas": [],
        "clipes_usados": {},
        "roteiros_usados": [],
    }


def _garantir_arquivo(db_path: str = DB_PATH):
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    if not os.path.exists(db_path):
        with open(db_path, "w", encoding="utf-8") as f:
            json.dump(_estrutura_inicial(), f, indent=2, ensure_ascii=False)


def carregar_historico(db_path: str = DB_PATH) -> dict:
    _garantir_arquivo(db_path)
    with open(db_path, "r", encoding="utf-8") as f:
        dados = json.load(f)

    if "uploads" not in dados:
        dados["uploads"] = dados.get("videos", {})
    dados.setdefault("tiktok_ids_usados", {})
    dados.setdefault("tiktok_ids_ignorados", {})
    dados.setdefault("frases_usadas", [])
    dados.setdefault("clipes_usados", {})
    dados.setdefault("roteiros_usados", [])
    return dados


def salvar_historico(dados: dict, db_path: str = DB_PATH):
    _garantir_arquivo(db_path)
    with open(db_path, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)


def tiktok_id_ja_processado(tiktok_id: str, db_path: str = DB_PATH) -> bool:
    tid = str(tiktok_id or "").strip()
    if not tid:
        return True
    dados = carregar_historico(db_path)
    if tid in dados["tiktok_ids_usados"] or tid in dados["tiktok_ids_ignorados"]:
        return True
    # Compatibilidade com chaves legadas (tiktok_<id> ou nicho_tt_<id>)
    for chave_legada in (f"tiktok_{tid}", f"nicho_tt_{tid}", tid):
        if chave_legada in dados["uploads"] or chave_legada in dados["clipes_usados"]:
            return True
    return False


def frase_similar_ja_usada(
    frase: str,
    limiar: float = 0.72,
    db_path: str = DB_PATH,
) -> tuple[bool, str | None]:
    """Verifica se a frase/legenda do TikTok já foi publicada (mesmo em vídeo diferente)."""
    norm = normalizar_texto(frase)
    if len(norm) < 12:
        return False, None

    dados = carregar_historico(db_path)
    for anterior in dados.get("frases_usadas", []):
        ant_norm = normalizar_texto(anterior)
        if not ant_norm:
            continue
        if norm == ant_norm or norm in ant_norm or ant_norm in norm:
            return True, anterior
        if SequenceMatcher(None, norm, ant_norm).ratio() >= limiar:
            return True, anterior

    return False, None


def titulo_ja_usado(titulo: str, limiar: float = 0.80, db_path: str = DB_PATH) -> bool:
    alvo = normalizar_texto(titulo)
    if not alvo:
        return False
    dados = carregar_historico(db_path)
    for item in dados.get("uploads", {}).values():
        if item.get("status") != "postado":
            continue
        existente = normalizar_texto(item.get("titulo", ""))
        if not existente:
            continue
        if existente == alvo or SequenceMatcher(None, alvo, existente).ratio() >= limiar:
            return True
    return False


def descricao_ja_usada(descricao: str, limiar: float = 0.82, db_path: str = DB_PATH) -> bool:
    alvo = normalizar_texto(descricao)
    if len(alvo) < 20:
        return False
    dados = carregar_historico(db_path)
    for item in dados.get("uploads", {}).values():
        if item.get("status") != "postado":
            continue
        existente = normalizar_texto(item.get("descricao_unica", ""))
        if existente and SequenceMatcher(None, alvo, existente).ratio() >= limiar:
            return True
    return False


def listar_titulos_recentes(limite: int = 40, db_path: str = DB_PATH) -> list[str]:
    dados = carregar_historico(db_path)
    itens = sorted(
        dados.get("uploads", {}).values(),
        key=lambda x: x.get("atualizado_em", ""),
    )
    return [i.get("titulo", "").strip() for i in itens if i.get("titulo")][-limite:]


def registrar_tiktok_ignorado(tiktok_id: str, motivo: str, db_path: str = DB_PATH):
    dados = carregar_historico(db_path)
    dados["tiktok_ids_ignorados"][str(tiktok_id)] = {
        "motivo": motivo,
        "registrado_em": datetime.now().isoformat(),
    }
    salvar_historico(dados, db_path)


def registrar_upload_tiktok(
    tiktok_id: str,
    url_tiktok: str,
    frase_original: str,
    titulo: str,
    descricao_unica: str,
    status: str,
    youtube_id: str | None = None,
    db_path: str = DB_PATH,
):
    dados = carregar_historico(db_path)
    agora = datetime.now().isoformat()
    producao_id = f"tiktok_{tiktok_id}"

    dados["uploads"][producao_id] = {
        "formato": "shorts",
        "tiktok_id": str(tiktok_id),
        "url_tiktok": url_tiktok,
        "frase_original": frase_original,
        "titulo": titulo,
        "descricao_unica": descricao_unica,
        "status": status,
        "youtube_id": youtube_id,
        "url_youtube": f"https://youtu.be/{youtube_id}" if youtube_id else None,
        "atualizado_em": agora,
    }

    if status == "postado":
        dados["tiktok_ids_usados"][str(tiktok_id)] = {
            "url_tiktok": url_tiktok,
            "youtube_id": youtube_id,
            "usado_em": agora,
        }
        norm = normalizar_texto(frase_original)
        if len(norm) >= 12:
            dados["frases_usadas"].append(frase_original.strip())

    salvar_historico(dados, db_path)


def contar_uploads_hoje(formato: str | None = None, db_path: str = DB_PATH) -> int:
    dados = carregar_historico(db_path)
    hoje = datetime.now().strftime("%Y-%m-%d")
    total = 0
    for item in dados.get("uploads", {}).values():
        if item.get("status") != "postado":
            continue
        if not item.get("atualizado_em", "").startswith(hoje):
            continue
        if formato and item.get("formato") != formato:
            continue
        total += 1
    return total


def _normalizar_titulo(titulo: str) -> str:
    return normalizar_texto(titulo)


def clipe_ja_usado(fonte: str, clipe_id: str | int | None = None, db_path: str = DB_PATH) -> bool:
    dados = carregar_historico(db_path)
    usados = dados.get("clipes_usados", [])
    chave = f"{fonte}_{clipe_id}" if clipe_id is not None else str(fonte)
    if isinstance(usados, dict):
        return chave in usados or str(clipe_id) in usados
    if isinstance(usados, list):
        return chave in usados or (clipe_id is not None and str(clipe_id) in usados)
    return False


def registrar_clipes_usados(clipes: list[dict], db_path: str = DB_PATH) -> None:
    dados = carregar_historico(db_path)
    usados = dados.setdefault("clipes_usados", [])
    if not isinstance(usados, list):
        usados = []
        dados["clipes_usados"] = usados
    for c in clipes:
        if isinstance(c, dict):
            cid = f"{c.get('fonte', 'src')}_{c.get('id', '')}".strip("_")
            if cid and cid not in usados:
                usados.append(cid)
    salvar_historico(dados, db_path)


def roteiro_ja_usado(nome_roteiro: str, db_path: str = DB_PATH) -> bool:
    dados = carregar_historico(db_path)
    usados = dados.get("roteiros_usados", [])
    return nome_roteiro in usados if isinstance(usados, list) else False


def registrar_roteiro_usado(nome_roteiro: str, db_path: str = DB_PATH) -> None:
    dados = carregar_historico(db_path)
    usados = dados.setdefault("roteiros_usados", [])
    if isinstance(usados, list) and nome_roteiro not in usados:
        usados.append(nome_roteiro)
    salvar_historico(dados, db_path)


def registrar_upload(
    producao_id: str,
    formato: str,
    titulo: str,
    status: str,
    youtube_id: str | None = None,
    clipes_ids: list[str] | None = None,
    db_path: str = DB_PATH,
) -> None:
    dados = carregar_historico(db_path)
    uploads = dados.setdefault("uploads", {})
    if isinstance(uploads, dict):
        uploads[producao_id] = {
            "formato": formato,
            "titulo": titulo,
            "status": status,
            "youtube_id": youtube_id,
            "url_youtube": f"https://youtu.be/{youtube_id}" if youtube_id else None,
            "clipes_ids": list(clipes_ids or []),
            "atualizado_em": datetime.now().isoformat(),
        }
    salvar_historico(dados, db_path)