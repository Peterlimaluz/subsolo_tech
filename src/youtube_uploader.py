import os
import re
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _sanitizar_texto(texto: str) -> str:
    """Remove caracteres proibidos pela API do YouTube (< e >) para evitar invalidDescription."""
    limpo = re.sub(r"[<>]", "", texto or "")
    return limpo.strip()


def _obter_servico_youtube():
    client_id = os.getenv("YT_CLIENT_ID")
    client_secret = os.getenv("YT_CLIENT_SECRET")
    refresh_token = os.getenv("YT_REFRESH_TOKEN")

    if not all([client_id, client_secret, refresh_token]):
        raise RuntimeError(
            "Defina YT_CLIENT_ID, YT_CLIENT_SECRET e YT_REFRESH_TOKEN no .env ou Secrets."
        )

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def formatar_metadados(
    titulo: str,
    descricao: str,
    tags: list[str],
    eh_short: bool,
    cfg: dict | None = None,
) -> dict:
    canal_cfg = (cfg or {}).get("canal", {})
    meta_cfg = (cfg or {}).get("metadados", {})

    titulo_limpo = _sanitizar_texto(titulo)
    descricao_limpa = _sanitizar_texto(descricao)
    tags_limpas = [_sanitizar_texto(t) for t in (tags or []) if _sanitizar_texto(t)]

    if eh_short:
        if "#shorts" not in titulo_limpo.lower():
            titulo_limpo = f"{titulo_limpo[:91].strip()} #Shorts"
        hashtags = meta_cfg.get("hashtags_shorts", ["#Shorts"])
        hashtags_str = " ".join(h for h in hashtags if h.lower() not in descricao_limpa.lower())
        if hashtags_str:
            descricao_limpa = f"{descricao_limpa}\n\n{hashtags_str}".strip()
        if "Shorts" not in tags_limpas:
            tags_limpas = ["Shorts"] + tags_limpas
    else:
        titulo_limpo = titulo_limpo[:100]

    privacidade = os.getenv(
        "YT_PRIVACY_STATUS",
        canal_cfg.get("privacidade_padrao", "public"),
    )

    return {
        "snippet": {
            "title": titulo_limpo,
            "description": descricao_limpa[:5000],
            "tags": tags_limpas[:15],
            "categoryId": str(canal_cfg.get("categoria_youtube", "22")),
            "defaultLanguage": canal_cfg.get("idioma", "pt-BR"),
        },
        "status": {
            "privacyStatus": privacidade,
            "selfDeclaredMadeForKids": False,
        },
    }


def enviar_thumbnail_youtube(video_id: str, caminho_thumb: str) -> bool:
    """Aplica thumbnail customizada em vídeos longos (requer conta verificada por SMS no YouTube)."""
    if not video_id or not caminho_thumb or not os.path.exists(caminho_thumb):
        return False
    try:
        youtube = _obter_servico_youtube()
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(caminho_thumb, mimetype="image/jpeg"),
        ).execute()
        print("    [OK] Thumbnail personalizada aplicada com sucesso!")
        return True
    except HttpError as e:
        print(f"    [AVISO] Thumbnail ignorada (verifique o telefone do canal no YouTube Studio): {e}")
        return False
    except Exception as e:
        print(f"    [AVISO] Falha ao enviar thumbnail: {e}")
        return False


def fazer_upload_youtube(
    caminho_arquivo: str,
    titulo: str,
    descricao: str = "",
    tags: list[str] | None = None,
    eh_short: bool = True,
    cfg: dict | None = None,
    caminho_thumb: str | None = None,
) -> str | None:
    """
    Envia o vídeo para o YouTube via upload resumível e aplica a thumbnail (se longo).
    """
    youtube = _obter_servico_youtube()
    body = formatar_metadados(titulo, descricao, tags or [], eh_short, cfg=cfg)

    media = MediaFileUpload(
        caminho_arquivo,
        mimetype="video/mp4",
        chunksize=5 * 1024 * 1024,
        resumable=True,
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    try:
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"    Upload: {int(status.progress() * 100)}%")

        video_id = response.get("id")
        print(f"    Publicado com sucesso! https://youtu.be/{video_id}")

        if not eh_short and caminho_thumb:
            enviar_thumbnail_youtube(video_id, caminho_thumb)

        return video_id

    except HttpError as e:
        erro_str = str(e)
        if "quotaExceeded" in erro_str:
            print("    [AVISO] Cota diária da API do YouTube atingida (quotaExceeded).")
        elif "uploadLimitExceeded" in erro_str:
            print("    [AVISO] Limite diário de uploads da conta atingido (uploadLimitExceeded).")
        else:
            print(f"    [ERRO API] {e}")
        return None
