"""
Integracao com o Google Drive via OAuth de usuario.

Usamos OAuth (em vez de Service Account) porque a conta do Drive
em uso e pessoal/gratuita - Service Accounts nao tem cota de
armazenamento proprio nesse tipo de conta (soh funciona com Shared
Drives do Google Workspace). O token foi gerado uma unica vez,
localmente, e salvo em token.json - esse arquivo e renovado
automaticamente pelo proprio codigo quando expira, contanto que
o refresh_token continue valido.
"""
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Full Drive access: needed to create folders inside a folder the app did not create.
SCOPES = ["https://www.googleapis.com/auth/drive"]
TOKEN_FILE = os.getenv("GOOGLE_TOKEN_FILE", "token.json")


def _get_drive_service():
    """Carrega o token salvo, renova se necessario, e retorna o cliente do Drive."""
    creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    return build("drive", "v3", credentials=creds)


def create_folder(name: str, parent_id: str | None = None) -> str:
    """Cria uma pasta no Drive (dentro de parent_id, se informado) e devolve o ID dela."""
    service = _get_drive_service()
    body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent_id:
        body["parents"] = [parent_id]
    folder = service.files().create(body=body, fields="id").execute()
    return folder.get("id")


def upload_file(local_path: str, filename: str, folder_id: str) -> str:
    """
    Envia um arquivo local pro Drive, dentro da pasta especificada.

    Retorna o ID do arquivo criado no Drive (util pra referencia futura,
    tipo gerar um link de download ou deletar depois na retencao GFS).
    """
    service = _get_drive_service()

    file_metadata = {
        "name": filename,
        "parents": [folder_id],
    }
    media = MediaFileUpload(local_path, resumable=True)

    uploaded_file = service.files().create(
        body=file_metadata,
        media_body=media,
        fields="id",
    ).execute()

    return uploaded_file.get("id")
