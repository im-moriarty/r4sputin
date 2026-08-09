"""
Validacao de API key dos clientes (sites WordPress).

Cada site manda sua key propria no header 'X-API-Key'. Isso e o que
substitui a autenticacao direta com o Google Drive: os sites so
conhecem essa key e o endereco do seu servidor, nunca falam com o
Drive diretamente.
"""
from fastapi import Header, HTTPException, status

from database import get_connection


def get_client_by_api_key(x_api_key: str = Header(...)):
    """
    Dependency do FastAPI - roda automaticamente antes do endpoint.
    Valida a key contra o banco e retorna os dados do cliente,
    ou barra a requisicao com 401 se a key for invalida/revogada.
    """
    with get_connection() as conn:
        client = conn.execute(
            "SELECT * FROM clients WHERE api_key = ? AND active = 1",
            (x_api_key,),
        ).fetchone()

    if not client:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key invalida ou cliente revogado",
        )
    return dict(client)
