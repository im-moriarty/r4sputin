"""
Modelos Pydantic - definem o formato esperado dos dados que entram
e saem da API. O FastAPI usa isso pra validar automaticamente.
"""
from pydantic import BaseModel


class ClientCreate(BaseModel):
    """O que voce manda pra cadastrar um novo cliente."""
    name: str
