import os
from dotenv import load_dotenv
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

client_id = os.getenv("YT_CLIENT_ID") or input("YT_CLIENT_ID: ").strip()
client_secret = os.getenv("YT_CLIENT_SECRET") or input("YT_CLIENT_SECRET: ").strip()

config = {
    "installed": {
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": ["http://localhost"],
    }
}

print("\nIMPORTANTE: Se este e-mail tem mais de um canal (Conta de Marca),")
print("escolha EXATAMENTE o canal desejado na tela do Google.\n")

flow = InstalledAppFlow.from_client_config(config, SCOPES)
creds = flow.run_local_server(port=0, prompt="consent")

try:
    yt = build("youtube", "v3", credentials=creds)
    resp = yt.channels().list(part="snippet", mine=True).execute()
    itens = resp.get("items", [])
    if itens:
        canal = itens[0]
        print("\n========================================")
        print(f"CANAL AUTENTICADO: {canal['snippet']['title']}")
        print(f"CHANNEL ID:        {canal['id']}")
        print("========================================")
    else:
        print("\n[AVISO] Nenhum canal encontrado nessa conta!")
except Exception as e:
    print(f"\n[AVISO] Não foi possível consultar o nome do canal: {e}")

print("\nYT_REFRESH_TOKEN (copie para os Secrets do GitHub):")
print(creds.refresh_token)
