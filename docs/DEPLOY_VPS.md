# Despliegue en VPS (Ubuntu 24.04)

Guía para desplegar con Docker Compose, HTTPS y Jenkins. La generación usa Gemini API; la VPS ejecuta PostgreSQL, FastAPI y Streamlit, sin descargar un modelo de lenguaje local.

## 1. Requisitos

- VPS Ubuntu 24.04, acceso SSH y permisos `sudo`.
- DNS `A` para el dominio de la tienda y un subdominio `ci.tudominio.com` para Jenkins.
- Acceso al firewall del proveedor.

Desde tu computador:

```bash
ssh usuario@IP_DE_LA_VPS
```

## 2. Instalar Docker Engine

En la VPS:

```bash
sudo apt update
sudo apt install -y ca-certificates curl git ufw nginx snapd
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
docker --version
docker compose version
```

Si ejecutar Docker sin `sudo` devuelve un error de permisos, agrega tu cuenta al grupo `docker` con `sudo usermod -aG docker "$USER"` y vuelve a iniciar sesión.

## 3. Clonar el proyecto

```bash
sudo mkdir -p /opt/amershop-agente
sudo chown "$USER":"$USER" /opt/amershop-agente
git clone --branch develop https://github.com/Desarrollo-de-software-2-DAM/Agente.git /opt/amershop-agente
cd /opt/amershop-agente
```

Si el repo es privado, configura acceso Git de solo lectura para `deploy` y clona con URL SSH.

La cuenta Linux que posee `/opt/amershop-agente` debe ser la cuenta SSH que Jenkins utilizará como `DEPLOY_USER`. Puedes usar tu usuario SSH actual o crear uno llamado `deploy`.

## 4. Crear secretos

```bash
cp .env.example .env
openssl rand -hex 32
nano .env
```

Pega el secreto aleatorio en `PLATFORM_ADMIN_KEY`, configura `GOOGLE_API_KEY` y reemplaza todos los valores `REEMPLAZAR`, incluida la contraseña PostgreSQL y las cuentas iniciales. El modelo predeterminado es `gemini-3.1-flash-lite`. Como Nginx expondrá la API bajo `/api`, define también `API_ROOT_PATH=/api` en `.env`.

Si actualizas una instalación existente, edita su `.env`: establece `LLM_MODEL_AGENT=gemini-3.1-flash-lite` y `GEMINI_TIMEOUT_SECONDS=2.5`, añade la clave de Gemini y quita las variables antiguas de Ollama, FAISS y Hugging Face. Los valores previos de `.env` prevalecen sobre los predeterminados de Compose.

Al desplegar con Jenkins, `backend/scripts/migrate_vps_model.py` cambia automáticamente `gemini-1.5-flash` a `gemini-3.1-flash-lite` en la VPS. Conserva cualquier otro modelo que el `.env` ya tenga configurado y no modifica las claves.

```bash
chmod 600 .env
git check-ignore .env
```

No subas `.env` a GitHub. Usa `X-Store-API-Key` desde el backend de la tienda, nunca en JavaScript público.

## 5. Construir y levantar la app

El backend y Streamlit quedan enlazados a `127.0.0.1`; PostgreSQL no publica puertos. Nginx será la entrada pública.

```bash
cd /opt/amershop-agente
docker compose up -d --build
docker compose ps
docker compose logs -f backend frontend
```

La primera ejecución descarga las imágenes y paquetes de la aplicación y construye el índice léxico desde los documentos; no descarga modelos de lenguaje ni embeddings. Verifica:

```bash
curl http://127.0.0.1:8000/
curl http://127.0.0.1:8000/status
```

Demo: `/v1/demo/store` y `/v1/demo/chat`. Swagger local: `http://127.0.0.1:8000/docs`.

## 6. Abrir firewall

En el panel del proveedor permite SSH (22), HTTP (80) y HTTPS (443). Mantén cerrados 8000, 8501, 5432 y 8080.

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status
```

Docker puede gestionar reglas por fuera de UFW. El enlace loopback de Compose restringe 8000/8501; confirma con `docker compose ps` y `ss -lnt`.

## 7. Configurar Nginx

Confirma que `tienda.tudominio.com` resuelva a la IP VPS. Crea `/etc/nginx/sites-available/amershop` y reemplaza el dominio:

Declara un límite simple para las solicitudes públicas a la demo:

```bash
sudo tee /etc/nginx/conf.d/amershop-limits.conf > /dev/null <<'EOF'
limit_req_zone $binary_remote_addr zone=public_demo:10m rate=10r/m;
EOF
```

```nginx
server {
    listen 80;
    server_name tienda.tudominio.com;
    client_max_body_size 20m;
    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 600;
    }
    location /api/v1/ {
        rewrite ^/api/(.*)$ /$1 break;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 600;
        proxy_request_buffering off;
    }
    location = /api/v1/demo/chat {
        limit_req zone=public_demo burst=5 nodelay;
        limit_req_status 429;
        rewrite ^/api/(.*)$ /$1 break;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 600;
    }
    location = /api/status {
        rewrite ^/api/status$ /status break;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
    location = /api/docs {
        rewrite ^/api/docs$ /docs break;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
    location = /api/openapi.json {
        rewrite ^/api/openapi.json$ /openapi.json break;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
    location /api/ { return 404; }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/amershop /etc/nginx/sites-enabled/amershop
sudo nginx -t
sudo systemctl reload nginx
```

El proxy publica `/api/v1/`, `/api/status`, `/api/docs` y `/api/openapi.json`. Las rutas heredadas de login, historial y chat de Amershop quedan disponibles solo para el frontend en la red interna de Compose.

## 8. Activar HTTPS

```bash
sudo snap install --classic certbot
sudo ln -s /snap/bin/certbot /usr/local/bin/certbot
sudo certbot --nginx -d tienda.tudominio.com
sudo certbot renew --dry-run
curl -I https://tienda.tudominio.com
curl https://tienda.tudominio.com/api/status
```

La validación HTTP de Let's Encrypt requiere DNS correcto y acceso entrante por el puerto 80. La API queda en `https://tienda.tudominio.com/api/v1/...` y Swagger en `/api/docs`.

## 9. Instalar Jenkins LTS

Este paso completa el CI/CD del PDF. Mantén 8080 cerrado al público y publica Jenkins por Nginx/HTTPS. Puedes instalar Jenkins en otra VPS; también requerirá Git y Docker Engine.

```bash
sudo apt update
sudo apt install -y fontconfig openjdk-21-jre wget
sudo install -m 0755 -d /etc/apt/keyrings
sudo wget -O /etc/apt/keyrings/jenkins-keyring.asc https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" | sudo tee /etc/apt/sources.list.d/jenkins.list > /dev/null
sudo apt update
sudo apt install -y jenkins
sudo usermod -aG docker jenkins
sudo systemctl enable --now jenkins
sudo systemctl restart jenkins
sudo systemctl status jenkins --no-pager
```

Jenkins en el grupo `docker` puede controlar Docker del host. Desbloquea con `sudo cat /var/lib/jenkins/secrets/initialAdminPassword`. Instala plugins sugeridos y confirma **Pipeline**, **GitHub Branch Source**, **SSH Agent** y **Credentials Binding**.

### 9.1 Publicar Jenkins con HTTPS

Apunta `ci.tudominio.com` a la VPS. Crea `/etc/nginx/sites-available/jenkins`:

```nginx
server {
    listen 80;
    server_name ci.tudominio.com;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 90;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/jenkins /etc/nginx/sites-enabled/jenkins
sudo nginx -t
sudo systemctl reload nginx
sudo certbot --nginx -d ci.tudominio.com
```

En Jenkins **Manage Jenkins → System**, configura la URL pública `https://ci.tudominio.com/`.

### 9.2 Credenciales SSH para despliegue

Usa la misma cuenta Linux propietaria del checkout, con acceso al repo y al grupo Docker. Si la llamaste `deploy`, usa `DEPLOY_USER=deploy`; con tu cuenta actual, usa ese nombre en Jenkins. Si Jenkins y la app comparten VPS, `DEPLOY_HOST=127.0.0.1`.

1. Crea credencial **SSH Username with private key**, ID `vps-deploy-key`, usuario de despliegue y clave privada.
2. Autoriza la clave pública en `/home/USUARIO/.ssh/authorized_keys`.
3. Ejecuta `ssh-keyscan -H IP_DE_LA_VPS`, confirma la huella por un canal confiable y guarda el archivo como credencial **Secret file**, ID `vps-known-hosts`.
4. Define `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_PATH=/opt/amershop-agente` y `DEPLOY_BRANCH=develop`.
5. Confirma que esa cuenta pueda ejecutar `docker compose ps` y `git fetch` sin contraseña.

La clave privada queda en Credentials de Jenkins, nunca en el repo.

### 9.3 Crear el pipeline y webhook

1. Crea un **Multibranch Pipeline**, conecta el repo y usa `Jenkinsfile` desde la raíz. Agrega una credencial GitHub de lectura si el repo es privado.
2. Habilita descubrimiento de la rama `develop`. Si usas un Pipeline sencillo en vez de Multibranch, configura el **Branch Specifier** como `*/develop`; el `Jenkinsfile` normaliza este valor antes de evaluar `Delivery`.
3. En GitHub crea un webhook `https://ci.tudominio.com/github-webhook/`, tipo `application/json`, evento **push**.
4. Pulsa **Scan Multibranch Pipeline Now**. El flujo muestra Checkout, Build, Test, Docker Build y Delivery en `develop`.

`Jenkinsfile` compila backend y frontend, construye el target Docker `test`, monta ambas suites dentro del contenedor, ejecuta pytest y construye backend/frontend. El `.env` productivo permanece en la VPS y no entra al checkout CI.

## 10. Probar y conectar tiendas

Abre `https://tienda.tudominio.com`, elige **Casa Nómada · Demo** y pregunta sobre productos, envíos o cambios. Para registrar una tienda, cargar sus fuentes y consultar al agente sigue [API_TIENDAS.md](API_TIENDAS.md). El alta usa `PLATFORM_ADMIN_KEY`; cada comercio usa `X-Store-API-Key`.

## 11. Actualizar manualmente

```bash
cd /opt/amershop-agente
git switch develop
git pull origin develop
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 backend frontend
```

Jenkins despliega automáticamente la rama integrada `develop`. Revisa **Console Output** si falla.

## 12. Copias de seguridad

PostgreSQL guarda usuarios e historial. `tenant_data` guarda documentos e índices por tienda; `keyword_index` conserva el índice de la tienda principal.

```bash
mkdir -p /opt/backups
cd /opt/amershop-agente
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > /opt/backups/postgres_$(date +%Y%m%d).sql
docker compose exec -T backend tar czf - -C /app tenant_data > /opt/backups/tenant_data_$(date +%Y%m%d).tar.gz
docker compose exec -T backend tar czf - -C /app keyword_index > /opt/backups/keyword_index_$(date +%Y%m%d).tar.gz
```

Guarda las copias fuera de la VPS y verifica que puedas restaurarlas. `docker compose down` conserva volúmenes; `docker compose down -v` los elimina.

## Referencias oficiales

- [Docker Engine en Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Jenkins LTS en Linux](https://www.jenkins.io/doc/book/installing/linux/)
- [FastAPI detrás de un proxy](https://fastapi.tiangolo.com/advanced/behind-a-proxy/)
- [Certbot con Nginx](https://certbot.eff.org/instructions?os=snap&ws=nginx)
- [Firewall UFW de Ubuntu](https://ubuntu.com/server/docs/security-firewall/)
- [Validación HTTP-01 de Let's Encrypt](https://letsencrypt.org/docs/challenge-types/)
