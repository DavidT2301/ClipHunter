"""Per-user Windows installation; no admin privileges or silent dependency installs."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

FILES = ("main.py", "social.py", "requirements.txt", "static/index.html")
LAUNCHER = Path(__file__).with_name("launch.py")


def install(source, target, *, runner=subprocess.run, shortcut=None):
    """Install only into a new directory; leave any earlier installation untouched."""
    source, target = Path(source), Path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Ya existe {target}. No se sobrescribira.")
    for name in FILES:
        if not (source / name).is_file():
            raise FileNotFoundError(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir()  # exclusive: no pre-existing user's files may be removed
    try:
        for name in FILES:
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, dest)
        shutil.copyfile(LAUNCHER, target / "launch.py")
        runner([sys.executable, "-m", "venv", str(target / ".venv")], check=True)
        python = target / ".venv" / "Scripts" / "python.exe"
        runner([str(python), "-m", "pip", "--isolated", "install", "--index-url",
                "https://pypi.org/simple", "-r", str(target / "requirements.txt")], check=True)
        runner([str(python), "-m", "pip", "check"], check=True)
        if shortcut:
            shortcut(target, python)
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise


def make_shortcut(target, python):
    # Use environment values rather than interpolating paths into PowerShell code.
    env = dict(os.environ, CH_INSTALL_DIR=str(target), CH_PYTHON=str(python))
    script = """
$ErrorActionPreference = 'Stop'
$folder = [Environment]::GetFolderPath('Programs')
$path = Join-Path $folder 'ClipHunter.lnk'
if (Test-Path -LiteralPath $path) { throw 'A ClipHunter shortcut already exists' }
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($path)
$s.TargetPath = $env:CH_PYTHON
$s.Arguments = '"' + (Join-Path $env:CH_INSTALL_DIR 'launch.py') + '"'
$s.WorkingDirectory = $env:CH_INSTALL_DIR
$s.Description = 'ClipHunter local video editor'
$s.Save()
"""
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   env=env, check=True)


def main():
    if os.name != "nt" or sys.version_info < (3, 10):
        raise RuntimeError("Se requiere Windows y Python 3.10 o posterior.")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"Falta {tool}. Instala FFmpeg y agregalo al PATH.")
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise RuntimeError("LOCALAPPDATA no esta disponible.")
    target = Path(base) / "ClipHunter"
    print(f"Destino: {target}")
    print("Se creara un entorno virtual y se descargaran dependencias desde PyPI.")
    print("No requiere administrador. No se cambiara una instalacion existente.")
    if input("Continuar? [s/N]: ").strip().lower() != "s":
        return
    install(Path(__file__).resolve().parent.parent, target, shortcut=make_shortcut)
    print("Instalacion completa. Busca ClipHunter en el menu Inicio.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
