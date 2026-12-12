"""Landing de Vitrina y tienda interactiva de demostración."""

import html
import json
import os
import re
import time

import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
DEMO_TIMEOUT_SECONDS = 10

_FALLBACK_STORE = {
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


def get_backend_status():
    """Obtiene el estado operativo que muestra la landing."""
    try:
        response = requests.get(f"{BACKEND_URL}/status", timeout=3)
        if response.ok:
            return response.json()
    except requests.RequestException:
        pass
    return None


def _get_demo_store():
    try:
        response = requests.get(f"{BACKEND_URL}/v1/demo/store", timeout=3)
        if response.ok:
            return response.json()
    except requests.RequestException:
        pass
    return _FALLBACK_STORE


def _safe_colour(value):
    return value if isinstance(value, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", value) else "#B84A32"


def render_landing_page():
    status = get_backend_status()
    connected = bool(status)
    model = (status or {}).get("llm_model", "Agente RAG")
    store_count_label = "API lista" if connected else "Esperando conexión"

    st.markdown(
        """
        <div class="vitrina-kicker">VITRINA <span>·</span> ASISTENTES PARA COMERCIO</div>
        """,
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.06, 0.94], gap="large", vertical_alignment="center")
    with left:
        st.markdown(
            """
            <div class="landing-copy">
              <div class="eyebrow">Tu tienda, atendida con conocimiento propio</div>
              <h1>Cada tienda tiene su voz.<br><em>Tu agente, también.</em></h1>
              <p>Conecta catálogo, envíos y políticas. Tu asistente responde con la información de tu negocio y se integra desde una API sencilla.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        cta1, cta2 = st.columns([1, 1])
        with cta1:
            if st.button("Explorar tienda demo ↗", type="primary", use_container_width=True, key="hero_demo"):
                st.session_state["current_page"] = "demo"
                st.rerun()
        with cta2:
            if st.button("Conectar mi tienda", use_container_width=True, key="hero_connect"):
                st.session_state["current_page"] = "connect"
                st.rerun()
        st.caption(f"● {store_count_label}   ·   Motor actual: {model}")

    with right:
        st.markdown(
            """
            <div class="preview-shell">
              <div class="preview-top"><span class="preview-brand">CASA NÓMADA</span><span class="preview-status">TIENDA DE MUESTRA</span></div>
              <div class="preview-scene">
                <div class="scene-orb"></div><div class="scene-vase"></div><div class="scene-lamp"></div>
                <div class="scene-label">Objetos para<br>hacer hogar</div>
              </div>
              <div class="preview-chat">
                <div class="chat-label"><span class="chat-dot"></span> NUMA · ASISTENTE DE CASA NÓMADA</div>
                <div class="chat-question">¿Qué material tiene la lámpara Ocaso?</div>
                <div class="chat-answer">Su pantalla es de lino natural y la base está hecha de madera de roble.</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div class='landing-spacer'></div>", unsafe_allow_html=True)
    st.markdown("<div class='section-overline'>HECHO PARA TIENDAS REALES</div>", unsafe_allow_html=True)
    st.markdown("<h2 class='section-title'>Tu conocimiento, listo para conversar.</h2>", unsafe_allow_html=True)
    step1, step2, step3 = st.columns(3, gap="medium")
    cards = [
        ("01", "Conecta", "Registra tu tienda, define su moneda y su identidad visual."),
        ("02", "Alimenta", "Carga catálogo, preguntas frecuentes y políticas en formatos comunes."),
        ("03", "Integra", "Consulta el agente desde tu backend con una clave privada por tienda."),
    ]
    for column, (number, title, description) in zip((step1, step2, step3), cards):
        with column:
            st.markdown(
                f"<div class='feature-card'><div class='feature-number'>{number}</div><h3>{title}</h3><p>{description}</p></div>",
                unsafe_allow_html=True,
            )

    st.markdown("<div class='landing-spacer small'></div>", unsafe_allow_html=True)
    demo_left, demo_right = st.columns([1, 1], gap="large")
    with demo_left:
        st.markdown("<div class='section-overline'>PRUÉBALO CON CONTENIDO REALISTA</div><h2 class='section-title'>Una tienda de principio a fin.</h2><p class='body-copy'>Entra a Casa Nómada, recorre sus productos y conversa con Numa. El agente usa su catálogo y sus políticas, no los documentos de Amershop.</p>", unsafe_allow_html=True)
    with demo_right:
        if st.button("Visitar Casa Nómada →", type="primary", use_container_width=True, key="lower_demo"):
            st.session_state["current_page"] = "demo"
            st.rerun()
        if st.button("Ver guía de integración API", use_container_width=True, key="lower_connect"):
            st.session_state["current_page"] = "connect"
            st.rerun()


def _ask_demo_agent(prompt, history):
    started = time.monotonic()
    try:
        with requests.post(
            f"{BACKEND_URL}/v1/demo/chat/stream",
            json={"prompt": prompt, "chat_history": history},
            stream=True,
            timeout=(1, 3),
        ) as response:
            if not response.ok:
                yield f"La API respondió {response.status_code}: {response.text}"
                return
            for line in response.iter_lines(decode_unicode=True):
                if time.monotonic() - started > DEMO_TIMEOUT_SECONDS:
                    yield "La respuesta superó el límite de tiempo. Inténtalo de nuevo."
                    return
                if not line or not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "sources":
                    st.session_state["demo_sources"] = event.get("sources", [])
                elif event.get("type") == "token":
                    yield event.get("text", "")
                elif event.get("type") == "error":
                    yield event.get("text", "No pude generar la respuesta.")
    except requests.Timeout:
        yield "Gemini tardó demasiado. Inténtalo de nuevo en un momento."
    except requests.RequestException:
        yield "No se pudo conectar con el backend. Inicia Docker Compose y vuelve a probar."


def render_demo_store():
    store = _get_demo_store()
    accent = _safe_colour(store.get("brand_color"))
    name = html.escape(store.get("name", _FALLBACK_STORE["name"]))
    description = html.escape(store.get("description", ""))

    if st.button("← Volver a Vitrina", key="demo_back"):
        st.session_state["current_page"] = "landing"
        st.rerun()

    st.markdown(
        f"""
        <div class="storefront-hero" style="--store-accent:{accent}">
          <div class="storefront-small">TIENDA DE MUESTRA <span>·</span> DECORACIÓN CON HISTORIA</div>
          <h1>{name}</h1><p>{description}</p>
          <div class="storefront-meta">HECHO PARA DURAR <span>✳</span> ENVÍOS EN COLOMBIA <span>✳</span> PIEZAS CON CARÁCTER</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("<div class='store-section-head'><div><div class='section-overline'>SELECCIÓN DE LA CASA</div><h2 class='section-title'>Objetos con un lugar propio.</h2></div><div class='store-caption'>Colección de muestra · precios en COP</div></div>", unsafe_allow_html=True)
    products = store.get("products", [])
    columns = st.columns(max(1, min(3, len(products))), gap="medium")
    product_colors = ["#DDE3D1", "#E9D8C9", "#D7DEE0"]
    product_shapes = ["◉", "◌", "〰"]
    for index, product in enumerate(products):
        with columns[index % len(columns)]:
            product_name = html.escape(str(product.get("name", "Producto")))
            category = html.escape(str(product.get("category", "")))
            detail = html.escape(str(product.get("detail", "")))
            price = html.escape(str(product.get("price", "")))
            st.markdown(
                f"""
                <div class="product-card">
                  <div class="product-art" style="background:{product_colors[index % len(product_colors)]};color:{accent}"><span>{product_shapes[index % len(product_shapes)]}</span><small>CASA NÓMADA</small></div>
                  <div class="product-category">{category.upper()}</div><h3>{product_name}</h3><p>{detail}</p><div class="product-price">{price}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div class='landing-spacer small'></div>", unsafe_allow_html=True)
    chat_col, info_col = st.columns([1.15, 0.85], gap="large")
    with chat_col:
        st.markdown(f"<div class='demo-agent-heading'><span class='agent-avatar' style='background:{accent}'>N</span><div><div class='section-overline'>ASISTENTE DE {name.upper()}</div><h2 class='section-title'>Conversa con Numa.</h2></div></div>", unsafe_allow_html=True)
        messages = st.session_state.setdefault("demo_messages", [])
        if not messages:
            st.markdown(f"<div class='demo-welcome'>{html.escape(store.get('welcome_message', '¿En qué puedo ayudarte?'))}</div>", unsafe_allow_html=True)
        for message in messages:
            with st.chat_message(message["role"], avatar="N" if message["role"] == "assistant" else "◦"):
                st.markdown(message["content"])

        suggestion = None
        if not messages:
            suggestion_cols = st.columns(2)
            for index, question in enumerate(("¿Qué materiales tiene la lámpara Ocaso?", "¿Cuánto tarda un envío?")):
                if suggestion_cols[index].button(question, key=f"demo_suggestion_{index}", use_container_width=True):
                    suggestion = question
        typed = st.chat_input("Pregunta por productos, envíos o cambios", key="demo_chat_input")
        prompt = suggestion or typed
        if prompt:
            history = list(messages)
            messages.append({"role": "user", "content": prompt})
            with st.chat_message("user", avatar="◦"):
                st.markdown(prompt)
            with st.chat_message("assistant", avatar="N"):
                st.session_state["demo_sources"] = []
                answer = st.write_stream(_ask_demo_agent(prompt, history))
                sources = st.session_state.pop("demo_sources", [])
                if sources:
                    st.caption("Fuentes: " + ", ".join(sources))
            messages.append({"role": "assistant", "content": answer})

    with info_col:
        st.markdown("<div class='agent-info-card'><div class='section-overline'>UNA DEMOSTRACIÓN AISLADA</div><h3>La tienda tiene su propia memoria.</h3><p>El agente consulta las fichas de producto y las políticas de Casa Nómada. Los datos de Amershop y los de otras tiendas no aparecen aquí.</p><div class='info-divider'></div><div class='info-line'><span>Base de conocimiento</span><strong>Catálogo + políticas</strong></div><div class='info-line'><span>Moneda configurada</span><strong>COP</strong></div><div class='info-line'><span>API</span><strong>/v1/demo/chat</strong></div></div>", unsafe_allow_html=True)
        if st.button("Conectar otra tienda", type="primary", use_container_width=True, key="demo_connect"):
            st.session_state["current_page"] = "connect"
            st.rerun()


def render_connect_page():
    if st.button("← Volver a Vitrina", key="connect_back"):
        st.session_state["current_page"] = "landing"
        st.rerun()
    st.markdown("<div class='section-overline'>INTEGRACIÓN</div><h1 class='connect-title'>Conecta el agente a tu tienda.</h1><p class='body-copy'>Registra un comercio, carga sus fuentes y consulta el endpoint desde el backend de tu plataforma. Cada integración recibe una clave independiente.</p>", unsafe_allow_html=True)
    st.markdown("### 1 · Registra tu comercio")
    st.code('''curl -X POST https://tu-dominio.com/v1/stores \\
  -H "X-Platform-Key: $PLATFORM_ADMIN_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"name":"Mi tienda","slug":"mi-tienda","currency":"COP","brand_color":"#246B4B"}' ''', language="bash")
    st.markdown("### 2 · Carga el catálogo y las políticas")
    st.code('''curl -X POST https://tu-dominio.com/v1/stores/mi-tienda/documents \\
  -H "X-Store-API-Key: $STORE_API_KEY" \\
  -F "file=@catalogo.xlsx" ''', language="bash")
    st.markdown("### 3 · Envía una pregunta")
    st.code('''curl -X POST https://tu-dominio.com/v1/stores/mi-tienda/chat \\
  -H "X-Store-API-Key: $STORE_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"prompt":"¿Qué productos tienen?","chat_history":[]}' ''', language="bash")
    st.info("Guarda la clave de tienda en el servidor que integra la API; nunca la publiques en el navegador. Consulta /docs en tu servidor para la definición OpenAPI completa.")
    st.markdown("Documentación extensa: `docs/API_TIENDAS.md` en el repositorio.")
