"""Windows desktop entry point. No browser or terminal required."""
import os
import secrets
import socket
import sys
import subprocess
import threading
import time
from pathlib import Path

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
    data.mkdir(parents=True, exist_ok=True)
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
    server = uvicorn.Server(uvicorn.Config(backend.app, log_config=None, access_log=False, timeout_graceful_shutdown=5))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("No se pudo iniciar ClipHunter.")
            time.sleep(.05)
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window("ClipHunter", f"http://127.0.0.1:{port}/desktop-login?token={token}",
                              width=1280, height=850, min_size=(850, 600))
        webview.start(gui="edgechromium", private_mode=True)
    finally:
        server.should_exit = True
        backend.stop_buffer()
        thread.join(7)
        sock.close()
    if backend.UPDATE_PENDING:
        # Re-check immediately before launching; normal installer UI, no silent installation.
        if backend.updater.signer(backend.UPDATE_PENDING) != backend.updater.current_signer() or not backend.updater.current_signer():
            raise RuntimeError("Firma de actualización inválida.")
        subprocess.Popen([str(backend.UPDATE_PENDING), "/CLOSEAPPLICATIONS"], creationflags=0x08000000)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(exc), "ClipHunter — Error", 0x10)
        else:
            raise
