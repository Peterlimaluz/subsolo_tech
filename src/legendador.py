import asyncio
import json
import os
import re
import subprocess
from typing import Any


def _formatar_tempo_ass(segundos: float) -> str:
    segundos = max(0.0, float(segundos))
    horas = int(segundos // 3600)
    minutos = int((segundos % 3600) // 60)
    segs = int(segundos % 60)
    centesimos = int(round((segundos - int(segundos)) * 100))
    if centesimos >= 100:
        centesimos = 99
    return f"{horas}:{minutos:02d}:{segs:02d}.{centesimos:02d}"


def _escapar_texto_ass(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").strip()


def _hex_para_ass_bgr(cor: str, padrao_ass: str = "&H0042C5F5&") -> str:
    """Converte '#RRGGBB' ou '&H00BBGGRR' para formato de override ASS '&H00BBGGRR&'."""
    c = (cor or "").strip()
    if c.upper().startswith("&H"):
        return c if c.endswith("&") else f"{c}&"
    h = c.lstrip("#")
    if len(h) == 6:
        try:
            r, g, b = h[0:2], h[2:4], h[4:6]
            int(h, 16)
            return f"&H00{b.upper()}{g.upper()}{r.upper()}&"
        except ValueError:
            pass
    return padrao_ass


def _obter_duracao_audio(caminho_audio: str) -> float:
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", caminho_audio,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    dados = json.loads(res.stdout)
    return float(dados.get("format", {}).get("duration") or 0.0)


def _agrupar_palavras(palavras_com_tempo: list[dict[str, Any]], max_palavras: int) -> list[dict[str, Any]]:
    """Agrupa palavras em blocos curtos preservando o timestamp individual de cada palavra."""
    blocos: list[dict[str, Any]] = []
    atual: list[dict[str, Any]] = []

    for item in palavras_com_tempo:
        atual.append(item)
        texto_palavra = str(item.get("texto", ""))
        termina_frase = bool(re.search(r"[.!?;:]$", texto_palavra))

        if len(atual) >= max_palavras or termina_frase:
            blocos.append({
                "inicio": float(atual[0]["inicio"]),
                "fim": max(float(atual[-1]["fim"]), float(atual[0]["inicio"]) + 0.25),
                "texto": " ".join(str(p["texto"]) for p in atual),
                "palavras": list(atual),
            })
            atual = []

    if atual:
        blocos.append({
            "inicio": float(atual[0]["inicio"]),
            "fim": max(float(atual[-1]["fim"]), float(atual[0]["inicio"]) + 0.25),
            "texto": " ".join(str(p["texto"]) for p in atual),
            "palavras": list(atual),
        })

    return blocos


def _blocos_proporcionais(texto: str, duracao_total: float, max_palavras: int) -> list[dict[str, Any]]:
    """Fallback quando a voz não emite WordBoundary: estima tempos por palavra proporcionalmente."""
    palavras = [p for p in texto.split() if p.strip()]
    if not palavras or duracao_total <= 0:
        return []

    total_chars = sum(max(len(p), 2) for p in palavras)
    cursor = 0.0
    palavras_tempo: list[dict[str, Any]] = []
    for p in palavras:
        fatia = duracao_total * (max(len(p), 2) / total_chars)
        palavras_tempo.append({
            "inicio": cursor,
            "fim": min(duracao_total, cursor + fatia),
            "texto": p,
        })
        cursor += fatia

    return _agrupar_palavras(palavras_tempo, max_palavras=max_palavras)


def escrever_arquivo_ass(
    blocos: list[dict[str, Any]],
    caminho_ass: str,
    cfg: dict[str, Any],
    formato: str = "shorts",
) -> str:
    """
    Gera arquivo .ass estilizado para Shorts (9:16) e Vídeos Longos (16:9),
    com destaque dinâmico palavra por palavra sincronizado à fala do narrador.
    """
    leg_cfg = cfg.get("legendas", {}) if isinstance(cfg.get("legendas"), dict) else {}
    ed_cfg = cfg.get("edicao", {}) if isinstance(cfg.get("edicao"), dict) else {}
    eh_short = formato == "shorts"
    play_res_x, play_res_y = (1080, 1920) if eh_short else (1920, 1080)

    fonte = str(leg_cfg.get("fonte", "DejaVu Sans"))
    tamanho = int(leg_cfg.get("tamanho_short", 62) if eh_short else leg_cfg.get("tamanho_longo", 54))
    cor_primaria = str(leg_cfg.get("cor_primaria", "&H00FFFFFF"))
    cor_contorno = str(leg_cfg.get("cor_contorno", "&H00000000"))

    # Cor de destaque da palavra falada (padrão dourado vibrante, ou cor configurada no nicho.json)
    cor_destaque_raw = str(
        leg_cfg.get("cor_destaque")
        or ed_cfg.get("cor_destaque_legenda")
        or "#F5C542"
    )
    cor_destaque_ass = _hex_para_ass_bgr(cor_destaque_raw, "&H0042C5F5&")
    destacar_palavra = bool(leg_cfg.get("destacar_palavra_ativa", True))

    margem_v = int(
        leg_cfg.get("margem_inferior_short", 280)
        if eh_short
        else leg_cfg.get("margem_inferior_longo", 76)
    )
    maiusculas = bool(leg_cfg.get("caixa_alta_short", True)) if eh_short else bool(leg_cfg.get("caixa_alta_longo", False))

    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{fonte},{tamanho},{cor_primaria},&H0000FFFF,{cor_contorno},&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,{margem_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    linhas = [cabecalho]
    for b in blocos:
        palavras_bloco = b.get("palavras")
        if destacar_palavra and isinstance(palavras_bloco, list) and palavras_bloco:
            textos_limpos = [
                _escapar_texto_ass(str(p.get("texto", ""))).upper()
                if maiusculas
                else _escapar_texto_ass(str(p.get("texto", "")))
                for p in palavras_bloco
            ]
            for idx, p in enumerate(palavras_bloco):
                ini_p = float(p.get("inicio", b["inicio"]))
                # Fecha exatamente quando a próxima palavra começa (evita piscar entre palavras)
                if idx + 1 < len(palavras_bloco):
                    fim_p = max(ini_p + 0.05, float(palavras_bloco[idx + 1].get("inicio", p.get("fim", ini_p + 0.2))))
                else:
                    fim_p = max(ini_p + 0.12, float(b.get("fim", p.get("fim", ini_p + 0.25))))

                partes: list[str] = []
                for j, tok in enumerate(textos_limpos):
                    if j == idx:
                        partes.append(f"{{\\c{cor_destaque_ass}\\fscx108\\fscy108}}{tok}{{\\r}}")
                    else:
                        partes.append(tok)

                linha_texto = " ".join(partes)
                linhas.append(
                    f"Dialogue: 0,{_formatar_tempo_ass(ini_p)},{_formatar_tempo_ass(fim_p)},Default,,0,0,0,,{linha_texto}\n"
                )
        else:
            ini = _formatar_tempo_ass(float(b["inicio"]))
            fim = _formatar_tempo_ass(float(b["fim"]))
            txt = _escapar_texto_ass(str(b["texto"]))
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
    cfg: dict[str, Any],
    formato: str = "shorts",
) -> tuple[str | None, str | None]:
    """
    Gera narração em MP3 via edge-tts e captura os timestamps exatos (WordBoundary)
    para criar a legenda sincronizada .ass com destaque palavra por palavra.
    """
    try:
        import edge_tts
    except ImportError:
        print("    [AVISO] edge-tts não instalado; seguindo sem narração/legenda automática.")
        return None, None

    nar_cfg = cfg.get("narracao", {}) if isinstance(cfg.get("narracao"), dict) else {}
    leg_cfg = cfg.get("legendas", {}) if isinstance(cfg.get("legendas"), dict) else {}
    voz = str(nar_cfg.get("voz_edge_tts", "pt-BR-AntonioNeural"))
    ativar_legenda = bool(leg_cfg.get("ativar", True))
    eh_short = formato == "shorts"
    max_palavras = int(
        leg_cfg.get("max_palavras_short", 4)
        if eh_short
        else leg_cfg.get("max_palavras_longo", 6)
    )

    palavras_tempo: list[dict[str, Any]] = []

    async def _run() -> None:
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
                    offset_raw = chunk.get("offset")
                    duracao_raw = chunk.get("duration")
                    if isinstance(offset_raw, (int, float)) and isinstance(duracao_raw, (int, float)):
                        inicio_s = float(offset_raw) / 10_000_000.0
                        duracao_s = float(duracao_raw) / 10_000_000.0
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