"""
Módulo de captura curada no Supabase Storage para vídeos longos da Senhora Intuição.

- Lista apenas os metadados das 5 pastas de humor visual + pasta opcional de músicas
  no bucket privado/público do Supabase (usando apenas `requests`, sem novas dependências).
- Aplica quarentena de 10 dias por clipe (via `data/historico.json`) para evitar
  repetição visual e proteger contra políticas de conteúdo repetitivo do YouTube.
- Baixa em streaming apenas os clipes necessários para o episódio do dia.

Teste rápido no terminal (com SUPABASE_URL e SUPABASE_KEY no .env):
    python src/capturador_supabase.py --testar
    python src/capturador_supabase.py --testar --baixar-amostra
"""

from __future__ import annotations

import argparse
import json
import os
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

EXTENSOES_VIDEO: tuple[str, ...] = (".mp4", ".mov", ".webm", ".mkv")
EXTENSOES_AUDIO: tuple[str, ...] = (".mp3", ".wav", ".m4a")

BUCKET_PADRAO = "senhora_intuicao"
PASTA_MUSICAS_PADRAO = "musicas"
HISTORICO_PADRAO = "data/historico.json"
TEMP_SUPABASE_DIR = "temp/supabase_clips"

PASTAS_HUMOR_PADRAO: dict[str, str] = {
    "solitude": "01_solitude_reflection",
    "rituals": "02_calm_rituals",
    "rain_dusk": "03_rain_dusk_depth",
    "freedom": "04_freedom_peace",
    "minimalist": "05_minimalist_luxury",
}

# Sequência narrativa padrão para um episódio de ~8:30 a 11:30 min:
# gancho emocional (chuva/noite) -> diagnóstico (solidão/rituais) ->
# virada prática (minimalismo/liberdade) -> fechamento de paz.
SEQUENCIA_HUMORES_EPISODIO: tuple[str, ...] = (
    "rain_dusk",
    "solitude",
    "rituals",
    "minimalist",
    "rain_dusk",
    "solitude",
    "minimalist",
    "freedom",
    "rituals",
    "solitude",
    "freedom",
    "minimalist",
    "rituals",
    "freedom",
    "freedom",
)


class SupabaseStorageError(RuntimeError):
    """Erro de comunicação ou autenticação com o Supabase Storage."""


class CapturadorSupabase:
    """Cliente leve para listar e baixar clipes curados do Supabase Storage."""

    def __init__(
        self,
        supabase_url: str | None = None,
        supabase_key: str | None = None,
        bucket: str = BUCKET_PADRAO,
        timeout: int = 45,
    ) -> None:
        url_env = (supabase_url or os.getenv("SUPABASE_URL", "")).strip().rstrip("/")
        key_env = (supabase_key or os.getenv("SUPABASE_KEY", "")).strip()

        if not url_env:
            raise ValueError(
                "SUPABASE_URL não configurado. Defina no .env ou nos Secrets do GitHub Actions "
                "(ex: https://qbnfjhfhyxhzkbpykyis.supabase.co)."
            )
        if not key_env:
            raise ValueError(
                "SUPABASE_KEY não configurado. Defina a chave service_role (bucket privado) "
                "ou anon (bucket público) no .env / Secrets."
            )

        self.supabase_url = url_env
        self.supabase_key = key_env
        self.bucket = bucket.strip("/")
        self.timeout = timeout
        self._headers: dict[str, str] = {
            "apikey": self.supabase_key,
            "Authorization": f"Bearer {self.supabase_key}",
        }

    def listar_arquivos_pasta(
        self,
        pasta: str,
        extensoes: tuple[str, ...] = EXTENSOES_VIDEO,
        limite_pagina: int = 1000,
    ) -> list[str]:
        """Retorna os caminhos completos (pasta/arquivo) dentro do bucket."""
        prefixo = pasta.strip("/")
        endpoint = f"{self.supabase_url}/storage/v1/object/list/{quote(self.bucket, safe='')}"
        arquivos: list[str] = []
        offset = 0

        while True:
            payload = {
                "prefix": prefixo,
                "limit": limite_pagina,
                "offset": offset,
                "sortBy": {"column": "name", "order": "asc"},
            }
            resp = self._requisitar_com_retry(
                "POST",
                endpoint,
                json=payload,
                headers={**self._headers, "Content-Type": "application/json"},
            )
            if resp.status_code != 200:
                raise SupabaseStorageError(
                    f"Falha ao listar '{prefixo}' no bucket '{self.bucket}' "
                    f"(HTTP {resp.status_code}): {resp.text[:300]}"
                )

            itens = resp.json()
            if not isinstance(itens, list) or not itens:
                break

            for item in itens:
                if not isinstance(item, dict):
                    continue
                nome = str(item.get("name") or "").strip()
                # Ignora placeholders do Supabase e subpastas sem id
                if not nome or nome.startswith(".") or item.get("id") is None:
                    continue
                if nome.lower().endswith(extensoes):
                    caminho = f"{prefixo}/{nome}" if prefixo else nome
                    arquivos.append(caminho)

            if len(itens) < limite_pagina:
                break
            offset += limite_pagina

        return arquivos

    def baixar_arquivo(self, caminho_remoto: str, caminho_local: str) -> str:
        """Baixa um arquivo do bucket em streaming (compatível com bucket privado)."""
        caminho_limpo = caminho_remoto.lstrip("/")
        endpoint = (
            f"{self.supabase_url}/storage/v1/object/"
            f"{quote(self.bucket, safe='')}/{quote(caminho_limpo, safe='/')}"
        )
        destino = Path(caminho_local)
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp_destino = destino.with_suffix(destino.suffix + ".part")

        resp = self._requisitar_com_retry(
            "GET",
            endpoint,
            headers=self._headers,
            stream=True,
        )
        if resp.status_code != 200:
            raise SupabaseStorageError(
                f"Falha ao baixar '{caminho_limpo}' (HTTP {resp.status_code}): {resp.text[:300]}"
            )

        total_bytes = 0
        try:
            with open(tmp_destino, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
                        total_bytes += len(chunk)
        except Exception:
            if tmp_destino.exists():
                tmp_destino.unlink(missing_ok=True)
            raise
        finally:
            resp.close()

        if total_bytes <= 0:
            tmp_destino.unlink(missing_ok=True)
            raise SupabaseStorageError(f"Arquivo baixado vazio: '{caminho_limpo}'.")

        tmp_destino.replace(destino)
        return str(destino)

    def _requisitar_com_retry(
        self,
        metodo: str,
        url: str,
        tentativas: int = 3,
        **kwargs: Any,
    ) -> requests.Response:
        ultimo_erro: Exception | None = None
        for tentativa in range(1, tentativas + 1):
            try:
                resp = requests.request(metodo, url, timeout=self.timeout, **kwargs)
                if resp.status_code in (429, 500, 502, 503, 504) and tentativa < tentativas:
                    resp.close()
                    time.sleep(2 * tentativa)
                    continue
                return resp
            except requests.RequestException as exc:
                ultimo_erro = exc
                if tentativa < tentativas:
                    time.sleep(2 * tentativa)
                    continue
                raise SupabaseStorageError(f"Erro de rede ao acessar Supabase: {exc}") from exc

        raise SupabaseStorageError(f"Falha após {tentativas} tentativas: {ultimo_erro}")


# ---------------------------------------------------------------------------
# Controle de quarentena (anti-repetição de clipes no data/historico.json)
# ---------------------------------------------------------------------------

def _ler_historico_json(caminho_historico: str) -> dict[str, Any]:
    path = Path(caminho_historico)
    if not path.exists():
        return {}
    try:
        dados = json.loads(path.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except Exception:
        return {}


def _salvar_historico_json(caminho_historico: str, dados: dict[str, Any]) -> None:
    path = Path(caminho_historico)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def carregar_mapa_uso_clipes(caminho_historico: str = HISTORICO_PADRAO) -> dict[str, str]:
    """Lê o mapa `{caminho_remoto: iso_timestamp}` de clipes usados recentemente."""
    dados = _ler_historico_json(caminho_historico)
    bruto = dados.get("clipes_supabase_usados")
    if not isinstance(bruto, dict):
        return {}
    return {str(k): str(v) for k, v in bruto.items()}


def registrar_uso_clipes(
    caminhos_remotos: list[str],
    caminho_historico: str = HISTORICO_PADRAO,
    agora: datetime | None = None,
) -> None:
    """Grava o timestamp UTC de uso dos clipes para respeitar a quarentena."""
    if not caminhos_remotos:
        return
    dados = _ler_historico_json(caminho_historico)
    mapa_raw = dados.get("clipes_supabase_usados")
    mapa: dict[str, str] = (
        {str(k): str(v) for k, v in mapa_raw.items()}
        if isinstance(mapa_raw, dict)
        else {}
    )
    ts = (agora or datetime.now(timezone.utc)).isoformat()
    for caminho in caminhos_remotos:
        mapa[caminho] = ts
    dados["clipes_supabase_usados"] = mapa
    _salvar_historico_json(caminho_historico, dados)


def _parse_iso_utc(valor: str | None) -> datetime | None:
    if not valor:
        return None
    try:
        dt = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _escolher_proximo_clipe(
    candidatos: list[str],
    mapa_uso: dict[str, str],
    ja_no_episodio: set[str],
    dias_quarentena: int = 10,
    agora: datetime | None = None,
) -> str | None:
    """
    Prioriza clipes nunca usados ou fora da quarentena (ordem aleatória).
    Se todos estiverem em quarentena (acervo ainda pequeno), escolhe o usado há mais tempo (LRU).
    """
    disponiveis = [c for c in candidatos if c not in ja_no_episodio]
    if not disponiveis:
        return None

    ref = agora or datetime.now(timezone.utc)
    limite = ref - timedelta(days=dias_quarentena)

    livres: list[str] = []
    em_quarentena: list[tuple[datetime, str]] = []

    for c in disponiveis:
        dt_uso = _parse_iso_utc(mapa_uso.get(c))
        if dt_uso is None or dt_uso <= limite:
            livres.append(c)
        else:
            em_quarentena.append((dt_uso, c))

    if livres:
        return random.choice(livres)

    em_quarentena.sort(key=lambda par: par[0])
    return em_quarentena[0][1]


# ---------------------------------------------------------------------------
# Funções de alto nível para o motor de vídeos longos
# ---------------------------------------------------------------------------

def selecionar_e_baixar_clipes_episodio(
    sequencia_humores: list[str] | tuple[str, ...] = SEQUENCIA_HUMORES_EPISODIO,
    bucket: str = BUCKET_PADRAO,
    pastas_humor: dict[str, str] | None = None,
    pasta_destino: str = TEMP_SUPABASE_DIR,
    caminho_historico: str = HISTORICO_PADRAO,
    dias_quarentena: int = 10,
    registrar_no_historico: bool = True,
    cliente: CapturadorSupabase | None = None,
) -> list[dict[str, str]]:
    """
    Lista as 5 pastas no Supabase, seleciona 1 clipe por batida emocional respeitando
    a quarentena de 10 dias (sem repetir no mesmo episódio) e baixa apenas os escolhidos.
    """
    cap = cliente or CapturadorSupabase(bucket=bucket)
    mapa_pastas = pastas_humor or PASTAS_HUMOR_PADRAO
    mapa_uso = carregar_mapa_uso_clipes(caminho_historico)

    # Lista cada pasta necessária apenas uma vez
    catalogo: dict[str, list[str]] = {}
    for humor in set(sequencia_humores):
        pasta_remota = mapa_pastas.get(humor, humor)
        catalogo[humor] = cap.listar_arquivos_pasta(pasta_remota, extensoes=EXTENSOES_VIDEO)

    # Fallback global caso alguma pasta específica ainda esteja vazia durante os uploads
    todos_clipes: list[str] = []
    for lista in catalogo.values():
        todos_clipes.extend(lista)

    if not todos_clipes:
        raise SupabaseStorageError(
            f"Nenhum vídeo encontrado nas pastas configuradas do bucket '{cap.bucket}'."
        )

    escolhidos: list[dict[str, str]] = []
    ja_no_episodio: set[str] = set()
    os.makedirs(pasta_destino, exist_ok=True)

    for indice, humor in enumerate(sequencia_humores, start=1):
        candidatos = catalogo.get(humor) or todos_clipes
        remoto = _escolher_proximo_clipe(
            candidatos=candidatos,
            mapa_uso=mapa_uso,
            ja_no_episodio=ja_no_episodio,
            dias_quarentena=dias_quarentena,
        )
        if not remoto and candidatos is not todos_clipes:
            remoto = _escolher_proximo_clipe(
                candidatos=todos_clipes,
                mapa_uso=mapa_uso,
                ja_no_episodio=ja_no_episodio,
                dias_quarentena=dias_quarentena,
            )
        if not remoto:
            break

        ja_no_episodio.add(remoto)
        ext = Path(remoto).suffix or ".mp4"
        nome_local = f"{indice:02d}_{humor}_{Path(remoto).stem[:40]}{ext}"
        caminho_local = os.path.join(pasta_destino, nome_local)

        print(f"    [Supabase] Baixando clipe {indice}/{len(sequencia_humores)}: {remoto}")
        cap.baixar_arquivo(remoto, caminho_local)
        escolhidos.append(
            {
                "humor": humor,
                "caminho_remoto": remoto,
                "caminho_local": caminho_local,
            }
        )

    if registrar_no_historico and escolhidos:
        registrar_uso_clipes(
            [item["caminho_remoto"] for item in escolhidos],
            caminho_historico=caminho_historico,
        )

    return escolhidos


def baixar_trilha_supabase(
    bucket: str = BUCKET_PADRAO,
    pasta_musicas: str = PASTA_MUSICAS_PADRAO,
    pasta_destino: str = TEMP_SUPABASE_DIR,
    caminho_historico: str = HISTORICO_PADRAO,
    dias_quarentena: int = 3,
    cliente: CapturadorSupabase | None = None,
) -> str | None:
    """Opcional: baixa uma trilha instrumental da pasta `musicas/` no bucket."""
    cap = cliente or CapturadorSupabase(bucket=bucket)
    trilhas = cap.listar_arquivos_pasta(pasta_musicas, extensoes=EXTENSOES_AUDIO)
    if not trilhas:
        return None

    mapa_uso = carregar_mapa_uso_clipes(caminho_historico)
    escolhida = _escolher_proximo_clipe(
        candidatos=trilhas,
        mapa_uso=mapa_uso,
        ja_no_episodio=set(),
        dias_quarentena=dias_quarentena,
    )
    if not escolhida:
        return None

    os.makedirs(pasta_destino, exist_ok=True)
    destino = os.path.join(pasta_destino, Path(escolhida).name)
    print(f"    [Supabase] Baixando trilha: {escolhida}")
    cap.baixar_arquivo(escolhida, destino)
    registrar_uso_clipes([escolhida], caminho_historico=caminho_historico)
    return destino


# ---------------------------------------------------------------------------
# CLI de diagnóstico rápido
# ---------------------------------------------------------------------------

def diagnosticar_bucket(
    bucket: str = BUCKET_PADRAO,
    baixar_amostra: bool = False,
) -> None:
    """Testa conexão, conta vídeos por pasta e opcionalmente baixa 1 clipe de teste."""
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    cap = CapturadorSupabase(bucket=bucket)
    print(f"[Supabase] Conectado em {cap.supabase_url} | Bucket: {cap.bucket}")

    total = 0
    primeiro_video: str | None = None
    for humor, pasta in PASTAS_HUMOR_PADRAO.items():
        arquivos = cap.listar_arquivos_pasta(pasta, extensoes=EXTENSOES_VIDEO)
        total += len(arquivos)
        if not primeiro_video and arquivos:
            primeiro_video = arquivos[0]
        print(f"  - {pasta:<26} ({humor:<10}): {len(arquivos)} vídeo(s)")

    trilhas = cap.listar_arquivos_pasta(PASTA_MUSICAS_PADRAO, extensoes=EXTENSOES_AUDIO)
    print(f"  - {PASTA_MUSICAS_PADRAO:<26} (áudio     ): {len(trilhas)} trilha(s)")
    print(f"[OK] Total de vídeos prontos no acervo: {total}")

    if baixar_amostra and primeiro_video:
        destino = os.path.join(TEMP_SUPABASE_DIR, "teste_amostra_" + Path(primeiro_video).name)
        baixado = cap.baixar_arquivo(primeiro_video, destino)
        tamanho_mb = os.path.getsize(baixado) / (1024 * 1024)
        print(f"[OK] Amostra baixada com sucesso: {baixado} ({tamanho_mb:.2f} MB)")
    elif baixar_amostra:
        print("[AVISO] Nenhum vídeo encontrado ainda para baixar amostra.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Diagnóstico do acervo curado no Supabase Storage (Senhora Intuição)."
    )
    parser.add_argument("--bucket", default=BUCKET_PADRAO, help="Nome do bucket no Supabase.")
    parser.add_argument(
        "--testar",
        action="store_true",
        help="Lista todas as 5 pastas e a pasta de músicas no Supabase.",
    )
    parser.add_argument(
        "--baixar-amostra",
        action="store_true",
        help="Baixa 1 clipe real do bucket para validar permissão de leitura.",
    )
    args = parser.parse_args()

    if args.testar or args.baixar_amostra:
        diagnosticar_bucket(bucket=args.bucket, baixar_amostra=args.baixar_amostra)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()