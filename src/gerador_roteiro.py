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


def _obter_modelos_gemini() -> list[str]:
    modelo_env = os.getenv("GEMINI_MODEL", "").strip()
    if modelo_env:
        return [modelo_env] + [m for m in MODELOS_GEMINI if m != modelo_env]
    return list(MODELOS_GEMINI)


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


def _montar_prompt(cfg: dict, formato: str, titulos_ja_usados: list[str] | None) -> str:
    canal_nome = cfg["canal"]["nome"]
    nicho = cfg["canal"]["nicho"]
    roteiro_cfg = cfg.get("roteiro", {})
    eh_short = formato == "shorts"

    evitar = ""
    if titulos_ja_usados:
        lista = "\n".join(f"- {t}" for t in titulos_ja_usados[-30:])
        evitar = (
            f"\nNÃO repita nem crie variações parecidas com estes títulos já publicados:\n{lista}\n"
        )

    diretrizes_nicho = roteiro_cfg.get("diretrizes", "").strip()
    exemplos_titulo = roteiro_cfg.get("exemplos_titulo", [])
    palavras_evitar = roteiro_cfg.get(
        "palavras_evitar_titulo",
        ["oculto", "oculta", "secreto", "secreta", "misterioso", "silencioso", "silenciosa"],
    )

    bloco_nicho = ""
    if diretrizes_nicho:
        bloco_nicho += f"\nDIRETRIZES ESPECÍFICAS DESTE CANAL:\n{diretrizes_nicho}\n"
    if exemplos_titulo:
        ex_str = "\n".join(f"- {e}" for e in exemplos_titulo)
        bloco_nicho += f"\nESTILOS DE TÍTULO QUE FUNCIONAM BEM NESTE CANAL (use como inspiração de formato, nunca copie):\n{ex_str}\n"

    if eh_short:
        regras_tamanho = (
            "Formato: YouTube Shorts (30 a 42 segundos de fala).\n"
            "Escreva entre 75 e 105 palavras na narração.\n"
            "Abra nos primeiros 2 segundos com uma frase direta, concreta e impossível de ignorar."
        )
    else:
        regras_tamanho = (
            "Formato: Vídeo longo de YouTube (3 a 5 minutos de fala).\n"
            "Escreva entre 480 e 720 palavras na narração, dividido em: gancho forte, "
            "3 blocos de desenvolvimento com exemplos concretos/reais e fechamento memorável."
        )

    return (
        f"Você é roteirista sênior de canais dark de altíssima retenção no YouTube Brasil.\n"
        f"Canal: {canal_nome}\n"
        f"Nicho: {nicho}\n"
        f"Idioma: Português do Brasil impecável (use acentuação correta sempre, tom natural, zero clichês robóticos).\n"
        f"{regras_tamanho}\n"
        f"{bloco_nicho}"
        f"{evitar}\n"
        f"REGRAS OBRIGATÓRIAS DE QUALIDADE:\n"
        f"- EVITE usar palavras gastas no título como: {', '.join(palavras_evitar)}. Prefira títulos específicos, concretos e curiosos.\n"
        f"- O título deve ter no máximo 72 caracteres, acentuação perfeita, sem aspas, sem hashtags e sem símbolos < ou >.\n"
        f"- A descrição deve ter 2 a 3 frases originais de SEO resumindo o assunto exato deste vídeo (sem < ou >).\n"
        f"- O campo 'texto_thumb' deve ter EXATAMENTE 2 a 4 palavras curtas em MAIÚSCULAS para capa de vídeo (ex: 'PERDA DE R$ 1.800' ou 'SALMO 91 HOJE').\n"
        f"- A narração deve ser texto corrido pronto para voz em áudio (sem [corte], sem asteriscos, sem emojis, sem listas numeradas).\n"
        f"- Responda APENAS com um JSON válido neste formato exato:\n"
        f'{{"titulo": "...", "descricao": "...", "texto_thumb": "...", "narracao": "..."}}'
    )


def _validar_resposta(dados: dict) -> tuple[str | None, str | None, str | None, str | None]:
    titulo = str(dados.get("titulo", "")).strip().strip('"').strip("'")
    narracao = str(dados.get("narracao", "")).strip()
    descricao = str(dados.get("descricao", "")).strip()
    texto_thumb = str(dados.get("texto_thumb", "")).strip().upper()

    if not titulo or len(narracao.split()) < 40:
        return None, None, None, None
    if not texto_thumb:
        texto_thumb = " ".join(titulo.split()[:3]).upper()
    return titulo, narracao, descricao or None, texto_thumb[:32]


def _chamar_gemini(prompt: str) -> tuple[str | None, str | None, str | None, str | None]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, None, None, None

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.9,
            "responseMimeType": "application/json",
        },
    }

    for modelo in _obter_modelos_gemini():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
        for tentativa in range(1, 4):
            try:
                resp = requests.post(url, params={"key": api_key}, json=payload, timeout=50)
                if resp.status_code == 404:
                    print(f"    [AVISO Gemini] Modelo {modelo} indisponível (404). Testando próximo...")
                    break
                if resp.status_code in (429, 500, 503):
                    espera = 6 * tentativa
                    print(f"    [AVISO Gemini] {modelo} HTTP {resp.status_code} (tentativa {tentativa}/3). Aguardando {espera}s...")
                    time.sleep(espera)
                    continue
                if resp.status_code != 200:
                    print(f"    [AVISO Gemini] {modelo} HTTP {resp.status_code}: {resp.text[:160]}")
                    break

                cand = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                res = _validar_resposta(_extrair_json(cand))
                if res[0]:
                    print(f"    [OK] Roteiro único gerado via Gemini ({modelo}).")
                    return res
            except Exception as e:
                print(f"    [AVISO Gemini] Erro em {modelo} (tentativa {tentativa}/3): {e}")
                time.sleep(4 * tentativa)

    return None, None, None, None


def _chamar_groq(prompt: str) -> tuple[str | None, str | None, str | None, str | None]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None, None, None, None

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    for modelo in MODELOS_GROQ:
        payload = {
            "model": modelo,
            "temperature": 0.85,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Você responde estritamente com JSON válido em Português do Brasil."},
                {"role": "user", "content": prompt},
            ],
        }
        try:
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=40,
            )
            if resp.status_code != 200:
                print(f"    [AVISO Groq] {modelo} HTTP {resp.status_code}: {resp.text[:160]}")
                continue
            conteudo = resp.json()["choices"][0]["message"]["content"]
            res = _validar_resposta(_extrair_json(conteudo))
            if res[0]:
                print(f"    [OK] Roteiro único gerado via Groq fallback ({modelo}).")
                return res
        except Exception as e:
            print(f"    [AVISO Groq] Erro em {modelo}: {e}")

    return None, None, None, None


def gerar_roteiro_automatico(
    cfg: dict,
    formato: str = "shorts",
    titulos_ja_usados: list[str] | None = None,
) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Gera (titulo, narracao, descricao_unica, texto_thumb) via Gemini,
    com fallback automático para Groq (Llama 3.3) se o Gemini der 503/timeout.
    """
    prompt = _montar_prompt(cfg, formato, titulos_ja_usados)

    res = _chamar_gemini(prompt)
    if res[0]:
        return res

    print("    [INFO] Gemini indisponível nesta execução; acionando fallback Groq...")
    res_groq = _chamar_groq(prompt)
    if res_groq[0]:
        return res_groq

    return None, None, None, None
