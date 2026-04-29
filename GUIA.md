# Real Estate Tracker — Guía completa

Aplicación que hace scraping automático de portales inmobiliarios de Elda
y muestra las propiedades en un panel web con filtros, historial de precios
y alertas por email.

---

## Índice

1. [Requisitos](#1-requisitos)
2. [Instalación](#2-instalación)
3. [Configuración (.env)](#3-configuración-env)
4. [Arrancar el servidor](#4-arrancar-el-servidor)
5. [Panel web](#5-panel-web)
6. [Scrapers — cómo funcionan](#6-scrapers--cómo-funcionan)
7. [Scheduler automático](#7-scheduler-automático)
8. [Depurar con VSCode](#8-depurar-con-vscode)
9. [Añadir un nuevo portal](#9-añadir-un-nuevo-portal)
10. [Estructura de archivos](#10-estructura-de-archivos)

---

## 1. Requisitos

- Python 3.8 o superior
- Conexión a internet (para el scraping)
- Cuenta Gmail con contraseña de aplicación (solo si quieres alertas por email)

Comprueba tu versión de Python:

```bash
python3 --version
```

---

## 2. Instalación

Ejecuta estos comandos una sola vez desde la carpeta del proyecto:

```bash
# 1. Crear entorno virtual (carpeta venv/ dentro del proyecto)
python3 -m venv venv

# 2. Instalar dependencias
venv/bin/pip install -r requirements.txt

# 3. Crear archivo de configuración
cp .env.example .env
```

El entorno virtual (`venv/`) es una carpeta aislada donde se instalan las
dependencias de este proyecto sin afectar al resto del sistema.

---

## 3. Configuración (.env)

Edita el archivo `.env` con tus valores. Solo es obligatorio tocarlo si
quieres alertas por email; para probar el scraping funciona tal cual.

```env
# Base de datos — no tocar
DATABASE_URL=sqlite:///./data/properties.db

# Email (opcional — dejar en blanco para desactivar alertas)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=tu_correo@gmail.com
SMTP_PASS=tu_contraseña_de_aplicacion   # contraseña de APP de Google, no la normal
ALERT_TO=destinatario@gmail.com

# Scraping automático — intervalo en minutos
SCRAPE_INTERVAL_MINUTES=360   # 360 = cada 6 horas, 15 = cada 15 minutos

# Filtro de precios (opcional)
PRICE_MIN=    # descarta propiedades por debajo de este precio (ej. 40000)
PRICE_MAX=    # descarta propiedades por encima de este precio (ej. 200000)
```

> Para obtener una contraseña de aplicación de Gmail:
> Cuenta Google → Seguridad → Verificación en dos pasos → Contraseñas de aplicación

---

## 4. Arrancar el servidor

```bash
venv/bin/uvicorn app.main:app --reload --port 8000
```

- `--reload` hace que el servidor se reinicie automáticamente al guardar cambios.
- Omite `--reload` en producción.

Al arrancar el servidor pasan tres cosas automáticamente:

1. Se crea la base de datos `data/properties.db` si no existe.
2. Se inicia el scheduler (scraping automático según `SCRAPE_INTERVAL_MINUTES`).
3. El panel web queda disponible en `http://localhost:8000`.

Para parar el servidor: `Ctrl+C` en la terminal.

---

## 5. Panel web

| URL | Qué muestra |
|-----|-------------|
| `http://localhost:8000` | Dashboard principal con todas las propiedades |
| `http://localhost:8000/propiedad/{id}` | Detalle de una propiedad + historial de precios |
| `http://localhost:8000/logs` | Historial de ejecuciones de scraping |
| `http://localhost:8000/health` | Estado del servidor (JSON) |

### Filtros disponibles en el dashboard

- **Fuente** — filtra por portal (novacasaelda.com, bienesyraices.es, fincasjuanjo.es)
- **Precio mín / máx** — rango de precios en €
- **Habitaciones mín** — número mínimo de habitaciones
- **Búsqueda** — busca en título y dirección

### Lanzar scraping manual

Sin esperar al scheduler, desde el panel hay un botón "Scraping manual".
También se puede lanzar por API:

```bash
curl -X POST http://localhost:8000/api/scrape
```

El scraping corre en segundo plano. Tarda entre 1 y 3 minutos en completarse.
Refresca el dashboard para ver los resultados.

---

## 6. Scrapers — cómo funcionan

Hay tres scrapers activos, cada uno en su archivo dentro de `app/scrapers/`:

### novacasaelda.com y bienesyraices.es (plataforma InmoPC)

Estos dos portales usan la misma plataforma. En lugar de visitar cada ficha
individualmente, extraen todos los datos de un objeto JavaScript embebido en
el HTML de cada página de listado (`listados.paginacion = {...}`).

Esto los hace mucho más rápidos: con 2-3 peticiones HTTP obtienen todas las
propiedades sin necesitar visitar fichas una a una.

El número de páginas está configurado en cada archivo:

```python
# app/scrapers/novacasaelda.py
VENTA_PAGES = 5      # si la web añade más páginas, sube este número
ALQUILER_PAGES = 2
```

### fincasjuanjo.es (WordPress)

Este portal usa BeautifulSoup sobre HTML estático. Sí visita cada ficha
individualmente. El listado de Elda cabe en una sola página (`?city=37999`),
así que no hay paginación.

### Ciclo de scraping completo

```
Para cada scraper:
  1. Fetch de las páginas de listado
  2. Extracción de URLs o datos directamente del JSON
  3. Para cada propiedad:
     - Si es nueva → se inserta en la BD y se registra en PriceHistory
     - Si ya existe y el precio cambió → se actualiza y se añade a PriceHistory
     - Si ya existe y no cambió → se actualiza updated_at y nada más
  4. Se guarda un registro en ScrapeLog con contadores
```

---

## 7. Scheduler automático

Cuando el servidor está corriendo, APScheduler ejecuta el scraping
automáticamente cada `SCRAPE_INTERVAL_MINUTES` minutos.

Para cambiar el intervalo, edita `.env` y reinicia el servidor:

```env
SCRAPE_INTERVAL_MINUTES=15    # cada 15 minutos
SCRAPE_INTERVAL_MINUTES=60    # cada hora
SCRAPE_INTERVAL_MINUTES=360   # cada 6 horas
```

Si el servidor no está corriendo, el scraping no se ejecuta.
Para un despliegue continuo sin servidor siempre encendido, lo más práctico
es usar Docker (ver `DEPLOY.md`).

---

## 8. Depurar con VSCode

El proyecto incluye configuraciones de debug listas para usar en `.vscode/launch.json`.

Abre el panel Run & Debug (`Ctrl+Shift+D`) y selecciona una de estas opciones:

| Configuración | Cuándo usarla |
|---------------|---------------|
| **FastAPI (servidor web)** | Para depurar rutas, consultas a BD, templates |
| **Scraper — novacasaelda.com** | Para depurar solo ese scraper de forma aislada |
| **Scraper — bienesyraices.es** | Ídem |
| **Scraper — fincasjuanjo.es** | Ídem |
| **Scraping completo** | Para depurar el flujo completo con persistencia en BD |

Los scrapers individuales imprimen los primeros 3 resultados en la consola
al terminar, útil para verificar que extraen los datos correctamente.

Pon breakpoints haciendo clic en el margen izquierdo del editor junto al
número de línea. La ejecución se pausará ahí y podrás inspeccionar variables.

---

## 9. Añadir un nuevo portal

### Si el portal usa la plataforma InmoPC

Crea un archivo nuevo en `app/scrapers/` copiando `novacasaelda.py` como plantilla:

```python
from app.scrapers.inmopc import InmoPCScraper

BASE = "https://www.nuevoportal.com"
PAGES = 3  # número de páginas del listado

class NuevoPortalScraper(InmoPCScraper):
    SOURCE_NAME = "nuevoportal.com"
    BASE_URL = BASE
    LISTING_URLS = [f"{BASE}/venta/"] + [f"{BASE}/venta/?pag={p}" for p in range(2, PAGES + 1)]
```

### Si el portal usa HTML estático (como fincasjuanjo.es)

Crea una subclase de `BaseScraper` e implementa estos tres métodos:

```python
from app.scrapers.base import BaseScraper

class NuevoPortalScraper(BaseScraper):
    SOURCE_NAME = "nuevoportal.com"
    BASE_URL = "https://www.nuevoportal.com"

    def get_listing_urls(self):
        # Devuelve la lista de URLs de páginas de listado
        return ["https://www.nuevoportal.com/pisos/elda/"]

    def get_property_links(self, soup, listing_url):
        # Extrae las URLs de las fichas individuales
        links = []
        for a in soup.find_all("a", href=True):
            if "/ficha/" in a["href"]:
                links.append(self.absolute_url(a["href"]))
        return list(dict.fromkeys(links))

    def parse_property(self, soup, url):
        # Extrae los datos de una ficha individual
        return {
            "title": soup.find("h1").get_text(strip=True),
            "price": self.clean_price(soup.find(class_="precio").get_text()),
            # ... resto de campos
        }
```

### Registrar el scraper

Una vez creado, añádelo en `app/scrape_engine.py`:

```python
from app.scrapers.nuevoportal import NuevoPortalScraper

ALL_SCRAPERS = [
    BienesYRaicesScraper(),
    FincasJuanjoScraper(),
    NovaCasaEldaScraper(),
    NuevoPortalScraper(),   # ← añadir aquí
]
```

---

## 10. Estructura de archivos

```
real-estate-tracker/
│
├── venv/                        Entorno virtual Python (no subir a git)
│
├── app/
│   ├── main.py                  Servidor web FastAPI — rutas HTTP y templates
│   ├── scrape_engine.py         Orquestador — llama scrapers y persiste en BD
│   ├── scheduler.py             Timer automático con APScheduler
│   ├── models.py                Modelos ORM — tablas properties, price_history, scrape_logs
│   ├── database.py              Conexión SQLite y SessionLocal
│   ├── email_service.py         Envío de alertas por email (SMTP)
│   └── scrapers/
│       ├── base.py              Clase base: fetch(), clean_price(), clean_int()...
│       ├── inmopc.py            Base para portales InmoPC (extrae JSON embebido)
│       ├── novacasaelda.py      novacasaelda.com
│       ├── bienesyraices.es     bienesyraices.es
│       └── fincasjuanjo.py      fincasjuanjo.es
│
├── app/templates/
│   ├── index.html               Dashboard principal
│   ├── property.html            Detalle de propiedad + gráfico de precios
│   └── logs.html                Historial de scraping
│
├── data/
│   └── properties.db            Base de datos SQLite (se crea automáticamente)
│
├── .env                         Tu configuración local (no subir a git)
├── .env.example                 Plantilla del .env
├── requirements.txt             Dependencias Python
├── Dockerfile                   Para desplegar en Docker
├── docker-compose.yml           Orquestación Docker
├── GUIA.md                      Este archivo
└── DEPLOY.md                    Instrucciones de despliegue en servidor
```
