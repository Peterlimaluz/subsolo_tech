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
    """Agrupa palavras em blocos curtos respeitando pontuação e limite de palavras."""
    blocos = []
    atual: list[dict] = []

    for item in palavras_com_tempo:
        atual.append(item)
        texto_palavra = item["texto"]
        termina_frase = bool(re.search(r"[.!?;:]$", texto_palavra))

        if len(atual) >= max_palavras or termina_frase:
            blocos.append({
                "inicio": atual[0]["inicio"],
                "fim": max(atual[-1]["fim"], atual[0]["inicio"] + 0.25),
                "texto": " ".join(p["texto"] for p in atual),
            })
            atual = []

    if atual:
        blocos.append({
            "inicio": atual[0]["inicio"],
            "fim": max(atual[-1]["fim"], atual[0]["inicio"] + 0.25),
            "texto": " ".join(p["texto"] for p in atual),
        })

    return blocos


def _blocos_proporcionais(texto: str, duracao_total: float, max_palavras: int) -> list[dict]:
    """Fallback quando a voz não emite WordBoundary: distribui blocos proporcionalmente ao tamanho."""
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
        })
        cursor += fatia

    return blocos


def escrever_arquivo_ass(
    blocos: list[dict],
    caminho_ass: str,
    cfg: dict,
    formato: str = "shorts",
) -> str:
    """Gera arquivo .ass estilizado para Shorts (9:16) ou Longo (16:9)."""
    leg_cfg = cfg.get("legendas", {})
    eh_short = formato == "shorts"
    play_res_x, play_res_y = (1080, 1920) if eh_short else (1920, 1080)

    fonte = leg_cfg.get("fonte", "DejaVu Sans")
    tamanho = int(leg_cfg.get("tamanho_short", 62) if eh_short else leg_cfg.get("tamanho_longo", 48))
    cor_primaria = leg_cfg.get("cor_primaria", "&H00FFFFFF")
    cor_contorno = leg_cfg.get("cor_contorno", "&H00000000")
    margem_v = int(
        leg_cfg.get("margem_inferior_short", 280)
        if eh_short
        else leg_cfg.get("margem_inferior_longo", 70)
    )
    maiusculas = bool(leg_cfg.get("caixa_alta_short", True)) if eh_short else False

    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{fonte},{tamanho},{cor_primaria},&H0000FFFF,{cor_contorno},&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,{margem_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    linhas = [cabecalho]
    for b in blocos:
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
    """
    Gera narração em MP3 via edge-tts e captura os timestamps exatos (WordBoundary)
    para criar a legenda sincronizada .ass sem depender de Whisper/GPU.
    """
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
        leg_cfg.get("max_palavras_short", 4)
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
                    audio_file.write(chunk["data"])
                elif tipo == "WordBoundary":
                    inicio_s = chunk["offset"] / 10_000_000.0
                    duracao_s = chunk["duration"] / 10_000_000.0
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
