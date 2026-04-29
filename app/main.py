"""
FastAPI app — panel web + API REST.
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, Request, BackgroundTasks, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy.orm import Session

from app.database import init_db, get_db
from app.models import Property, PriceHistory, ScrapeLog, Settings, User
from app.scrape_engine import run_all_scrapers
from app.email_service import send_alert
from app.scheduler import start_scheduler

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")

_serializer = URLSafeTimedSerializer(SECRET_KEY)


# ── Auth helpers ──────────────────────────────────────────────────────────

def create_session() -> str:
    return _serializer.dumps("ok")

def verify_session(token: str) -> bool:
    try:
        _serializer.loads(token, max_age=60 * 60 * 24 * 7)  # 7 días
        return True
    except (BadSignature, SignatureExpired):
        return False

def is_authenticated(request: Request) -> bool:
    token = request.cookies.get("session")
    return bool(token and verify_session(token))


# ── Lifespan ──────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    yield


app = FastAPI(title="Real Estate Tracker — Elda", lifespan=lifespan)
templates = Jinja2Templates(directory="app/templates")


# ── Helpers ───────────────────────────────────────────────────────────────

def fmt_price(value):
    if value is None:
        return "N/D"
    return f"{int(value):,}".replace(",", ".") + " €"

templates.env.filters["fmt_price"] = fmt_price


# ── Auth middleware ───────────────────────────────────────────────────────

@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    public = {"/login", "/health"}
    if request.url.path not in public and not is_authenticated(request):
        return RedirectResponse("/login", status_code=302)
    return await call_next(request)


# ── Login / Logout ────────────────────────────────────────────────────────

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = ""):
    return templates.TemplateResponse("login.html", {"request": request, "error": error})

from app.security import verify_password


@app.post("/login")
def login(
    request: Request,
    db: Session = Depends(get_db),
    username: str = Form(...),
    password: str = Form(...)
):
    user = db.query(User).filter_by(username=username).first()

    if not user:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Usuario o contraseña incorrectos"},
            status_code=401,
        )

    if not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Usuario o contraseña incorrectos"},
            status_code=401,
        )

    response = RedirectResponse("/", status_code=302)
    response.set_cookie("session", create_session(), httponly=True, samesite="lax")
    return response

@app.get("/logout")
def logout():
    response = RedirectResponse("/login", status_code=302)
    response.delete_cookie("session")
    return response


# ── Config ────────────────────────────────────────────────────────────────

def get_setting(db: Session, key: str, default: str = "") -> str:
    s = db.query(Settings).filter_by(key=key).first()
    return s.value if s and s.value else default

def set_setting(db: Session, key: str, value: str):
    s = db.query(Settings).filter_by(key=key).first()
    if s:
        s.value = value
    else:
        db.add(Settings(key=key, value=value))

@app.get("/config", response_class=HTMLResponse)
def config_page(request: Request, db: Session = Depends(get_db), saved: str = ""):
    return templates.TemplateResponse("config.html", {
        "request": request,
        "price_min": get_setting(db, "price_min"),
        "price_max": get_setting(db, "price_max"),
        "saved": saved,
    })

@app.post("/config")
def config_save(
    request: Request,
    db: Session = Depends(get_db),
    price_min: str = Form(""),
    price_max: str = Form(""),
):
    set_setting(db, "price_min", price_min.strip())
    set_setting(db, "price_max", price_max.strip())
    db.commit()
    return RedirectResponse("/config?saved=1", status_code=302)


# ── Dashboard ─────────────────────────────────────────────────────────────

SORT_OPTIONS = {
    "newest":     Property.created_at.desc(),
    "oldest":     Property.created_at.asc(),
    "updated":    Property.updated_at.desc(),
    "price_asc":  Property.price.asc(),
    "price_desc": Property.price.desc(),
}

@app.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    db: Session = Depends(get_db),
    source: str = "",
    city: str = "",
    min_price: str = "",
    max_price: str = "",
    rooms: str = "",
    q: str = "",
    sort: str = "newest",
):
    query = db.query(Property).filter(Property.active == True)

    if source:
        query = query.filter(Property.source == source)
    if city:
        query = query.filter(Property.address.ilike(f"{city}%"))
    if min_price:
        try:
            query = query.filter(Property.price >= float(min_price))
        except ValueError:
            pass
    if max_price:
        try:
            query = query.filter(Property.price <= float(max_price))
        except ValueError:
            pass
    if rooms:
        try:
            query = query.filter(Property.rooms >= int(rooms))
        except ValueError:
            pass
    if q:
        like = f"%{q}%"
        query = query.filter(
            Property.title.ilike(like) | Property.address.ilike(like)
        )

    order = SORT_OPTIONS.get(sort, Property.created_at.desc())
    properties = query.order_by(order).all()
    sources = [r[0] for r in db.query(Property.source).distinct().all()]

    # Ciudades únicas extraídas del campo address ("Ciudad - Zona")
    cities = sorted({
        p.address.split(" - ")[0].strip()
        for p in db.query(Property.address).filter(Property.active == True).all()
        if p.address and " - " in p.address
    })

    stats = {
        "total": db.query(Property).filter(Property.active == True).count(),
        "sources": len(sources),
    }

    price_min_db = get_setting(db, "price_min")
    price_max_db = get_setting(db, "price_max")
    price_filter_info = None
    if price_min_db or price_max_db:
        price_filter_info = {"min": price_min_db or "—", "max": price_max_db or "—"}

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "properties": properties,
            "sources": sources,
            "cities": cities,
            "stats": stats,
            "filters": {
                "source": source, "city": city,
                "min_price": min_price, "max_price": max_price,
                "rooms": rooms, "q": q, "sort": sort,
            },
            "price_filter_info": price_filter_info,
        },
    )


# ── Detalle propiedad ─────────────────────────────────────────────────────

@app.get("/propiedad/{prop_id}", response_class=HTMLResponse)
def property_detail(prop_id: int, request: Request, db: Session = Depends(get_db)):
    prop = db.query(Property).filter(Property.id == prop_id).first()
    if not prop:
        return HTMLResponse("<h1>Propiedad no encontrada</h1>", status_code=404)

    history = (
        db.query(PriceHistory)
        .filter(PriceHistory.property_id == prop_id)
        .order_by(PriceHistory.recorded_at.asc())
        .all()
    )

    chart_labels = [h.recorded_at.strftime("%d/%m/%Y %H:%M") for h in history]
    chart_data = [h.price for h in history]

    return templates.TemplateResponse(
        "property.html",
        {
            "request": request,
            "prop": prop,
            "history": history,
            "chart_labels": chart_labels,
            "chart_data": chart_data,
        },
    )


# ── Logs ──────────────────────────────────────────────────────────────────

@app.get("/logs", response_class=HTMLResponse)
def logs_view(request: Request, db: Session = Depends(get_db)):
    logs = db.query(ScrapeLog).order_by(ScrapeLog.started_at.desc()).limit(100).all()
    return templates.TemplateResponse("logs.html", {"request": request, "logs": logs})


# ── API ───────────────────────────────────────────────────────────────────

@app.post("/api/scrape")
async def manual_scrape(background_tasks: BackgroundTasks):
    def _run():
        summary = run_all_scrapers()
        all_new, all_changed = [], []
        for sd in summary.values():
            all_new.extend(sd.get("new_props", []))
            all_changed.extend(sd.get("changed_props", []))
        if all_new or all_changed:
            send_alert(all_new, all_changed)

    background_tasks.add_task(_run)
    return JSONResponse({"status": "started"})


@app.get("/health")
def health():
    return {"status": "ok"}
