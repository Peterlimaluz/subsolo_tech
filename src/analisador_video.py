import json
import subprocess

MAX_DURACAO_SHORTS = 60.0  # Ajuste para 180.0 se quiser Shorts de até 3 min


def analisar_video(caminho_arquivo: str) -> dict:
    """
    Usa ffprobe para extrair duração, dimensões reais e classificar
    se o vídeo deve ir para YouTube Shorts ou formato tradicional.
    """
    comando = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        caminho_arquivo,
    ]

    resultado = subprocess.run(comando, capture_output=True, text=True, check=True)
    dados = json.loads(resultado.stdout)

    stream_video = next(
        (s for s in dados.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    if not stream_video:
        raise ValueError(f"Nenhuma trilha de vídeo encontrada em: {caminho_arquivo}")

    largura = int(stream_video.get("width", 0))
    altura = int(stream_video.get("height", 0))

    rotacao = int(stream_video.get("tags", {}).get("rotate", 0))
    if not rotacao:
        for side_data in stream_video.get("side_data_list", []):
            if "rotation" in side_data:
                rotacao = abs(int(side_data["rotation"]))
                break

    if rotacao in (90, 270):
        largura, altura = altura, largura

    duracao = float(
        stream_video.get("duration")
        or dados.get("format", {}).get("duration")
        or 0.0
    )

    vertical_ou_quadrado = altura >= largura
    eh_short = vertical_ou_quadrado and 0 < duracao <= MAX_DURACAO_SHORTS

    return {
        "duracao": round(duracao, 2),
        "largura": largura,
        "altura": altura,
        "eh_short": eh_short,
        "formato": "shorts" if eh_short else "longo",
    }
