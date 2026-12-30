import json
import os
import re
import time
import requests

MODELOS_GEMINI = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]

MODELOS_GROQ = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
]


def _extrair_json(texto: str) -> dict:
    limpo = texto.strip()
    bloco = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", limpo, re.DOTALL)
    if bloco:
        limpo = bloco.group(1)
    inicio = limpo.find("{")
    fim = limpo.rfind("}")
    if inicio != -1 and fim != -1 and fim > inicio:
        limpo = limpo[inicio:fim + 1]
    return json.loads(limpo)


def _montar_prompt(legenda_original: str, titulos_recentes: list[str]) -> str:
    evitar = ""
    if titulos_recentes:
        lista = "\n".join(f"- {t}" for t in titulos_recentes[-35:])
        evitar = f"\nNÃO repita nem crie variações parecidas com estes títulos já publicados:\n{lista}\n"

    contexto = legenda_original.strip() if legenda_original.strip() else "Reflexão feminina sobre força, amor-próprio, intuição e postura."

    return (
        "Você é estrategista de YouTube Shorts da marca feminina 'Senhora Intuição' "
        "(força feminina, intuição, amor-próprio, limites e maturidade emocional).\n"
        f"Legenda/tema original do vídeo publicado pela autora no TikTok:\n---\n{contexto[:600]}\n---\n"
        f"{evitar}\n"
        "REGRAS OBRIGATÓRIAS:\n"
        "- Crie um TÍTULO único, elegante e forte em Português do Brasil (máximo 68 caracteres, sem hashtags, sem aspas, sem < ou >, nunca comece com 'Video' nem copie hashtags como #fyp).\n"
        "- Crie uma DESCRIÇÃO original de 2 frases curtas que contextualize a reflexão deste vídeo específico e convide mulheres a comentarem (sem < ou >).\n"
        "- Responda APENAS com JSON válido neste formato:\n"
        '{"titulo": "...", "descricao": "..."}'
    )


def _chamar_gemini(prompt: str) -> tuple[str | None, str | None]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, None
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.85, "responseMimeType": "application/json"},
    }
    for modelo in MODELOS_GEMINI:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
        for tentativa in range(1, 4):
            try:
                resp = requests.post(url, params={"key": api_key}, json=payload, timeout=45)
                if resp.status_code == 404:
                    break
                if resp.status_code in (429, 500, 503):
                    time.sleep(5 * tentativa)
                    continue
                if resp.status_code != 200:
                    break
                txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                d = _extrair_json(txt)
                titulo = str(d.get("titulo", "")).strip().strip('"').strip("'")
                desc = str(d.get("descricao", "")).strip()
                if titulo and desc:
                    print(f"    [OK] Título e descrição únicos gerados via Gemini ({modelo}).")
                    return titulo[:70], desc
            except Exception:
                time.sleep(3 * tentativa)
    return None, None


def _chamar_groq(prompt: str) -> tuple[str | None, str | None]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None, None
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    for modelo in MODELOS_GROQ:
        payload = {
            "model": modelo,
            "temperature": 0.8,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Responda apenas com JSON válido em Português do Brasil."},
                {"role": "user", "content": prompt},
            ],
        }
        try:
            resp = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload, timeout=35)
            if resp.status_code != 200:
                continue
            d = _extrair_json(resp.json()["choices"][0]["message"]["content"])
            titulo = str(d.get("titulo", "")).strip().strip('"').strip("'")
            desc = str(d.get("descricao", "")).strip()
            if titulo and desc:
                print(f"    [OK] Título e descrição únicos gerados via Groq ({modelo}).")
                return titulo[:70], desc
        except Exception:
            continue
    return None, None


def gerar_titulo_e_descricao_unicos(
    legenda_original: str,
    titulos_recentes: list[str],
) -> tuple[str | None, str | None]:
    prompt = _montar_prompt(legenda_original, titulos_recentes)
    titulo, desc = _chamar_gemini(prompt)
    if titulo and desc:
        return titulo, desc
    return _chamar_groq(prompt)