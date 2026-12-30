from __future__ import annotations

import base64
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import requests

MODELOS_GEMINI_VISION = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]


def _extrair_frame_meio(video_path: Path, destino_jpg: Path) -> Path | None:
    """Extrai um frame aos 2.5s (ou início) para o Gemini Vision ler a frase real na tela."""
    destino_jpg.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        "2.5",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "3",
        str(destino_jpg),
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if res.returncode == 0 and destino_jpg.exists() and destino_jpg.stat().st_size > 2_000:
        return destino_jpg
    # Fallback no frame 0.5s para vídeos curtíssimos
    cmd[3] = "0.5"
    res2 = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if res2.returncode == 0 and destino_jpg.exists() and destino_jpg.stat().st_size > 2_000:
        return destino_jpg
    return None


def _extrair_json(texto: str) -> dict[str, Any]:
    limpo = texto.strip()
    bloco = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", limpo, re.DOTALL)
    if bloco:
        limpo = bloco.group(1)
    ini = limpo.find("{")
    fim = limpo.rfind("}")
    if ini != -1 and fim != -1 and fim > ini:
        limpo = limpo[ini : fim + 1]
    dados = json.loads(limpo)
    return dados if isinstance(dados, dict) else {}


def gerar_titulo_fiel_ao_video(
    video_path: Path,
    legenda_tiktok: str = "",
    titulos_recentes: list[str] | None = None,
) -> tuple[str, str]:
    """
    Lê a frase real escrita na tela do Short via Gemini Vision e gera título + descrição
    100% alinhados (eliminando títulos inventados que derrubam a retenção inicial).
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    evitar = (titulos_recentes or [])[-25:]
    frame_jpg = video_path.with_suffix(".vision_frame.jpg")
    frame_ok = _extrair_frame_meio(video_path, frame_jpg) if video_path.exists() else None

    if api_key and frame_ok:
        img_b64 = base64.b64encode(frame_ok.read_bytes()).decode("ascii")
        prompt = (
            "Leia EXATAMENTE a frase escrita dentro desta imagem de vídeo do canal feminino 'Senhora Intuição'.\n"
            f"Legenda auxiliar do post original: {legenda_tiktok[:300]}\n"
            f"Não repita estes títulos recentes: {evitar}\n"
            "REGRAS OBRIGATÓRIAS:\n"
            "1) Crie um título curto (até 58 caracteres) em PT-BR que reflita 100% a frase lida na imagem — "
            "NUNCA invente outro tema.\n"
            "2) Evite palavras genéricas repetitivas ('A elegância de...', 'A arte de...', 'A maturidade de...').\n"
            "3) Crie uma descrição de 2 frases curtas convidando mulheres a comentarem.\n"
            'Retorne APENAS JSON válido: {"frase_lida": "...", "titulo": "...", "descricao": "..."}'
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.45, "responseMimeType": "application/json"},
        }
        for modelo in MODELOS_GEMINI_VISION:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent?key={api_key}"
            try:
                resp = requests.post(url, json=payload, timeout=45)
                if resp.status_code != 200:
                    continue
                texto = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                dados = _extrair_json(texto)
                titulo = str(dados.get("titulo", "")).strip().strip('"')[:62]
                desc = str(dados.get("descricao", "")).strip()
                if titulo:
                    frame_jpg.unlink(missing_ok=True)
                    return titulo, desc or "Salve esse lembrete e comente o que você sentiu ao ler isso."
            except Exception:
                continue

    if frame_jpg.exists():
        frame_jpg.unlink(missing_ok=True)

    # Fallback seguro: usa a legenda real limpa (sem hashtags) em vez de inventar tema aleatório
    legenda_limpa = re.sub(r"#\S+", "", legenda_tiktok).strip()
    if len(legenda_limpa) >= 12:
        titulo_fb = legenda_limpa[:58].rstrip(" .,;:-")
    else:
        titulo_fb = "Lembrete importante para a sua paz hoje"
    return (
        titulo_fb,
        "Uma reflexão direta do Senhora Intuição sobre amor-próprio, limites e clareza emocional.",
    )
