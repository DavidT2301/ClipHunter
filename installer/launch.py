"""Start the installed editor on loopback and open it after Uvicorn starts."""
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import webbrowser

HOST, PORT = "127.0.0.1", 8000


def main():
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"Falta {tool} en PATH.")
    # Refuse to open a pre-existing service on the same port.
    with socket.socket() as probe:
        probe.bind((HOST, PORT))
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", HOST, "--port", str(PORT)],
        cwd=Path(__file__).resolve().parent,
    )
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("El servidor termino antes de arrancar.")
            try:
                with socket.create_connection((HOST, PORT), timeout=.2):
                    pass
            except OSError:
                time.sleep(.1)
                continue
            if process.poll() is None:
                webbrowser.open(f"http://{HOST}:{PORT}/")
                break
        else:
            raise RuntimeError("El servidor no respondio a tiempo.")
        print("Usa las credenciales mostradas arriba. Ctrl+C para cerrar ClipHunter.")
        process.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Error: {exc}")
        input("Pulsa Enter para cerrar.")
        sys.exit(1)
