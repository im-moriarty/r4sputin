"""
Modelos Pydantic - definem o formato esperado dos dados que entram
e saem da API. O FastAPI usa isso pra validar automaticamente.
"""
from pydantic import BaseModel
from typing import Optional


class ClientCreate(BaseModel):
    """O que voce manda pra cadastrar um novo cliente."""
    name: str
    drive_folder_id: Optional[str] = None
