"""
Endpoint que recebe os backups enviados pelos sites WordPress.

Fluxo desta fase 1 (esqueleto):
1. O site manda o arquivo (dump do banco ou zip de arquivos) via POST,
   autenticado com a API key dele no header X-API-Key.
2. Salvamos localmente numa pasta de staging.
3. TODO proxima etapa: enviar pro Google Drive via Service Account
   e so depois apagar a copia local (a VPS e zona de transito, nao
   armazenamento permanente - isso ja foi decidido na arquitetura).
"""
import os
import shutil
from datetime import datetime

from fastapi import APIRouter, UploadFile, File, Depends

from security import get_client_by_api_key
from database import get_connection

router = APIRouter(prefix="/backup", tags=["backup"])

STAGING_DIR = "staging"
os.makedirs(STAGING_DIR, exist_ok=True)


@router.post("/upload")
async def upload_backup(
    file: UploadFile = File(...),
    client: dict = Depends(get_client_by_api_key),
):
    """Recebe um arquivo de backup de um cliente autenticado."""
    client_dir = os.path.join(STAGING_DIR, str(client["id"]))
    os.makedirs(client_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{file.filename}"
    filepath = os.path.join(client_dir, filename)

    with open(filepath, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    size_bytes = os.path.getsize(filepath)

    with get_connection() as conn:
        conn.execute(
            "INSERT INTO backups (client_id, filename, size_bytes, status) "
            "VALUES (?, ?, ?, 'received')",
            (client["id"], filename, size_bytes),
        )
        conn.commit()

    # TODO: chamar funcao de upload pro Google Drive aqui (Service Account)
    # TODO: depois de confirmar sucesso no Drive, apagar o arquivo local

    return {
        "status": "ok",
        "client": client["name"],
        "filename": filename,
        "size_bytes": size_bytes,
    }
