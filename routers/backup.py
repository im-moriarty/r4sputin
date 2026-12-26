"""
Endpoint que recebe os backups enviados pelos sites WordPress.

Fluxo completo:
1. O site manda o arquivo (dump do banco ou zip de arquivos) via POST,
   autenticado com a API key dele no header X-API-Key.
2. Salvamos localmente numa pasta de staging.
3. Enviamos pro Google Drive via Service Account, na pasta do cliente.
4. Se o upload der certo: atualiza o status no banco e apaga a copia
   local (a VPS e zona de transito, nao armazenamento permanente).
5. Se o upload falhar: mantem o arquivo local e marca o status como
   erro, pra nao perder o backup por falha de rede/API - da pra
   tentar reenviar depois.
"""
import os
import re
import shutil
from datetime import datetime

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException

from security import get_client_by_api_key
from database import get_connection
from drive_service import upload_file

router = APIRouter(prefix="/backup", tags=["backup"])

STAGING_DIR = "staging"
os.makedirs(STAGING_DIR, exist_ok=True)


@router.post("/upload")
def upload_backup(
    file: UploadFile = File(...),
    client: dict = Depends(get_client_by_api_key),
):
    """Recebe um arquivo de backup de um cliente autenticado."""
    if not client["drive_folder_id"]:
        raise HTTPException(
            status_code=400,
            detail="Cliente sem pasta do Drive configurada. "
                   "Cadastre o drive_folder_id antes de enviar backups.",
        )

    client_dir = os.path.join(STAGING_DIR, str(client["id"]))
    os.makedirs(client_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    # Keep only the base name and safe characters: the client controls file.filename.
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(file.filename or "backup"))
    filename = f"{timestamp}_{safe_name}"
    filepath = os.path.join(client_dir, filename)

    with open(filepath, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    size_bytes = os.path.getsize(filepath)

    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO backups (client_id, filename, size_bytes, status) "
            "VALUES (?, ?, ?, 'received')",
            (client["id"], filename, size_bytes),
        )
        conn.commit()
        backup_id = cursor.lastrowid

    try:
        drive_file_id = upload_file(
            local_path=filepath,
            filename=filename,
            folder_id=client["drive_folder_id"],
        )
    except Exception as e:
        with get_connection() as conn:
            conn.execute(
                "UPDATE backups SET status = 'upload_failed' WHERE id = ?",
                (backup_id,),
            )
            conn.commit()
        raise HTTPException(
            status_code=502,
            detail=f"Backup salvo localmente, mas falhou ao enviar pro Drive: {e}",
        )

    with get_connection() as conn:
        conn.execute(
            "UPDATE backups SET status = 'uploaded', drive_file_id = ? WHERE id = ?",
            (drive_file_id, backup_id),
        )
        conn.commit()

    os.remove(filepath)

    return {
        "status": "ok",
        "client": client["name"],
        "filename": filename,
        "size_bytes": size_bytes,
        "drive_file_id": drive_file_id,
    }
