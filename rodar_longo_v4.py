from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.pipeline_longo_v4 import executar_video_longo_v4


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa apenas o vídeo longo v4 (sem alterar Shorts).")
    parser.add_argument("--teste", action="store_true", help="Roda teste offline rápido com FFmpeg e Pillow.")
    parser.add_argument("--sem-upload", action="store_true", help="Gera vídeo e capa sem subir para o YouTube.")
    parser.add_argument("--saida", default="temp/longo_v4", help="Pasta de saída.")
    args = parser.parse_args()

    cfg_path = Path("config/nicho.json")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}

    res = executar_video_longo_v4(
        cfg_canal=cfg,
        preset_path=Path("config/preset_longo_v4.json"),
        pasta_saida=Path(args.saida),
        teste_offline=args.teste,
        publicar=not args.sem_upload and not args.teste,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
