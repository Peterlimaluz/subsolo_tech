# Template de Automação para Canais Dark (YouTube)

Repositório template projetado para ser **duplicado por canal/conta** (1 conta + 1 projeto Google Cloud + 1 repositório), evitando conflito de cotas da API do YouTube e permitindo trocar de nicho apenas editando `config/nicho.json`.

## O que foi reaproveitado e melhorado

- **Reaproveitado:** `gerar_token.py`, `src/analisador_video.py`, `src/youtube_uploader.py` (agora sem tags fixas, com sanitização contra `invalidDescription` e tratamento de `uploadLimitExceeded`) e o fluxo de commit automático do `data/historico.json` no GitHub Actions.
- **Substituído para monetização segura (YPP):** saiu o scraping de terceiros via `yt-dlp` (`buscador_nicho.py` e `monitor_perfis.py`) e entrou `src/capturador_midia.py` usando APIs comerciais gratuitas (**Pexels** e **Pixabay**) com registro de origem dos clipes e bloqueio de repetição.
- **Narração + Legenda Sincronizada (`src/legendador.py`):** usa os eventos nativos `WordBoundary` do `edge-tts` (sem precisar de Whisper ou GPU) para gerar legendas `.ass` sincronizadas palavra por palavra, com fallback automático proporcional e posição ajustada para não colidir com os botões dos Shorts.
- **Motor de transformação (`src/transformador_video.py`):** monta o vídeo composto a partir de vários clipes curtos com ponto de corte aleatório, padronização 16:9 ou 9:16, grade de cor do nicho, vinheta, ajuste leve de ritmo, remoção de áudio/metadados de origem, marca d'água opcional, trilha livre de direitos e queima de legendas `.ass` via `libass`.

## Como subir um novo canal em 5 minutos

1. Duplique este repositório para a conta/canal desejado.
2. Edite `config/nicho.json` (nome, nicho, `queries_longo`, `queries_short`, filtro de cor, voz, estilo das legendas, tags e descrição).
3. Adicione trilhas instrumentais livres de direitos em `assets/musicas/` e, se quiser, o logo transparente em `assets/logo.png`.
4. Adicione seus roteiros `.txt` em `content/roteiros/` (Linha 1 = título, demais linhas = texto da narração). Use `longo_` ou `short_` no nome do arquivo.
5. Rode `python gerar_token.py` localmente com o `client_secret.json` daquela conta para obter o `YT_REFRESH_TOKEN`.
6. Cadastre os **Secrets** no GitHub (`Settings > Secrets and variables > Actions`):
   - `YT_CLIENT_ID`
   - `YT_CLIENT_SECRET`
   - `YT_REFRESH_TOKEN`
   - `PEXELS_API_KEY` (gratuita em pexels.com/api)
   - `PIXABAY_API_KEY` (opcional como fallback, gratuita em pixabay.com/api/docs)

## Teste local sem subir no YouTube

```bash
pip install -r requirements.txt
python main.py --modo short --dry-run
```
