from __future__ import annotations

import json
import os
import random
import re
from typing import Any

import requests

from src.gerador_thumb_editorial import sanitizar_texto_thumb_editorial

MODELOS_GEMINI = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
]

# Catálogo de vídeos longos (8 a 11 min) voltados ao público feminino 25-45 anos
CATALOGO_LONGOS_FEMININOS: list[dict[str, Any]] = [
    {
        "titulo": "Você Cuida de Todos, Mas Quem Cuida de Você? (Psicologia Feminina)",
        "texto_thumb": "CUIDE DE SI",
        "subtitulo_thumb": "Quando amar demais vira exaustão",
        "pilar": "cuidar_de_todos_e_esquecer_de_si",
        "capitulos": [
            {
                "titulo": "O peso invisível de ser sempre a forte",
                "pasta_supabase": "01_solitude_reflection",
                "narracao": (
                    "Existe um cansaço que nenhuma noite de sono resolve. É o cansaço de ser a mulher que "
                    "antecipa o problema de todo mundo, segura a casa, acalma o parceiro, resolve no trabalho "
                    "e, quando fecha a porta do quarto, sente que ninguém perguntou se ela está bem."
                ),
            },
            {
                "titulo": "Por que aprendemos a confundir amor com sacrifício",
                "pasta_supabase": "02_calm_rituals",
                "narracao": (
                    "Desde cedo muitas mulheres foram elogiadas não por saberem dizer não, mas por aguentarem "
                    "caladas. Na psicologia emocional, isso cria um padrão silencioso: você só se sente digna "
                    "de afeto quando está sendo útil para alguém."
                ),
            },
            {
                "titulo": "Os 3 sinais de que sua intuição está pedindo pausa",
                "pasta_supabase": "03_rain_dusk_depth",
                "narracao": (
                    "Primeiro sinal: irritação repentina com pedidos pequenos que antes não incomodavam. "
                    "Segundo sinal: sensação de solidão mesmo acompanhada. Terceiro sinal: culpa imediata "
                    "toda vez que você reserva trinta minutos apenas para si."
                ),
            },
            {
                "titulo": "O que acontece nas relações quando você coloca limite",
                "pasta_supabase": "04_freedom_peace",
                "narracao": (
                    "Quem realmente te ama pode estranhar no começo, mas respeita. Quem só se beneficiava da "
                    "sua falta de limites vai chamar sua postura de frieza. E esse filtro, apesar de doer nos "
                    "primeiros dias, economiza anos da sua paz."
                ),
            },
            {
                "titulo": "Como reconstruir sua energia sem culpa",
                "pasta_supabase": "05_minimalist_luxury",
                "narracao": (
                    "Comece pequeno: uma resposta que não precisa ser imediata, um favor que você recusa com "
                    "educação e sem inventar desculpa longa, e um ritual diário que pertence só a você. "
                    "Quando você volta para o centro da própria vida, tudo ao redor se reorganiza."
                ),
            },
        ],
    },
    {
        "titulo": "Por Que o Silêncio de Uma Mulher Madura Assusta Tanto",
        "texto_thumb": "SILÊNCIO MADURO",
        "subtitulo_thumb": "O momento em que você para de implorar",
        "pilar": "silencio_elegante_e_postura",
        "capitulos": [
            {
                "titulo": "A diferença entre brigar por atenção e retirar presença",
                "pasta_supabase": "01_solitude_reflection",
                "narracao": (
                    "Enquanto você discute, envia textos longos explicando o que doeu e tenta provar seu valor, "
                    "o outro sente que ainda tem total controle sobre o seu estado emocional. O dia em que "
                    "você para de explicar e simplesmente se retira é o dia em que o jogo muda por completo."
                ),
            },
            {
                "titulo": "Por que explicar demais desgasta a sua imagem",
                "pasta_supabase": "03_rain_dusk_depth",
                "narracao": (
                    "Quem escolhe não entender raramente muda de ideia por causa de um argumento melhor. "
                    "Repetir a mesma dor para quem minimiza o que você sente apenas ensina ao seu próprio "
                    "cérebro que os seus limites são negociáveis."
                ),
            },
            {
                "titulo": "O que a sua intuição percebe antes das palavras",
                "pasta_supabase": "02_calm_rituals",
                "narracao": (
                    "A intuição feminina não é mágica — é leitura rápida de micro-sinais: mudança no tom, "
                    "demora seletiva nas respostas, promessas vagas. Ignorar esse alerta para manter a paz "
                    "aparente cobra um preço alto meses depois."
                ),
            },
            {
                "titulo": "A elegância de encerrar ciclos sem escândalo",
                "pasta_supabase": "04_freedom_peace",
                "narracao": (
                    "Você não precisa de uma última discussão para validar a sua saída. Recolher sua energia "
                    "com calma, sem indiretas nas redes sociais e sem desejar o mal, é a forma mais alta de "
                    "autorrespeito."
                ),
            },
            {
                "titulo": "A paz que chega depois da decisão",
                "pasta_supabase": "05_minimalist_luxury",
                "narracao": (
                    "Nos primeiros dias bate o silêncio estranho da falta de drama. Logo depois vem a clareza: "
                    "você não perdeu alguém que te valorizava — você recuperou o espaço onde a sua vida real "
                    "pode florescer."
                ),
            },
        ],
    },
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


def gerar_roteiro_longo_feminino(
    cfg: dict[str, Any],
    titulos_recentes: list[str] | None = None,
    permitir_api: bool = True,
) -> dict[str, Any]:
    """Gera roteiro longo de 8-11 min em 5-6 capítulos com texto_thumb anti-corte."""
    evitar = titulos_recentes or []
    api_key = os.getenv("GEMINI_API_KEY", "").strip() if permitir_api else ""

    if api_key:
        prompt = f"""
Você é roteirista chefe do canal brasileiro "Senhora Intuição" (psicologia feminina, intuição,
amor-próprio, limites emocionais e relacionamentos maduros para mulheres de 25 a 45 anos).
Tom de voz: íntimo, acolhedor, firme e elegante — como uma conversa honesta de amiga madura/psicóloga
(inspirado em Dra. Andréa Vermont e Pamela Magalhães), ZERO clichês místicos de "sal do mar" ou "perfume".

NÃO repita estes títulos recentes: {evitar[-20:]}

Crie um vídeo longo de 1.150 a 1.450 palavras (~8 a 10 minutos de narração) dividido em 5 capítulos.
Cada capítulo deve indicar qual pasta estética do Supabase combina melhor:
"01_solitude_reflection", "02_calm_rituals", "03_rain_dusk_depth", "04_freedom_peace" ou "05_minimalist_luxury".

REGRAS PARA `texto_thumb`:
- 2 a 3 palavras de alto impacto emocional em CAIXA ALTA (ex.: "CUIDE DE SI", "SILÊNCIO MADURO", "PARE DE IMPLORAR").
- PROIBIDO começar com "POR QUE A" ou terminar em artigo/preposição.

Retorne APENAS JSON válido:
{{
  "titulo": "Título forte em PT-BR (até 68 caracteres)",
  "texto_thumb": "2 A 3 PALAVRAS",
  "subtitulo_thumb": "Frase curta complementar (até 42 caracteres)",
  "capitulos": [
    {{
      "titulo": "Nome do capítulo",
      "pasta_supabase": "01_solitude_reflection",
      "narracao": "Texto profundo e fluido em PT-BR (220 a 300 palavras por capítulo)"
    }}
  ]
}}
""".strip()

        for modelo in MODELOS_GEMINI:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent?key={api_key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.75, "responseMimeType": "application/json"},
            }
            try:
                resp = requests.post(url, json=payload, timeout=50)
                if resp.status_code != 200:
                    continue
                texto = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                dados = _extrair_json(texto)
                if dados.get("titulo") and isinstance(dados.get("capitulos"), list) and dados["capitulos"]:
                    dados["texto_thumb"] = sanitizar_texto_thumb_editorial(str(dados.get("texto_thumb", "")))
                    return dados
            except Exception:
                continue

    escolhido = dict(random.choice(CATALOGO_LONGOS_FEMININOS))
    escolhido["texto_thumb"] = sanitizar_texto_thumb_editorial(str(escolhido.get("texto_thumb", "")))
    return escolhido
