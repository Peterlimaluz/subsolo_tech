import asyncio
import json
import os
import re
import subprocess


def _formatar_tempo_ass(segundos: float) -> str:
    segundos = max(0.0, segundos)
    horas = int(segundos // 3600)
    minutos = int((segundos % 3600) // 60)
    segs = int(segundos % 60)
    centesimos = int(round((segundos - int(segundos)) * 100))
    if centesimos >= 100:
        centesimos = 99
    return f"{horas}:{minutos:02d}:{segs:02d}.{centesimos:02d}"


def _escapar_texto_ass(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").strip()


def _obter_duracao_audio(caminho_audio: str) -> float:
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", caminho_audio,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    dados = json.loads(res.stdout)
    return float(dados.get("format", {}).get("duration") or 0.0)


def _agrupar_palavras(palavras_com_tempo: list[dict], max_palavras: int) -> list[dict]:
    """Agrupa palavras em blocos curtos preservando timestamps individuais para karaokê."""
    blocos = []
    atual: list[dict] = []

    for item in palavras_com_tempo:
        atual.append(item)
        texto_palavra = item["texto"]
        termina_frase = bool(re.search(r"[.!?;:,]$", texto_palavra))

        if len(atual) >= max_palavras or (termina_frase and len(atual) >= 2):
            blocos.append({
                "inicio": atual[0]["inicio"],
                "fim": max(atual[-1]["fim"], atual[0]["inicio"] + 0.25),
                "texto": " ".join(p["texto"] for p in atual),
                "palavras": list(atual),
            })
            atual = []

    if atual:
        blocos.append({
            "inicio": atual[0]["inicio"],
            "fim": max(atual[-1]["fim"], atual[0]["inicio"] + 0.25),
            "texto": " ".join(p["texto"] for p in atual),
            "palavras": list(atual),
        })

    return blocos


def _blocos_proporcionais(texto: str, duracao_total: float, max_palavras: int) -> list[dict]:
    """Fallback quando a voz não emite WordBoundary."""
    palavras = [p for p in texto.split() if p.strip()]
    if not palavras or duracao_total <= 0:
        return []

    grupos: list[str] = []
    atual: list[str] = []
    for p in palavras:
        atual.append(p)
        if len(atual) >= max_palavras or re.search(r"[.!?;:]$", p):
            grupos.append(" ".join(atual))
            atual = []
    if atual:
        grupos.append(" ".join(atual))

    total_chars = sum(max(len(g), 1) for g in grupos)
    cursor = 0.0
    blocos = []
    for g in grupos:
        fatia = duracao_total * (max(len(g), 1) / total_chars)
        blocos.append({
            "inicio": cursor,
            "fim": min(duracao_total, cursor + fatia),
            "texto": g,
            "palavras": [],
        })
        cursor += fatia

    return blocos


def escrever_arquivo_ass(
    blocos: list[dict],
    caminho_ass: str,
    cfg: dict,
    formato: str = "shorts",
) -> str:
    """
    Gera arquivo .ass v2:
    - Shorts: zona segura (MarginV=620), fonte grande (84px), 2-3 palavras e destaque karaokê na palavra falada.
    - Longo: legenda limpa e legível na base (MarginV=90, fonte 56px).
    """
    leg_cfg = cfg.get("legendas", {})
    eh_short = formato == "shorts"
    play_res_x, play_res_y = (1080, 1920) if eh_short else (1920, 1080)

    fonte = leg_cfg.get("fonte", "DejaVu Sans")
    tamanho = int(leg_cfg.get("tamanho_short", 84) if eh_short else leg_cfg.get("tamanho_longo", 56))
    cor_primaria = leg_cfg.get("cor_primaria", "&H00FFFFFF")
    cor_destaque = leg_cfg.get("cor_destaque", "&H0000D7FF")  # Dourado/Amarelo (BGR)
    cor_contorno = leg_cfg.get("cor_contorno", "&H00000000")
    outline = 6 if eh_short else 4
    shadow = 3 if eh_short else 2
    margem_v = int(
        leg_cfg.get("margem_inferior_short", 620)
        if eh_short
        else leg_cfg.get("margem_inferior_longo", 90)
    )
    maiusculas = bool(leg_cfg.get("caixa_alta_short", True)) if eh_short else False
    usar_karaoke = bool(leg_cfg.get("karaoke_short", True)) if eh_short else False

    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{fonte},{tamanho},{cor_primaria},{cor_destaque},{cor_contorno},&H90000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,70,70,{margem_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    linhas = [cabecalho]
    for b in blocos:
        palavras = b.get("palavras") or []
        if usar_karaoke and palavras:
            # Emite 1 linha por palavra ativa dentro do bloco, destacando em cor_destaque
            for i, p_ativa in enumerate(palavras):
                ini_p = p_ativa["inicio"]
                fim_p = palavras[i + 1]["inicio"] if i + 1 < len(palavras) else b["fim"]
                if fim_p <= ini_p:
                    fim_p = ini_p + 0.12

                partes = []
                for j, p in enumerate(palavras):
                    txt_p = _escapar_texto_ass(p["texto"])
                    if maiusculas:
                        txt_p = txt_p.upper()
                    if j == i:
                        partes.append(f"{{\\c{cor_destaque}&}}{txt_p}{{\\c{cor_primaria}&}}")
                    else:
                        partes.append(txt_p)

                linha_txt = " ".join(partes)
                linhas.append(
                    f"Dialogue: 0,{_formatar_tempo_ass(ini_p)},{_formatar_tempo_ass(fim_p)},Default,,0,0,0,,{linha_txt}\n"
                )
        else:
            ini = _formatar_tempo_ass(b["inicio"])
            fim = _formatar_tempo_ass(b["fim"])
            txt = _escapar_texto_ass(b["texto"])
            if maiusculas:
                txt = txt.upper()
            linhas.append(f"Dialogue: 0,{ini},{fim},Default,,0,0,0,,{txt}\n")

    os.makedirs(os.path.dirname(caminho_ass) or ".", exist_ok=True)
    with open(caminho_ass, "w", encoding="utf-8") as f:
        f.writelines(linhas)

    return caminho_ass


def gerar_narracao_e_legenda(
    texto: str,
    caminho_audio: str,
    caminho_ass: str,
    cfg: dict,
    formato: str = "shorts",
) -> tuple[str | None, str | None]:
    """Gera narração em MP3 via edge-tts e legenda sincronizada .ass com karaokê nos Shorts."""
    try:
        import edge_tts
    except ImportError:
        print("    [AVISO] edge-tts não instalado; seguindo sem narração/legenda automática.")
        return None, None

    voz = cfg.get("narracao", {}).get("voz_edge_tts", "pt-BR-AntonioNeural")
    leg_cfg = cfg.get("legendas", {})
    ativar_legenda = bool(leg_cfg.get("ativar", True))
    eh_short = formato == "shorts"
    max_palavras = int(
        leg_cfg.get("max_palavras_short", 3)
        if eh_short
        else leg_cfg.get("max_palavras_longo", 6)
    )

    palavras_tempo: list[dict] = []

    async def _run():
        communicate = edge_tts.Communicate(texto, voz, boundary="WordBoundary")
        os.makedirs(os.path.dirname(caminho_audio) or ".", exist_ok=True)
        with open(caminho_audio, "wb") as audio_file:
            async for chunk in communicate.stream():
                tipo = chunk.get("type")
                if tipo == "audio":
                    dados_audio = chunk.get("data")
                    if isinstance(dados_audio, (bytes, bytearray)):
                        audio_file.write(dados_audio)
                elif tipo == "WordBoundary":
                    offset = chunk.get("offset")
                    duracao = chunk.get("duration")
                    if isinstance(offset, (int, float)) and isinstance(duracao, (int, float)):
                        inicio_s = float(offset) / 10_000_000.0
                        duracao_s = float(duracao) / 10_000_000.0
                        palavra = str(chunk.get("text", "")).strip()
                        if palavra:
                            palavras_tempo.append({
                                "inicio": inicio_s,
                                "fim": inicio_s + duracao_s,
                                "texto": palavra,
                            })

    asyncio.run(_run())

    if not os.path.exists(caminho_audio) or os.path.getsize(caminho_audio) == 0:
        return None, None

    if not ativar_legenda:
        return caminho_audio, None

    if palavras_tempo:
        blocos = _agrupar_palavras(palavras_tempo, max_palavras=max_palavras)
    else:
        duracao_audio = _obter_duracao_audio(caminho_audio)
        blocos = _blocos_proporcionais(texto, duracao_audio, max_palavras=max_palavras)

    if not blocos:
        return caminho_audio, None

    escrever_arquivo_ass(blocos, caminho_ass, cfg, formato=formato)
    return caminho_audio, caminho_ass
