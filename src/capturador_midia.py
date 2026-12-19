import os
import random
import requests
from src.database import clipe_ja_usado

TEMP_CLIPS_DIR = os.path.join("temp", "clipes")

# Bloqueia clipes com texto pronto, datas, intros e cenas fora de contexto
TAGS_BLOQUEADAS_BASE = {
    "new year", "happy new year", "christmas", "natal", "greeting", "birthday",
    "subscribe", "intro", "outro", "countdown", "logo", "text", "template",
    "holiday", "sale", "promo", "banner", "lower third", "title", "typography",
    "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025",
    "child", "children", "kid", "kids", "baby", "toddler", "toy", "toys",
    "ball pit", "playground", "party", "balloon", "balloons", "cartoon",
    "anime", "wedding", "selfie", "makeup", "living room", "sofa", "couch",
    "kitchen", "cooking", "food", "cat", "dog", "puppy", "kitten", "pet",
}


def _tem_tag_bloqueada(tags_str: str, extras: set[str], permitir: set[str]) -> bool:
    texto = (tags_str or "").lower()
    bloqueadas = (TAGS_BLOQUEADAS_BASE | extras) - permitir
    return any(termo in texto for termo in bloqueadas)


def _bate_tag_obrigatoria(tags_str: str, obrigatorias: list[str]) -> bool:
    if not obrigatorias:
        return True
    texto = (tags_str or "").lower()
    return any(tag.lower() in texto for tag in obrigatorias)


def _buscar_pexels(
    query: str,
    orientacao: str,
    duracao_min: int,
    largura_min: int,
    tags_obrigatorias: list[str],
    tags_bloqueadas_extras: set[str],
    tags_permitidas: set[str],
    ignorar_obrigatorias: bool = False,
) -> list[dict]:
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return []

    pagina = random.randint(1, 5)
    try:
        resp = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": api_key},
            params={
                "query": query,
                "orientation": orientacao,
                "per_page": 15,
                "page": pagina,
            },
            timeout=25,
        )
    except requests.RequestException as e:
        print(f"    [AVISO Pexels] Erro de rede para '{query}': {e}")
        return []

    if resp.status_code != 200:
        print(f"    [AVISO Pexels] HTTP {resp.status_code} para '{query}'")
        return []

    resultados = []
    for vid in resp.json().get("videos", []):
        vid_id = str(vid.get("id", ""))
        duracao = float(vid.get("duration") or 0)
        url_slug = str(vid.get("url", "")).lower()
        if not vid_id or duracao < duracao_min or clipe_ja_usado("pexels", vid_id):
            continue
        if _tem_tag_bloqueada(url_slug, tags_bloqueadas_extras, tags_permitidas):
            continue
        if not ignorar_obrigatorias and not _bate_tag_obrigatoria(url_slug, tags_obrigatorias):
            continue

        arquivos = [
            f for f in vid.get("video_files", [])
            if f.get("file_type") == "video/mp4"
            and (f.get("width") or 0) >= largura_min
            and (f.get("width") or 0) <= 1920
        ]
        if not arquivos:
            continue

        arquivos.sort(key=lambda x: x.get("width", 0), reverse=True)
        escolhido = arquivos[0]

        resultados.append({
            "fonte": "pexels",
            "id": vid_id,
            "url_download": escolhido["link"],
            "pagina_origem": vid.get("url", ""),
            "duracao": duracao,
            "query": query,
        })

    return resultados


def _buscar_pixabay(
    query: str,
    orientacao: str,
    duracao_min: int,
    largura_min: int,
    tags_obrigatorias: list[str],
    tags_bloqueadas_extras: set[str],
    tags_permitidas: set[str],
    aceitar_horizontal_em_short: bool = False,
    ignorar_obrigatorias: bool = False,
) -> list[dict]:
    api_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return []

    pagina = random.randint(1, 3)
    try:
        resp = requests.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": api_key,
                "q": query,
                "video_type": "film",
                "per_page": 20,
                "page": pagina,
                "safesearch": "true",
            },
            timeout=25,
        )
    except requests.RequestException as e:
        print(f"    [AVISO Pixabay] Erro de rede para '{query}': {e}")
        return []

    if resp.status_code != 200:
        print(f"    [AVISO Pixabay] HTTP {resp.status_code} para '{query}'")
        return []

    resultados = []
    for hit in resp.json().get("hits", []):
        vid_id = str(hit.get("id", ""))
        duracao = float(hit.get("duration") or 0)
        tags = hit.get("tags", "")
        if not vid_id or duracao < duracao_min or clipe_ja_usado("pixabay", vid_id):
            continue

        if _tem_tag_bloqueada(tags, tags_bloqueadas_extras, tags_permitidas):
            continue

        if not ignorar_obrigatorias and not _bate_tag_obrigatoria(tags, tags_obrigatorias):
            continue

        videos_dict = hit.get("videos", {})
        escolhido = videos_dict.get("medium") or videos_dict.get("large") or videos_dict.get("small")
        if not escolhido or not escolhido.get("url"):
            continue

        w = int(escolhido.get("width") or 0)
        h = int(escolhido.get("height") or 0)
        if w < largura_min:
            continue

        if orientacao == "portrait" and not aceitar_horizontal_em_short and w > h:
            continue

        resultados.append({
            "fonte": "pixabay",
            "id": vid_id,
            "url_download": escolhido["url"],
            "pagina_origem": hit.get("pageURL", ""),
            "duracao": duracao,
            "query": query,
        })

    return resultados


def _baixar_arquivo(url: str, destino: str) -> bool:
    try:
        with requests.get(url, stream=True, timeout=60) as r:
            if r.status_code != 200:
                return False
            with open(destino, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
        return os.path.exists(destino) and os.path.getsize(destino) > 50_000
    except Exception as e:
        print(f"    [AVISO] Falha ao baixar clipe: {e}")
        return False


def capturar_clipes(cfg: dict, formato: str = "shorts", qtd_desejada: int = 8) -> list[dict]:
    """
    Busca e baixa clipes únicos (priorizando Pexels quando disponível e aplicando
    filtro rígido de tags obrigatórias e bloqueadas no Pixabay).
    """
    os.makedirs(TEMP_CLIPS_DIR, exist_ok=True)
    cap_cfg = cfg["captura"]
    eh_short = formato == "shorts"
    orientacao = "portrait" if eh_short else "landscape"
    duracao_min = int(cap_cfg.get("duracao_min_clipe_seg", 5))
    largura_min = int(cap_cfg.get("largura_min_px", 720))

    queries = list(cap_cfg["queries_short" if eh_short else "queries_longo"])
    random.shuffle(queries)

    fontes_cfg = list(cap_cfg.get("fontes", ["pexels", "pixabay"]))
    # Se PEXELS_API_KEY estiver configurada, prioriza Pexels antes do Pixabay
    if os.getenv("PEXELS_API_KEY", "").strip() and "pexels" not in fontes_cfg:
        fontes_cfg = ["pexels"] + fontes_cfg

    tags_obrigatorias = list(cap_cfg.get("tags_obrigatorias", []))
    tags_bloqueadas_extras = {t.lower() for t in cap_cfg.get("tags_bloqueadas_extras", [])}
    tags_permitidas = {t.lower() for t in cap_cfg.get("tags_permitidas", [])}

    candidatos: list[dict] = []
    vistos: set[str] = set()

    def _adicionar(lista: list[dict]):
        random.shuffle(lista)
        for item in lista:
            chave = f"{item['fonte']}_{item['id']}"
            if chave not in vistos:
                vistos.add(chave)
                candidatos.append(item)

    # Rodada 1: busca estrita (Pexels + Pixabay com tags obrigatórias)
    for query in queries:
        if len(candidatos) >= qtd_desejada * 2:
            break
        for fonte in fontes_cfg:
            if fonte == "pexels":
                _adicionar(_buscar_pexels(query, orientacao, duracao_min, largura_min, tags_obrigatorias, tags_bloqueadas_extras, tags_permitidas))
            elif fonte == "pixabay":
                _adicionar(_buscar_pixabay(
                    query, orientacao, duracao_min, largura_min,
                    tags_obrigatorias, tags_bloqueadas_extras, tags_permitidas,
                    aceitar_horizontal_em_short=eh_short,
                ))

    # Rodada 2 (fallback se poucos clipes passaram): mantém bloqueios rígidos, relaxa apenas tags_obrigatorias
    if len(candidatos) < qtd_desejada and "pixabay" in fontes_cfg:
        print("    [INFO] Poucos clipes na rodada estrita; complementando com filtro de bloqueio ativo...")
        for query in queries:
            if len(candidatos) >= qtd_desejada * 2:
                break
            _adicionar(_buscar_pixabay(
                query, orientacao, duracao_min, largura_min,
                tags_obrigatorias, tags_bloqueadas_extras, tags_permitidas,
                aceitar_horizontal_em_short=True,
                ignorar_obrigatorias=True,
            ))

    random.shuffle(candidatos)
    baixados: list[dict] = []

    for idx, item in enumerate(candidatos):
        if len(baixados) >= qtd_desejada:
            break
        destino = os.path.join(TEMP_CLIPS_DIR, f"clipe_{idx:02d}_{item['fonte']}_{item['id']}.mp4")
        if _baixar_arquivo(item["url_download"], destino):
            item["caminho_local"] = destino
            baixados.append(item)

    return baixados
