# YT Local Backend

Backend personal y local (FastAPI + MongoDB/Beanie + Redis) que recibe una URL de YouTube desde el teléfono,
descarga el contenido por partes, lo reconstruye con `ffmpeg` y lo entrega al teléfono mediante una cola de
pendientes, con un respaldo asíncrono e independiente a Google Drive.

> Úsalo solo con contenido que tengas derecho a descargar. Descargar vídeos de YouTube puede incumplir sus
> Términos de Servicio según el caso.

## Flujo

```
Teléfono ──POST /downloads {url}──▶ API (202) ──▶ descarga solo audio + miniatura (yt-dlp) ──▶ ffmpeg (.mp3)
                                                                    │
                                    ┌───────────────────────────────┴──────────────────────────────┐
                                    ▼                                                              ▼
              COLA 1  ytdl:delivery:{device_id}:*                             COLA 2  ytdl:backup:*
              (entrega pendiente al teléfono)                                 (respaldo a Google Drive)
                                    │                                                              │
 Teléfono ──POST /devices/{id}/ready──▶ recibe pendientes                         backup-worker ──▶ Drive
 Teléfono ──GET  file_url─────────────▶ descarga el archivo                       (reintentos con backoff,
 Teléfono ──POST /downloads/{id}/ack──▶ DELIVERED (no se reenvía)                  dead-letter, estado en Mongo)
```

**Cola 1 – entrega al teléfono.** El backend no puede empujar al teléfono sin un canal de notificaciones, así que
el modelo es *pull*: al terminar, el archivo se encola siempre en la cola del dispositivo (equivale al caso
"teléfono no disponible"). Cuando el teléfono se reconecta manda `POST /api/v1/devices/{device_id}/ready`; el backend
reserva los elementos pendientes (mueve `pending → processing`), los devuelve y el teléfono confirma cada uno con
`POST /api/v1/downloads/{id}/ack`. Lo que no se confirma vuelve a la cola en el siguiente `ready`; lo confirmado
queda `DELIVERED` y no se reenvía.

**Cola 2 – respaldo a Drive.** Se encola de forma independiente en cuanto el archivo está listo (si
`ENABLE_DRIVE_BACKUP=true`). El `backup-worker` consume la cola, sube el archivo (subida reanudable por chunks) y
guarda `drive_file_id` en Mongo. Si falla: reintento con backoff exponencial (`BACKUP_RETRY_BASE_SECONDS * 2^intento`)
hasta `BACKUP_MAX_ATTEMPTS`; después pasa a `dead` y `backup_status=FAILED`. Un fallo aquí nunca afecta a la entrega
local. Puedes relanzarlo con `POST /api/v1/downloads/{id}/backup/retry`.

Ambas colas usan el mismo patrón fiable (`app/queues/base.py`): `LMOVE` atómico a una lista `processing`, `ZSET`
de reintentos y lista `dead`. Redis corre con AOF para que las colas sobrevivan a reinicios.

## Estructura

```
app/
  main.py, container.py, db.py        # app factory, composición de dependencias, init Beanie
  core/        config.py, errors.py
  domain/      models.py              # entidad Download + enums de estado
  repositories/ documents.py, downloads.py   # Beanie + interfaz (Protocol) del repositorio
  services/    downloader.py          # interfaz + yt-dlp (descarga por partes)
               processor.py           # interfaz + ffmpeg (reconstrucción)
               download_service.py    # orquestación
               delivery_service.py    # cola 1
               backup_service.py      # cola 2 (procesador)
  queues/      base.py, delivery.py, backup.py
  backup/      drive.py               # interfaz + Google Drive (OAuth2 refresh_token)
  workers/     backup_worker.py
  api/         deps.py, routers/{downloads,devices,health}.py
  schemas/     downloads.py
scripts/get_refresh_token.py
tests/
```

## Variables de entorno

Copia `.env.example` a `.env`.

| Variable | Descripción | Defecto |
|---|---|---|
| `API_KEY` | Si se define, exige la cabecera `X-API-Key` en `/api/v1/*` | vacío (sin auth) |
| `MONGO_URI`, `MONGO_DB` | Conexión a MongoDB | `mongodb://mongo:27017`, `ytdl` |
| `REDIS_URL` | Conexión a Redis | `redis://redis:6379/0` |
| `STORAGE_DIR`, `TMP_DIR` | Archivos finales / temporales | `/data/storage`, `/data/tmp` |
| `MAX_CONCURRENT_DOWNLOADS` | Descargas simultáneas | `2` |
| `YTDLP_FORMAT` | Selector de formato de yt-dlp | ba[ext=m4a]/ba/b |
| `AUDIO_BITRATE_KBPS` | Bitrate del MP3 final | `192` |
| `YTDLP_HTTP_CHUNK_SIZE` | Tamaño de chunk HTTP (bytes) | 10 MiB |
| `YTDLP_CONCURRENT_FRAGMENTS` | Fragmentos concurrentes | `4` |
| `DELIVERY_BATCH_SIZE` | Máx. de pendientes por `ready` | `20` |
| `ENABLE_DRIVE_BACKUP` | Activa cola 2 + worker | `false` |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REFRESH_TOKEN` | Credenciales OAuth2 | — |
| `GOOGLE_DRIVE_FOLDER_ID` | ID de la carpeta destino (lo que va tras `/folders/` en su URL) | — |
| `BACKUP_MAX_ATTEMPTS` / `BACKUP_RETRY_BASE_SECONDS` | Reintentos del respaldo | `5` / `30` |

## Obtener el `refresh_token` (cuenta personal de Google)

1. En [Google Cloud Console](https://console.cloud.google.com/) crea un proyecto y habilita **Google Drive API**.
2. *APIs y servicios → Pantalla de consentimiento de OAuth*: tipo **Externo**, agrega tu correo como usuario de prueba.
3. *Credenciales → Crear credenciales → ID de cliente OAuth* → tipo **Aplicación de escritorio**. Descarga el JSON
   como `client_secret.json`.
4. En tu máquina (necesita navegador):
   ```bash
   pip install google-auth-oauthlib
   python scripts/get_refresh_token.py client_secret.json
   ```
   Autoriza con tu cuenta; el script imprime `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` y `GOOGLE_REFRESH_TOKEN`.
5. Pásalos al `.env`, junto con `GOOGLE_DRIVE_FOLDER_ID` y `ENABLE_DRIVE_BACKUP=true`.

Notas importantes:
- Mientras la app esté en estado **"Testing"**, Google caduca los refresh tokens a los **7 días**. Para uso personal
  prolongado, cambia la pantalla de consentimiento a **"En producción"** (verás un aviso de app sin verificar, que
  puedes aceptar siendo tú el único usuario) y vuelve a generar el token.
- Se usa el scope completo `drive`. Con `drive.file` Google puede rechazar la subida a una carpeta que la app no
  creó (error 404), por eso no se usa.

## Levantar con Docker

```bash
cp .env.example .env     # edita API_KEY y, si quieres, las credenciales de Drive
docker compose up --build
```

Levanta `api` (puerto 8000), `backup-worker`, `mongo` y `redis`. Docs interactivas: http://localhost:8000/docs.
Si la descarga de YouTube empieza a fallar, actualiza yt-dlp (`docker compose build --no-cache`), ya que YouTube
cambia con frecuencia.

## Tests

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Los tests no necesitan Mongo, Redis, ffmpeg ni Google: usan `fakeredis`, un repositorio en memoria y fakes del
descargador, el procesador y el servicio de respaldo.

## Endpoints (ejemplos)

```bash
H='-H X-API-Key:cambia-esto-por-un-secreto-largo'

# 1) El teléfono envía el enlace
curl -X POST localhost:8000/api/v1/downloads $H -H 'Content-Type: application/json' \
  -d '{"url":"https://youtu.be/dQw4w9WgXcQ","device_id":"pixel-8"}'
# -> 202 {"id":"3f2a...","status":"PENDING", ...}

# 2) Consultar estado (descarga, entrega y respaldo)
curl localhost:8000/api/v1/downloads/3f2a... $H

# 3) Señal de reconexión: "estoy listo para recibir pendientes"
curl -X POST localhost:8000/api/v1/devices/pixel-8/ready $H
# -> {"device_id":"pixel-8","count":1,"items":[{"download_id":"3f2a...","file_url":"/api/v1/downloads/3f2a.../file", ...}]}

# 4) Descargar el archivo
curl -o video.mp4 localhost:8000/api/v1/downloads/3f2a.../file $H

# 5) Confirmar recepción (no se reenviará)
curl -X POST localhost:8000/api/v1/downloads/3f2a.../ack $H

# Extras
curl 'localhost:8000/api/v1/downloads?device_id=pixel-8' $H
curl -X POST localhost:8000/api/v1/downloads/3f2a.../backup/retry $H   # relanzar respaldo
curl localhost:8000/health
```

## Decisiones y límites

- La descarga se procesa en la propia API (en segundo plano, con semáforo). Si el contenedor se reinicia, las
  descargas incompletas se reanudan al arrancar. Si más adelante quieres escalarla, bastaría moverla a un worker.
- `requeue_processing()` en el arranque del worker asume **un único** worker de respaldo.
- Al ser un backend local, la seguridad es una API key simple; no lo expongas a Internet sin HTTPS/proxy.
