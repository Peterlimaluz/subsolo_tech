import json
import os
import re
import unicodedata
from datetime import datetime

DB_PATH = os.path.join("data", "historico.json")


def _normalizar_titulo(titulo: str) -> str:
    texto = (titulo or "").lower()
    texto = re.sub(r"#shorts?", "", texto)
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    texto = re.sub(r"[^a-z0-9]+", " ", texto).strip()
    return texto


def _estrutura_inicial() -> dict:
    return {
        "uploads": {},
        "clipes_usados": {},
        "roteiros_usados": [],
    }


def _garantir_arquivo(db_path: str = DB_PATH):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if not os.path.exists(db_path):
        with open(db_path, "w", encoding="utf-8") as f:
            json.dump(_estrutura_inicial(), f, indent=2, ensure_ascii=False)


def carregar_historico(db_path: str = DB_PATH) -> dict:
    _garantir_arquivo(db_path)
    with open(db_path, "r", encoding="utf-8") as f:
        dados = json.load(f)

    if "uploads" not in dados:
        dados["uploads"] = dados.get("videos", {})
    dados.setdefault("clipes_usados", {})
    dados.setdefault("roteiros_usados", [])
    return dados


def salvar_historico(dados: dict, db_path: str = DB_PATH):
    _garantir_arquivo(db_path)
    with open(db_path, "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)


def clipe_ja_usado(fonte: str, clipe_id: str, db_path: str = DB_PATH) -> bool:
    dados = carregar_historico(db_path)
    chave = f"{fonte}_{clipe_id}"
    return chave in dados["clipes_usados"]


def registrar_clipes_usados(clipes: list[dict], db_path: str = DB_PATH):
    dados = carregar_historico(db_path)
    agora = datetime.now().isoformat()
    for clipe in clipes:
        chave = f"{clipe['fonte']}_{clipe['id']}"
        dados["clipes_usados"][chave] = {
            "fonte": clipe["fonte"],
            "id": str(clipe["id"]),
            "query": clipe.get("query", ""),
            "pagina_origem": clipe.get("pagina_origem", ""),
            "usado_em": agora,
        }
    salvar_historico(dados, db_path)


def roteiro_ja_usado(nome_arquivo: str, db_path: str = DB_PATH) -> bool:
    dados = carregar_historico(db_path)
    return nome_arquivo in dados["roteiros_usados"]


def registrar_roteiro_usado(nome_arquivo: str, db_path: str = DB_PATH):
    dados = carregar_historico(db_path)
    if nome_arquivo not in dados["roteiros_usados"]:
        dados["roteiros_usados"].append(nome_arquivo)
        salvar_historico(dados, db_path)


def listar_titulos_recentes(limite: int = 30, db_path: str = DB_PATH) -> list[str]:
    """Retorna os últimos títulos publicados para evitar repetição na geração automática."""
    dados = carregar_historico(db_path)
    itens = sorted(
        dados.get("uploads", {}).values(),
        key=lambda x: x.get("atualizado_em", ""),
    )
    titulos = [item.get("titulo", "").strip() for item in itens if item.get("titulo")]
    return titulos[-limite:]


def titulo_ja_usado(titulo: str, db_path: str = DB_PATH) -> bool:
    """Bloqueia upload se um título igual (ou quase idêntico) já foi postado antes."""
    alvo = _normalizar_titulo(titulo)
    if not alvo:
        return False
    dados = carregar_historico(db_path)
    for item in dados.get("uploads", {}).values():
        if item.get("status") != "postado":
            continue
        existente = _normalizar_titulo(item.get("titulo", ""))
        if existente and existente == alvo:
            return True
    return False


def registrar_upload(
    producao_id: str,
    formato: str,
    titulo: str,
    status: str,
    youtube_id: str | None = None,
    clipes_ids: list[str] | None = None,
    db_path: str = DB_PATH,
):
    dados = carregar_historico(db_path)
    dados["uploads"][producao_id] = {
        "formato": formato,
        "titulo": titulo,
        "status": status,
        "youtube_id": youtube_id,
        "url_youtube": f"https://youtu.be/{youtube_id}" if youtube_id else None,
        "clipes_ids": clipes_ids or [],
        "atualizado_em": datetime.now().isoformat(),
    }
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
