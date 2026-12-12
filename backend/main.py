"""Amershop: API FastAPI con Gemini y búsqueda léxica local."""

import os
import logging
import hashlib
import hmac
import json
import secrets
import threading
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends, File, Header, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Literal, Optional
from sqlalchemy.orm import Session

# Configurar logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Cargar entorno
_project_root = Path(__file__).resolve().parent
env_file_path = _project_root / ".env"
_parent_env = _project_root.parent / ".env"

if _parent_env.exists():
    load_dotenv(dotenv_path=_parent_env)
elif env_file_path.exists():
    load_dotenv(dotenv_path=env_file_path)
else:
    load_dotenv()

from config import (
    DOCUMENTS_DIR, LLM_PROVIDER, LLM_MODEL_AGENT, MAX_CHAT_HISTORY_MESSAGES,
    STORE_NAME, APP_TITLE, GOOGLE_API_KEY, PLATFORM_ADMIN_KEY, TENANT_DATA_DIR,
    CORS_ORIGINS
)
from retrieval.keyword_store import KeywordIndexManager
from agents.rag_agent import RAGAgent

# IMPORTAR COMPONENTES DE LA BASE DE DATOS
from db import (
    Base, engine, get_db, SessionLocal, User, Message, TenantStore,
    hash_password, verify_password, seed_corporate_users
)

# Crear las tablas en PostgreSQL si no existen
try:
    Base.metadata.create_all(bind=engine)
    logger.info("Tablas de base de datos verificadas/creadas con éxito.")
except Exception as e:
    logger.warning(f"No se pudieron crear las tablas al importar (se reintentará en startup): {e}")

# Crear aplicación FastAPI
app = FastAPI(
    title="Tienda IA API",
    description="API multi-tienda para agentes RAG aislados por catálogo y documentos.",
    version="3.0.0"
)

# Permitir CORS para cualquier cliente frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Variables globales para los componentes
vector_store = None
agent = None

# --- Modelos Pydantic para recibir peticiones ---
class UserRegister(BaseModel):
    username: str
    email: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str

class ChatHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class QueryRequest(BaseModel):
    prompt: str
    chat_history: List[ChatHistoryMessage] = Field(default_factory=list)
    username: Optional[str] = None  # Permite asociar el chat a un usuario logueado


class TenantStoreCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])$")
    description: str = Field(default="", max_length=500)
    currency: str = Field(default="COP", pattern=r"^[A-Z]{3}$")
    brand_color: str = Field(default="#1B4332", pattern=r"^#[0-9A-Fa-f]{6}$")
    welcome_message: str = Field(default="¿En qué puedo ayudarte?", max_length=300)


# Los índices de cada tienda se almacenan separados para impedir cruces de catálogo.
_tenant_managers: dict[str, KeywordIndexManager] = {}
_tenant_agents: dict[str, RAGAgent] = {}
_tenant_cache_lock = threading.Lock()
_SUPPORTED_UPLOADS = {".pdf", ".docx", ".xlsx", ".pptx", ".md", ".csv", ".json", ".html", ".htm"}
_MAX_UPLOAD_BYTES = 15 * 1024 * 1024
_DEMO_STORE = {
    "slug": "casa-nomada",
    "name": "Casa Nómada",
    "description": "Objetos para hacer hogar en cualquier lugar.",
    "brand_color": "#B84A32",
    "welcome_message": "Hola, soy Numa. ¿Qué rincón de tu casa quieres transformar?",
    "products": [
        {"name": "Lámpara Ocaso", "category": "Iluminación", "price": "$189.000 COP", "detail": "Lino natural y madera de roble."},
        {"name": "Jarrón Bruma", "category": "Cerámica", "price": "$96.000 COP", "detail": "Pieza artesanal esmaltada a mano."},
        {"name": "Manta Horizonte", "category": "Textiles", "price": "$145.000 COP", "detail": "Algodón tejido para noches frescas."},
    ],
}


@app.on_event("startup")
def startup_event():
    """Inicializa la BD, usuarios por defecto y el agente RAG al arrancar."""
    global vector_store, agent

    # 1. Crear tablas si no estaban listas y sembrar usuarios corporativos
    try:
        Base.metadata.create_all(bind=engine)
        db = next(get_db())
        seed_corporate_users(db)
        logger.info("Usuarios corporativos sembrados correctamente.")
    except Exception as e:
        logger.warning(f"Aviso al inicializar base de datos / usuarios: {e}")

    # 2. Inicializar sistema RAG
    try:
        vector_store = KeywordIndexManager()
        agent = RAGAgent(vector_store_manager=vector_store)
        logger.info("Agente RAG inicializado: proveedor=%s modelo=%s", LLM_PROVIDER, LLM_MODEL_AGENT)
    except Exception as e:
        logger.error(f"Error al inicializar agente RAG: {e}")

    # 3. Crear o actualizar el índice si cambió el contenido de los documentos.
    try:
        docs_path = Path(DOCUMENTS_DIR)
        if (
            vector_store
            and docs_path.is_dir()
            and not vector_store.has_current_sources(str(docs_path))
        ):
            logger.info(f"Indexando documentos desde {docs_path}...")
            count = vector_store.reindex_from_directory(str(docs_path))
            logger.info(f"Indexación completada: {count} fragmentos.")
    except Exception as e:
        logger.error(f"Error al indexar documentos iniciales: {e}")


@app.get("/")
def health_check():
    """Health check general del backend."""
    doc_count = vector_store.get_document_count() if vector_store else 0
    return {
        "status": "ok",
        "message": f"Backend de {STORE_NAME} activo",
        "llm_provider": LLM_PROVIDER,
        "model": LLM_MODEL_AGENT,
        "llm_configured": bool(GOOGLE_API_KEY),
        "documents_indexed": doc_count
    }


@app.get("/status")
def system_status(db: Session = Depends(get_db)):
    """Estado detallado del sistema para la Landing Page y monitoreo."""
    users_count = 0
    messages_count = 0
    db_ok = False
    try:
        users_count = db.query(User).count()
        messages_count = db.query(Message).count()
        db_ok = True
    except Exception:
        db_ok = False

    doc_count = vector_store.get_document_count() if vector_store else 0
    sources = vector_store.get_indexed_sources() if vector_store else []

    return {
        "status": "healthy" if db_ok and GOOGLE_API_KEY else "degraded",
        "store_name": STORE_NAME,
        "llm_provider": LLM_PROVIDER,
        "llm_model": LLM_MODEL_AGENT,
        "llm_local": False,
        "llm_configured": bool(GOOGLE_API_KEY),
        "database_connected": db_ok,
        "total_users": users_count,
        "total_messages": messages_count,
        "documents_indexed": doc_count,
        "indexed_sources": sources,
    }


def _api_key_hash(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def require_platform_admin(x_platform_key: Optional[str] = Header(default=None)):
    """La clave maestra se mantiene en el backend y nunca se devuelve por API."""
    if not PLATFORM_ADMIN_KEY:
        raise HTTPException(status_code=503, detail="La administración de tiendas no está configurada.")
    if not x_platform_key or not hmac.compare_digest(x_platform_key, PLATFORM_ADMIN_KEY):
        raise HTTPException(status_code=403, detail="Clave de administración inválida.")


def _public_store(store: TenantStore) -> dict:
    return {
        "slug": store.slug,
        "name": store.name,
        "description": store.description,
        "currency": store.currency,
        "brand_color": store.brand_color,
        "welcome_message": store.welcome_message,
        "active": store.is_active,
    }


def _get_tenant_store(store_slug: str, api_key: Optional[str], db: Session) -> TenantStore:
    store = db.query(TenantStore).filter(
        TenantStore.slug == store_slug,
        TenantStore.is_active.is_(True),
    ).first()
    if not store:
        raise HTTPException(status_code=404, detail="No existe una tienda activa con ese identificador.")
    if not api_key or not hmac.compare_digest(_api_key_hash(api_key), store.api_key_hash):
        raise HTTPException(status_code=401, detail="Se requiere la clave privada de esta tienda.")
    return store


def _store_document_dir(store_slug: str) -> Path:
    return Path(TENANT_DATA_DIR).resolve() / "stores" / store_slug / "documents"


def _store_index_dir(store_slug: str) -> Path:
    return Path(TENANT_DATA_DIR).resolve() / "stores" / store_slug / "index"


def _tenant_agent(store: TenantStore) -> RAGAgent:
    with _tenant_cache_lock:
        if store.slug not in _tenant_agents:
            documents_dir = _store_document_dir(store.slug)
            documents_dir.mkdir(parents=True, exist_ok=True)
            manager = KeywordIndexManager(
                persist_directory=str(_store_index_dir(store.slug)),
                collection_name=f"{store.slug}_docs",
            )
            if not manager.has_current_sources(str(documents_dir)):
                manager.reindex_from_directory(str(documents_dir))
            _tenant_managers[store.slug] = manager
            _tenant_agents[store.slug] = RAGAgent(
                vector_store_manager=manager,
                store_name=store.name,
                currency=store.currency,
            )
        return _tenant_agents[store.slug]


def _demo_agent() -> RAGAgent:
    demo_docs = Path(__file__).resolve().parent / "demo_store" / "documents"
    with _tenant_cache_lock:
        if "__demo__" not in _tenant_agents:
            demo_index = Path(TENANT_DATA_DIR).resolve() / "demo-index"
            manager = KeywordIndexManager(
                persist_directory=str(demo_index),
                collection_name="casa_nomada_docs",
            )
            if not manager.has_current_sources(str(demo_docs)):
                manager.reindex_from_directory(str(demo_docs))
            _tenant_managers["__demo__"] = manager
            _tenant_agents["__demo__"] = RAGAgent(
                vector_store_manager=manager,
                store_name=_DEMO_STORE["name"],
            )
        return _tenant_agents["__demo__"]


@app.post("/v1/stores", status_code=201, tags=["Tiendas"])
def create_tenant_store(
    payload: TenantStoreCreate,
    _admin=Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    """Registra una tienda y entrega una clave privada una sola vez."""
    if db.query(TenantStore).filter(TenantStore.slug == payload.slug).first():
        raise HTTPException(status_code=409, detail="Ese identificador de tienda ya está ocupado.")
    api_key = f"shop_{secrets.token_urlsafe(32)}"
    store = TenantStore(
        slug=payload.slug,
        name=payload.name.strip(),
        description=payload.description.strip(),
        currency=payload.currency,
        brand_color=payload.brand_color.upper(),
        welcome_message=payload.welcome_message.strip(),
        api_key_hash=_api_key_hash(api_key),
    )
    db.add(store)
    db.commit()
    db.refresh(store)
    _store_document_dir(store.slug).mkdir(parents=True, exist_ok=True)
    return {"store": _public_store(store), "api_key": api_key, "key_notice": "Guárdala ahora: no se vuelve a mostrar."}


@app.get("/v1/stores", tags=["Tiendas"])
def list_tenant_stores(
    _admin=Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    """Lista tiendas sin exponer hashes ni claves privadas."""
    stores = db.query(TenantStore).order_by(TenantStore.created_at.asc()).all()
    return {"stores": [_public_store(store) for store in stores]}


@app.post("/v1/stores/{store_slug}/rotate-key", tags=["Tiendas"])
def rotate_tenant_key(
    store_slug: str,
    _admin=Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    """Revoca la clave previa y entrega una nueva una sola vez."""
    store = db.query(TenantStore).filter(TenantStore.slug == store_slug).first()
    if not store:
        raise HTTPException(status_code=404, detail="No existe una tienda con ese identificador.")
    api_key = f"shop_{secrets.token_urlsafe(32)}"
    store.api_key_hash = _api_key_hash(api_key)
    db.commit()
    return {"store": _public_store(store), "api_key": api_key, "key_notice": "Guárdala ahora: no se vuelve a mostrar."}


@app.delete("/v1/stores/{store_slug}", tags=["Tiendas"])
def deactivate_tenant_store(
    store_slug: str,
    _admin=Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    """Desactiva una tienda sin borrar sus documentos ni historial del disco."""
    store = db.query(TenantStore).filter(TenantStore.slug == store_slug).first()
    if not store:
        raise HTTPException(status_code=404, detail="No existe una tienda con ese identificador.")
    store.is_active = False
    db.commit()
    return {"store": store.slug, "active": False}


@app.get("/v1/stores/{store_slug}", tags=["Tiendas"])
def get_tenant_store(store_slug: str, db: Session = Depends(get_db)):
    """Devuelve solo los datos públicos de una tienda, nunca su clave privada."""
    store = db.query(TenantStore).filter(
        TenantStore.slug == store_slug,
        TenantStore.is_active.is_(True),
    ).first()
    if not store:
        raise HTTPException(status_code=404, detail="No existe una tienda activa con ese identificador.")
    return _public_store(store)


@app.post("/v1/stores/{store_slug}/documents", tags=["Tiendas"])
def upload_tenant_document(
    store_slug: str,
    file: UploadFile = File(...),
    x_store_api_key: Optional[str] = Header(default=None, alias="X-Store-API-Key"),
    db: Session = Depends(get_db),
):
    """Carga una fuente privada y reconstruye solo el índice de esa tienda."""
    store = _get_tenant_store(store_slug, x_store_api_key, db)
    filename = Path((file.filename or "").replace("\\", "/")).name
    suffix = Path(filename).suffix.lower()
    if not filename or suffix not in _SUPPORTED_UPLOADS:
        raise HTTPException(status_code=415, detail="Formato no admitido para la base documental.")
    content = file.file.read(_MAX_UPLOAD_BYTES + 1)
    if not content or len(content) > _MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="El archivo debe tener contenido y pesar máximo 15 MB.")

    documents_dir = _store_document_dir(store.slug)
    documents_dir.mkdir(parents=True, exist_ok=True)
    safe_path = documents_dir / f"{secrets.token_hex(5)}_{filename}"
    safe_path.write_bytes(content)
    manager = _tenant_managers.get(store.slug)
    if manager is None:
        _tenant_agent(store)
        manager = _tenant_managers[store.slug]
    indexed_chunks = manager.reindex_from_directory(str(documents_dir))
    if not indexed_chunks:
        safe_path.unlink(missing_ok=True)
        manager.reindex_from_directory(str(documents_dir))
        raise HTTPException(status_code=422, detail="No se pudo extraer texto indexable del archivo.")
    return {"store": store.slug, "file": filename, "indexed_chunks": indexed_chunks}


@app.post("/v1/stores/{store_slug}/chat", tags=["Agente"])
def tenant_chat_endpoint(
    store_slug: str,
    request: QueryRequest,
    x_store_api_key: Optional[str] = Header(default=None, alias="X-Store-API-Key"),
    db: Session = Depends(get_db),
):
    """Consulta el agente de una tienda, aislado del catálogo de las demás."""
    if not request.prompt.strip():
        raise HTTPException(status_code=422, detail="La consulta no puede estar vacía.")
    store = _get_tenant_store(store_slug, x_store_api_key, db)
    result = _tenant_agent(store).query(
        question=request.prompt,
        chat_history=[(message.role, message.content) for message in request.chat_history],
    )
    return {"store": store.slug, "answer": result.get("answer", "Sin respuesta."), "sources": result.get("sources", [])}


@app.post("/v1/stores/{store_slug}/chat/stream", tags=["Agente"])
def tenant_chat_stream_endpoint(
    store_slug: str,
    request: QueryRequest,
    x_store_api_key: Optional[str] = Header(default=None, alias="X-Store-API-Key"),
    db: Session = Depends(get_db),
):
    """Entrega progresivamente la respuesta del agente de una tienda."""
    if not request.prompt.strip():
        raise HTTPException(status_code=422, detail="La consulta no puede estar vacía.")
    store = _get_tenant_store(store_slug, x_store_api_key, db)
    selected_agent = _tenant_agent(store)
    history = [(message.role, message.content) for message in request.chat_history]
    return StreamingResponse(
        _sse_events(selected_agent.query_stream(request.prompt, history)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/v1/demo/store", tags=["Demostración"])
def get_demo_store():
    """Ficha pública de la tienda de muestra para la landing interactiva."""
    return _DEMO_STORE


def _sse_events(events):
    for event in events:
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.post("/v1/demo/chat", tags=["Demostración"])
def demo_chat_endpoint(request: QueryRequest):
    """Agente público con contenido de muestra, aislado del contenido de clientes."""
    if not request.prompt.strip():
        raise HTTPException(status_code=422, detail="La consulta no puede estar vacía.")
    result = _demo_agent().query(
        question=request.prompt,
        chat_history=[(message.role, message.content) for message in request.chat_history],
    )
    return {"store": _DEMO_STORE["slug"], "answer": result.get("answer", "Sin respuesta."), "sources": result.get("sources", [])}


@app.post("/v1/demo/chat/stream", tags=["Demostración"])
def demo_chat_stream_endpoint(request: QueryRequest):
    """Devuelve la respuesta de demostración en cuanto Gemini genera texto."""
    if not request.prompt.strip():
        raise HTTPException(status_code=422, detail="La consulta no puede estar vacía.")
    history = [(message.role, message.content) for message in request.chat_history]
    return StreamingResponse(
        _sse_events(_demo_agent().query_stream(request.prompt, history)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Endpoints de Autenticación e Historial ---

@app.post("/register")
def register_endpoint(user: UserRegister, db: Session = Depends(get_db)):
    """Registra un nuevo usuario en la base de datos."""
    clean_username = user.username.strip().lower()
    clean_email = user.email.strip().lower()

    if not clean_username or not user.password:
        raise HTTPException(status_code=400, detail="Usuario y contraseña no pueden estar vacíos.")

    existing_user = db.query(User).filter(
        (User.username == clean_username) | (User.email == clean_email)
    ).first()
    
    if existing_user:
        raise HTTPException(status_code=400, detail="El usuario o correo ya existe.")
    
    new_user = User(
        username=clean_username,
        email=clean_email,
        password_hash=hash_password(user.password)
    )
    db.add(new_user)
    db.commit()
    return {"message": "Usuario registrado exitosamente.", "username": clean_username}


@app.post("/login")
def login_endpoint(user: UserLogin, db: Session = Depends(get_db)):
    """Valida las credenciales del usuario."""
    clean_username = user.username.strip().lower()
    db_user = db.query(User).filter(User.username == clean_username).first()
    
    if not db_user or not verify_password(user.password, db_user.password_hash):
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")
    
    return {
        "message": "Login exitoso", 
        "username": db_user.username, 
        "email": db_user.email
    }


@app.get("/history/{username}")
def get_history(username: str, db: Session = Depends(get_db)):
    """Devuelve el historial de chat de un usuario específico."""
    clean_username = username.strip().lower()
    user = db.query(User).filter(User.username == clean_username).first()
    if not user:
        return {"messages": []}
    
    messages = db.query(Message).filter(Message.user_id == user.id).order_by(Message.created_at.asc()).all()
    formatted_messages = [{"role": msg.role, "content": msg.content} for msg in messages]
    
    return {"messages": formatted_messages}


# --- Endpoint del Chat RAG ---

def _format_chat_history(request: QueryRequest) -> list[tuple[str, str]]:
    history = request.chat_history
    if history and history[-1].role == "user" and history[-1].content == request.prompt:
        history = history[:-1]
    turns = []
    pending_user = None
    for message in history:
        if message.role == "user":
            pending_user = message.content
        elif pending_user is not None:
            turns.extend((("human", pending_user), ("ai", message.content)))
            pending_user = None
    return turns[-max(0, MAX_CHAT_HISTORY_MESSAGES):] if MAX_CHAT_HISTORY_MESSAGES else []


def _ensure_main_agent() -> None:
    global agent, vector_store
    if agent is not None:
        return
    try:
        if vector_store is None:
            vector_store = KeywordIndexManager()
        agent = RAGAgent(vector_store_manager=vector_store)
    except Exception as exc:
        logger.exception("No se pudo inicializar el agente Gemini")
        raise HTTPException(status_code=503, detail=str(exc)) from exc

@app.post("/chat")
def chat_endpoint(request: QueryRequest, db: Session = Depends(get_db)):
    """Procesa preguntas del usuario y guarda el historial si está logueado."""
    global agent, vector_store
    
    _ensure_main_agent()

    try:
        # Buscar el usuario en la BD (solo si no es invitado)
        user = None
        if request.username:
            clean_username = request.username.strip().lower()
            user = db.query(User).filter(User.username == clean_username).first()

        # Guardar la pregunta del usuario en la BD
        if user:
            user_msg = Message(user_id=user.id, role="user", content=request.prompt)
            db.add(user_msg)
            db.commit()

        chat_history_formatted = _format_chat_history(request)
        result = agent.query(question=request.prompt, chat_history=chat_history_formatted)
        answer = result.get("answer", "Error al generar respuesta.")

        # Guardar la respuesta de la IA en la BD
        if user:
            ai_msg = Message(user_id=user.id, role="assistant", content=answer)
            db.add(ai_msg)
            db.commit()

        return {
            "answer": answer,
            "sources": result.get("sources", [])
        }
    
    except Exception as e:
        logger.error(f"Error en chat_endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat/stream", tags=["Agente"])
def chat_stream_endpoint(request: QueryRequest, db: Session = Depends(get_db)):
    """Entrega tokens al frontend progresivamente y guarda el turno al terminar."""
    if not request.prompt.strip():
        raise HTTPException(status_code=422, detail="La consulta no puede estar vacía.")
    _ensure_main_agent()

    user = None
    if request.username:
        user = db.query(User).filter(
            User.username == request.username.strip().lower()
        ).first()
    if user:
        db.add(Message(user_id=user.id, role="user", content=request.prompt))
        db.commit()

    selected_agent = agent
    selected_history = _format_chat_history(request)
    user_id = user.id if user else None

    def generate():
        answer_parts = []
        completed = False
        failed = False
        for event in selected_agent.query_stream(request.prompt, selected_history):
            if event.get("type") == "token":
                answer_parts.append(event.get("text", ""))
            elif event.get("type") == "error":
                failed = True
            elif event.get("type") == "done":
                completed = not failed
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        if completed and user_id is not None and answer_parts:
            session = SessionLocal()
            try:
                if session.get(User, user_id) is not None:
                    session.add(Message(
                        user_id=user_id,
                        role="assistant",
                        content="".join(answer_parts),
                    ))
                    session.commit()
            except Exception:
                session.rollback()
                logger.exception("No se pudo guardar la respuesta transmitida.")
            finally:
                session.close()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
