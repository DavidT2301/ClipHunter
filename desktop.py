"""Windows desktop entry point. No browser or terminal required."""
import os
import secrets
import socket
import sys
import subprocess
import threading
import time
from pathlib import Path

class CloseCoordinator:
    """Never synchronously call the renderer from its native closing event."""
    def __init__(self, window, snapshots):
        self.window = window
        self.snapshots = snapshots
        self.allowed = False
        self.busy = False
        self.lock = threading.Lock()

    def request(self, *args):
        with self.lock:
            if self.allowed:
                return True
            if not self.busy:
                self.busy = True
                threading.Thread(target=self._finish, daemon=True).start()
        return False

    def _finish(self):
        # Let the native event return before requesting work on the UI thread.
        time.sleep(.1)
        done = threading.Event()
        result = {}
        def capture():
            try:
                value = self.window.evaluate_js(
                    "window.collectPendingEdits ? window.collectPendingEdits() : ({})")
                if isinstance(value, dict):
                    result.update(value)
            except Exception:
                import logging
                logging.getLogger(__name__).exception("Could not capture final edits")
            finally:
                done.set()
        threading.Thread(target=capture, daemon=True).start()
        if done.wait(4):
            self.snapshots.update(result)
        else:
            # Periodic autosave has already persisted earlier edits; never wait forever
            # for an unresponsive renderer on the Windows closing path.
            import logging
            logging.getLogger(__name__).warning("Final snapshot timed out on close")
        with self.lock:
            self.allowed = True
        self.window.destroy()


def store_data_directory(legacy):
    """Use the packaged application's LocalState and copy previous projects once."""
    import ctypes
    from ctypes import wintypes
    length = wintypes.UINT(0)
    get_family = ctypes.windll.kernel32.GetCurrentPackageFamilyName
    if get_family(ctypes.byref(length), None) != 122:
        raise RuntimeError("No se pudo identificar el paquete de Microsoft Store")
    family = ctypes.create_unicode_buffer(length.value)
    if get_family(ctypes.byref(length), family) != 0:
        raise RuntimeError("No se pudo identificar el paquete de Microsoft Store")
    target = Path(os.environ["LOCALAPPDATA"]) / "Packages" / family.value / "LocalState" / "data"
    return migrate_workspace(legacy, target)


def migrate_workspace(legacy, target):
    """Copy legacy data once; close SQLite handles before Windows directory rename."""
    import shutil
    import sqlite3
    from contextlib import closing
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    import tempfile
    staging = Path(tempfile.mkdtemp(prefix="migration-", dir=target.parent))
    try:
        for name in ("clips", "assets"):
            if (legacy / name).is_dir():
                shutil.copytree(legacy / name, staging / name)
        if (legacy / "workspace.sqlite3").is_file():
            with closing(sqlite3.connect(str(legacy / "workspace.sqlite3"), timeout=10)) as source:
                with closing(sqlite3.connect(str(staging / "workspace.sqlite3"))) as dest:
                    source.backup(dest)
                    dest.commit()
        if (legacy / "onboarding-v1.done").is_file():
            shutil.copy2(legacy / "onboarding-v1.done", staging / "onboarding-v1.done")
        for attempt in range(4):
            try:
                staging.rename(target)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.15 * (attempt + 1))
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return target


class WindowControls:
    def __init__(self):
        self.window = None
        self.fullscreen = False

    def set_fullscreen(self, exit_only=False):
        if exit_only and not self.fullscreen:
            return False
        self.window.toggle_fullscreen()
        self.fullscreen = not self.fullscreen
        return self.fullscreen


def main():
    # Windowed PyInstaller processes have no console streams.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    import uvicorn
    import webview
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    data = Path(os.environ["LOCALAPPDATA"]) / "ClipHunterDesktop" / "data"
    store_edition = (base / "store-edition").is_file()
    alpha_qa = (base / "alpha-qa").is_file()
    if store_edition:
        data = store_data_directory(data.parent / "alpha-qa-empty" if alpha_qa else data)
        os.environ["CLIPHUNTER_STORE"] = "1"
    else:
        os.environ.pop("CLIPHUNTER_STORE", None)
    data.mkdir(parents=True, exist_ok=True)
    import logging
    from logging.handlers import RotatingFileHandler
    try:
        handler = RotatingFileHandler(data / "updates.log", maxBytes=256_000, backupCount=1, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        for name in ("updater", "main", "__main__"):
            logger = logging.getLogger(name)
            logger.addHandler(handler)
            logger.setLevel(logging.WARNING)
    except OSError:
        pass
    os.environ["PATH"] = str(base / "tools") + os.pathsep + os.environ.get("PATH", "")
    os.environ["CLIPHUNTER_DESKTOP"] = "1"
    os.environ["CLIPHUNTER_DATA"] = str(data)
    token = secrets.token_urlsafe(32)
    os.environ["CLIPHUNTER_BOOTSTRAP"] = token
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    os.environ["CLIPHUNTER_HOST"] = f"127.0.0.1:{port}"
    import main as backend
    if alpha_qa:
        backend.updater.VERSION = "0.9.0-alpha.1"
    server = uvicorn.Server(uvicorn.Config(backend.app, log_config=None, access_log=False, timeout_graceful_shutdown=5))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("No se pudo iniciar VeyClip.")
            time.sleep(.05)
        webview.settings["ALLOW_DOWNLOADS"] = True
        controls = WindowControls()
        window = webview.create_window("VeyClip Alpha QA" if alpha_qa else "VeyClip", f"http://127.0.0.1:{port}/desktop-login?token={token}",
                              width=1280, height=850, min_size=(850, 600))
        controls.window = window
        # Expose only the callable, not the native window object graph.
        window.expose(controls.set_fullscreen)
        closing_edits = {}
        closing = CloseCoordinator(window, closing_edits)
        window.events.closing += closing.request
        webview.start(gui="edgechromium", private_mode=True)
    finally:
        server.should_exit = True
        backend.shutdown_media()
        thread.join(7)
        sock.close()
    # After the server drains, commit the newest in-memory snapshots.
    for cid, snapshot in locals().get("closing_edits", {}).items():
        backend.store_edit(cid, backend.Snapshot(snapshot=snapshot))
    if not store_edition and backend.UPDATE_PENDING:
        # Re-check immediately before launching; normal installer UI, no silent installation.
        if not backend.updater.verify_integrity(backend.UPDATE_PENDING, backend.UPDATE_STATE.get("size"), backend.UPDATE_STATE.get("sha256")):
            raise RuntimeError("Integridad de actualización inválida.")
        if backend.updater.signer(backend.UPDATE_PENDING) != backend.updater.current_signer() or not backend.updater.current_signer():
            raise RuntimeError("Firma de actualización inválida.")
        args = [str(backend.UPDATE_PENDING), "/CLOSEAPPLICATIONS"]
        if backend.UPDATE_STATE.get("incremental"):
            args += ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
        subprocess.Popen(args, creationflags=0x08000000)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(exc), "VeyClip — Error", 0x10)
        else:
            raise
