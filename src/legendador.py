import shutil
import tempfile
import time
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


def _dividir_texto_em_blocos_tts(texto: str, max_chars: int = 700) -> list[str]:
    """Divide textos longos em blocos seguros respeitando parágrafos e frases."""
    limpo = re.sub(r"\s+", " ", (texto or "").strip())
    if not limpo:
        return []
    if len(limpo) <= max_chars:
        return [limpo]

    frases = re.split(r"(?<=[.!?…])\s+", limpo)
    blocos: list[str] = []
    atual = ""
    for frase in frases:
        frase = frase.strip()
        if not frase:
            continue
        if len(frase) > max_chars:
            # Quebra frase gigante por vírgulas ou palavras
            palavras = frase.split()
            for p in palavras:
                candidato = f"{atual} {p}".strip() if atual else p
                if len(candidato) > max_chars and atual:
                    blocos.append(atual)
                    atual = p
                else:
                    atual = candidato
            continue
        candidato = f"{atual} {frase}".strip() if atual else frase
        if len(candidato) > max_chars and atual:
            blocos.append(atual)
            atual = frase
        else:
            atual = candidato
    if atual:
        blocos.append(atual)
    return blocos


def _concatenar_mp3s(arquivos: list[str], destino: str) -> bool:
    """Concatena múltiplos MP3s usando FFmpeg concat demuxer (fallback binário)."""
    if not arquivos:
        return False
    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)
    if len(arquivos) == 1:
        shutil.copyfile(arquivos[0], destino)
        return os.path.exists(destino) and os.path.getsize(destino) > 0

    lista_path = destino + ".concat.txt"
    try:
        with open(lista_path, "w", encoding="utf-8") as lf:
            for arq in arquivos:
                safe = arq.replace("'", "'\\''")
                lf.write(f"file '{safe}'\n")
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", lista_path, "-c", "copy", destino,
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode == 0 and os.path.exists(destino) and os.path.getsize(destino) > 0:
            return True
    except Exception:
        pass
    finally:
        if os.path.exists(lista_path):
            try:
                os.remove(lista_path)
            except OSError:
                pass

    # Fallback: concatenação direta de bytes MP3
    with open(destino, "wb") as out_f:
        for arq in arquivos:
            with open(arq, "rb") as in_f:
                out_f.write(in_f.read())
    return os.path.exists(destino) and os.path.getsize(destino) > 0


async def _sintetizar_bloco_edge_tts(
    edge_tts_mod: Any,
    texto_bloco: str,
    voz: str,
    destino_mp3: str,
    rate: str = "+0%",
    pitch: str = "+0Hz",
    tentativas: int = 4,
) -> list[dict[str, Any]]:
    """Sintetiza um bloco no Edge TTS com retry + backoff contra IncompleteAudio (1006)."""
    ultimo_erro: Exception | None = None
    for tentativa in range(1, tentativas + 1):
        palavras_bloco: list[dict[str, Any]] = []
        try:
            kwargs: dict[str, Any] = {"boundary": "WordBoundary"}
            if rate and rate != "+0%":
                kwargs["rate"] = rate
            if pitch and pitch != "+0Hz":
                kwargs["pitch"] = pitch
            communicate = edge_tts_mod.Communicate(texto_bloco, voz, **kwargs)
            with open(destino_mp3, "wb") as audio_file:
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
                                palavras_bloco.append({
                                    "inicio": inicio_s,
                                    "fim": inicio_s + duracao_s,
                                    "texto": palavra,
                                })
            if os.path.exists(destino_mp3) and os.path.getsize(destino_mp3) > 0:
                return palavras_bloco
            raise RuntimeError("Edge TTS retornou arquivo MP3 vazio.")
        except Exception as exc:
            ultimo_erro = exc
            if os.path.exists(destino_mp3):
                try:
                    os.remove(destino_mp3)
                except OSError:
                    pass
            if tentativa < tentativas:
                espera = 1.5 * tentativa
                print(
                    f"    [AVISO] Falha no Edge TTS (tentativa {tentativa}/{tentativas}: "
                    f"{type(exc).__name__}). Tentando novamente em {espera:.1f}s..."
                )
                await asyncio.sleep(espera)

    if ultimo_erro is not None:
        raise ultimo_erro
    raise RuntimeError("Falha desconhecida ao sintetizar áudio no Edge TTS.")


def gerar_narracao_e_legenda(
    texto: str,
    caminho_audio: str,
    caminho_ass: str,
    cfg: dict[str, Any],
    formato: str = "shorts",
) -> tuple[str | None, str | None]:
    """
    Gera narração em MP3 via edge-tts (em blocos com retry contra IncompleteAudio / erro 1006)
    e captura os timestamps exatos (WordBoundary) para legenda sincronizada .ass karaokê.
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
    rate_cfg = str(
        nar_cfg.get("rate_short", nar_cfg.get("velocidade", "+0%"))
        if eh_short
        else nar_cfg.get("rate_longo", nar_cfg.get("velocidade", "+0%"))
    ).strip()
    pitch_cfg = str(nar_cfg.get("tom", "+0Hz")).strip()

    blocos_texto = _dividir_texto_em_blocos_tts(texto, max_chars=700)
    if not blocos_texto:
        return None, None

    palavras_tempo: list[dict[str, Any]] = []
    arquivos_partes: list[str] = []
    tmp_dir = tempfile.mkdtemp(prefix="edge_tts_chunks_")

    try:
        async def _run_todos() -> None:
            offset_acumulado = 0.0
            for idx, bloco in enumerate(blocos_texto):
                parte_mp3 = os.path.join(tmp_dir, f"parte_{idx:03d}.mp3")
                palavras_parte = await _sintetizar_bloco_edge_tts(
                    edge_tts_mod=edge_tts,
                    texto_bloco=bloco,
                    voz=voz,
                    destino_mp3=parte_mp3,
                    rate=rate_cfg,
                    pitch=pitch_cfg,
                    tentativas=4,
                )
                arquivos_partes.append(parte_mp3)

                for item in palavras_parte:
                    palavras_tempo.append({
                        "inicio": float(item["inicio"]) + offset_acumulado,
                        "fim": float(item["fim"]) + offset_acumulado,
                        "texto": str(item["texto"]),
                    })

                dur_parte = _obter_duracao_audio(parte_mp3)
                if dur_parte <= 0 and palavras_parte:
                    dur_parte = float(palavras_parte[-1]["fim"]) + 0.18
                offset_acumulado += max(0.0, dur_parte)

        asyncio.run(_run_todos())

        if not _concatenar_mp3s(arquivos_partes, caminho_audio):
            return None, None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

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