from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

from src.gerador_thumb_universal_v4 import sanitizar_texto_capa

MODELOS_GEMINI = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
]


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


def gerar_historia_documental_v4(
    canal_chave: str,
    preset_canal: dict[str, Any],
    tema_opcional: str = "",
    titulos_recentes: list[str] | None = None,
) -> dict[str, Any] | None:
    """
    Gera um mini-documentário de 8 a 11 minutos (1.250 a 1.650 palavras) em 5 atos com:
    - marcação de emoção por ato (`gancho`, `tensao`, `investigacao`, `climax`, `reflexao`)
      para o narrador expressivo modular velocidade, tom e pausas;
    - 3 queries visuais literais por ato (15 cenas alinhadas ao texto — zero skate/túnel neon);
    - `texto_capa` validado de 2 a 3 palavras fortes.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    estilo = str(preset_canal.get("estilo_narrativo", "Documentário investigativo envolvente em PT-BR"))
    bloqueados = preset_canal.get("termos_bloqueados_visuais", [])
    evitar = (titulos_recentes or [])[-25:]
    foco_tema = f"Tema obrigatório: {tema_opcional}." if tema_opcional.strip() else "Escolha uma história REAL, famosa e cinematográfica deste nicho."

    prompt = f"""
Você é roteirista e diretor de documentários do canal brasileiro "{preset_canal.get('selo', canal_chave)}".
Estilo obrigatório: {estilo}
{foco_tema}
NÃO repita estes títulos recentes: {evitar}

REGRAS PARA SAIR DA ZONA MORTA DE 2 MINUTOS E PRENDER ATENÇÃO POR 8 A 11 MINUTOS:
1) Escreva entre 1.250 e 1.600 palavras no total, divididas em EXATAMENTE 5 atos:
   - Ato 1 (emocao: "gancho"): abra no meio da ação ou no detalhe mais chocante (zero "olá pessoal").
   - Ato 2 (emocao: "investigacao"): contexto real, personagens, datas e o que estava em jogo.
   - Ato 3 (emocao: "tensao"): o conflito escalando, erros, pressões ou bastidores pouco contados.
   - Ato 4 (emocao: "climax"): a virada decisiva contada com paixão, ritmo incisivo e frases curtas de impacto.
   - Ato 5 (emocao: "reflexao"): consequência real até hoje + fechamento memorável.
2) Use frases naturais para voz falada, com perguntas retóricas e pausas pontuadas (., ?, !).
3) Para CADA ato, forneça 3 `queries_visuais` em inglês que RETRATEM literalmente a cena falada.
   PROIBIDO sugerir cenas genéricas como {bloqueados}.
4) `texto_capa`: 2 a 3 palavras fortes em CAIXA ALTA que gerem curiosidade (NUNCA corte em "POR QUE A").

Retorne APENAS JSON válido:
{{
  "titulo": "Título forte, realista e clicável (até 68 caracteres)",
  "texto_capa": "2 A 3 PALAVRAS",
  "subtitulo_capa": "Complemento curto (até 42 caracteres)",
  "descricao": "Descrição rica em PT-BR (3 frases) + convite para comentário",
  "atos": [
    {{
      "titulo": "Nome do capítulo para o YouTube",
      "emocao": "gancho|investigacao|tensao|climax|reflexao",
      "queries_visuais": ["literal scene 1", "literal scene 2", "literal scene 3"],
      "narracao": "Texto profundo e expressivo deste ato (240 a 330 palavras)"
    }}
  ]
}}
""".strip()

    for modelo in MODELOS_GEMINI:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.78, "responseMimeType": "application/json"},
        }
        try:
            resp = requests.post(url, json=payload, timeout=55)
            if resp.status_code != 200:
                continue
            texto = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            dados = _extrair_json(texto)
            if dados.get("titulo") and isinstance(dados.get("atos"), list) and len(dados["atos"]) >= 4:
                dados["texto_capa"] = sanitizar_texto_capa(str(dados.get("texto_capa", "")))
                return dados
        except Exception:
            continue
    return None
