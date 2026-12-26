"""
Banco de dados SQLite simples - guarda os clientes cadastrados,
suas API keys, e o historico de backups recebidos.

De proposito sem ORM (SQLAlchemy) por enquanto - SQL puro pra voce
aprender a base primeiro. Da pra migrar depois se o projeto crescer
e precisar de queries mais complexas.
"""
import sqlite3
from contextlib import contextmanager

DB_PATH = "orquestrador.db"


def init_db():
    """Cria as tabelas se ainda nao existirem. Roda uma vez ao iniciar o app."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                api_key TEXT UNIQUE NOT NULL,
                drive_folder_id TEXT,
                active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS backups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                size_bytes INTEGER,
                status TEXT DEFAULT 'received',
                drive_file_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (client_id) REFERENCES clients (id)
            )
        """)
        conn.commit()


@contextmanager
def get_connection():
    """Context manager - abre conexao, entrega, fecha sozinho no final."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # permite acessar colunas por nome
    try:
        yield conn
    finally:
        conn.close()
