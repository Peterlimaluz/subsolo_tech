from __future__ import annotations

import asyncio
import importlib
import re
import subprocess
from pathlib import Path
from typing import Any

# Perfis de interpretação dramática aplicados bloco a bloco (sem soar robótico ou acelerado)
PERFIS_EMOCAO: dict[str, dict[str, Any]] = {
    "gancho": {"rate_delta": -4, "pitch_delta": -1, "pausa_apos_seg": 0.65},
    "tensao": {"rate_delta": -10, "pitch_delta": -3, "pausa_apos_seg": 0.75},
    "investigacao": {"rate_delta": -8, "pitch_delta": -2, "pausa_apos_seg": 0.45},
    "climax": {"rate_delta": -3, "pitch_delta": +1, "pausa_apos_seg": 0.80},
    "reflexao": {"rate_delta": -13, "pitch_delta": -4, "pausa_apos_seg": 0.90},
}


def _somar_pct(base_str: str, delta: int) -> str:
    m = re.search(r"-?\d+", base_str)
    base = int(m.group(0)) if m else -8
    total = max(-25, min(5, base + delta))
    return f"{total:+d}%"


def _somar_hz(base_str: str, delta: int) -> str:
    m = re.search(r"-?\d+", base_str)
    base = int(m.group(0)) if m else -3
    total = max(-10, min(6, base + delta))
    return f"{total:+d}Hz"


def _dividir_em_frases_expressivas(texto: str) -> list[str]:
    """Divide parágrafo em frases naturais preservando exclamações, perguntas e reticências."""
    limpo = " ".join(texto.strip().split())
    if not limpo:
        return []
    partes = re.split(r"(?<=[.!?…])\s+", limpo)
    frases: list[str] = []
    buffer = ""
    for p in partes:
        if not p:
            continue
        if len(buffer) + len(p) < 165:
            buffer = f"{buffer} {p}".strip()
        else:
            if buffer:
                frases.append(buffer)
            buffer = p
    if buffer:
        frases.append(buffer)
    return frases


def gerar_silencio_mp3(destino_mp3: Path, duracao_seg: float) -> Path:
    """Gera pausa real de respiração/dramaturgia via FFmpeg (edge-tts sozinho engole pausas)."""
    destino_mp3.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=24000:cl=mono",
            "-t",
            f"{max(duracao_seg, 0.15):.2f}",
            "-q:a",
            "4",
            "-c:a",
            "libmp3lame",
            str(destino_mp3),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return destino_mp3


def obter_duracao_audio(caminho: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(caminho),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return max(float(res.stdout.strip()), 0.5)


def concatenar_audios_mp3(arquivos: list[Path], saida_mp3: Path) -> Path:
    saida_mp3.parent.mkdir(parents=True, exist_ok=True)
    if len(arquivos) == 1:
        saida_mp3.write_bytes(arquivos[0].read_bytes())
        return saida_mp3
    lista_txt = saida_mp3.with_suffix(".concat.txt")
    lista_txt.write_text("\n".join(f"file '{a.resolve()}'" for a in arquivos), encoding="utf-8")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(lista_txt),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(saida_mp3),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    lista_txt.unlink(missing_ok=True)
    return saida_mp3


def narrar_ato_expressivo(
    texto: str,
    saida_mp3: Path,
    emocao: str = "investigacao",
    voz: str = "pt-BR-AntonioNeural",
    rate_base: str = "-9%",
    pitch_base: str = "-3Hz",
    modo_teste_silencio: bool = False,
) -> float:
    """
    Narrador documental com pausas reais e variação de velocidade/tom por emoção.
    Retorna a duração exata do áudio gerado em segundos.
    """
    perfil = PERFIS_EMOCAO.get(emocao, PERFIS_EMOCAO["investigacao"])
    rate_ato = _somar_pct(rate_base, int(perfil["rate_delta"]) // 2)
    pitch_ato = _somar_hz(pitch_base, int(perfil["pitch_delta"]) // 2)
    pausa_final = float(perfil["pausa_apos_seg"])

    if modo_teste_silencio:
        gerar_silencio_mp3(saida_mp3, 2.5)
        return obter_duracao_audio(saida_mp3)

    edge_tts = importlib.import_module("edge_tts")
    frases = _dividir_em_frases_expressivas(texto)
    if not frases:
        gerar_silencio_mp3(saida_mp3, 1.0)
        return 1.0

    tmp_dir = saida_mp3.parent / f"_parts_{saida_mp3.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    pecas: list[Path] = []

    async def _sintetizar(f_txt: str, dest: Path, r: str, p: str) -> None:
        com = edge_tts.Communicate(f_txt, voice=voz, rate=r, pitch=p)
        await com.save(str(dest))

    for i, frase in enumerate(frases):
        # Perguntas e exclamações ganham leve ênfase e pausa maior logo depois
        eh_enfase = frase.endswith(("?", "!"))
        r_atual = _somar_pct(rate_ato, 2 if eh_enfase else 0)
        p_atual = _somar_hz(pitch_ato, 1 if eh_enfase else 0)
        parte_mp3 = tmp_dir / f"f_{i:03d}.mp3"
        asyncio.run(_sintetizar(frase, parte_mp3, r_atual, p_atual))
        pecas.append(parte_mp3)

        pausa = 0.55 if eh_enfase else 0.32
        sil_mp3 = tmp_dir / f"s_{i:03d}.mp3"
        gerar_silencio_mp3(sil_mp3, pausa)
        pecas.append(sil_mp3)

    sil_fim = tmp_dir / "s_final.mp3"
    gerar_silencio_mp3(sil_fim, pausa_final)
    pecas.append(sil_fim)

    concatenar_audios_mp3(pecas, saida_mp3)
    for f in tmp_dir.glob("*"):
        f.unlink(missing_ok=True)
    tmp_dir.rmdir()
    return obter_duracao_audio(saida_mp3)
