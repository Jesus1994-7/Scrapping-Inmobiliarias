# Despliegue en VPS

## Requisitos
- VPS con Ubuntu 22.04 (o similar)
- Docker + Docker Compose instalados
- Puerto 8000 abierto (o usar nginx como proxy)

---

## 1. Subir el proyecto

```bash
scp -r real-estate-tracker/ usuario@tu-vps:/opt/tracker
```

O clona desde un repo privado si lo prefieres.

---

## 2. Configurar variables de entorno

```bash
cd /opt/tracker
cp .env.example .env
nano .env
```

Rellena obligatoriamente:
- `SMTP_USER` — tu cuenta Gmail
- `SMTP_PASS` — contraseña de aplicación (16 caracteres, sin espacios)
  - Genera en: https://myaccount.google.com/apppasswords
- `ALERT_TO` — email donde quieres recibir las alertas

Configura el filtro de precios según tus preferencias:
```
PRICE_MIN=40000    # precio mínimo en €  (dejar vacío = sin límite)
PRICE_MAX=200000   # precio máximo en €  (dejar vacío = sin límite)
```

---

## 3. Arrancar con Docker

```bash
cd /opt/tracker
docker compose up -d --build
```

Comprueba que está corriendo:
```bash
docker compose logs -f
curl http://localhost:8000/health
```

Panel web en: **http://tu-ip-vps:8000**

---

## 4. Primer scraping

Una vez arrancado, puedes lanzar el primer scraping desde el panel web
pulsando **"Scraping manual"**, o via API:

```bash
curl -X POST http://localhost:8000/api/scrape
```

El scheduler arrancará automáticamente según `SCRAPE_INTERVAL_HOURS`.

---

## 5. Nginx + HTTPS (opcional pero recomendado)

Instala nginx y certbot:
```bash
apt install nginx certbot python3-certbot-nginx -y
```

Crea `/etc/nginx/sites-available/tracker`:
```nginx
server {
    server_name tracker.tudominio.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

Activa y obtén certificado:
```bash
ln -s /etc/nginx/sites-available/tracker /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
certbot --nginx -d tracker.tudominio.com
```

---

## 6. Ajustar selectores si el scraper falla

Los sitios web cambian su HTML con el tiempo. Si un scraper deja de funcionar:

### bienesyraices.es
Fichero: `app/scrapers/bienesyraices.py`
- URL de listado Elda: `ELDA_SEARCH` (verifica el parámetro `areas=`)
- Detección de fichas: busca `<a href="ficha/...">` — si cambia el patrón, edita `get_property_links()`
- Número de páginas: ajusta `TOTAL_PAGES` si hay más de 4 páginas

### fincasjuanjo.es
Fichero: `app/scrapers/fincasjuanjo.py`
- URL de listado Elda: `ELDA_LISTING` (city ID = 37999, confirmar si cambia)
- Detección de fichas: busca `<a href="/vivienda/...">` — edita `get_property_links()` si cambia

---

## 7. Añadir novacasa.es cuando vuelva a estar activo

1. Comprueba que `novacasa.es` es de nuevo un portal inmobiliario
2. Analiza sus URLs de listado y fichas
3. Crea `app/scrapers/novacasa.py` heredando de `BaseScraper`
4. Añade `NovaCasaScraper()` a `ALL_SCRAPERS` en `app/scrape_engine.py`

---

## 8. Backups

La base de datos es un único fichero SQLite en `./data/properties.db`.
Para hacer backup:

```bash
cp /opt/tracker/data/properties.db /opt/tracker/data/properties.db.bak
```

O automatiza con cron:
```bash
0 3 * * * cp /opt/tracker/data/properties.db /opt/backups/properties_$(date +\%F).db
```
