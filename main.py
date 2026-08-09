"""
Ponto de entrada do Orquestrador Central.

Rodar localmente para testar:
    pip install -r requirements.txt
    uvicorn main:app --reload

Documentacao automatica (interativa, gerada pelo FastAPI):
    http://localhost:8000/docs
"""
from fastapi import FastAPI
from dotenv import load_dotenv

from database import init_db
from routers import backup, admin

load_dotenv()

app = FastAPI(title="Orquestrador Central - Kernel Technology")

init_db()

app.include_router(backup.router)
app.include_router(admin.router)


@app.get("/")
def root():
    return {"status": "online", "service": "orquestrador-central"}
