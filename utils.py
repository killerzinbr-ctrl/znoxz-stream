"""Funções auxiliares: logging, nomes de arquivo, tamanhos (zNoXz Stream)."""
import logging
import logging.handlers
import os
import re
import sys
import unicodedata

if getattr(sys, "frozen", False):
    LOG_DIR = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "zNoXz Stream", "logs")
else:
    LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.handlers.RotatingFileHandler(
            os.path.join(LOG_DIR, "app.log"),
            maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("znoxz")


def sanitize_filename(name, max_len=150):
    """Sanitiza nome de arquivo/pasta para Windows."""
    name = unicodedata.normalize("NFKC", str(name))
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        return "video"
    if len(name) > max_len:
        name = name[:max_len].rstrip(" .")
    return name


def human_size(n):
    """Bytes -> texto legível."""
    if not n:
        return "--"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"