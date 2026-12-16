import os
import random
import requests
from src.database import clipe_ja_usado

TEMP_CLIPS_DIR = os.path.join("temp", "clipes")

# Bloqueia clipes com texto pronto, datas antigas, cartões comemorativos ou intros prontas
TAGS_BLOQUEADAS = {
    "new year", "happy new year", "christmas", "natal", "greeting", "birthday",
    "subscribe", "intro", "outro", "countdown", "logo", "text", "template",
    "holiday", "sale", "promo", "banner", "lower third", "title", "typography",
    "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025",
}


def _tem_tag_bloqueada(tags_str: str) -> bool:
    texto = (tags_str or "").lower()
    return any(termo in texto for termo in TAGS_BLOQUEADAS)


def _buscar_pexels(query: str, orientacao: str, duracao_min: int, largura_min: int) -> list[dict]:
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return []

    pagina = random.randint(1, 5)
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
    if resp.status_code != 200:
        print(f"    [AVISO Pexels] HTTP {resp.status_code} para '{query}'")
        return []

    resultados = []
    for vid in resp.json().get("videos", []):
        vid_id = str(vid.get("id", ""))
        duracao = float(vid.get("duration") or 0)
        if not vid_id or duracao < duracao_min or clipe_ja_usado("pexels", vid_id):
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
    aceitar_horizontal_em_short: bool = False,
) -> list[dict]:
    api_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return []

    pagina = random.randint(1, 3)
    resp = requests.get(
        "https://pixabay.com/api/videos/",
        params={
            "key": api_key,
            "q": query,
            "video_type": "film",  # Somente filmagens reais; bloqueia animações/textos prontos
            "per_page": 20,
            "page": pagina,
            "safesearch": "true",
        },
        timeout=25,
    )
    if resp.status_code != 200:
        print(f"    [AVISO Pixabay] HTTP {resp.status_code} para '{query}'")
        return []

    resultados = []
    for hit in resp.json().get("hits", []):
        vid_id = str(hit.get("id", ""))
        duracao = float(hit.get("duration") or 0)
        if not vid_id or duracao < duracao_min or clipe_ja_usado("pixabay", vid_id):
            continue

        if _tem_tag_bloqueada(hit.get("tags", "")):
            continue

        videos_dict = hit.get("videos", {})
        escolhido = videos_dict.get("medium") or videos_dict.get("large") or videos_dict.get("small")
        if not escolhido or not escolhido.get("url"):
            continue

        w = escolhido.get("width", 0)
        h = escolhido.get("height", 0)
        if w < largura_min:
            continue

        if orientacao == "portrait" and w > h:
            # No fallback para Shorts, aceita vídeo horizontal HD (o FFmpeg recorta 1080x1920)
            if not aceitar_horizontal_em_short or w < 1280:
                continue
        if orientacao == "landscape" and h > w:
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
            r.raise_for_status()
            with open(destino, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
        return os.path.exists(destino) and os.path.getsize(destino) > 50_000
    except Exception as e:
        print(f"    [ERRO Download] {e}")
        return False


def capturar_clipes(cfg: dict, formato: str = "shorts", qtd_desejada: int | None = None) -> list[dict]:
    """
    Busca e baixa clipes filmados livres de direitos comerciais (Pexels / Pixabay),
    bloqueando textos prontos/datas antigas e garantindo clipes suficientes para a narração.
    """
    os.makedirs(TEMP_CLIPS_DIR, exist_ok=True)
    captura_cfg = cfg["captura"]
    edicao_cfg = cfg["edicao"]

    eh_short = formato == "shorts"
    orientacao = "portrait" if eh_short else "landscape"
    queries = list(captura_cfg["queries_short"] if eh_short else captura_cfg["queries_longo"])
    random.shuffle(queries)

    qtd_alvo = qtd_desejada or int(
        edicao_cfg["qtd_clipes_short"] if eh_short else edicao_cfg["qtd_clipes_longo"]
    )
    duracao_min = int(captura_cfg.get("duracao_min_clipe_seg", 5))
    largura_min = int(captura_cfg.get("largura_min_px", 720))
    fontes = captura_cfg.get("fontes", ["pexels", "pixabay"])

    baixados: list[dict] = []
    ids_sessao: set[str] = set()

    # Passada 1: orientação exata; Passada 2 (se faltar clipe em Short): aceita horizontal HD
    passadas = [False, True] if eh_short else [False]

    for aceitar_horizontal in passadas:
        if len(baixados) >= qtd_alvo:
            break

        tentativas = 0
        max_tentativas = max(len(queries) * 2, 6)
        while len(baixados) < qtd_alvo and tentativas < max_tentativas:
            query = queries[tentativas % len(queries)]
            tentativas += 1

            candidatos = []
            for fonte in fontes:
                if fonte == "pexels":
                    candidatos.extend(_buscar_pexels(query, orientacao, duracao_min, largura_min))
                elif fonte == "pixabay":
                    candidatos.extend(
                        _buscar_pixabay(
                            query,
                            orientacao,
                            duracao_min,
                            largura_min,
                            aceitar_horizontal_em_short=aceitar_horizontal,
                        )
                    )

            random.shuffle(candidatos)
            for cand in candidatos:
                if len(baixados) >= qtd_alvo:
                    break
                chave = f"{cand['fonte']}_{cand['id']}"
                if chave in ids_sessao:
                    continue

                destino = os.path.join(TEMP_CLIPS_DIR, f"{chave}.mp4")
                print(f" -> Baixando clipe licenciado {chave} ({cand['query']})...")
                if _baixar_arquivo(cand["url_download"], destino):
                    cand["caminho_local"] = destino
                    baixados.append(cand)
                    ids_sessao.add(chave)

    return baixados
