"""ClipsHunter - Fase 1: buffer en vivo, clips al instante, recorte y exportación vertical."""
import re, shutil, subprocess, sys, threading, time, uuid, os, secrets, base64, binascii
import hashlib, json, sqlite3, logging
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from social import upload_youtube

BASE = Path(__file__).parent
DATA = Path(os.environ.get("CLIPHUNTER_DATA", str(BASE / "data")))
DESKTOP = os.environ.get("CLIPHUNTER_DESKTOP") == "1"
STORE_EDITION = DESKTOP and os.environ.get("CLIPHUNTER_STORE") == "1"
DESKTOP_BOOTSTRAP = os.environ.pop("CLIPHUNTER_BOOTSTRAP", "")
DESKTOP_COOKIE = secrets.token_urlsafe(32) if DESKTOP else ""
DESKTOP_LOCK = threading.Lock()
ACCOUNT_ACTIVE = False
LOGIN_NEXT = 0.0
BUF, CLIPS, ASSETS = DATA / "buffer", DATA / "clips", DATA / "assets"
SEG_SECONDS = 2
BUFFER_SECONDS = 600  # cuánto se guarda hacia atrás (10 min)
for d in (BUF, CLIPS, ASSETS):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="VeyClip")
AUTH_USER = os.environ.get("CLIPHUNTER_USER", "admin")
AUTH_PASSWORD = os.environ.get("CLIPHUNTER_PASSWORD") or secrets.token_urlsafe(24)
if not DESKTOP and not os.environ.get("CLIPHUNTER_PASSWORD"):
    import logging
    logging.getLogger(__name__).warning("Set CLIPHUNTER_PASSWORD explicitly to access development mode")


@app.middleware("http")
async def authenticate(request, call_next):
    # Desktop uses a one-time bootstrap and a session cookie; normal web mode stays unchanged.
    if DESKTOP:
        if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
        origin = request.headers.get("origin")
        if origin and origin != f"http://{os.environ.get('CLIPHUNTER_HOST')}":
            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
        if request.headers.get("host") != os.environ.get("CLIPHUNTER_HOST"):
            return JSONResponse({"detail": "Host no permitido"}, status_code=403)
        if request.url.path == "/desktop-login" and request.method == "GET":
            global DESKTOP_BOOTSTRAP
            with DESKTOP_LOCK:
                token = request.query_params.get("token", "")
                if not DESKTOP_BOOTSTRAP or not secrets.compare_digest(token.encode(), DESKTOP_BOOTSTRAP.encode()):
                    return JSONResponse({"detail": "Acceso no permitido"}, status_code=403)
                DESKTOP_BOOTSTRAP = ""
            response = RedirectResponse("/", status_code=303)
            response.set_cookie("cliphunter_session", DESKTOP_COOKIE, httponly=True, samesite="strict")
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Cache-Control"] = "no-store"
            return response
    # Protect API, media, static content and documentation alike.
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    with DESKTOP_LOCK:
        valid = DESKTOP and secrets.compare_digest(request.cookies.get("cliphunter_session", "").encode(), DESKTOP_COOKIE.encode())
        account_active = ACCOUNT_ACTIVE
    if not DESKTOP and scheme.lower() == "basic":
        try:
            raw = base64.b64decode(token, validate=True)
            user, sep, password = raw.partition(b":")
            valid = bool(sep) & secrets.compare_digest(user, AUTH_USER.encode()) & secrets.compare_digest(password, AUTH_PASSWORD.encode())
        except (ValueError, binascii.Error):
            pass
    if DESKTOP and not valid:
        return JSONResponse({"detail": "Acceso no permitido"}, status_code=403)
    if not valid:
        return JSONResponse({"detail": "Autenticación requerida"}, status_code=401,
                            headers={"WWW-Authenticate": 'Basic realm="ClipsHunter", charset="UTF-8"', "Cache-Control": "no-store"})
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("Origin")
        if origin and origin != f"{request.url.scheme}://{request.url.netloc}":
            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
    if DESKTOP and not account_active and request.url.path not in {"/", "/api/account/status", "/api/account/register", "/api/account/login", "/vendor/hls.min.js", "/legal", "/legal/notices"}:
        return JSONResponse({"detail": "Inicia sesión primero"}, status_code=401)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response

proc: Optional[subprocess.Popen] = None
lock = threading.RLock()


@app.middleware("http")
async def no_cache_buffer(request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/buffer"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


# Local workspace catalog; no external account service or cloud storage.
@contextmanager
def db():
    conn = sqlite3.connect(DATA / "workspace.sqlite3", timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS account (id INTEGER PRIMARY KEY CHECK(id=1), email TEXT, salt TEXT, digest TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS folders (id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE)")
    conn.execute("CREATE TABLE IF NOT EXISTS clip_folder (clip TEXT PRIMARY KEY, folder TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS clip_names (clip TEXT PRIMARY KEY, name TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS edits (clip TEXT PRIMARY KEY, snapshot TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT)")
    try:
        with conn:
            yield conn
    finally:
        conn.close()

class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=256)

def password_digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()

@app.get("/api/account/status")
def account_status():
    if not DESKTOP:
        return {"required": False, "active": True}
    with db() as conn:
        row = conn.execute("SELECT email FROM account WHERE id=1").fetchone()
    return {"required": True, "registered": bool(row), "active": ACCOUNT_ACTIVE, "store": STORE_EDITION, "version": updater.VERSION, "email": row[0] if row and ACCOUNT_ACTIVE else None}

def require_current_session(request: Request):
    if not secrets.compare_digest(request.cookies.get("cliphunter_session", "").encode(), DESKTOP_COOKIE.encode()):
        raise HTTPException(403, "Sesión no válida")


def rotate_session(response: Response, active: bool):
    """Invalidate the previous browser credential at each account transition."""
    global DESKTOP_COOKIE, ACCOUNT_ACTIVE
    DESKTOP_COOKIE = secrets.token_urlsafe(32)
    ACCOUNT_ACTIVE = active
    response.set_cookie("cliphunter_session", DESKTOP_COOKIE, httponly=True,
                        samesite="strict", path="/")


@app.post("/api/account/register")
def register(r: Credentials, response: Response, request: Request):
    global ACCOUNT_ACTIVE
    if not DESKTOP:
        raise HTTPException(404)
    email = r.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(400, "Correo inválido")
    with DESKTOP_LOCK, db() as conn:
        require_current_session(request)
        if conn.execute("SELECT id FROM account").fetchone():
            raise HTTPException(409, "Ya existe una cuenta local")
        salt = secrets.token_hex(16)
        conn.execute("INSERT INTO account VALUES (1,?,?,?)", (email, salt, password_digest(r.password, salt)))
        rotate_session(response, True)
    return {"email": email}

@app.post("/api/account/login")
def login(r: Credentials, response: Response, request: Request):
    global ACCOUNT_ACTIVE, LOGIN_NEXT
    if not DESKTOP:
        raise HTTPException(404)
    with DESKTOP_LOCK, db() as conn:
        require_current_session(request)
        if time.monotonic() < LOGIN_NEXT:
            raise HTTPException(429, "Espera unos segundos")
        LOGIN_NEXT = time.monotonic() + 2
        row = conn.execute("SELECT email,salt,digest FROM account WHERE id=1").fetchone()
        if not row or not secrets.compare_digest(password_digest(r.password,row[1]),row[2]) or r.email.strip().lower() != row[0]:
            raise HTTPException(401, "Correo o contraseña incorrectos")
        rotate_session(response, True)
    return {"email": row[0]}

@app.post("/api/account/logout")
def logout(response: Response, request: Request):
    global ACCOUNT_ACTIVE
    if DESKTOP:
        with DESKTOP_LOCK:
            require_current_session(request)
            rotate_session(response, False)
    stop_buffer()
    return {"ok": True}

class FolderName(BaseModel):
    name: str = Field(min_length=1,max_length=80)

class MoveClip(BaseModel):
    folder: Optional[str] = None

@app.get("/api/folders")
def folders():
    with db() as conn:
        return [{"id": i,"name": n} for i,n in conn.execute("SELECT id,name FROM folders ORDER BY name")]

@app.post("/api/folders")
def create_folder(r: FolderName):
    name = r.name.strip()
    if not name:
        raise HTTPException(400,"Escribe un nombre")
    fid = uuid.uuid4().hex
    try:
        with db() as conn:
            conn.execute("INSERT INTO folders VALUES (?,?)",(fid,name))
    except sqlite3.IntegrityError:
        raise HTTPException(409,"Ya existe esa carpeta")
    return {"id":fid,"name":name}

@app.put("/api/folders/{fid}")
def rename_folder(fid: str,r: FolderName):
    if not r.name.strip():
        raise HTTPException(400,"Escribe un nombre")
    try:
        with db() as conn:
            if not conn.execute("UPDATE folders SET name=? WHERE id=?",(r.name.strip(),fid)).rowcount:
                raise HTTPException(404,"Carpeta no encontrada")
    except sqlite3.IntegrityError:
        raise HTTPException(409,"Ya existe esa carpeta")
    return {"ok":True}

@app.delete("/api/folders/{fid}")
def delete_folder(fid: str):
    # Removing a folder only unassigns its clips; media and edits remain intact.
    with db() as conn:
        if not conn.execute("DELETE FROM folders WHERE id=?", (fid,)).rowcount:
            raise HTTPException(404, "Carpeta no encontrada")
        conn.execute("DELETE FROM clip_folder WHERE folder=?", (fid,))
    return {"ok": True}

@app.put("/api/clips/{cid}/name")
def rename_clip(cid: str, r: FolderName):
    valid_id(cid)
    name = r.name.strip()
    if not name:
        raise HTTPException(400, "Escribe un nombre")
    if not (CLIPS / f"clip_{cid}.mp4").is_file():
        raise HTTPException(404, "Clip no encontrado")
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO clip_names VALUES (?,?)", (cid, name))
    return {"ok": True}

@app.put("/api/clips/{cid}/folder")
def move_clip(cid: str,r: MoveClip):
    valid_id(cid)
    if not (CLIPS / f"clip_{cid}.mp4").is_file():
        raise HTTPException(404,"Clip no encontrado")
    with db() as conn:
        if r.folder and not conn.execute("SELECT id FROM folders WHERE id=?",(r.folder,)).fetchone():
            raise HTTPException(404,"Carpeta no encontrada")
        conn.execute("INSERT OR REPLACE INTO clip_folder VALUES (?,?)",(cid,r.folder))
    return {"ok":True}

class Snapshot(BaseModel):
    snapshot: str = Field(max_length=500_000)

@app.put("/api/clips/{cid}/edit")
def store_edit(cid: str,r: Snapshot):
    valid_id(cid)
    if not (CLIPS / f"clip_{cid}.mp4").is_file():
        raise HTTPException(404,"Clip no encontrado")
    try:
        if not isinstance(json.loads(r.snapshot),dict):
            raise ValueError()
    except ValueError:
        raise HTTPException(400,"Proyecto inválido")
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO edits VALUES (?,?)",(cid,r.snapshot))
    return {"ok":True}

class Theme(BaseModel):
    theme: str

@app.get("/api/preferences/theme")
def theme():
    with db() as conn:
        row=conn.execute("SELECT value FROM preferences WHERE key='theme'").fetchone()
    return {"theme":row[0] if row else "light"}

@app.put("/api/preferences/theme")
def set_theme(r: Theme):
    if r.theme not in {"light","dark"}:
        raise HTTPException(400,"Tema inválido")
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO preferences VALUES ('theme',?)",(r.theme,))
    return {"theme":r.theme}

# Updates are opt-in and restricted to the desktop application.
import updater
UPDATE_PENDING = None
UPDATE_LOCK = threading.Lock()

@app.post("/api/store/updates")
def open_store_updates():
    if not STORE_EDITION or os.name != "nt":
        raise HTTPException(404)
    try:
        os.startfile("ms-windows-store://downloadsandupdates")
    except OSError:
        raise HTTPException(503, "No se pudo abrir Microsoft Store. Abre la tienda y busca actualizaciones en Descargas.")
    return {"opened": True}


@app.get("/api/updates")
def check_update():
    if not DESKTOP or STORE_EDITION:
        raise HTTPException(404)
    try:
        release = updater.release_info()
        return {"current": updater.VERSION, "available": release["version"] if release else None,
                "notes": release.get("notes", "") if release else "", "incremental": bool(release and release.get("incremental")), "size": release["size"] if release else 0, "trusted": bool(updater.current_signer()), "release_url": updater.RELEASE_PAGE}
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("Update check failed")
        from urllib.error import HTTPError, URLError
        if isinstance(exc, HTTPError):
            message = f"GitHub no respondió correctamente (HTTP {exc.code}). Intenta más tarde."
        elif isinstance(exc, (URLError, TimeoutError, ConnectionError)):
            message = "No se pudo conectar con GitHub. Revisa tu conexión e intenta de nuevo."
        else:
            message = "No se pudo validar la información de la actualización."
        raise HTTPException(503, message) from exc

UPDATE_STATE = {"state": "idle", "received": 0, "total": 0}
UPDATE_FILE = None

@app.get("/api/updates/progress")
def update_progress():
    if not DESKTOP or STORE_EDITION:
        raise HTTPException(404)
    with UPDATE_LOCK:
        return dict(UPDATE_STATE)

@app.post("/api/updates/prepare")
def prepare_update():
    if not DESKTOP or STORE_EDITION:
        raise HTTPException(404)
    with UPDATE_LOCK:
        if UPDATE_STATE["state"] in ("downloading", "ready"):
            return dict(UPDATE_STATE)
        UPDATE_STATE.clear()
        UPDATE_STATE.update(state="downloading", received=0, total=0, speed=0, eta=None)
    threading.Thread(target=update_worker, daemon=True).start()
    return {"state": "downloading"}

def update_worker():
    global UPDATE_FILE
    started = time.monotonic()
    def progress(received, total):
        elapsed = time.monotonic() - started
        speed = received / elapsed if elapsed > 0 and received else 0
        with UPDATE_LOCK:
            UPDATE_STATE.update(received=received, total=total, speed=round(speed),
                                eta=round((total-received)/speed) if speed else None)
    try:
        release = updater.release_info()
        if not release:
            raise ValueError("No hay actualizaciones")
        updater.cleanup_old_downloads(DATA / "updates")
        started = time.monotonic()
        progress(0, release["size"])
        path = updater.download_integrity(release, DATA / "updates", progress)
        trusted = updater.current_signer()
        try:
            signed = bool(trusted and updater.signer(path) == trusted)
        except (OSError, subprocess.SubprocessError, KeyError):
            signed = False
        with UPDATE_LOCK:
            UPDATE_FILE = path
            UPDATE_STATE.update(state="ready", version=release["version"], signed=signed, incremental=release.get("incremental", False), sha256=release["sha256"], size=release["size"])
    except Exception:
        import logging
        logging.getLogger(__name__).warning("Update download failed")
        with UPDATE_LOCK:
            UPDATE_STATE.update(state="error")

@app.post("/api/updates/install")
def update_install():
    global UPDATE_PENDING
    if not DESKTOP or STORE_EDITION or os.name != "nt":
        raise HTTPException(404)
    with UPDATE_LOCK:
        if UPDATE_STATE["state"] != "ready" or not UPDATE_STATE.get("signed") or not UPDATE_FILE:
            raise HTTPException(409, "Se requiere un instalador con firma de confianza")
        if not updater.verify_integrity(UPDATE_FILE, UPDATE_STATE.get("size"), UPDATE_STATE.get("sha256")):
            raise HTTPException(409, "La descarga fue modificada")
        UPDATE_PENDING = UPDATE_FILE
    return {"ready": True}

@app.post("/api/updates/folder")
def update_folder():
    if not DESKTOP or STORE_EDITION or os.name != "nt":
        raise HTTPException(404)
    with UPDATE_LOCK:
        if UPDATE_STATE["state"] != "ready" or not UPDATE_FILE or not UPDATE_FILE.is_file():
            raise HTTPException(409, "No hay una descarga verificada")
        # Open Explorer only; never launch an unsigned installer.
        subprocess.Popen(["explorer.exe", "/select,", str(UPDATE_FILE)])
    return {"ready": True}

# ---------- utilidades ----------
MEDIA_LOCK = threading.RLock()
MEDIA_PROCESSES = set()
MEDIA_CLOSING = False
MEDIA_SHUTDOWN_LOCK = threading.Lock()

def start_media(cmd, **kw):
    with MEDIA_LOCK:
        if len(MEDIA_PROCESSES) >= 8:
            raise HTTPException(429, "Demasiados procesos multimedia activos")
        if MEDIA_CLOSING:
            raise HTTPException(503, "VeyClip se está cerrando")
        if os.name == "nt" and DESKTOP:
            kw.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        # Media subprocesses do not need application authentication or OAuth credentials.
        env = dict(kw.pop("env", os.environ))
        for key in tuple(env):
            if key.startswith("CLIPHUNTER_"):
                env.pop(key)
        child = subprocess.Popen(cmd, env=env, **kw)
        MEDIA_PROCESSES.add(child)
        return child

def forget_media(child):
    with MEDIA_LOCK:
        if child.poll() is not None:
            MEDIA_PROCESSES.discard(child)

def terminate_media(child):
    if child.poll() is None:
        try:
            child.terminate()
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=3)
        except ProcessLookupError:
            pass
    forget_media(child)

def shutdown_media():
    global MEDIA_CLOSING
    with MEDIA_SHUTDOWN_LOCK:
        with MEDIA_LOCK:
            MEDIA_CLOSING = True
            children = list(MEDIA_PROCESSES)
        for child in children:
            try:
                terminate_media(child)
            except (OSError, subprocess.TimeoutExpired):
                import logging
                logging.getLogger(__name__).exception("Could not stop owned media process")
        stop_buffer()

def run(cmd, **kw):
    timeout = kw.pop("timeout", 60)
    child = start_media(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        text=True, encoding="utf-8", errors="replace", **kw)
    try:
        try:
            stdout, stderr = child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            raise
        return subprocess.CompletedProcess(cmd, child.returncode, stdout, stderr)
    finally:
        forget_media(child)


def safe_source(url: str):
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
        if parts.scheme in {"http", "https"} and parts.hostname and not parts.username and not parts.password:
            return url
    except ValueError:
        pass
    raise HTTPException(400, "Solo se admiten enlaces HTTP o HTTPS sin credenciales")


def resolve_source(url: str):
    """Devuelve 1 o 2 URLs directas (video, y audio si vienen separados)."""
    direct = url.split("?")[0].lower().endswith((".m3u8", ".mp4", ".mkv", ".webm", ".ts"))
    safe_source(url)
    if direct:
        return [url]
    try:
        r = run(([str(BASE / "tools" / "yt-dlp.exe")] if getattr(sys, "frozen", False) else [sys.executable, "-m", "yt_dlp"]) + ["-f", "best[height<=1080]/best", "-g", "--no-playlist", "--ignore-config", "--", url], timeout=60)
    except FileNotFoundError:
        raise HTTPException(500, "Falta yt-dlp. Instálalo con: py -m pip install -U yt-dlp")
    except subprocess.TimeoutExpired:
        raise HTTPException(400, "Tardó demasiado en abrir el link.")
    lines = [l.strip() for l in r.stdout.splitlines() if l.strip()]
    if r.returncode or not lines:
        logging.getLogger(__name__).warning("Source resolution failed; exit=%s", r.returncode)
        raise HTTPException(400, "No se pudo abrir el link")
    return [safe_source(line) for line in lines[:2]]


def read_segments():
    p = BUF / "index.m3u8"
    if not p.exists():
        return []
    segs, dur = [], None
    for line in p.read_text().splitlines():
        if line.startswith("#EXTINF:"):
            dur = float(line[8:].split(",")[0])
        elif line and not line.startswith("#") and dur is not None:
            f = BUF / line
            if re.fullmatch(r"seg_[0-9]+\.ts", line) and f.is_file() and not f.is_symlink():
                segs.append((f, dur))
            dur = None
    return segs


def probe_duration(path: Path) -> float:
    try:
        stat = path.stat()
        return _probe_cached(str(path), stat.st_size, stat.st_mtime_ns)
    except (OSError, subprocess.TimeoutExpired):
        return 0.0

from functools import lru_cache
@lru_cache(maxsize=512)
def _probe_cached(path: str, size: int, mtime: int) -> float:
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], timeout=15)
    try:
        return round(float(r.stdout.strip()), 2)
    except ValueError:
        return 0.0


def stop_buffer():
    global proc
    with lock:
        if proc:
            terminate_media(proc)
        proc = None


def valid_id(cid: str):
    if not re.fullmatch(r"[a-f0-9]{8}", cid):
        raise HTTPException(400, "ID de clip inválido")


# ---------- API ----------
class LoadReq(BaseModel):
    url: str = Field(min_length=1, max_length=8192)


class ClipReq(BaseModel):
    back: float = Field(default=30, gt=0, le=BUFFER_SECONDS, allow_inf_nan=False)        # segundos hacia atrás
    end_offset: float = Field(default=0, ge=0, le=BUFFER_SECONDS, allow_inf_nan=False)   # cuántos segundos detrás del vivo termina el clip


class Crop(BaseModel):
    x: float = 0.5   # 0..1 posición horizontal del recorte
    y: float = 0.5   # 0..1 posición vertical
    z: float = 1.0   # zoom 1..4


class TextOv(BaseModel):
    text: str = Field(max_length=4000)
    x: float = 0.5   # centro, 0..1 del ancho
    y: float = 0.8   # centro, 0..1 del alto
    size: int = 64   # px sobre un lienzo de 1080 de ancho
    t0: float = 0    # segundos dentro del clip
    t1: float = 9999


class ImgOv(BaseModel):
    asset: str
    x: float = 0.5   # centro, 0..1
    y: float = 0.4
    w: float = 0.3   # ancho como fracción del ancho total
    t0: float = 0
    t1: float = 9999


class VidOv(BaseModel):
    asset: str
    x: float = 0.72   # centro, 0..1
    y: float = 0.22
    w: float = 0.45   # ancho como fracción del ancho total
    t0: float = 0     # segundo del clip en que aparece
    t1: float = 9999  # segundo del clip en que desaparece
    offset: float = 0 # desde qué segundo del video subido empieza
    vol: float = 1.0


class AudioItem(BaseModel):
    asset: str
    at: float = 0       # sonidos: segundo del clip en que suena
    offset: float = 0   # música: segundo del archivo desde el que empieza
    vol: float = 1.0


class ExportReq(BaseModel):
    clip_id: str
    job_id: Optional[str] = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    start: float = Field(default=0, ge=0, allow_inf_nan=False)
    end: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    layout: str = "A"       # A = 16:9 con bordes difuminados, B = doble recorte, C = 9:16 recortado
    crop_x: float = 0.5     # diseño C
    ratio: float = 0.5      # diseño B: alto del recuadro de arriba (0.35..0.65)
    top: Crop = Crop(x=0.3)
    bottom: Crop = Crop(x=0.7)
    texts: list[TextOv] = Field(default_factory=list, max_length=32)
    videos: list[VidOv] = Field(default_factory=list, max_length=32)
    images: list[ImgOv] = Field(default_factory=list, max_length=32)
    music: Optional[AudioItem] = None
    sounds: list[AudioItem] = Field(default_factory=list, max_length=32)
    orig_vol: float = 1.0


@app.post("/api/load")
def load(req: LoadReq):
    global proc
    sources = resolve_source(req.url.strip())
    with lock:
        stop_buffer()
        for f in BUF.glob("*"):
            f.unlink()
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-re"]
        for s in sources:
            cmd += ["-protocol_whitelist", "http,https,tcp,tls,crypto", "-i", s]
        if len(sources) == 2:
            cmd += ["-map", "0:v:0", "-map", "1:a:0"]
        cmd += ["-c", "copy", "-f", "hls", "-hls_time", str(SEG_SECONDS),
                "-hls_list_size", str(BUFFER_SECONDS // SEG_SECONDS),
                "-hls_flags", "delete_segments",
                "-hls_segment_filename", str(BUF / "seg_%06d.ts"), str(BUF / "index.m3u8")]
        proc = start_media(cmd, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    return {"ok": True}


@app.get("/api/status")
def status():
    segs = read_segments()
    running = proc is not None and proc.poll() is None
    return {"running": running, "ready": len(segs) >= 2,
            "buffered": round(sum(d for _, d in segs), 1),
            "ended": proc is not None and not running}


@app.post("/api/clip")
def make_clip(r: ClipReq):
    segs = read_segments()
    if not segs:
        raise HTTPException(400, "Todavía no hay buffer. Carga un link primero.")
    if r.end_offset >= sum(d for _, d in segs):
        raise HTTPException(400, "El momento solicitado ya no está en el buffer.")
    end, acc = len(segs), 0.0
    while end > 1 and acc + segs[end - 1][1] <= r.end_offset:
        acc += segs[end - 1][1]
        end -= 1
    start, acc = end, 0.0
    while start > 0 and acc < r.back:
        start -= 1
        acc += segs[start][1]
    chosen = segs[start:end]
    cid = uuid.uuid4().hex[:8]
    lst = CLIPS / f"{cid}.txt"
    lst.write_text("".join(f"file '{p.resolve().as_posix().replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'\n" for p, _ in chosen))
    out = CLIPS / f"clip_{cid}.mp4"
    res = run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file", "-f", "concat", "-safe", "0",
               "-i", str(lst), "-c", "copy", str(out)])
    lst.unlink(missing_ok=True)
    if res.returncode:
        out.unlink(missing_ok=True)
        logging.getLogger(__name__).warning("Clip creation failed; exit=%s", res.returncode)
        raise HTTPException(500, "No se pudo crear el clip")
    return {"id": cid, "url": f"/files/{out.name}", "duration": probe_duration(out)}


@app.get("/api/clips")
def list_clips():
    files = sorted(CLIPS.glob("clip_*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    with db() as conn:
        mapping = dict(conn.execute("SELECT clip,folder FROM clip_folder"))
        edits = dict(conn.execute("SELECT clip,snapshot FROM edits"))
        names = dict(conn.execute("SELECT clip,name FROM clip_names"))
    return [{"id": f.stem[5:], "url": f"/files/{f.name}", "duration": probe_duration(f), "folder":mapping.get(f.stem[5:]), "snapshot":edits.get(f.stem[5:]), "name":names.get(f.stem[5:], "Clip "+f.stem[5:])} for f in files]


@app.delete("/api/clips/{cid}")
def delete_clip(cid: str):
    valid_id(cid)
    source = CLIPS / f"clip_{cid}.mp4"
    if not source.is_file():
        raise HTTPException(404, "Clip no encontrado")
    source.unlink()
    # Exported copies remain available; never match arbitrary substrings.
    with db() as conn:
        conn.execute("DELETE FROM clip_folder WHERE clip=?",(cid,))
        conn.execute("DELETE FROM edits WHERE clip=?",(cid,))
        conn.execute("DELETE FROM clip_names WHERE clip=?",(cid,))
    return {"ok": True}


FONTS = ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
         "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]


def find_font():
    for f in FONTS:
        if Path(f).exists():
            return f
    raise HTTPException(500, "No encontré una fuente del sistema para el texto.")


def ffp(p):  # ruta escapada para filtros de ffmpeg
    return str(p).replace("\\", "/").replace(":", "\\:")


def clamp(v, a, b):
    return min(max(v, a), b)


def panel(c: Crop, w: int, h: int):
    asp, z = w / h, clamp(c.z, 1, 4)
    cx, cy = clamp(c.x, 0, 1), clamp(c.y, 0, 1)
    return (f"crop=w='min(iw,ih*{asp:.5f})/{z}':h='min(iw,ih*{asp:.5f})/{asp:.5f}/{z}':"
            f"x='(iw-ow)*{cx}':y='(ih-oh)*{cy}',scale={w}:{h}:flags=bilinear")


IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
AUD_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac"}
VID_EXT = {".mp4", ".mov", ".webm", ".mkv"}


def asset_info(p: Path):
    ext = p.suffix.lower()
    kind = "image" if ext in IMG_EXT else "video" if ext in VID_EXT else "audio"
    return {"id": p.name[:8], "name": p.name[9:], "kind": kind, "url": f"/assets/{p.name}"}


def find_asset(aid: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{8}", aid or ""):
        raise HTTPException(400, "Archivo inválido")
    m = list(ASSETS.glob(f"{aid}_*"))
    if not m:
        raise HTTPException(404, "No encontré un archivo subido. Vuelve a subirlo.")
    return m[0]


def has_audio(p: Path) -> bool:
    r = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
             "-of", "csv=p=0", str(p)])
    return bool(r.stdout.strip())


@app.post("/api/assets")
async def upload_asset(request: Request, name: str):
    ext = Path(name).suffix.lower()
    if ext not in IMG_EXT | AUD_EXT | VID_EXT:
        raise HTTPException(400, "Formato no soportado. Imágenes: png, jpg, webp, gif. Video: mp4, mov, webm. Audio: mp3, wav, m4a, ogg, aac.")
    limit = 200 * 1024 * 1024
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).stem)[:40] + ext
    aid = uuid.uuid4().hex[:8]
    p = ASSETS / f"{aid}_{safe}"
    staging = DATA / "uploads"
    staging.mkdir(exist_ok=True)
    temp = staging / f"{aid}{ext}"
    size = 0
    try:
        with temp.open("xb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, "Archivo mayor de 200 MB")
                f.write(chunk)
        if not size:
            raise HTTPException(400, "Archivo vacío")
        from starlette.concurrency import run_in_threadpool
        await run_in_threadpool(validate_media, temp, ext)
        temp.replace(p)
    finally:
        temp.unlink(missing_ok=True)
    return asset_info(p)


def validate_media(path: Path, ext: str):
    import json
    formats = {
        ".png": {"png_pipe"}, ".jpg": {"jpeg_pipe"}, ".jpeg": {"jpeg_pipe"},
        ".webp": {"webp_pipe"}, ".gif": {"gif"},
        ".mp3": {"mp3"}, ".wav": {"wav"}, ".m4a": {"mov"},
        ".ogg": {"ogg"}, ".aac": {"aac"}, ".flac": {"flac"},
        ".mp4": {"mov"}, ".mov": {"mov"}, ".webm": {"matroska", "webm"}, ".mkv": {"matroska", "webm"},
    }
    try:
        result = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_format", "-show_streams", "-of", "json",
                      str(path)], timeout=20)
        if result.returncode:
            raise ValueError()
        info = json.loads(result.stdout)
        kinds = set(info["format"]["format_name"].split(","))
        streams = info["streams"]
        if not isinstance(streams, list) or not 0 < len(streams) <= 32:
            raise ValueError()
        for stream in streams:
            if stream.get("codec_type") == "video":
                width, height = int(stream.get("width", 0)), int(stream.get("height", 0))
                if not (0 < width <= 8192 and 0 < height <= 8192 and width * height <= 33_554_432):
                    raise ValueError()
            if stream.get("codec_type") == "audio" and not 0 < int(stream.get("channels", 0)) <= 32:
                raise ValueError()
        expected = "audio" if ext in AUD_EXT else "video"
        if not kinds.intersection(formats[ext]) or not any(
            stream.get("codec_type") == expected and not stream.get("disposition", {}).get("attached_pic")
            for stream in streams
        ):
            raise ValueError()
        # Verify that at least the opening media can actually be decoded.
        decoded = run(["ffmpeg", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-i", str(path),
                       "-map", "0:a:0" if expected == "audio" else "0:v:0",
                       "-t", "1", "-f", "null", "-"], timeout=25)
        if decoded.returncode:
            raise ValueError()
    except (ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
        raise HTTPException(400, "El contenido no coincide con el formato o está dañado")


# Smart Clips uses existing validated media, never arbitrary filesystem paths.
import smartclips
import math
SMART_LOCK = threading.Lock()

class SmartRequest(BaseModel):
    source: str = Field(pattern="^(clip|asset)$")
    id: str = Field(pattern="^[a-f0-9]{8}$")
    length: int = Field(default=30, ge=5, le=60)

class SmartCut(SmartRequest):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)

def smart_source(r):
    path = CLIPS / f"clip_{r.id}.mp4" if r.source == "clip" else find_asset(r.id)
    if not path.is_file() or path.suffix.lower() not in VID_EXT:
        raise HTTPException(404, "Vídeo no encontrado")
    duration_result = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], timeout=15)
    try:
        duration = float(duration_result.stdout.strip()) if duration_result.returncode == 0 else 0
    except ValueError:
        duration = 0
    if not math.isfinite(duration) or not 0 < duration <= smartclips.MAX_DURATION:
        raise HTTPException(400, "Se admiten vídeos de hasta 30 minutos")
    return path, duration

@app.post("/api/smart/analyze")
def smart_analyze(r: SmartRequest):
    if not SMART_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Ya hay un análisis o recorte en curso")
    try:
        path, duration = smart_source(r)
        common = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file", "-threads", "2", "-i", str(path)]
        audio = []
        audio_probe = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "a:0", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)], timeout=15)
        if audio_probe.returncode:
            raise HTTPException(422, "No se pudo leer el vídeo")
        if audio_probe.stdout.strip():
            result = run(common + ["-vn", "-af", "aresample=8000,asetnsamples=n=8000:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-"], timeout=180)
            if result.returncode:
                raise HTTPException(422, "No se pudo analizar el audio")
            audio = list(smartclips.metadata(result.stdout, "lavfi.astats.Overall.RMS_level"))
        result = run(common + ["-an", "-filter_threads", "1", "-vf", "fps=4,scale=320:-2:flags=bilinear,select=gt(scene\\,0.30),metadata=print:key=lavfi.scene_score:file=-", "-f", "null", "-"], timeout=240)
        if result.returncode:
            raise HTTPException(422, "No se pudo analizar la imagen")
        scenes = list(smartclips.metadata(result.stdout, "lavfi.scene_score"))
        return {"duration": duration, "suggestions": smartclips.suggest(duration, audio, scenes, r.length)}
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "El análisis tardó demasiado; prueba un vídeo más corto")
    finally:
        SMART_LOCK.release()

@app.post("/api/smart/cut")
def smart_cut(r: SmartCut):
    if not SMART_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Ya hay un análisis o recorte en curso")
    out = None
    try:
        path, duration = smart_source(r)
        if not 0 <= r.start < r.end <= duration+.01 or r.end-r.start > 60.01:
            raise HTTPException(400, "Intervalo inválido")
        cid = uuid.uuid4().hex[:8]
        out = CLIPS / f".smart_{cid}.mp4"
        if out.exists() or (CLIPS / f"clip_{cid}.mp4").exists():
            out = None
            raise HTTPException(409, "Reintenta el recorte")
        result = run(["ffmpeg", "-nostdin", "-n", "-v", "error", "-protocol_whitelist", "file", "-ss", str(r.start), "-i", str(path),
                      "-t", str(r.end-r.start), "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "fast", "-threads", "2",
                      "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(out)], timeout=180)
        if result.returncode or not out.is_file():
            raise HTTPException(422, "No se pudo crear el clip")
        final = CLIPS / f"clip_{cid}.mp4"
        actual_duration = probe_duration(out)
        if actual_duration <= 0:
            raise HTTPException(422, "El clip generado no es válido")
        out.rename(final)
        return {"id": cid, "url": f"/files/{final.name}", "duration": actual_duration}
    except subprocess.TimeoutExpired:
        if out: out.unlink(missing_ok=True)
        raise HTTPException(504, "El recorte tardó demasiado")
    except Exception:
        if out: out.unlink(missing_ok=True)
        raise
    finally:
        SMART_LOCK.release()


@app.get("/api/assets")
def list_assets():
    return [asset_info(p) for p in sorted(ASSETS.glob("*_*"), key=lambda p: p.stat().st_mtime, reverse=True)]


@app.delete("/api/assets/{aid}")
def delete_asset(aid: str):
    find_asset(aid).unlink()
    return {"ok": True}


# One active render and at most three waiting requests.
export_slots = threading.BoundedSemaphore(4)
export_worker = threading.Lock()
EXPORT_TIMEOUT = 600
ENCODER_OPTIONS = {
    "cpu": ["-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "20"],
    "nvenc": ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20"],
    "qsv": ["-c:v", "h264_qsv", "-global_quality", "20"],
    "amf": ["-c:v", "h264_amf", "-quality", "balanced", "-qp_i", "20", "-qp_p", "20"],
}
def encoder_command(cmd, encoder):
    start = cmd.index("-c:v")
    end = cmd.index("-c:a", start)
    return cmd[:start] + ENCODER_OPTIONS[encoder] + cmd[end:]

def run_encoder(cmd, work, out, progress_path):
    requested = os.getenv("CLIPHUNTER_ENCODER", "cpu").lower()
    encoder = requested if requested in ENCODER_OPTIONS else "cpu"
    deadline = time.monotonic() + EXPORT_TIMEOUT
    result = run(encoder_command(cmd, encoder), cwd=str(work), timeout=EXPORT_TIMEOUT)
    if result.returncode and encoder != "cpu":
        out.unlink(missing_ok=True)
        progress_path.unlink(missing_ok=True)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(cmd, EXPORT_TIMEOUT)
        result = run(encoder_command(cmd, "cpu"), cwd=str(work), timeout=remaining)
        encoder = "cpu"
    return result, encoder

jobs = {}
jobs_lock = threading.Lock()


@app.get("/api/export/progress/{job_id}")
def export_progress(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return {"state": "pending", "percent": 0}
        state, duration, path = job
    percent = 0
    if state == "rendering" and path and duration:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
            times = [int(line.split("=", 1)[1]) for line in lines if re.fullmatch(r"out_time_us=[0-9]+", line)]
            if times:
                percent = min(99, int(max(times) / 1_000_000 / duration * 100))
        except (OSError, ValueError):
            pass
    return {"state": state, "percent": percent}



@app.post("/api/export")
def export(r: ExportReq):
    if r.job_id:
        with jobs_lock:
            if r.job_id in jobs:
                raise HTTPException(409, "ID de exportación en uso")
            jobs[r.job_id] = ("queued", 0, None)
    if not export_slots.acquire(blocking=False):
        if r.job_id:
            with jobs_lock:
                jobs.pop(r.job_id, None)
        raise HTTPException(429, "Cola de exportación llena. Inténtalo más tarde.")
    try:
        if not export_worker.acquire(timeout=60):
            raise HTTPException(503, "La cola está ocupada. Inténtalo más tarde.")
        try:
            return render_export(r)
        finally:
            export_worker.release()
    finally:
        export_slots.release()
        if r.job_id:
            with jobs_lock:
                jobs.pop(r.job_id, None)


def render_export(r: ExportReq):
    valid_id(r.clip_id)
    src = CLIPS / f"clip_{r.clip_id}.mp4"
    if not src.exists():
        raise HTTPException(404, "Clip no encontrado")
    clip_dur = probe_duration(src)
    start = r.start
    end = min(r.end, clip_dur) if r.end is not None else clip_dur
    dur = end - start
    if not 0.2 <= dur <= 1800:
        raise HTTPException(400, "El fin debe ser mayor que el inicio.")
    # --- video base ---
    if r.layout == "C":
        base = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase:flags=bilinear,"
                f"crop=1080:1920:x='(iw-ow)*{clamp(r.crop_x, 0, 1)}':y=0[vb]")
    elif r.layout == "B":
        h1 = round(1920 * clamp(r.ratio, 0.35, 0.65) / 2) * 2
        base = (f"[0:v]split=2[a][b];[a]{panel(r.top, 1080, h1)}[ta];"
                f"[b]{panel(r.bottom, 1080, 1920 - h1)}[tb];[ta][tb]vstack=inputs=2[vb]")
    else:
        base = ("[0:v]split=2[bg][fg];"
                "[bg]scale=1080:1920:force_original_aspect_ratio=increase:flags=bilinear,crop=1080:1920,boxblur=40:6[b];"
                "[fg]scale=1080:-2:flags=bilinear[f];[b][f]overlay=(W-w)/2:(H-h)/2[vb]")
    # --- imágenes encima ---
    extra, n, cur, vaud = [], 1, "vb", []
    for i, vo in enumerate(r.videos):
        a, b = max(vo.t0 - start, 0), min(vo.t1, end) - start
        if b - a < 0.1:
            continue
        p = find_asset(vo.asset)
        d = b - a
        off = max(vo.offset, 0) + max(start - vo.t0, 0)
        wpx = max(16, int(1080 * clamp(vo.w, 0.05, 1))) // 2 * 2
        x, y = clamp(vo.x, 0, 1), clamp(vo.y, 0, 1)
        extra += ["-protocol_whitelist", "file", "-i", str(p.resolve())]
        base += (f";[{n}:v]trim=start={off:.2f}:duration={d:.2f},setpts=PTS-STARTPTS+{a:.2f}/TB,scale={wpx}:-2:flags=bilinear[vo{i}];"
                 f"[{cur}][vo{i}]overlay=x='max(0,min(main_w-overlay_w,main_w*{x}-overlay_w/2))':"
                 f"y='max(0,min(main_h-overlay_h,main_h*{y}-overlay_h/2))':eof_action=pass:"
                 f"enable='between(t,{a:.2f},{b:.2f})'[ov{i}]")
        if has_audio(p) and vo.vol > 0:
            vaud.append((n, off, a, d, clamp(vo.vol, 0, 2)))
        cur, n = f"ov{i}", n + 1
    for i, im in enumerate(r.images):
        a, b = max(im.t0 - start, 0), im.t1 - start
        if b <= 0:
            continue
        p = find_asset(im.asset)
        wpx = max(16, int(1080 * clamp(im.w, 0.05, 1))) // 2 * 2
        x, y = clamp(im.x, 0, 1), clamp(im.y, 0, 1)
        extra += ["-loop", "1", "-protocol_whitelist", "file", "-i", str(p.resolve())]
        base += (f";[{n}:v]format=rgba,scale={wpx}:-2:flags=bilinear[im{i}];[{cur}][im{i}]overlay="
                 f"x='max(0,min(main_w-overlay_w,main_w*{x}-overlay_w/2))':"
                 f"y='max(0,min(main_h-overlay_h,main_h*{y}-overlay_h/2))':"
                 f"enable='between(t,{a:.2f},{b:.2f})'[o{i}]")
        cur, n = f"o{i}", n + 1
    # --- audio: original + música + sonidos ---
    af = [f"[0:a]volume={clamp(r.orig_vol, 0, 2)}[a0]" if has_audio(src)
          else "anullsrc=channel_layout=stereo:sample_rate=44100[a0]"]
    labels = ["[a0]"]
    if r.music:
        extra += ["-protocol_whitelist", "file", "-i", str(find_asset(r.music.asset).resolve())]
        af.append(f"[{n}:a]atrim=start={max(r.music.offset, 0)},asetpts=PTS-STARTPTS,"
                  f"volume={clamp(r.music.vol, 0, 2)}[am]")
        labels.append("[am]")
        n += 1
    for j, sf in enumerate(r.sounds):
        if sf.at < start - 0.05 or sf.at >= end:
            continue
        extra += ["-protocol_whitelist", "file", "-i", str(find_asset(sf.asset).resolve())]
        af.append(f"[{n}:a]volume={clamp(sf.vol, 0, 2)},adelay={int(max(sf.at - start, 0) * 1000)}:all=1[as{j}]")
        labels.append(f"[as{j}]")
        n += 1
    for j, (idx, off, a, d, vol) in enumerate(vaud):
        af.append(f"[{idx}:a]atrim=start={off:.2f}:duration={d:.2f},asetpts=PTS-STARTPTS,"
                  f"volume={vol},adelay={int(a * 1000)}:all=1[va{j}]")
        labels.append(f"[va{j}]")
    if len(labels) == 1:
        af.append("[a0]anull[a]")
    else:
        af.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0,"
                  f"volume={len(labels)},alimiter=limit=0.95[a]")
    # --- textos (ffmpeg corre dentro de data/tmp con nombres relativos) ---
    work = DATA / "tmp"
    work.mkdir(exist_ok=True)
    tmp, dts, uid = [], [], uuid.uuid4().hex[:8]
    try:
        for i, t in enumerate(r.texts):
            a, b = max(t.t0 - start, 0), t.t1 - start
            if not t.text.strip() or b <= 0:
                continue
            if not (work / "font.ttf").exists():
                shutil.copyfile(find_font(), work / "font.ttf")
            name = f"{uid}_{i}.txt"
            (work / name).write_text(t.text, encoding="utf-8")
            tmp.append(work / name)
            s, x, y = clamp(t.size, 10, 300), clamp(t.x, 0, 1), clamp(t.y, 0, 1)
            dts.append(f"drawtext=fontfile=font.ttf:textfile={name}:expansion=none:"
                       f"fontsize={s}:fontcolor=white:box=1:boxcolor=black:boxborderw={int(s * 0.25)}:"
                       f"x='max(0,min(W-text_w,W*{x}-text_w/2))':y='max(0,min(H-text_h,H*{y}-text_h/2))':"
                       f"enable='between(t,{a:.2f},{b:.2f})'")
        fc = ("sws_flags=bilinear;" + base + f";[{cur}]" + (",".join(dts) if dts else "null") + ",format=yuv420p[v];" + ";".join(af))
        out = CLIPS / f"export_{r.clip_id}_{uuid.uuid4().hex}.mp4"
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(start), "-to", str(end),
               "-protocol_whitelist", "file", "-i", str(src.resolve())] + extra + [
               "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}",
               "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
               "-movflags", "+faststart", str(out.resolve())]
        progress_path = work / f"progress_{uid}.txt"
        if r.job_id:
            with jobs_lock:
                jobs[r.job_id] = ("rendering", dur, progress_path)
            cmd[1:1] = ["-progress", str(progress_path.resolve()), "-nostats"]
        try:
            res, encoder = run_encoder(cmd, work, out, progress_path)
        except subprocess.TimeoutExpired:
            out.unlink(missing_ok=True)
            raise HTTPException(504, "La exportación superó los 10 minutos.")
    finally:
        if "progress_path" in locals():
            progress_path.unlink(missing_ok=True)
        for f in tmp:
            f.unlink(missing_ok=True)
    if res.returncode:
        out.unlink(missing_ok=True)
        logging.getLogger(__name__).warning("Export failed; exit=%s", res.returncode)
        raise HTTPException(500, "No se pudo exportar el vídeo")
    return {"url": f"/files/{out.name}", "duration": probe_duration(out), "encoder": encoder}


class PublishReq(BaseModel):
    filename: str = Field(pattern=r"^export_[a-f0-9]{8}_[a-f0-9]{32}\.mp4$")
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    confirmed: bool = False


publish_lock = threading.Lock()


@app.get("/api/publish/status")
def publish_status():
    return {"youtube": bool(os.getenv("CLIPHUNTER_YOUTUBE_TOKEN"))}


@app.post("/api/publish/youtube")
def publish_youtube(r: PublishReq):
    if not r.confirmed:
        raise HTTPException(400, "Confirma la subida privada.")
    token = os.getenv("CLIPHUNTER_YOUTUBE_TOKEN")
    if not token:
        raise HTTPException(503, "Configura un token OAuth de YouTube.")
    path = CLIPS / r.filename
    if not path.is_file():
        raise HTTPException(404, "Exportación no encontrada.")
    if not publish_lock.acquire(blocking=False):
        raise HTTPException(429, "Ya hay una subida en curso.")
    try:
        video_id = upload_youtube(path, token, r.title, r.description)
        return {"id": video_id, "privacy": "private"}
    except Exception:
        # Never expose tokens, upload session URLs or raw provider responses.
        raise HTTPException(502, "YouTube no confirmó la subida. Revisa YouTube Studio antes de reintentar.")
    finally:
        publish_lock.release()


@app.on_event("shutdown")
def _shutdown():
    if DESKTOP:
        shutdown_media()
    else:
        stop_buffer()


@app.get("/api/preferences/onboarding")
def onboarding_preference():
    return {"completed": (DATA / "onboarding-v1.done").is_file()}


@app.post("/api/preferences/onboarding")
def complete_onboarding():
    # A fixed filename in the authenticated user's local data directory.
    (DATA / "onboarding-v1.done").touch()
    return {"completed": True}


@app.get("/")
def index():
    if DESKTOP:
        html = (BASE / "static" / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("https://cdnjs.cloudflare.com/ajax/libs/hls.js/1.7.5/hls.min.js", "/vendor/hls.min.js"))
    return FileResponse(BASE / "static" / "index.html")


if (BASE / "static" / "hls.min.js").is_file():
    app.mount("/vendor", StaticFiles(directory=BASE / "static"))

app.mount("/buffer", StaticFiles(directory=BUF))
app.mount("/files", StaticFiles(directory=CLIPS))
app.mount("/assets", StaticFiles(directory=ASSETS))


@app.get("/legal")
def legal_page():
    return FileResponse(BASE / "static" / "legal.html")


@app.get("/legal/notices")
def legal_notices():
    path = BASE / "static" / "third-party-notices.txt"
    if not path.is_file():
        return JSONResponse({"detail": "Build inventory unavailable"}, status_code=404)
    return FileResponse(path, media_type="text/plain; charset=utf-8")
