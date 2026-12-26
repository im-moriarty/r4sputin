"""
Endpoints administrativos - protegidos pela sua master key (nao a dos
clientes), usados pelo bot do Telegram e por voce diretamente.

Aqui mora o poder de revogar: desativar um cliente (ou todos) impede
que os backups automaticos continuem funcionando, sem precisar mexer
em nenhum dos sites individualmente.
"""
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Header

from database import get_connection
from schemas import ClientCreate

router = APIRouter(prefix="/admin", tags=["admin"])

MASTER_KEY = os.getenv("MASTER_KEY")
if not MASTER_KEY:
    # No silent default: the repo is public, so any default here would be known to everyone.
    raise RuntimeError("MASTER_KEY is not set. Put it in the .env file before starting the app.")


def verify_master_key(x_master_key: str = Header(...)):
    """Dependency - protege todo endpoint /admin/* com sua chave mestra."""
    if x_master_key != MASTER_KEY:
        raise HTTPException(status_code=401, detail="Master key invalida")


@router.post("/clients")
def create_client(data: ClientCreate, _: None = Depends(verify_master_key)):
    """Cadastra um novo cliente e gera a API key unica dele."""
    api_key = secrets.token_urlsafe(32)
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO clients (name, api_key, drive_folder_id) VALUES (?, ?, ?)",
            (data.name, api_key, data.drive_folder_id),
        )
        conn.commit()
        client_id = cursor.lastrowid

    return {"id": client_id, "name": data.name, "api_key": api_key, "drive_folder_id": data.drive_folder_id}


@router.post("/clients/{client_id}/drive-folder")
def create_client_drive_folder(
    client_id: int,
    parent_folder_id: str | None = None,
    _: None = Depends(verify_master_key),
):
    """Cria a pasta de backups do cliente no Drive e guarda o ID dela.

    parent_folder_id: pasta existente (ex.: a pasta do cliente) onde criar a
    subpasta. Sem ele, a pasta fica na raiz da conta autorizada.
    """
    from drive_service import create_folder

    with get_connection() as conn:
        client = conn.execute(
            "SELECT name FROM clients WHERE id = ?", (client_id,)
        ).fetchone()
        if not client:
            raise HTTPException(status_code=404, detail="Cliente nao encontrado")
        folder_id = create_folder(
            f"R4sputin backups - {client['name']}", parent_id=parent_folder_id
        )
        conn.execute(
            "UPDATE clients SET drive_folder_id = ? WHERE id = ?",
            (folder_id, client_id),
        )
        conn.commit()
    return {"client_id": client_id, "drive_folder_id": folder_id}


@router.get("/status")
def get_status(_: None = Depends(verify_master_key)):
    """Lista todos os clientes com o timestamp do ultimo backup de cada um."""
    with get_connection() as conn:
        clients = conn.execute("SELECT * FROM clients").fetchall()
        result = []
        for c in clients:
            last_backup = conn.execute(
                "SELECT * FROM backups WHERE client_id = ? "
                "ORDER BY created_at DESC LIMIT 1",
                (c["id"],),
            ).fetchone()
            result.append({
                "id": c["id"],
                "name": c["name"],
                "active": bool(c["active"]),
                "last_backup": dict(last_backup) if last_backup else None,
            })
    return result


@router.post("/revoke/{client_id}")
def revoke_client(client_id: int, _: None = Depends(verify_master_key)):
    """Desativa um cliente especifico - a API key dele para de funcionar."""
    with get_connection() as conn:
        conn.execute("UPDATE clients SET active = 0 WHERE id = ?", (client_id,))
        conn.commit()
    return {"status": "revoked", "client_id": client_id}


@router.post("/revoke-all")
def revoke_all(_: None = Depends(verify_master_key)):
    """Desativa TODOS os clientes de uma vez - o botao de emergencia."""
    with get_connection() as conn:
        conn.execute("UPDATE clients SET active = 0")
        conn.commit()
    return {"status": "all revoked"}


@router.post("/restore/{client_id}")
def restore_client(client_id: int, _: None = Depends(verify_master_key)):
    """Reativa um cliente que tinha sido revogado."""
    with get_connection() as conn:
        conn.execute("UPDATE clients SET active = 1 WHERE id = ?", (client_id,))
        conn.commit()
    return {"status": "restored", "client_id": client_id}
