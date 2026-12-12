"""
Vitrina — Frontend Streamlit
Plataforma API multi-tienda con demostración interactiva.
"""

import os
import json
import time
from pathlib import Path
import requests
import streamlit as st
from landing import render_connect_page, render_demo_store, render_landing_page

# Configuración inicial de ventana
st.set_page_config(
    page_title="Vitrina — Agentes para tiendas",
    page_icon="✳",
    layout="wide",
    initial_sidebar_state="expanded",
)

# URL del backend (obtenida desde la variable de entorno de Docker)
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
CHAT_CONNECT_TIMEOUT_SECONDS = 1
CHAT_READ_TIMEOUT_SECONDS = 3
CHAT_TOTAL_TIMEOUT_SECONDS = 10

_project_root = Path(__file__).resolve().parent
LOGO_PATH = os.path.join(_project_root, "assets", "logo.jpg")


def stream_backend_api(prompt: str, messages_history: list):
    """Lee eventos SSE para mostrar el primer texto sin esperar la respuesta completa."""
    started = time.monotonic()
    try:
        with requests.post(
            f"{BACKEND_URL}/chat/stream",
            json={
                "prompt": prompt,
                "chat_history": messages_history,
                "username": st.session_state.get("username"),
            },
            stream=True,
            timeout=(CHAT_CONNECT_TIMEOUT_SECONDS, CHAT_READ_TIMEOUT_SECONDS),
        ) as response:
            if response.status_code != 200:
                yield f"Error en el servidor: {response.status_code} - {response.text}"
                return
            for line in response.iter_lines(decode_unicode=True):
                if time.monotonic() - started > CHAT_TOTAL_TIMEOUT_SECONDS:
                    yield "La solicitud superó el límite de tiempo. Inténtalo de nuevo."
                    return
                if not line or not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "sources":
                    st.session_state["last_chat_sources"] = event.get("sources", [])
                elif event.get("type") == "token":
                    yield event.get("text", "")
                elif event.get("type") == "error":
                    yield event.get("text", "No pude generar la respuesta.")
    except requests.exceptions.ConnectionError:
        yield "No se pudo conectar con el backend. Revisa que Docker Compose esté activo."
    except requests.exceptions.Timeout:
        yield "Gemini tardó demasiado en responder. Inténtalo otra vez en un momento."
    except requests.RequestException:
        yield "Falló la conexión con el backend. Inténtalo de nuevo."


def login_backend_api(username: str, password: str):
    """Valida usuario y contraseña contra el backend. Devuelve (ok, datos_o_mensaje_error)."""
    try:
        response = requests.post(
            f"{BACKEND_URL}/login",
            json={"username": username, "password": password},
            timeout=15,
        )
        if response.status_code == 200:
            return True, response.json()
        return False, response.json().get("detail", "Usuario o contraseña incorrectos.")
    except requests.exceptions.ConnectionError:
        return False, "No se pudo conectar con el Backend. Verifica que el contenedor esté corriendo."
    except Exception as e:
        return False, f"Error de conexión: {e}"


def register_backend_api(username: str, email: str, password: str):
    """Crea un nuevo usuario en el backend. Devuelve (ok, datos_o_mensaje_error)."""
    try:
        response = requests.post(
            f"{BACKEND_URL}/register",
            json={"username": username, "email": email, "password": password},
            timeout=15,
        )
        if response.status_code == 200:
            return True, response.json()
        return False, response.json().get("detail", "No se pudo completar el registro.")
    except requests.exceptions.ConnectionError:
        return False, "No se pudo conectar con el Backend. Verifica que el contenedor esté corriendo."
    except Exception as e:
        return False, f"Error de conexión: {e}"


def load_history_api(username: str) -> list:
    """Carga el historial de mensajes ya guardado de un usuario."""
    try:
        response = requests.get(f"{BACKEND_URL}/history/{username}", timeout=15)
        if response.status_code == 200:
            return response.json().get("messages", [])
    except Exception:
        pass
    return []


def inject_custom_css():
    st.markdown("""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:ital,wght@0,500;0,600;1,500;1,600&display=swap');
        .stMarkdown, p, h1, h2, h3, h4, h5, h6, li, label, div[data-testid="stMarkdownContainer"] {
            font-family: 'DM Sans', sans-serif !important;
        }
        [data-testid="stAppViewContainer"] {
            background: #f4f1e9;
            color: #1c312a;
        }
        [data-testid="stHeader"] {
            background: rgba(244, 241, 233, 0.88) !important;
            backdrop-filter: blur(12px) !important;
            border-bottom: 1px solid #e5dfd3 !important;
        }
        [data-testid="stSidebar"] {
            background: #eae5d9 !important;
            border-right: 1px solid #ded7c9;
        }
        .stButton>button {
            color: #24463a;
            border: 1px solid #c7d0c5;
            border-radius: 7px;
            padding: 10px 18px;
            font-weight: 600;
            transition: all 0.18s ease;
        }
        .stButton>button:hover {
            border-color: #476c58;
            color: #17382b;
            transform: translateY(-1px);
        }
        .stButton>button[kind="primary"] { background: #214c3b !important; color: #fffaf0 !important; border-color: #214c3b !important; }
        .stButton>button[kind="primary"]:hover { background: #173b2c !important; color: white !important; }
        [data-testid="stChatMessage"] {
            background: #fffdf8;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 12px;
            border: 1px solid #e8e1d4;
        }
        [data-testid="stChatInput"] > div, div[data-baseweb="input"] {
            border: 1px solid #c8d2c8 !important;
            border-radius: 10px !important;
            background: #fffdf8 !important;
            color: #1c312a !important;
        }
        .user-profile-badge {
            background: #f6f1e7;
            border: 1px solid #d9d1c1;
            border-radius: 12px;
            padding: 14px;
            text-align: center;
            margin-bottom: 20px;
        }
        .vitrina-kicker, .section-overline, .eyebrow { letter-spacing: .16em; font-size: .69rem; font-weight: 700; color: #68796b; }
        .vitrina-kicker { margin: 8px 0 22px; color: #254c3c; }
        .vitrina-kicker span, .storefront-small span { color: #bc634b; padding: 0 8px; }
        .landing-copy { max-width: 640px; padding: 22px 0 14px; }
        .landing-copy .eyebrow { margin-bottom: 18px; color: #a24e3b; }
        .landing-copy h1, .connect-title { color: #1d382d; font-family: 'Playfair Display', serif !important; font-size: clamp(2.6rem, 5.2vw, 4.6rem); line-height: 1.08; letter-spacing: -.045em; margin: 0 0 20px; }
        .landing-copy h1 em { color: #a74f3b; font-weight: 500; }
        .landing-copy p, .body-copy { color: #68746a; font-size: 1.03rem; line-height: 1.8; max-width: 570px; }
        .preview-shell { background: #fffdf8; border: 1px solid #e4dccf; border-radius: 13px; padding: 14px; box-shadow: 0 22px 60px rgba(42, 54, 40, .12); transform: rotate(1deg); }
        .preview-top { display:flex; justify-content:space-between; align-items:center; padding: 4px 5px 13px; color:#254b3b; font-weight:700; font-size:.68rem; letter-spacing:.13em; }
        .preview-status { color:#8a8d76; font-size:.55rem; }
        .preview-scene { position:relative; height:260px; overflow:hidden; border-radius:8px; background:linear-gradient(145deg,#d9dfd1 0%,#bac8b5 48%,#849a83 100%); }
        .scene-orb { position:absolute; width:170px;height:170px;border-radius:50%;background:#ece6d5;right:12%;top:15%;box-shadow:0 12px 34px #54654a45; }
        .scene-vase { position:absolute; width:65px;height:112px;bottom:15px;left:30%;background:linear-gradient(90deg,#a84f38,#cf8063 52%,#9f452f);border-radius:27px 27px 20px 20px;box-shadow:0 15px 20px #233a2b38; }
        .scene-vase:before { content:''; position:absolute;width:27px;height:24px;top:-13px;left:19px;background:#b65d43;border-radius:4px 4px 1px 1px; }
        .scene-lamp { position:absolute;width:86px;height:73px;right:15%;bottom:18px;background:#f2e7d0;clip-path:polygon(28% 0,72% 0,100% 68%,0 68%);filter:drop-shadow(0 8px 8px #233a2b44); }
        .scene-label { position:absolute;left:22px;bottom:22px;color:#294b3b;font-family:'Playfair Display',serif;font-size:1.55rem;line-height:1.05; }
        .preview-chat { padding:14px 5px 2px; }.chat-label { color:#718071;font-size:.59rem;letter-spacing:.09em;font-weight:700; }.chat-dot { display:inline-block;width:7px;height:7px;border-radius:50%;background:#79906d;margin-right:6px; }
        .chat-question { margin:12px 0 7px auto;background:#eee7d8;border-radius:10px 10px 2px 10px;padding:9px 12px;color:#405747;font-size:.78rem;width:max-content;max-width:90%; }
        .chat-answer { background:#f7f5ef;border:1px solid #ebe5da;border-radius:10px 10px 10px 2px;padding:10px 12px;color:#344c3e;font-size:.78rem;max-width:93%;line-height:1.5; }
        .landing-spacer { height: 64px; }.landing-spacer.small { height:35px; }
        .section-title { color:#1f3d30;font-family:'Playfair Display',serif !important;font-size:clamp(1.65rem,3vw,2.4rem);margin:6px 0 16px; }
        .feature-card { background:#fbf9f3;border:1px solid #e5dfd2;border-radius:9px;padding:22px;min-height:175px; }
        .feature-number { color:#b56049;font-size:.7rem;letter-spacing:.16em;font-weight:700; }.feature-card h3 { color:#274938;font-size:1.16rem;margin:18px 0 6px; }.feature-card p { color:#737a6f;font-size:.88rem;line-height:1.6;margin:0; }
        .storefront-hero { background:radial-gradient(circle at 83% 22%,#47715b 0,transparent 26%),linear-gradient(120deg,#16382b,#254b39 72%,#3f6950);border-radius:12px;padding:36px 42px;color:#f5f0e4;margin:10px 0 40px; }
        .storefront-small { color:#d7c9a5;font-size:.67rem;letter-spacing:.14em;font-weight:700; }.storefront-hero h1 { color:#fff9ec;font:500 clamp(2.7rem,5vw,4.7rem)/1.05 'Playfair Display',serif;margin:18px 0 7px; }.storefront-hero p { color:#dce4d7;max-width:480px;font-size:1.03rem; }.storefront-meta { color:#d2d9c9;font-size:.61rem;letter-spacing:.1em;margin-top:27px; }.storefront-meta span { color:#df967b;padding:0 9px; }
        .store-section-head { display:flex;justify-content:space-between;align-items:end;gap:20px; }.store-caption { color:#818273;font-size:.74rem;margin-bottom:19px; }
        .product-card { background:#fffdf8;border:1px solid #e5dfd2;border-radius:10px;overflow:hidden;padding:10px 10px 18px;min-height:340px; }.product-art { height:176px;border-radius:6px;position:relative;display:flex;align-items:center;justify-content:center;font-size:5rem; }.product-art small { position:absolute;left:11px;bottom:9px;font-size:.49rem;letter-spacing:.16em;font-weight:700;opacity:.58; }.product-category { color:#9b5b45;font-size:.6rem;letter-spacing:.13em;font-weight:700;margin:17px 4px 5px; }.product-card h3 { color:#254435;font-family:'Playfair Display',serif !important;font-size:1.25rem;margin:0 4px 4px; }.product-card p { color:#777b70;font-size:.78rem;line-height:1.5;margin:0 4px 12px;min-height:37px; }.product-price { color:#274d3a;font-size:.82rem;font-weight:700;margin:0 4px; }
        .demo-agent-heading { display:flex;align-items:center;gap:14px;margin:8px 0 16px; }.agent-avatar { width:42px;height:42px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fffdf8;font-family:'Playfair Display',serif;font-size:1.4rem; }.demo-welcome { background:#edf0e8;border:1px solid #dfe5d9;border-radius:10px;padding:13px 16px;color:#405848;margin:9px 0 14px; }
        .agent-info-card { background:#e8e9dc;border:1px solid #d9ddcc;border-radius:10px;padding:26px;margin-top:14px; }.agent-info-card h3 { color:#254536;font-family:'Playfair Display',serif !important;font-size:1.5rem;margin:12px 0 7px; }.agent-info-card p { color:#647165;line-height:1.7;font-size:.88rem; }.info-divider { height:1px;background:#d2d8c9;margin:20px 0 10px; }.info-line { display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-bottom:1px solid #d6dbcf;color:#6c7568;font-size:.73rem; }.info-line strong { color:#31513e;font-weight:600; }
        .connect-title { font-size:clamp(2.5rem,5vw,4rem);margin-top:10px; }
        @media(max-width:760px) { .storefront-hero {padding:28px 22px}.store-section-head {display:block}.preview-shell {transform:none}.product-card {min-height:310px}.landing-spacer {height:38px} }
        </style>
    """, unsafe_allow_html=True)


def render_sidebar():
    with st.sidebar:
        st.markdown("<h1 style='text-align:center; color:#214c3b; font-size: 1.65rem; margin-bottom: 3px; letter-spacing:.12em;'>VITRINA</h1>", unsafe_allow_html=True)
        st.markdown("<p style='text-align:center; color:#788276; font-size: 0.75rem; margin-bottom: 20px;'>Agentes propios para tiendas</p>", unsafe_allow_html=True)

        if st.session_state.get("authenticated", False):
            user_name = st.session_state.get("user_name", "Usuario")
            user_email = st.session_state.get("user_email", "")
            auth_type = st.session_state.get("auth_type", "Invitado")

            st.markdown(f"""
                <div class="user-profile-badge">
                    <div style="font-size: 24px;">👤</div>
                    <div style="font-weight: 600; color: #294d3b;">{user_name}</div>
                    <div style="font-size: 12px; color: #466b55;">{user_email if user_email else auth_type}</div>
                </div>
            """, unsafe_allow_html=True)

        st.markdown("### 🧭 Navegación")
        current = st.session_state.get("current_page", "landing")

        if st.button("🏠 Landing Page", use_container_width=True, type="secondary" if current != "landing" else "primary"):
            st.session_state["current_page"] = "landing"
            st.rerun()

        if st.button("🏡 Casa Nómada · Demo", use_container_width=True, type="secondary" if current != "demo" else "primary"):
            st.session_state["current_page"] = "demo"
            st.rerun()

        if st.button("🔌 Conectar una tienda", use_container_width=True, type="secondary" if current != "connect" else "primary"):
            st.session_state["current_page"] = "connect"
            st.rerun()

        if st.button("💬 Chat del Asistente", use_container_width=True, type="secondary" if current != "chat" else "primary"):
            # Si no está autenticado, asignamos modo invitado suave
            if not st.session_state.get("authenticated", False):
                st.session_state["authenticated"] = True
                st.session_state["username"] = None
                st.session_state["user_name"] = "Invitado"
                st.session_state["user_email"] = ""
                st.session_state["auth_type"] = "Acceso Invitado"
            st.session_state["current_page"] = "chat"
            st.rerun()

        if not st.session_state.get("authenticated", False) or st.session_state.get("username") is None:
            if st.button("🔑 Iniciar Sesión / Registro", use_container_width=True, type="secondary" if current != "login" else "primary"):
                st.session_state["current_page"] = "login"
                st.rerun()

        st.markdown("---")
        st.markdown("### ⚡ Acciones Rápidas")
        if st.button("✨ Limpiar / Nuevo Chat", use_container_width=True):
            st.session_state["messages"] = []
            st.session_state["demo_messages"] = []
            st.rerun()

        if st.session_state.get("authenticated", False) and st.session_state.get("username"):
            if st.button("🚪 Cerrar Sesión", use_container_width=True):
                st.session_state["authenticated"] = False
                st.session_state["username"] = None
                st.session_state["user_name"] = None
                st.session_state["messages"] = []
                st.session_state["current_page"] = "landing"
                st.rerun()

        st.markdown("---")
        st.markdown("""
            <div style="font-size: 11px; color: #6e6e88; text-align: center;">
                Backend: <code>FastAPI</code><br>
                LLM: <code>Gemini Flash-Lite</code><br>
                Búsqueda: <code>Índice léxico local</code><br>
                BD: <code>PostgreSQL 16</code>
            </div>
        """, unsafe_allow_html=True)


def render_login():
    col1, col2, col3 = st.columns([1, 2.2, 1])
    with col2:
        img_col1, img_col2, img_col3 = st.columns([1, 1.2, 1])
        with img_col2:
            if os.path.exists(LOGO_PATH):
                st.image(LOGO_PATH, width=140)

        st.markdown("""
            <div style="text-align: center; margin-bottom: 15px;">
                <h1 style="color: #315640; font-weight: 600;">Bienvenido a Amershop</h1>
                <p style="color: #a0a0c0; font-size: 14px;">Inicia sesión para acceder al asistente virtual corporativo</p>
            </div>
        """, unsafe_allow_html=True)

        tab_login, tab_registro = st.tabs(["Iniciar Sesión", "Registrarse"])

        with tab_login:
            with st.form("login_form"):
                username = st.text_input("Usuario", placeholder="admin, ventas, o tu usuario registrado")
                password = st.text_input("Contraseña", type="password", placeholder="••••••••", key="login_password")
                submitted = st.form_submit_button("Iniciar Sesión", use_container_width=True)

                if submitted:
                    if username and password:
                        ok, data = login_backend_api(username.strip().lower(), password)
                        if ok:
                            st.session_state["authenticated"] = True
                            st.session_state["username"] = data["username"]
                            st.session_state["user_name"] = data["username"].capitalize()
                            st.session_state["user_email"] = data.get("email", "")
                            st.session_state["auth_type"] = "Cuenta Registrada"
                            st.session_state["messages"] = load_history_api(data["username"])
                            st.session_state["current_page"] = "chat"
                            st.rerun()
                        else:
                            st.error(data)
                    else:
                        st.error("Por favor ingresa tu usuario y contraseña.")

        with tab_registro:
            with st.form("register_form"):
                new_username = st.text_input("Elige un usuario", placeholder="sin espacios, ej: jperez")
                new_email = st.text_input("Correo Electrónico", placeholder="tu@correo.com")
                new_password = st.text_input("Elige una contraseña", type="password", key="register_password")
                submitted_reg = st.form_submit_button("Crear Cuenta", use_container_width=True)

                if submitted_reg:
                    if new_username and new_email and new_password:
                        ok, data = register_backend_api(new_username.strip().lower(), new_email.strip(), new_password)
                        if ok:
                            st.success("Cuenta creada exitosamente. Ve a la pestaña 'Iniciar Sesión' para entrar.")
                        else:
                            st.error(data)
                    else:
                        st.error("Completa todos los campos para registrarte.")

        st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
        if st.button("👤 Acceder como Invitado (Sin Guardar Historial)", use_container_width=True):
            st.session_state["authenticated"] = True
            st.session_state["username"] = None
            st.session_state["user_name"] = "Invitado"
            st.session_state["user_email"] = ""
            st.session_state["auth_type"] = "Acceso Invitado"
            st.session_state["messages"] = []
            st.session_state["current_page"] = "chat"
            st.rerun()

        if st.button("⬅️ Volver a la Landing Page", use_container_width=True):
            st.session_state["current_page"] = "landing"
            st.rerun()


def render_chat():
    st.header("🛒 Asistente Virtual Inteligente")
    st.write("Resuelve dudas sobre políticas, envíos, métodos de pago, garantías y catálogo de productos.")

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    suggestion_prompt = None
    if not st.session_state["messages"]:
        suggestions = [
            "¿Cuál es la política de devoluciones?",
            "¿Cuánto cuesta el envío express?",
            "¿En qué moneda están los precios?",
            "¿Tienen envío gratuito?",
            "¿Qué modelos de portátiles tienen?",
            "¿Cuál es el número de teléfono de la tienda?"
        ]
        cols = st.columns(3)
        for i, s in enumerate(suggestions):
            if cols[i % 3].button(s, key=f"sug_{i}", use_container_width=True):
                suggestion_prompt = s

    avatar_logo = LOGO_PATH if os.path.exists(LOGO_PATH) else "🤖"
    for msg in st.session_state["messages"]:
        av = avatar_logo if msg["role"] == "assistant" else "👤"
        with st.chat_message(msg["role"], avatar=av):
            st.markdown(msg["content"])

    user_input = st.chat_input("Escribe tu pregunta sobre Amershop...")
    prompt = suggestion_prompt or user_input

    if prompt:
        st.session_state["messages"].append({"role": "user", "content": prompt})
        with st.chat_message("user", avatar="👤"):
            st.markdown(prompt)

        with st.chat_message("assistant", avatar=avatar_logo):
            st.session_state["last_chat_sources"] = []
            answer = st.write_stream(stream_backend_api(prompt, st.session_state["messages"]))
            sources = st.session_state.pop("last_chat_sources", [])
            if sources:
                st.text("Fuentes: " + ", ".join(sources))
            st.session_state["messages"].append({"role": "assistant", "content": answer})


def main():
    inject_custom_css()

    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "landing"

    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False

    render_sidebar()

    # Router de navegación
    page = st.session_state.get("current_page", "landing")

    if page == "landing":
        render_landing_page()
    elif page == "demo":
        render_demo_store()
    elif page == "connect":
        render_connect_page()
    elif page == "login":
        render_login()
    elif page == "chat":
        render_chat()
    else:
        render_landing_page()


if __name__ == "__main__":
    main()
