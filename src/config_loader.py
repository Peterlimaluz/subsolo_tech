import json
import os

DEFAULT_CONFIG_PATH = os.path.join("config", "nicho.json")


def carregar_config(caminho: str | None = None) -> dict:
    """
    Carrega config/nicho.json e permite sobrescrever limites básicos via variáveis de ambiente.
    """
    path = caminho or os.getenv("NICHO_CONFIG_PATH", DEFAULT_CONFIG_PATH)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Arquivo de configuração não encontrado: {path}")

    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    # Sobrescritas opcionais via ambiente (útil para testes no GitHub Actions)
    limites = cfg.setdefault("limites", {})
    if os.getenv("MAX_LONGOS_DIA"):
        limites["max_longos_dia"] = int(os.environ["MAX_LONGOS_DIA"])
    if os.getenv("MAX_SHORTS_DIA"):
        limites["max_shorts_dia"] = int(os.environ["MAX_SHORTS_DIA"])
    if os.getenv("MAX_UPLOADS_POR_EXECUCAO"):
        limites["max_uploads_por_execucao"] = int(os.environ["MAX_UPLOADS_POR_EXECUCAO"])

    return cfg
