#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
       MEGA-DOWNLOADER: Motor Soberano Universal de Descarga, Conversión
                   y Extracción de Medios para NotebookLM
===============================================================================
Gobernanza: Supreme Directive v8.5, meta-script & CoHaLo Engineering
Versión: 1.0.0
Características Principales:
1. Multi-Provider Ingestion: Mega.nz (megatools / API), Sync.com (AES streaming),
   Google Drive y Enlaces Directos HTTP / HLS.
2. FUSE Shield & Localstorage Staging: Descargas y cómputo masivo 100% en NVMe local
   (/var/www/localstorage/mega_downloads/), previniendo bloqueos de I/O en Google Drive.
3. NotebookLM Speech Standard: Transcodificación M4A con -movflags +faststart,
   24k mono AAC (-c:a aac -b:a 24k -ac 1) y duración exacta validada vía ffprobe.
4. Smart Archive Unpacking: Descompresión de archivos multipart (.part1.rar),
   .rar, .zip y .7z con purga inmediata de binarios para conservar espacio.
5. Three Execution Modes:
   - Modo 1 (--url): Descarga y procesamiento directo de enlace individual.
   - Modo 2 (--scan / --manifest): Escaneo de recibos y procesamiento de cola en lote.
   - Modo 3 (--reprocess): Saneamiento local de cursos existentes (remuxing AAC a M4A,
     transcodificación de videos/mp3 pesados y organización en NOTEBOOKLM_AUDIOS/).
===============================================================================
"""

import os
import sys
import errno
import fcntl
import shutil
import re
import json
import base64
import time
import argparse
import subprocess
import zipfile
import urllib.request
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

# Gobernanza CoHaLo: Cero generación de bytecode en filesystem o Google Drive
sys.dont_write_bytecode = True

VERSION = "1.3.0"

# Rutas Canónicas del Ecosistema
DEFAULT_STAGING_BASE = "/var/www/localstorage/mega_downloads"
DEFAULT_GDRIVE_BASE = "/var/www/baiosfera/CURSOS"
DEFAULT_PLATZI_DEST = "/var/www/onedrive/PLATZI"
DEFAULT_PLATZI_COOKIES = "/var/www/onedrive/PLATZI/cookies.json"
DEFAULT_RECEIPTS_DIR = "/var/www/baiosfera/CURSOS/CA/3. CUA/txt-mega"
DEFAULT_MANIFEST_PATH = os.path.join(DEFAULT_STAGING_BASE, "mega_links_manifest.json")

# Extensiones Reconocidas
MEDIA_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".ts", ".m4v",
    ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus"
}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".ts", ".m4v"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus"}
DOC_EXTENSIONS = {
    ".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".epub",
    ".zip", ".rar", ".7z", ".srt", ".vtt"
}
ARCHIVE_EXTENSIONS = {".rar", ".zip", ".7z", ".tar", ".gz"}

# ANSI Colors
CYAN = "\033[1;36m"
GREEN = "\033[1;32m"
YELLOW = "\033[1;33m"
RED = "\033[1;31m"
BOLD = "\033[1m"
RESET = "\033[0m"


def log(msg: str, level: str = "INFO"):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prefix = {
        "INFO": f"{GREEN}[{ts}]{RESET}",
        "WARN": f"{YELLOW}[{ts}] ⚠️{RESET}",
        "ERROR": f"{RED}[{ts}] ❌{RESET}",
        "ACTION": f"{CYAN}[{ts}] 🚀{RESET}",
        "AUDIO": f"{CYAN}[{ts}] 🎧{RESET}",
    }.get(level, f"[{ts}]")
    print(f"{prefix} {msg}", flush=True)


_TRANSIENT_FUSE_ERRNOS = {errno.EIO, errno.EAGAIN, errno.ETIMEDOUT, errno.ENOENT}


def safe_makedirs(path: str, retries: int = 5, delay: float = 1.5) -> None:
    """Crea directorios de forma resiliente ante EIO transitorio en montajes FUSE (OneDrive/rclone)."""
    if not path:
        return
    for attempt in range(1, retries + 1):
        try:
            os.makedirs(path, exist_ok=True)
            return
        except OSError as exc:
            if exc.errno not in _TRANSIENT_FUSE_ERRNOS or attempt == retries:
                raise
            wait_s = delay * attempt
            log(f"FUSE/VFS EIO al crear '{path}' (intento {attempt}/{retries}), reintentando en {wait_s:.1f}s...", "WARN")
            time.sleep(wait_s)


def safe_write_file(path: str, data: Any, binary: bool = False, retries: int = 5, delay: float = 1.5) -> None:
    """Escribe un archivo de forma resiliente ante EIO transitorio en montajes FUSE."""
    parent = os.path.dirname(path)
    if parent:
        safe_makedirs(parent, retries=retries, delay=delay)
    mode = "wb" if binary else "w"
    kwargs: Dict[str, Any] = {} if binary else {"encoding": "utf-8"}
    for attempt in range(1, retries + 1):
        try:
            with open(path, mode, **kwargs) as f:
                f.write(data)
            return
        except OSError as exc:
            if exc.errno not in _TRANSIENT_FUSE_ERRNOS or attempt == retries:
                raise
            wait_s = delay * attempt
            log(f"FUSE/VFS EIO al escribir '{path}' (intento {attempt}/{retries}), reintentando en {wait_s:.1f}s...", "WARN")
            time.sleep(wait_s)


def safe_copy2(src: str, dst: str, retries: int = 5, delay: float = 1.5) -> None:
    """Copia un archivo de forma resiliente ante EIO transitorio en montajes FUSE."""
    parent = os.path.dirname(dst)
    if parent:
        safe_makedirs(parent, retries=retries, delay=delay)
    for attempt in range(1, retries + 1):
        try:
            shutil.copy2(src, dst)
            return
        except OSError as exc:
            if exc.errno not in _TRANSIENT_FUSE_ERRNOS or attempt == retries:
                raise
            wait_s = delay * attempt
            log(f"FUSE/VFS EIO al copiar a '{dst}' (intento {attempt}/{retries}), reintentando en {wait_s:.1f}s...", "WARN")
            time.sleep(wait_s)


# =============================================================================
# 1. NORMALIZER & SANITIZER (Nomenclatura Jerárquica y Saneamiento)
# =============================================================================

class Sanitizer:
    GARBAGE_SUB_PATTERNS = [
        re.compile(r'[\.\-]subt[ií]tulos?\.txt$', re.IGNORECASE),
        re.compile(r'\.mp4\-subt.*\.txt$', re.IGNORECASE),
        re.compile(r'\_subt[ií]tulos?\.txt$', re.IGNORECASE),
        re.compile(r'\.vtt$', re.IGNORECASE),
    ]

    NOBLE_DOC_NAMES = {
        "readme.txt", "notas.txt", "resumen.txt", "temario.txt",
        "info.txt", "reporte.txt", "license.txt", "instrucciones.txt"
    }

    @staticmethod
    def is_garbage_transcript(filename: str, filepath: Optional[str] = None) -> bool:
        """
        Determina si un archivo es un volcado crudo de subtítulos o WebVTT corrupto.
        Protege estrictamente documentos nobles (README, temarios, notas, .pdf, .docx, .xlsx).
        """
        fn = filename.lower()
        if fn in Sanitizer.NOBLE_DOC_NAMES:
            return False

        # 1. Detección por patrón de nombre de archivo
        for pat in Sanitizer.GARBAGE_SUB_PATTERNS:
            if pat.search(filename):
                return True

        # 2. Detección por inspección de cabecera si es .txt o .srt < 200KB
        if filepath and os.path.exists(filepath) and fn.endswith((".txt", ".srt")):
            try:
                sz = os.path.getsize(filepath)
                if 0 < sz < 200 * 1024:
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                        header = f.read(512)
                        if "WEBVTT" in header:
                            return True
                        if re.search(r'<\d{2}:\d{2}:\d{2}\.\d{3}>', header):
                            return True
            except Exception:
                pass
        return False

    @staticmethod
    def clean_webvtt_text(raw_text: str) -> str:
        """
        Filtro higiénico para limpiar volcados WebVTT si se requiriera rescatar el texto.
        Elimina timestamps <00:00:13.519>, tags de karaoke <c>...</c>, cabeceras WebVTT y deduplica frases.
        """
        t = raw_text
        t = re.sub(r'^WEBVTT.*?\n\n', '', t, flags=re.DOTALL | re.IGNORECASE)
        t = re.sub(r'^(Kind|Language):.*?\n', '', t, flags=re.MULTILINE | re.IGNORECASE)
        t = re.sub(r'\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}.*?\n', '', t)
        t = re.sub(r'<\d{2}:\d{2}:\d{2}\.\d{3}>', '', t)
        t = re.sub(r'</?[a-zA-Z][^>]*>', '', t)
        lines = [line.strip() for line in t.splitlines() if line.strip()]
        deduped = []
        prev = ""
        for line in lines:
            if line != prev:
                deduped.append(line)
                prev = line
        return "\n".join(deduped)

    @staticmethod
    def purge_garbage_transcripts(target_dir: str, dry_run: bool = False) -> Tuple[int, int]:
        """
        Escanea y purga físicamente todos los volcados *-subtítulos.txt y WebVTT corruptos en un árbol.
        Preserva intactos todos los PDFs, DOCX, XLSX y audios M4A.
        Retorna (archivos_eliminados, bytes_liberados).
        """
        if not os.path.exists(target_dir):
            return 0, 0

        purged_count = 0
        bytes_freed = 0

        for root, _, files in os.walk(target_dir):
            for f in files:
                fpath = os.path.join(root, f)
                if Sanitizer.is_garbage_transcript(f, fpath):
                    try:
                        sz = os.path.getsize(fpath)
                    except Exception:
                        sz = 0
                    if not dry_run:
                        try:
                            os.remove(fpath)
                            purged_count += 1
                            bytes_freed += sz
                        except Exception as ex:
                            log(f"No se pudo eliminar {f}: {ex}", "WARN")
                    else:
                        purged_count += 1
                        bytes_freed += sz
        return purged_count, bytes_freed


class Normalizer:
    @staticmethod
    def sanitize_slug(text: str) -> str:
        """Convierte texto en un slug seguro para filesystem (sin espacios ni caracteres raros)."""
        t = re.sub(r'[\s\-\,]+', '_', text)
        t = re.sub(r'[^\w\d_\.]', '', t)
        t = re.sub(r'_+', '_', t).strip('_')
        return t

    @staticmethod
    def clean_title(text: str) -> str:
        """Limpia etiquetas de resolución, codecs, bitrates y ruidos típicos."""
        t = text
        # Eliminar extensiones
        t = re.sub(r'\.[a-zA-Z0-9]{2,4}$', '', t)
        # Quitar resoluciones (1366x652, 1080p, 4k, etc.)
        t = re.sub(r'\b\d+x\d+\b', '', t, flags=re.I)
        t = re.sub(r'\b\d+[kK]\b', '', t)
        t = re.sub(r'\b(1080p|720p|480p|360p|2160p|4k|x264|h264|hevc|webrip|bluray)\b', '', t, flags=re.I)
        # Quitar prefijos numéricos redundantes si se va a re-etiquetar
        t = re.sub(r'^\d+[\.\-\_\s]+', '', t)
        return Normalizer.sanitize_slug(t)

    @staticmethod
    def format_audio_name(parent_folder: str, filename: str, idx: int) -> str:
        """
        Formatea el nombre final de la lección para NotebookLM:
        MODULO-{MM:02d}_CLASE-{CC:02d}_{clean_title}.m4a
        """
        clean_fn = Normalizer.clean_title(filename)

        # Detectar número de módulo del directorio padre
        mod_num = 1
        m_parent = re.search(r'(?:modulo|m[oó]dulo|mod|chapter|capitulo|cap[ií]tulo|seccion|secci[oó]n|d[ií]a|day)[\s\-_]*(\d+)', parent_folder, re.I)
        if m_parent:
            try:
                mod_num = int(m_parent.group(1))
            except ValueError:
                pass
        else:
            # Buscar número líder en la carpeta (ej: "04 Capitulo 2")
            m_lead = re.match(r'^(\d+)[\.\s\-_]', parent_folder)
            if m_lead:
                try:
                    mod_num = int(m_lead.group(1))
                except ValueError:
                    pass

        # Detectar número de clase del archivo
        cls_num = idx
        m_file = re.search(r'(?:clase|class|leccion|lecci[oó]n|lesson|video|capitulo|cap[ií]tulo|d[ií]a|day)[\s\-_]*(\d+)', filename, re.I)
        if m_file:
            try:
                cls_num = int(m_file.group(1))
            except ValueError:
                pass
        else:
            m_num = re.match(r'^(\d+)[\.\s\-_]', filename)
            if m_num:
                try:
                    cls_num = int(m_num.group(1))
                except ValueError:
                    pass

        return f"MODULO-{mod_num:02d}_CLASE-{cls_num:02d}_{clean_fn}.m4a"


# =============================================================================
# 2. TRANSCODER (FFmpeg Speech Engine & Atomic Faststart Remuxer)
# =============================================================================

class Transcoder:
    @staticmethod
    def get_duration(file_path: str) -> float:
        """Obtiene la duración exacta en segundos vía ffprobe."""
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            file_path
        ]
        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
            val = float(res.stdout.strip())
            return val
        except Exception:
            return 0.0

    @staticmethod
    def extract_m4a_speech(input_path: str, output_path: str) -> bool:
        """
        Transcodifica cualquier video o audio a M4A Speech (24k mono AAC + faststart).
        Garantiza compatibilidad absoluta con NotebookLM y reproductores web de Google Drive.
        """
        safe_makedirs(os.path.dirname(output_path))
        tmp_output = output_path + ".tmp.m4a"

        cmd = [
            "nice", "-n", "19", "ionice", "-c", "3",
            "ffmpeg", "-y", "-threads", "2",
            "-i", input_path,
            "-vn",
            "-c:a", "aac",
            "-b:a", "24k",
            "-ac", "1",
            "-movflags", "+faststart",
            tmp_output
        ]

        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=600)
            if os.path.exists(tmp_output) and os.path.getsize(tmp_output) > 1024:
                dur = Transcoder.get_duration(tmp_output)
                if dur > 1.0:
                    shutil.move(tmp_output, output_path)
                    return True
            if os.path.exists(tmp_output):
                os.remove(tmp_output)
            return False
        except Exception as e:
            if os.path.exists(tmp_output):
                os.remove(tmp_output)
            log(f"Error transcodificando {os.path.basename(input_path)}: {e}", "ERROR")
            return False

    @staticmethod
    def remux_aac_to_m4a(input_path: str, output_path: str) -> bool:
        """
        Remuxing ultrarrápido (-c copy) para audios AAC que carecen de cabecera moov o duración.
        Tarda <0.2s por archivo y repara la barra de adelantado/retroceso instantáneamente.
        """
        safe_makedirs(os.path.dirname(output_path))
        tmp_output = output_path + ".tmp.m4a"

        cmd = [
            "nice", "-n", "19", "ionice", "-c", "3",
            "ffmpeg", "-y", "-threads", "2",
            "-i", input_path,
            "-c", "copy",
            "-movflags", "+faststart",
            tmp_output
        ]

        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=300)
            if os.path.exists(tmp_output) and os.path.getsize(tmp_output) > 1024:
                dur = Transcoder.get_duration(tmp_output)
                if dur > 1.0:
                    shutil.move(tmp_output, output_path)
                    return True
            if os.path.exists(tmp_output):
                os.remove(tmp_output)
            return False
        except Exception:
            if os.path.exists(tmp_output):
                os.remove(tmp_output)
            # Fallback a transcodificación completa si falla el remuxing directo
            return Transcoder.extract_m4a_speech(input_path, output_path)


# =============================================================================
# 3. ARCHIVE EXTRACTOR (Smart Multi-part Unpacker)
# =============================================================================

class ArchiveExtractor:
    @staticmethod
    def is_secondary_part(filepath: str) -> bool:
        """Determina si un archivo es una parte secundaria (.part2.rar, .z01, etc.)."""
        fn = os.path.basename(filepath).lower()
        if re.search(r'\.part0*[2-9]\d*\.rar$', fn):
            return True
        if re.search(r'\.part[1-9]\d+\.rar$', fn):
            return True
        if re.search(r'\.z0[1-9]$', fn):
            return True
        return False

    @staticmethod
    def unpack_all(directory: str) -> bool:
        """
        Descomprime recursivamente archivos .rar, .zip y .7z en el directorio NVMe.
        Elimina los comprimidos tras extraerlos exitosamente para evitar saturar el disco.
        """
        unpacked_any = False
        for root, _, files in os.walk(directory):
            for f in sorted(files):
                ext = os.path.splitext(f)[1].lower()
                full_path = os.path.join(root, f)

                if ext not in ARCHIVE_EXTENSIONS:
                    continue

                if ArchiveExtractor.is_secondary_part(full_path):
                    continue

                log(f"Desempaquetando archivo comprimido: {f}", "ACTION")
                extract_target = os.path.join(root, os.path.splitext(f)[0])
                safe_makedirs(extract_target)

                success = False
                try:
                    if ext == ".rar":
                        cmd = ["unrar", "x", "-inul", "-y", full_path, extract_target]
                        subprocess.run(cmd, check=True)
                        success = True
                    elif ext == ".zip":
                        cmd = ["unzip", "-o", "-q", full_path, "-d", extract_target]
                        subprocess.run(cmd, check=True)
                        success = True
                    elif ext in [".7z", ".tar", ".gz"]:
                        cmd = ["7z", "x", "-y", f"-o{extract_target}", full_path]
                        subprocess.run(cmd, check=True)
                        success = True
                except Exception as ex:
                    log(f"Fallo al extraer {f}: {ex}", "WARN")

                if success:
                    unpacked_any = True
                    # Purga preventiva del archivo comprimido para liberar NVMe
                    try:
                        os.remove(full_path)
                    except Exception:
                        pass

        return unpacked_any


# =============================================================================
# 4. PROVIDER DRIVERS (Mega, Sync.com, HTTP)
# =============================================================================

class ProviderDriver:
    @staticmethod
    def detect_provider(url: str) -> str:
        u = url.lower()
        if "mega.nz" in u or "mega.co.nz" in u:
            return "mega"
        elif "platzi.com" in u:
            return "platzi"
        elif "sync.com" in u:
            return "sync"
        elif "drive.google.com" in u:
            return "gdrive"
        return "direct"

    @staticmethod
    def download_mega(url: str, target_dir: str) -> bool:
        """Descarga una carpeta o archivo público de Mega vía megatools dl en NVMe."""
        safe_makedirs(target_dir)

        if "#P!" in url:
            log("Enlace de Mega protegido con contraseña (#P!). Saltando descarga desatendida.", "WARN")
            return False

        cmd = [
            "megatools", "dl",
            "--no-ask-password",
            "--path", target_dir,
            url
        ]

        log(f"Iniciando descarga de Mega vía megatools dl...", "ACTION")
        try:
            subprocess.run(cmd, check=True)
            return True
        except subprocess.CalledProcessError as e:
            log(f"Error en megatools dl: {e}", "ERROR")
            return False

    @staticmethod
    def download_direct(url: str, target_dir: str, filename: Optional[str] = None) -> bool:
        """Descarga de archivos HTTP/HTTPS directos."""
        safe_makedirs(target_dir)
        if not filename:
            filename = os.path.basename(urllib.parse.urlparse(url).path) or "download.bin"

        dest_file = os.path.join(target_dir, filename)
        log(f"Descargando archivo HTTP directo a {dest_file}...", "ACTION")

        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (SovereignMediaEngine/1.0)'})
            with urllib.request.urlopen(req) as response, open(dest_file, 'wb') as out_file:
                shutil.copyfileobj(response, out_file)
            return True
        except Exception as e:
            log(f"Error descargando {url}: {e}", "ERROR")
            return False


class MegaSequentialDriver:
    """Descarga quirúrgica ítem por ítem vía megatools --choose-files con corte limpio ante cuota 403."""

    _ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
    _TREE_DIR_RE = re.compile(r"^([|+\s`-]*)(?:\d+\.\s+)?([^/]+)/$")
    _TREE_FILE_RE = re.compile(r"^([|+\s`-]*?)(\d+)\.\s+(.*?)\s+\(([^)]+)\)$")

    @staticmethod
    def is_quota_exceeded_line(line: str) -> bool:
        """Detecta errores de cuota agotada (403 / Over Quota) en salida de megatools."""
        low = line.lower()
        return "403" in low or "over quota" in low

    @classmethod
    def parse_choose_files_tree(cls, raw_output: str) -> List[Dict[str, Any]]:
        """Parsea el árbol numerado de megatools --choose-files en una lista ordenada de ítems."""
        items: List[Dict[str, Any]] = []
        folder_stack: List[Tuple[int, str]] = []
        class_counters: Dict[str, int] = {}

        for raw_line in raw_output.splitlines():
            clean = cls._ANSI_RE.sub("", raw_line).rstrip()
            if not clean:
                continue

            m_dir = cls._TREE_DIR_RE.match(clean)
            if m_dir:
                depth = len(m_dir.group(1))
                dir_name = m_dir.group(2).strip()
                while folder_stack and folder_stack[-1][0] >= depth:
                    folder_stack.pop()
                folder_stack.append((depth, dir_name))
                continue

            m_file = cls._TREE_FILE_RE.match(clean)
            if not m_file:
                continue

            depth = len(m_file.group(1))
            idx = int(m_file.group(2))
            filename = m_file.group(3).strip()
            size_label = m_file.group(4).strip()

            while folder_stack and folder_stack[-1][0] >= depth:
                folder_stack.pop()

            parent_folder = folder_stack[-1][1] if folder_stack else "Modulo 01"
            if Sanitizer.is_garbage_transcript(filename):
                continue

            ext = os.path.splitext(filename)[1].lower()
            if ext in MEDIA_EXTENSIONS:
                kind = "media"
                class_counters[parent_folder] = class_counters.get(parent_folder, 0) + 1
                cls_num = class_counters[parent_folder]
            elif ext in ARCHIVE_EXTENSIONS:
                kind = "archive"
                cls_num = 0
            elif ext in DOC_EXTENSIONS:
                kind = "doc"
                cls_num = 0
            else:
                continue

            items.append({
                "idx": idx,
                "filename": filename,
                "size": size_label,
                "parent_folder": parent_folder,
                "kind": kind,
                "cls_num": cls_num,
                "ext": ext,
            })

        return items

    @classmethod
    def list_choose_files_tree(cls, url: str, timeout_sec: int = 120) -> str:
        """Obtiene el árbol numerado de una carpeta Mega sin descargar archivos."""
        if "#P!" in url:
            log("Enlace de Mega protegido con contraseña (#P!).", "ERROR")
            return ""

        cmd = ["megatools", "dl", "--choose-files", "--no-ask-password", url]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        lines: List[str] = []
        deadline = time.monotonic() + timeout_sec
        assert proc.stdout is not None and proc.stdin is not None

        for line in iter(proc.stdout.readline, ""):
            lines.append(line)
            if "Enter numbers" in line:
                try:
                    proc.stdin.write("\n")
                    proc.stdin.flush()
                except Exception:
                    pass
                break
            if time.monotonic() > deadline:
                proc.kill()
                break

        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        return "".join(lines)

    @classmethod
    def download_single_item(cls, url: str, item_idx: int, target_dir: str) -> str:
        """Descarga exactamente un índice vía megatools --choose-files."""
        shutil.rmtree(target_dir, ignore_errors=True)
        safe_makedirs(target_dir)

        cmd = ["megatools", "dl", "--choose-files", "--no-ask-password", "--path", target_dir, url]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None and proc.stdin is not None

        prompted = False
        quota_exceeded = False

        for line in iter(proc.stdout.readline, ""):
            if not prompted and "Enter numbers" in line:
                proc.stdin.write(f"{item_idx}\n")
                proc.stdin.flush()
                prompted = True
                continue
            if cls.is_quota_exceeded_line(line):
                log(f"Cuota de MEGA agotada (403 Over Quota) en índice {item_idx}.", "WARN")
                quota_exceeded = True
                proc.kill()
                break

        proc.wait()
        if quota_exceeded:
            return "QUOTA_EXCEEDED"

        has_files = any(files for _, _, files in os.walk(target_dir))
        return "OK" if proc.returncode == 0 and has_files else "ERROR"

    @classmethod
    def process_sequential(cls, url: str, gdrive_dest: str, title: str, flat: bool = False) -> int:
        """Descarga, transcodifica y promueve ítem por ítem con skip idempotente y purga inmediata."""
        log(f"Listando árbol remoto de '{title}' para descarga secuencial...", "ACTION")
        raw_tree = cls.list_choose_files_tree(url)
        items = cls.parse_choose_files_tree(raw_tree)
        if not items:
            log("No se detectaron ítems descargables en la carpeta Mega.", "ERROR")
            return 1

        audios_dest = gdrive_dest if flat else os.path.join(gdrive_dest, "NOTEBOOKLM_AUDIOS")
        docs_dest = gdrive_dest if flat else os.path.join(gdrive_dest, "DOCS")
        safe_makedirs(audios_dest)
        safe_makedirs(docs_dest)

        staging_root = os.path.join(DEFAULT_STAGING_BASE, ".staging", f"seq_{Normalizer.sanitize_slug(title)}")
        converted_audios = 0
        preserved_docs = 0

        for pos, item in enumerate(items, start=1):
            kind = item["kind"]
            filename = item["filename"]
            ext = item["ext"]

            if kind == "doc":
                out_name = f"DOC_{Normalizer.clean_title(filename)}{ext}"
                out_path = os.path.join(docs_dest, out_name)
                if os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
                    preserved_docs += 1
                    continue
            elif kind == "media":
                out_name = Normalizer.format_audio_name(item["parent_folder"], filename, item["cls_num"])
                out_path = os.path.join(audios_dest, out_name)
                if os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
                    converted_audios += 1
                    continue
            else:
                out_name = filename
                out_path = ""

            log(f"[{pos}/{len(items)}] Descargando índice {item['idx']}: {filename} ({item['size']})", "ACTION")
            item_staging = os.path.join(staging_root, f"item_{item['idx']}")
            status = cls.download_single_item(url, item["idx"], item_staging)

            if status == "QUOTA_EXCEEDED":
                shutil.rmtree(staging_root, ignore_errors=True)
                log(f"Corte preventivo por cuota 403 en [{pos}/{len(items)}]. Re-ejecutá el mismo comando para reanudar.", "WARN")
                return 42
            if status != "OK":
                shutil.rmtree(item_staging, ignore_errors=True)
                log(f"Error descargando índice {item['idx']} ({filename}).", "ERROR")
                continue

            if kind == "archive":
                res = CourseProcessor(title, item_staging, gdrive_dest, flat=flat).process()
                converted_audios += res.get("audios", 0)
                preserved_docs += res.get("docs", 0)
                continue

            downloaded = [os.path.join(r, f) for r, _, fs in os.walk(item_staging) for f in fs]
            if downloaded:
                src_file = downloaded[0]
                if kind == "doc":
                    safe_copy2(src_file, out_path)
                    preserved_docs += 1
                    log(f"Documento promovido: {out_name}", "INFO")
                elif kind == "media":
                    ok = Transcoder.remux_aac_to_m4a(src_file, out_path) if ext == ".aac" else Transcoder.extract_m4a_speech(src_file, out_path)
                    if ok:
                        converted_audios += 1
                        log(f"Audio promovido: {out_name}", "AUDIO")

            shutil.rmtree(item_staging, ignore_errors=True)

        shutil.rmtree(staging_root, ignore_errors=True)
        report_path = os.path.join(gdrive_dest, "README_REPORTE.txt")
        report_txt = (
            f"REPORTE DE PROCESAMIENTO - MEGA-DOWNLOADER v{VERSION}\n"
            f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Curso: {title}\n"
            f"Total Audios M4A Generados: {converted_audios}\n"
            f"Total Documentos Preservados: {preserved_docs}\n"
            "Estándar: M4A 24k mono AAC + faststart\n"
        )
        safe_write_file(report_path, report_txt)

        log(f"✅ Descarga secuencial de '{title}' completada: {converted_audios} audios, {preserved_docs} docs.", "INFO")
        if not flat and converted_audios > 0:
            try:
                AudioMerger.merge_course_audios(gdrive_dest)
            except Exception as ex:
                log(f"Aviso consolidando audios NotebookLM: {ex}", "WARN")
        return 0


class AudioMerger:
    """Consolida audios M4A individuales de un curso en 1 (o N) fuentes seguras para NotebookLM Free (<=180MB, <=16h)."""

    DEFAULT_MAX_MB = 180
    DEFAULT_MAX_HOURS = 16.0
    WORDS_PER_SEC_EST = 3.0  # ~180 palabras/min conservador; 16h ≈ 172k palabras (<< 500k límite NotebookLM)

    @staticmethod
    def _fmt_hms(seconds: float) -> str:
        s = max(0, int(round(seconds)))
        h, rem = divmod(s, 3600)
        m, sec = divmod(rem, 60)
        return f"{h:02d}:{m:02d}:{sec:02d}"

    @staticmethod
    def _safe_course_prefix(course_dir: str) -> str:
        raw = os.path.basename(os.path.abspath(course_dir)) or "Curso"
        cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", raw)
        cleaned = re.sub(r'\s+', " ", cleaned).strip(" .")
        return cleaned[:70].rstrip(" .") or "Curso"

    @classmethod
    def merge_course_audios(
        cls,
        course_dir: str,
        max_mb: int = DEFAULT_MAX_MB,
        max_hours: float = DEFAULT_MAX_HOURS,
        force: bool = False,
    ) -> Dict[str, Any]:
        import tempfile

        audios_dir = os.path.join(course_dir, "NOTEBOOKLM_AUDIOS")
        if not os.path.isdir(audios_dir):
            return {"parts": 0, "files": 0, "skipped": True}

        m4as = sorted(
            os.path.join(audios_dir, f)
            for f in os.listdir(audios_dir)
            if f.lower().endswith(".m4a")
            and not f.lower().endswith(".tmp.m4a")
            and not f.startswith("00_CURSO_COMPLETO")
            and os.path.isfile(os.path.join(audios_dir, f))
            and os.path.getsize(os.path.join(audios_dir, f)) > 1024
        )
        if not m4as:
            return {"parts": 0, "files": 0, "skipped": True}

        total_bytes = sum(os.path.getsize(p) for p in m4as)
        out_dir = os.path.join(course_dir, "NOTEBOOKLM_COMPLETO")
        manifest_path = os.path.join(out_dir, ".merge_manifest.json")

        if not force and os.path.isfile(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as mf:
                    prev = json.load(mf)
                prev_parts = prev.get("parts") or []
                if (
                    prev.get("source_count") == len(m4as)
                    and prev.get("total_bytes") == total_bytes
                    and prev_parts
                    and all(os.path.isfile(os.path.join(out_dir, p)) and os.path.getsize(os.path.join(out_dir, p)) > 1024 for p in prev_parts)
                ):
                    return {"parts": len(prev_parts), "files": len(m4as), "skipped": True}
            except Exception:
                pass

        max_bytes = max_mb * 1024 * 1024
        max_seconds = max_hours * 3600.0

        entries: List[Tuple[str, int, float]] = []
        for p in m4as:
            sz = os.path.getsize(p)
            dur = Transcoder.get_duration(p)
            if dur <= 0:
                dur = sz / 3000.0  # ~24 kbps fallback
            entries.append((p, sz, dur))

        parts: List[List[Tuple[str, int, float]]] = []
        cur: List[Tuple[str, int, float]] = []
        cur_bytes = 0
        cur_secs = 0.0
        for item in entries:
            _, sz, dur = item
            if cur and (cur_bytes + sz > max_bytes or cur_secs + dur > max_seconds):
                parts.append(cur)
                cur = []
                cur_bytes = 0
                cur_secs = 0.0
            cur.append(item)
            cur_bytes += sz
            cur_secs += dur
        if cur:
            parts.append(cur)

        safe_makedirs(out_dir)
        prefix = cls._safe_course_prefix(course_dir)
        generated_parts: List[str] = []
        index_lines = [
            f"NOTEBOOKLM AUDIO CONSOLIDADO - {os.path.basename(os.path.abspath(course_dir))}",
            f"Límites seguros por fuente: <= {max_mb} MB | <= {max_hours:.1f} h (~{int(max_hours * 3600 * cls.WORDS_PER_SEC_EST):,} palabras máx.)",
            f"Total clases consolidadas: {len(entries)} | Partes generadas: {len(parts)}",
            "",
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            for p_idx, chunk in enumerate(parts, start=1):
                if len(parts) == 1:
                    part_name = f"{prefix}_COMPLETO.m4a"
                else:
                    part_name = f"{prefix}_COMPLETO_Parte_{p_idx:02d}_de_{len(parts):02d}.m4a"

                list_path = os.path.join(tmp_dir, f"concat_{p_idx}.txt")
                with open(list_path, "w", encoding="utf-8") as lf:
                    for fp, _, _ in chunk:
                        esc = fp.replace("'", "'\\''")
                        lf.write(f"file '{esc}'\n")

                tmp_out = os.path.join(tmp_dir, f"out_{p_idx}.m4a")
                cmd_copy = [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", list_path,
                    "-c", "copy", "-movflags", "+faststart", tmp_out,
                ]
                ok = False
                try:
                    res = subprocess.run(cmd_copy, capture_output=True, text=True, timeout=300)
                    if res.returncode == 0 and os.path.isfile(tmp_out) and os.path.getsize(tmp_out) > 1024:
                        ok = True
                except Exception:
                    pass

                if not ok:
                    cmd_re = [
                        "nice", "-n", "19", "ionice", "-c", "3",
                        "ffmpeg", "-y", "-loglevel", "error", "-threads", "2",
                        "-f", "concat", "-safe", "0", "-i", list_path,
                        "-c:a", "aac", "-b:a", "24k", "-ac", "1", "-movflags", "+faststart", tmp_out,
                    ]
                    subprocess.run(cmd_re, capture_output=True, text=True, check=True, timeout=600)

                final_part = os.path.join(out_dir, part_name)
                safe_copy2(tmp_out, final_part)
                generated_parts.append(part_name)

                part_mb = os.path.getsize(final_part) / (1024 * 1024)
                part_secs = sum(d for _, _, d in chunk)
                est_words = int(part_secs * cls.WORDS_PER_SEC_EST)
                index_lines.append(f"=== {part_name} ({part_mb:.1f} MB | {cls._fmt_hms(part_secs)} | ~{est_words:,} palabras est.) ===")
                offset = 0.0
                for fp, _, d in chunk:
                    index_lines.append(f"  [{cls._fmt_hms(offset)}] {os.path.basename(fp)}")
                    offset += d
                index_lines.append("")

        safe_write_file(os.path.join(out_dir, "INDICE_TIMESTAMPS.txt"), "\n".join(index_lines))
        safe_write_file(
            manifest_path,
            json.dumps(
                {
                    "source_count": len(m4as),
                    "total_bytes": total_bytes,
                    "parts": generated_parts,
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        log(f"🧩 Consolidado NotebookLM: {len(entries)} clases -> {len(generated_parts)} fuente(s) en {out_dir}", "AUDIO")
        return {"parts": len(generated_parts), "files": len(entries), "skipped": False}

    @classmethod
    def merge_tree(
        cls,
        root_dir: str,
        max_mb: int = DEFAULT_MAX_MB,
        max_hours: float = DEFAULT_MAX_HOURS,
        force: bool = False,
    ) -> Dict[str, Any]:
        if not os.path.isdir(root_dir):
            raise FileNotFoundError(f"Directorio no encontrado: {root_dir}")
        courses_merged = 0
        courses_skipped = 0
        total_parts = 0
        for root, dirs, _ in os.walk(root_dir):
            if os.path.basename(root) == "NOTEBOOKLM_AUDIOS":
                course_dir = os.path.dirname(root)
                try:
                    res = cls.merge_course_audios(course_dir, max_mb=max_mb, max_hours=max_hours, force=force)
                    if res.get("skipped"):
                        courses_skipped += 1
                    else:
                        courses_merged += 1
                        total_parts += res.get("parts", 0)
                except Exception as ex:
                    log(f"Error consolidando '{course_dir}': {ex}", "WARN")
                dirs[:] = []
        log(
            f"✅ Consolidación masiva completada: {courses_merged} cursos consolidados ({total_parts} fuentes), "
            f"{courses_skipped} ya actualizados/omitidos.",
            "INFO",
        )
        return {"merged": courses_merged, "skipped": courses_skipped, "parts": total_parts}


class PlatziDriver:
    """
    Driver soberano para Platzi.com (Escuela -> Ruta -> Curso -> Clase).
    Usa cookies.json (EditThisCookie), selecciona la mínima resolución HLS (.m3u8),
    usa /var/www/localstorage solo como staging efímero por clase y promueve
    VIDEOS/ + NOTEBOOKLM_AUDIOS/ ordenados a OneDrive (/var/www/onedrive/PLATZI).
    """

    USER_AGENT = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    HEADERS_HTTP = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        "Referer": "https://platzi.com/",
        "Origin": "https://platzi.com",
    }

    def __init__(
        self,
        cookies_path: str = DEFAULT_PLATZI_COOKIES,
        dest_base: str = DEFAULT_PLATZI_DEST,
        staging_base: str = "/tmp/platzi_staging",
        keep_videos: bool = True,
        limit_courses: Optional[int] = None,
        max_height: Optional[int] = None,
        index_path: str = "/var/www/localstorage/platzi_index.json",
        catalog_only: bool = False,
        recheck: bool = False,
        sub_lang: Optional[str] = None,
    ):
        import requests
        self.cookies_path = cookies_path
        self.dest_base = dest_base
        self.cursos_dir = os.path.join(dest_base, "CURSOS")
        self.staging_base = staging_base
        self.keep_videos = keep_videos
        self.limit_courses = limit_courses
        self.max_height = max_height
        self.index_path = index_path
        self.catalog_only = catalog_only
        self.recheck = recheck
        self.sub_lang = (sub_lang or "").strip().lower() or None
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS_HTTP)
        self._load_cookies()

    def _load_cookies(self):
        if not os.path.exists(self.cookies_path):
            raise FileNotFoundError(f"cookies.json no encontrado en: {self.cookies_path}")
        with open(self.cookies_path, "r", encoding="utf-8") as f:
            cookies_list = json.load(f)
        for c in cookies_list:
            self.session.cookies.set(
                c["name"],
                c["value"],
                domain=c.get("domain", ".platzi.com"),
                path=c.get("path", "/"),
            )

    @staticmethod
    def _decode_rsc(html: str) -> str:
        pushes = re.findall(r'\.rsc\.push\("((?:[^"\\]|\\.)*)"\)', html)
        chunks = []
        for p in pushes:
            try:
                chunks.append(json.loads(f'"{p}"'))
            except Exception:
                pass
        return "".join(chunks)

    @staticmethod
    def _slug_to_title(slug: str) -> str:
        return slug.strip("/").split("/")[-1].replace("-", " ").title()

    @staticmethod
    def _safe_folder(name: str, max_len: int = 90) -> str:
        cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name)
        cleaned = re.sub(r'\s+', " ", cleaned).strip(" .")
        return cleaned[:max_len].rstrip(" .") or "Sin_Titulo"

    @staticmethod
    def _safe_resource_filename(base_prefix: str, raw_name: str, max_total_len: int = 210) -> str:
        """Sanitiza el nombre de un recurso preservando intacta su extensión y evitando nombres inválidos en OneDrive."""
        stem, ext = os.path.splitext((raw_name or "").strip())
        ext_clean = re.sub(r'[^a-zA-Z0-9.]', '', ext)[:16]
        if ext_clean and not ext_clean.startswith("."):
            ext_clean = f".{ext_clean}"
        stem_clean = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", stem)
        stem_clean = re.sub(r'\s+', " ", stem_clean).strip(" .")
        budget = max(16, min(90, max_total_len - len(base_prefix) - 1 - len(ext_clean)))
        stem_clean = stem_clean[:budget].rstrip(" .") or "recurso"
        return f"{base_prefix}_{stem_clean}{ext_clean}"

    def _http_get_with_retry(
        self,
        url: str,
        timeout: int = 25,
        max_retries: int = 4,
        use_session: bool = True,
        allow_redirects: bool = True,
    ):
        import requests
        retry_codes = {429, 500, 502, 503, 504}
        req_timeout = (8, timeout)
        if use_session and (time.time() - getattr(self, "_last_429_ts", 0.0)) < 90:
            time.sleep(2.5)
        last_exc: Optional[Exception] = None
        for attempt in range(1, max_retries + 1):
            try:
                if use_session:
                    r = self.session.get(url, timeout=req_timeout, allow_redirects=allow_redirects)
                else:
                    r = requests.get(
                        url,
                        headers={"User-Agent": self.USER_AGENT, "Accept": "*/*"},
                        timeout=req_timeout,
                        allow_redirects=allow_redirects,
                    )
                if r.status_code in retry_codes and attempt < max_retries:
                    ra = r.headers.get("Retry-After", "").strip()
                    if r.status_code == 429:
                        self._last_429_ts = time.time()
                        default_wait = min(120, 15 * (2 ** (attempt - 1)))
                        wait_s = int(ra) if ra.isdigit() else default_wait
                        wait_s = max(5, min(wait_s, 180))
                    else:
                        wait_s = int(ra) if ra.isdigit() else min(60, 4 * attempt)
                        wait_s = max(2, min(wait_s, 60))
                    log(f"HTTP {r.status_code} en {url[:100]}, esperando {wait_s}s (intento {attempt}/{max_retries})...", "WARN")
                    time.sleep(wait_s)
                    continue
                if r.status_code == 429:
                    self._last_429_ts = time.time()
                return r
            except requests.RequestException as exc:
                last_exc = exc
                effective_max = 2 if (not use_session and isinstance(exc, requests.ConnectTimeout)) else max_retries
                if attempt >= effective_max:
                    raise
                wait_s = min(30, 3 * attempt)
                log(f"Error de red ({type(exc).__name__}) en {url[:100]}, reintentando en {wait_s}s (intento {attempt}/{effective_max})...", "WARN")
                time.sleep(wait_s)
        if last_exc is not None:
            raise last_exc
        raise RuntimeError(f"Fallo inesperado descargando {url}")

    def fetch_html(self, url: str, max_retries: int = 5) -> str:
        full = url if url.startswith("http") else f"https://platzi.com{url}"
        r = self._http_get_with_retry(full, timeout=25, max_retries=max_retries, use_session=True, allow_redirects=True)
        r.raise_for_status()
        return r.text

    @staticmethod
    def _normalize_course_url(url: str) -> str:
        parsed = urllib.parse.urlparse(url)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] == "cursos":
            return f"https://platzi.com/cursos/{parts[1]}/"
        return url

    def parse_course(self, course_url: str) -> Dict[str, Any]:
        html = self.fetch_html(course_url)
        joined = self._decode_rsc(html)
        dec = json.JSONDecoder()

        course_id = None
        title = None
        for m_c in re.finditer(r'"course"\s*:\s*\{', joined):
            try:
                c_obj, _ = dec.raw_decode(joined, m_c.end() - 1)
                if isinstance(c_obj, dict) and c_obj.get("course_id") is not None:
                    course_id = str(c_obj["course_id"])
                    if c_obj.get("title"):
                        title = str(c_obj["title"])
                    break
            except Exception:
                continue

        if course_id is None or not title:
            for m_cd in re.finditer(r'"courseData"\s*:\s*\{', joined):
                try:
                    cd_obj, _ = dec.raw_decode(joined, m_cd.end() - 1)
                    if isinstance(cd_obj, dict):
                        if course_id is None and cd_obj.get("id") is not None:
                            course_id = str(cd_obj["id"])
                        if not title and (cd_obj.get("title") or cd_obj.get("name")):
                            title = str(cd_obj.get("title") or cd_obj.get("name"))
                        if course_id is not None and title:
                            break
                except Exception:
                    continue

        if course_id is None:
            m_cid = re.search(r'"course_id"\s*:\s*"?(\d+)"?', joined)
            if m_cid:
                course_id = m_cid.group(1)
        if not title:
            m_cname = re.search(r'"course_name"\s*:\s*"([^"]+)"', joined)
            if m_cname:
                title = m_cname.group(1)
        if not title:
            title = self._slug_to_title(course_url)

        launch_date = ""
        year_month = ""
        m_date = re.search(r'"launch_date":"(\d{4}-\d{2}-\d{2}[^"]*)"', joined)
        if m_date:
            launch_date = m_date.group(1)
            year_month = launch_date[:7]

        modules: Optional[List[Dict[str, Any]]] = None
        for m_syl in re.finditer(r'"syllabusSections"\s*:\s*\{', joined):
            try:
                cand, _ = dec.raw_decode(joined, m_syl.end() - 1)
                if isinstance(cand, dict) and isinstance(cand.get("concepts"), list):
                    modules = cand["concepts"]
                    break
            except Exception:
                continue

        if modules is None:
            for m_con in re.finditer(r'"concepts"\s*:\s*\[', joined):
                try:
                    cand_list, _ = dec.raw_decode(joined, m_con.end() - 1)
                    if isinstance(cand_list, list) and (
                        not cand_list or isinstance(cand_list[0], dict)
                    ):
                        modules = cand_list
                        break
                except Exception:
                    continue

        if modules is None:
            raise RuntimeError(f"No se encontró syllabusSections en {course_url}")
        return {
            "course_id": course_id,
            "title": title,
            "launch_date": launch_date,
            "year_month": year_month,
            "url": course_url,
            "modules": modules,
        }

    def parse_home(self, home_url: str = "https://platzi.com/home/") -> List[str]:
        from bs4 import BeautifulSoup
        html = self.fetch_html(home_url)
        soup = BeautifulSoup(html, "html.parser")
        escuelas: List[str] = []
        for a in soup.find_all("a", href=True):
            h = a["href"].split("?")[0]
            if h.startswith("/escuela/") and h.count("/") == 3 and h not in escuelas:
                escuelas.append(h)
        return escuelas

    def _load_index(self) -> Dict[str, Any]:
        if os.path.exists(self.index_path):
            try:
                with open(self.index_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("courses", {})
                    data.setdefault("catalog", {})
                    return data
            except Exception as ex:
                log(f"Aviso leyendo índice Platzi ({self.index_path}): {ex}", "WARN")
        return {"courses": {}, "catalog": {}}

    def _save_index(self, index_data: Dict[str, Any]) -> None:
        lock_path = f"{self.index_path}.lock"
        tmp_path = f"{self.index_path}.tmp.{os.getpid()}"
        try:
            safe_makedirs(os.path.dirname(self.index_path))
            with open(lock_path, "w", encoding="utf-8") as lf:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
                try:
                    merged: Dict[str, Any] = {"courses": {}, "catalog": {}}
                    if os.path.exists(self.index_path):
                        try:
                            with open(self.index_path, "r", encoding="utf-8") as existing_f:
                                on_disk = json.load(existing_f)
                            if isinstance(on_disk, dict):
                                merged["courses"].update(on_disk.get("courses") or {})
                                merged["catalog"].update(on_disk.get("catalog") or {})
                        except Exception:
                            pass
                    merged["courses"].update(index_data.get("courses") or {})
                    for esc_k, rutas_v in (index_data.get("catalog") or {}).items():
                        if isinstance(rutas_v, dict):
                            merged["catalog"].setdefault(esc_k, {}).update(rutas_v)
                    with open(tmp_path, "w", encoding="utf-8") as f:
                        json.dump(merged, f, ensure_ascii=False, indent=2)
                    os.replace(tmp_path, self.index_path)
                finally:
                    fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
        except Exception as ex:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            log(f"Aviso guardando índice Platzi ({self.index_path}): {ex}", "WARN")

    def _scan_existing_courses(self, index_data: Dict[str, Any]) -> Dict[str, str]:
        """Mapea course_id -> ruta real actual en disco (usa índice primero para evitar os.walk lento en FUSE)."""
        found: Dict[str, str] = {}
        stale = False
        for cid, meta in (index_data.get("courses") or {}).items():
            p = meta.get("path") if isinstance(meta, dict) else None
            if p:
                if os.path.isdir(p):
                    found[str(cid)] = p
                else:
                    stale = True

        if found and not stale and not getattr(self, "recheck", False):
            return found

        if os.path.isdir(self.dest_base):
            skip_dirs = {"VIDEOS", "NOTEBOOKLM_AUDIOS", "DOCS", ".git", "__pycache__"}
            base_depth = self.dest_base.rstrip("/").count("/")
            for root, dirs, files in os.walk(self.dest_base):
                dirs[:] = [d for d in dirs if d not in skip_dirs]
                if ".platzi_course.json" in files:
                    meta_path = os.path.join(root, ".platzi_course.json")
                    try:
                        with open(meta_path, "r", encoding="utf-8") as mf:
                            meta = json.load(mf)
                        cid = meta.get("course_id")
                        if cid:
                            found[str(cid)] = root
                            index_data["courses"][str(cid)] = {
                                "path": root,
                                "title": meta.get("title", ""),
                                "launch_date": meta.get("launch_date", ""),
                                "year_month": meta.get("year_month", ""),
                                "url": meta.get("url", ""),
                            }
                    except Exception:
                        pass
                    dirs[:] = []
                    continue
                if root.rstrip("/").count("/") - base_depth >= 4:
                    dirs[:] = []
        return found

    def _resolve_course_dest(
        self,
        info: Dict[str, Any],
        existing_courses: Dict[str, str],
        parent_dir: Optional[str] = None,
    ) -> str:
        cid = str(info.get("course_id") or "")
        if cid and cid in existing_courses and os.path.isdir(existing_courses[cid]):
            return existing_courses[cid]
        base = parent_dir or os.path.join(self.dest_base, "_CURSOS_SUELTOS")
        ym = info.get("year_month") or ""
        prefix = f"{ym}_" if ym else ""
        folder_name = f"{prefix}{self._safe_folder(info['title'])}"
        return os.path.join(base, folder_name)

    def _write_duplicate_pointer(self, parent_dir: str, info: Dict[str, Any], existing_path: str) -> None:
        if os.path.abspath(os.path.dirname(existing_path)) == os.path.abspath(parent_dir):
            return
        ym = info.get("year_month") or ""
        prefix = f"{ym}_" if ym else ""
        ptr_name = f"[EN_OTRA_RUTA] {prefix}{self._safe_folder(info['title'])}.txt"
        rel_target = os.path.relpath(existing_path, self.dest_base)
        try:
            ptr_body = (
                f"Curso: {info.get('title', '')}\n"
                f"Course ID: {info.get('course_id', '')}\n"
                f"URL: {info.get('url', '')}\n"
                f"Ubicación física en OneDrive: {rel_target}\n"
            )
            safe_write_file(os.path.join(parent_dir, ptr_name), ptr_body)
        except Exception as ex:
            log(f"Aviso escribiendo puntero en {parent_dir}: {ex}", "WARN")

    def _write_course_meta(self, course_dest: str, info: Dict[str, Any], index_data: Dict[str, Any]) -> None:
        meta = {
            "course_id": str(info.get("course_id") or ""),
            "title": info.get("title", ""),
            "launch_date": info.get("launch_date", ""),
            "year_month": info.get("year_month", ""),
            "url": info.get("url", ""),
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        try:
            safe_write_file(os.path.join(course_dest, ".platzi_course.json"), json.dumps(meta, ensure_ascii=False, indent=2))
        except Exception as ex:
            log(f"Aviso escribiendo .platzi_course.json en {course_dest}: {ex}", "WARN")

        if meta["course_id"]:
            index_data["courses"][meta["course_id"]] = {
                "path": course_dest,
                "title": meta["title"],
                "launch_date": meta["launch_date"],
                "year_month": meta["year_month"],
                "url": meta["url"],
            }
            self._save_index(index_data)

    def _render_catalog_md(self, index_data: Dict[str, Any], filename: str = "CATALOGO_PLATZI.md", include_unlisted: bool = True) -> None:
        catalog = index_data.get("catalog") or {}
        courses_map = index_data.get("courses") or {}
        if not catalog and not courses_map:
            return
        lines = [
            "# Catálogo Platzi (Biblioteca Deduplicada)",
            "",
            f"Actualizado: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
        ]
        in_catalog_cids: set = set()
        for esc_name, rutas in catalog.items():
            lines.append(f"## {esc_name}")
            lines.append("")
            for ruta_name, cids in rutas.items():
                lines.append(f"### {ruta_name}")
                for cid in cids:
                    in_catalog_cids.add(str(cid))
                    cm = courses_map.get(str(cid)) or {}
                    ym = cm.get("year_month") or "????-??"
                    title = cm.get("title") or f"Curso {cid}"
                    rel = os.path.relpath(cm["path"], self.dest_base) if cm.get("path") else "(pendiente)"
                    lines.append(f"- `[{ym}]` **{title}** (`id:{cid}`) → `{rel}`")
                lines.append("")

        unlisted = [
            (str(cid), cm)
            for cid, cm in courses_map.items()
            if str(cid) not in in_catalog_cids and isinstance(cm, dict) and cm.get("path")
        ] if include_unlisted else []
        if unlisted:
            unlisted.sort(key=lambda x: (x[1].get("year_month") or "0000-00", x[1].get("title") or ""), reverse=True)
            lines.append("## Cursos Sueltos (Fuera de Escuelas/Rutas)")
            lines.append("")
            for cid, cm in unlisted:
                ym = cm.get("year_month") or "????-??"
                title = cm.get("title") or f"Curso {cid}"
                rel = os.path.relpath(cm["path"], self.dest_base)
                lines.append(f"- `[{ym}]` **{title}** (`id:{cid}`) → `{rel}`")
            lines.append("")
        try:
            safe_write_file(os.path.join(self.dest_base, filename), "\n".join(lines))
        except Exception as ex:
            log(f"Aviso escribiendo {filename}: {ex}", "WARN")

    @staticmethod
    def _extract_ruta_courses_meta(joined: str) -> Dict[str, Dict[str, str]]:
        """Extrae {path_url: {course_id, title, url, launch_date, year_month}} directo del RSC de /ruta/."""
        meta_map: Dict[str, Dict[str, str]] = {}
        pat = re.compile(
            r'"id":(\d+),"title":"([^"]+)","url":"(/cursos/[^"]+/)"[^}]{0,450}?"launch_date":"(\d{4}-\d{2}-\d{2}[^"]*)"'
        )
        for cid, title, c_path, ldate in pat.findall(joined):
            norm_p = c_path.rstrip("/")
            meta_map[norm_p] = {
                "course_id": cid,
                "title": title,
                "url": c_path,
                "launch_date": ldate,
                "year_month": ldate[:7],
            }
        return meta_map

    def parse_ruta_with_meta(self, ruta_url: str) -> Tuple[str, List[str], Dict[str, Dict[str, str]]]:
        from bs4 import BeautifulSoup
        html = self.fetch_html(ruta_url)
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        title = h1.get_text(" ", strip=True) if h1 else self._slug_to_title(ruta_url)
        courses: List[str] = []
        for a in soup.find_all("a", href=True):
            h = a["href"].split("?")[0]
            if h.startswith("/cursos/") and h.count("/") == 3 and h not in courses:
                courses.append(h)
        joined = self._decode_rsc(html)
        meta_map = self._extract_ruta_courses_meta(joined)
        if not courses:
            for cid, c_title, slug in re.findall(r'\{"id":(\d+),"title":"([^"]+)","slug":"([^"]+)"', joined):
                c_url = f"/cursos/{slug}/"
                if c_url not in courses:
                    courses.append(c_url)
                meta_map.setdefault(
                    c_url.rstrip("/"),
                    {
                        "course_id": cid,
                        "title": c_title,
                        "url": c_url,
                        "launch_date": "",
                        "year_month": "",
                    },
                )
        return title, courses, meta_map

    def parse_ruta(self, ruta_url: str) -> Tuple[str, List[str]]:
        title, courses, _ = self.parse_ruta_with_meta(ruta_url)
        return title, courses

    def parse_escuela(self, escuela_url: str) -> Tuple[str, List[str]]:
        from bs4 import BeautifulSoup
        html = self.fetch_html(escuela_url)
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        title = h1.get_text(" ", strip=True) if h1 else self._slug_to_title(escuela_url)
        if "/english-academy" in escuela_url:
            title = "English Academy"
        rutas: List[str] = []
        for a in soup.find_all("a", href=True):
            h = a["href"].split("?")[0]
            if h.startswith("/ruta/") and h.count("/") == 3 and h not in rutas:
                rutas.append(h)
        if not rutas:
            joined = self._decode_rsc(html)
            for r_path in re.findall(r'"url":"(/ruta/[^"]+/)"', joined):
                if r_path.count("/") == 3 and r_path not in rutas:
                    rutas.append(r_path)
        return title, rutas

    @staticmethod
    def _matches_sub_lang(lang_val: str, name_val: str, target_lang: str) -> bool:
        t = target_lang.strip().lower()
        lv = (lang_val or "").strip().lower()
        nv = (name_val or "").strip().lower()
        if not t:
            return False
        if lv == t or lv.startswith(f"{t}-") or lv.startswith(f"{t}_"):
            return True
        if t == "es":
            if lv in {"spa", "esl"} or any(w in nv for w in ("español", "espanol", "spanish")):
                return True
        elif t == "en":
            if lv in {"eng"} or "english" in nv or "inglés" in nv or "ingles" in nv:
                return True
        return False

    @classmethod
    def _parse_subtitle_from_master(cls, lines: List[str], base_url: str, target_lang: str) -> Optional[str]:
        if not target_lang:
            return None
        for ln in lines:
            if not ln.startswith("#EXT-X-MEDIA:") or "TYPE=SUBTITLES" not in ln:
                continue
            lang_m = re.search(r'LANGUAGE="([^"]*)"', ln)
            name_m = re.search(r'NAME="([^"]*)"', ln)
            uri_m = re.search(r'URI="([^"]+)"', ln)
            if not uri_m:
                continue
            if cls._matches_sub_lang(
                lang_m.group(1) if lang_m else "",
                name_m.group(1) if name_m else "",
                target_lang,
            ):
                return urllib.parse.urljoin(base_url, uri_m.group(1))
        return None

    @classmethod
    def _parse_subtitle_from_query(cls, master_m3u8_url: str, target_lang: str) -> Optional[str]:
        if not target_lang or "?" not in master_m3u8_url:
            return None
        try:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(master_m3u8_url).query)
            raw_b64 = (qs.get("subtitles") or [None])[0]
            if not raw_b64:
                return None
            padded = raw_b64 + "=" * (-len(raw_b64) % 4)
            try:
                decoded = base64.b64decode(padded).decode("utf-8", errors="ignore")
            except Exception:
                decoded = base64.urlsafe_b64decode(padded).decode("utf-8", errors="ignore")
            data = json.loads(decoded)
            items = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
            for item in items:
                if not isinstance(item, dict):
                    continue
                lang_v = str(item.get("lang") or item.get("language") or item.get("code") or item.get("srclang") or "")
                name_v = str(item.get("label") or item.get("name") or "")
                src_v = item.get("src") or item.get("url") or item.get("file") or item.get("uri")
                if src_v and cls._matches_sub_lang(lang_v, name_v, target_lang):
                    return urllib.parse.urljoin(master_m3u8_url, str(src_v))
        except Exception:
            return None
        return None

    def _select_hls_tracks(self, master_m3u8_url: str, sub_lang: Optional[str] = "es") -> Tuple[str, Optional[str]]:
        sub_from_query = self._parse_subtitle_from_query(master_m3u8_url, sub_lang) if sub_lang else None
        r = self._http_get_with_retry(master_m3u8_url, timeout=20, max_retries=4, use_session=True)
        if r.status_code >= 400 and "?" in master_m3u8_url:
            clean_url = master_m3u8_url.split("?", 1)[0]
            log(f"Master m3u8 devolvió HTTP {r.status_code} con query params, reintentando sin query: {clean_url}", "WARN")
            r = self._http_get_with_retry(clean_url, timeout=20, max_retries=4, use_session=True)
        r.raise_for_status()
        lines = [ln.strip() for ln in r.text.splitlines() if ln.strip()]
        sub_url = (
            self._parse_subtitle_from_master(lines, getattr(r, "url", None) or master_m3u8_url, sub_lang)
            if sub_lang else None
        ) or sub_from_query
        variants: List[Tuple[int, int, str]] = []
        for i, ln in enumerate(lines):
            if ln.startswith("#EXT-X-STREAM-INF:") and i + 1 < len(lines):
                bw_m = re.search(r'BANDWIDTH=(\d+)', ln)
                res_m = re.search(r'RESOLUTION=(\d+)x(\d+)', ln)
                bw = int(bw_m.group(1)) if bw_m else 9_999_999
                height = int(res_m.group(2)) if res_m else 9999
                stream_url = urllib.parse.urljoin(master_m3u8_url, lines[i + 1])
                variants.append((height, bw, stream_url))
        if not variants:
            return master_m3u8_url, sub_url
        variants.sort(key=lambda x: (x[0], x[1]))
        height, bw, chosen = variants[0]
        log(f"Resolución mínima seleccionada: {height}p ({bw // 1000} kbps)", "INFO")
        return chosen, sub_url

    def _select_lowest_hls_variant(self, master_m3u8_url: str) -> str:
        chosen, _ = self._select_hls_tracks(master_m3u8_url, sub_lang=None)
        return chosen

    def _extract_lesson_resources(self, html: str, joined: str) -> Tuple[List[str], List[str]]:
        """Extrae bloques Markdown de lectura/guía y URLs de archivos adjuntos de la clase."""
        md_blocks: List[str] = []
        seen_prefixes = set()
        for m in re.finditer(r'([0-9a-f]+):T([0-9a-f]+),', joined):
            length = int(m.group(2), 16)
            if length < 120:
                continue
            body = joined[m.end():m.end() + length]
            if body.lstrip().startswith('{"@context"'):
                continue
            prefix = body[:120]
            if prefix in seen_prefixes:
                continue
            seen_prefixes.add(prefix)
            cleaned = body.replace("&#x20;", " ").replace("\\_", "_").strip()
            if cleaned:
                md_blocks.append(cleaned)

        file_exts = r'(?:pdf|docx?|xlsx?|pptx?|csv|zip|rar|7z|md|txt|ipynb|py|json|sql)'
        searchable = re.sub(r'\\+_', '_', joined + "\n" + html)
        raw_urls = re.findall(
            r'https://static\.platzi\.com/media/(?:public/)?uploads/[^\s"\'<>\\)\]]+',
            searchable,
        )
        raw_urls += re.findall(
            rf'https?://[^\s"\'<>\\)\]]+\.{file_exts}(?:\?[^\s"\'<>\\)\]]*)?',
            "\n".join(md_blocks),
            flags=re.IGNORECASE,
        )
        files: List[str] = []
        for u in raw_urls:
            u_clean = u.rstrip(".,;:")
            u_low = u_clean.lower()
            # Evitar thumbnails/avatars genéricos del UI de Platzi
            if any(skip in u_low for skip in ("thumbnail", "default_thumb", "call_simulator", "/avatars/", "icon_", "/badges/", "/certificates/")):
                continue
            if u_clean not in files:
                files.append(u_clean)
        return md_blocks, files

    def _fetch_api_resources(
        self, course_id: Optional[str], material_id: Optional[Any]
    ) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        """Consulta las APIs oficiales de Platzi para archivos adjuntos, links y recursos visuales."""
        files_out: List[Dict[str, str]] = []
        links_out: List[Dict[str, str]] = []
        if not course_id or not material_id:
            return files_out, links_out

        try:
            r = self._http_get_with_retry(
                f"https://api.platzi.com/materials/v1/{material_id}/course/{course_id}/links-files/",
                timeout=15,
                max_retries=4,
                use_session=True,
            )
            if r.status_code == 200:
                data = r.json().get("data") or {}
                for f in data.get("files") or []:
                    u = f.get("archive") or f.get("url")
                    if u:
                        files_out.append({"name": f.get("name") or "", "url": u})
                for lk in data.get("links") or []:
                    u = lk.get("archive") or lk.get("url") or lk.get("link")
                    if u:
                        links_out.append({"name": lk.get("name") or lk.get("title") or u, "url": u})
        except Exception as ex:
            log(f"Aviso consultando links-files API ({material_id}): {ex}", "WARN")

        try:
            rv = self._http_get_with_retry(
                f"https://api.platzi.com/courses/v1/materials/{material_id}/visual-resources/",
                timeout=15,
                max_retries=4,
                use_session=True,
            )
            if rv.status_code == 200:
                for vr in rv.json().get("data") or []:
                    u = vr.get("signed_url") or vr.get("url")
                    if u:
                        files_out.append({"name": vr.get("title") or "", "url": u})
        except Exception as ex:
            log(f"Aviso consultando visual-resources API ({material_id}): {ex}", "WARN")

        return files_out, links_out

    @staticmethod
    def _infer_ext_from_response(headers: Dict[str, Any]) -> str:
        cd = str(headers.get("Content-Disposition") or headers.get("content-disposition") or "")
        m_cd = re.search(r'filename\*?=(?:UTF-8\'\')?["\']?([^"\';\r\n]+)', cd, re.IGNORECASE)
        if m_cd:
            ext_cd = os.path.splitext(urllib.parse.unquote(m_cd.group(1).strip()))[1]
            if ext_cd:
                return ext_cd
        ct = str(headers.get("Content-Type") or headers.get("content-type") or "").split(";")[0].strip().lower()
        return {
            "application/pdf": ".pdf",
            "application/zip": ".zip",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
            "text/plain": ".txt",
            "text/csv": ".csv",
            "image/png": ".png",
            "image/jpeg": ".jpg",
        }.get(ct, "")

    def _download_resource_file(self, f_url: str, preferred_name: str, base_prefix: str, docs_dest: str) -> bool:
        parsed = urllib.parse.urlparse(f_url)
        url_path = parsed.path
        url_base = urllib.parse.unquote(os.path.basename(url_path))
        url_ext = os.path.splitext(url_base)[1]

        raw_name = preferred_name.strip() if preferred_name.strip() else url_base
        if not raw_name:
            return False
        if url_ext and not os.path.splitext(raw_name)[1]:
            raw_name = f"{raw_name}{url_ext}"

        out_name = self._safe_resource_filename(base_prefix, raw_name)
        out_file = os.path.join(docs_dest, out_name)
        if os.path.exists(out_file) and os.path.getsize(out_file) > 0:
            return True

        dead_urls = getattr(self, "_dead_urls", None)
        if dead_urls is None:
            self._dead_urls = set()
            dead_urls = self._dead_urls
        dead_hosts = getattr(self, "_dead_hosts", None)
        if dead_hosts is None:
            self._dead_hosts = set()
            dead_hosts = self._dead_hosts

        netloc_low = parsed.netloc.lower()
        if f_url in dead_urls or netloc_low in dead_hosts:
            raise RuntimeError(f"Omitido (URL/host caído previamente en esta corrida): {f_url}")

        is_platzi = netloc_low.endswith("platzi.com")
        try:
            r = self._http_get_with_retry(f_url, timeout=30, max_retries=4, use_session=is_platzi)
        except Exception as exc:
            if "ConnectTimeout" in type(exc).__name__ and not is_platzi and netloc_low:
                dead_hosts.add(netloc_low)
            raise
        if r.status_code != 200 or not r.content:
            if r.status_code in (403, 404, 410):
                dead_urls.add(f_url)
            raise RuntimeError(f"HTTP {r.status_code} descargando recurso {f_url}")
        if r.content.lstrip().startswith(b"<?xml") and b"AccessDenied" in r.content[:400]:
            dead_urls.add(f_url)
            raise RuntimeError(f"S3 AccessDenied en recurso {f_url}")

        if not os.path.splitext(out_name)[1]:
            inferred_ext = self._infer_ext_from_response(r.headers)
            if inferred_ext:
                out_name = self._safe_resource_filename(base_prefix, f"{raw_name}{inferred_ext}")
                out_file = os.path.join(docs_dest, out_name)
                if os.path.exists(out_file) and os.path.getsize(out_file) > 0:
                    return True

        ext_low = os.path.splitext(out_file)[1].lower()
        ct_low = str(r.headers.get("Content-Type") or "").lower()
        head = r.content[:1024].lstrip()
        if ext_low == ".pdf" and b"%PDF-" not in head:
            raise RuntimeError(f"Contenido inválido para PDF (Content-Type={ct_low}, sin cabecera %PDF-): {f_url}")
        if ext_low in {".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".rar", ".7z"} and "text/html" in ct_low:
            raise RuntimeError(f"Servidor devolvió HTML en lugar de {ext_low}: {f_url}")

        safe_write_file(out_file, r.content, binary=True)
        return True

    def _save_lesson_resources(
        self,
        lesson_url: str,
        base_name: str,
        docs_dest: str,
        course_id: Optional[str],
        material_id: Optional[Any],
        html: Optional[str],
        joined: Optional[str],
    ) -> int:
        safe_makedirs(docs_dest)
        saved = 0

        api_files, api_links = self._fetch_api_resources(course_id, material_id)
        md_blocks: List[str] = []
        inline_urls: List[str] = []
        if html and joined:
            md_blocks, inline_urls = self._extract_lesson_resources(html, joined)

        all_files: List[Dict[str, str]] = list(api_files)
        known_urls = {f["url"] for f in all_files}
        for u in inline_urls:
            if u not in known_urls:
                all_files.append({"name": "", "url": u})
                known_urls.add(u)

        md_path = os.path.join(docs_dest, f"{base_name}.md")
        if md_blocks and not os.path.exists(md_path):
            md_lines = [f"# {base_name}\n\nFuente: https://platzi.com{lesson_url}\n\n"]
            if all_files or api_links:
                md_lines.append("## Recursos y enlaces adjuntos\n")
                for f in all_files:
                    label = f["name"] or os.path.basename(urllib.parse.urlparse(f["url"]).path)
                    md_lines.append(f"- [{label}]({f['url']})\n")
                for lk in api_links:
                    md_lines.append(f"- [{lk['name']}]({lk['url']})\n")
                md_lines.append("\n---\n\n")
            md_lines.append("\n\n---\n\n".join(md_blocks) + "\n")
            safe_write_file(md_path, "".join(md_lines))
            saved += 1

        for f in all_files:
            try:
                if self._download_resource_file(f["url"], f["name"], base_name, docs_dest):
                    saved += 1
            except Exception as ex:
                log(f"Error descargando recurso ({f['name'] or f['url']}): {ex}", "WARN")

        return saved

    def _extract_lesson_m3u8(self, lesson_url: str, html: Optional[str] = None, joined: Optional[str] = None) -> Optional[str]:
        if html is None:
            html = self.fetch_html(lesson_url)
        if joined is None:
            joined = self._decode_rsc(html)
        m = re.search(r'https://api\.platzi\.com/mdstrm/v1/video/[^\s"\'<>\\\[\]]+', joined)
        if m:
            raw_u = m.group(0)
            # Limpiar artefacto de frontera de chunk RSC concatenado tras '=' (ej. ...V0=b8:[)
            raw_u = re.sub(r'[0-9a-f]+:$', '', raw_u)
            raw_u = re.sub(r'(?<==)[0-9a-f]+$', '', raw_u)
            return raw_u
        m2 = re.search(r'https?://[^\s"\'<>\\\[\]]+\.m3u8[^\s"\'<>\\\[\]]*', html)
        return m2.group(0) if m2 else None

    def _download_hls_to_ts(self, variant_url: str, out_ts: str) -> bool:
        hdrs = f"Referer: https://platzi.com/\r\nOrigin: https://platzi.com\r\nUser-Agent: {self.USER_AGENT}\r\n"
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-rw_timeout", "15000000",
            "-fflags", "+genpts+igndts",
            "-headers", hdrs,
            "-i", variant_url,
            "-c", "copy",
            "-f", "mpegts",
            out_ts,
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired:
            log("ffmpeg HLS->TS excedió timeout (900s)", "WARN")
            return False
        if res.returncode == 0 and os.path.exists(out_ts) and os.path.getsize(out_ts) > 1024:
            return True
        log(f"ffmpeg HLS->TS falló ({res.returncode}): {res.stderr[:200]}", "WARN")
        return False

    def _download_subtitle_vtt(self, sub_url: str, out_vtt: str) -> bool:
        try:
            r = self._http_get_with_retry(sub_url, timeout=20, max_retries=3, use_session=True)
            r.raise_for_status()
            text = r.text
            if text.lstrip().startswith("#EXTM3U"):
                seg_urls = [
                    urllib.parse.urljoin(getattr(r, "url", None) or sub_url, ln.strip())
                    for ln in text.splitlines()
                    if ln.strip() and not ln.strip().startswith("#")
                ]
                if not seg_urls:
                    return False
                parts: List[str] = []
                for idx, su in enumerate(seg_urls):
                    sr = self._http_get_with_retry(su, timeout=20, max_retries=3, use_session=True)
                    sr.raise_for_status()
                    seg_txt = sr.text.lstrip("\ufeff")
                    if idx > 0 and seg_txt.startswith("WEBVTT"):
                        seg_txt = re.sub(r'^WEBVTT[^\n]*\n+', '', seg_txt)
                    parts.append(seg_txt.strip())
                text = "\n\n".join(p for p in parts if p)
                if not text.lstrip().startswith("WEBVTT"):
                    text = "WEBVTT\n\n" + text
            if "-->" not in text:
                return False
            with open(out_vtt, "w", encoding="utf-8") as f:
                f.write(text)
            return os.path.exists(out_vtt) and os.path.getsize(out_vtt) > 16
        except Exception as ex:
            log(f"Aviso descargando subtítulos ({sub_url}): {ex}", "WARN")
            return False

    @staticmethod
    def _convert_vtt_to_srt(in_vtt: str, out_srt: str) -> bool:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", in_vtt, out_srt]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            return res.returncode == 0 and os.path.exists(out_srt) and os.path.getsize(out_srt) > 0
        except Exception:
            return False

    def _remux_ts_to_mp4(
        self,
        in_ts: str,
        out_mp4: str,
        compress_height: Optional[int] = None,
        sub_vtt: Optional[str] = None,
        sub_lang: str = "es",
    ) -> bool:
        use_subs = bool(sub_vtt and os.path.exists(sub_vtt) and os.path.getsize(sub_vtt) > 16)
        iso_lang = {"es": "spa", "en": "eng"}.get((sub_lang or "es").lower(), "spa")
        if compress_height:
            cmd = [
                "nice", "-n", "19", "ionice", "-c", "3",
                "ffmpeg", "-y", "-loglevel", "error", "-threads", "2",
                "-fflags", "+genpts+igndts",
                "-i", in_ts,
            ]
            if use_subs:
                cmd += ["-i", sub_vtt, "-map", "0:v:0", "-map", "0:a:0?", "-map", "1:0"]
            cmd += [
                "-vf", f"scale=-2:'min(ih,{compress_height})'",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                "-c:a", "aac", "-b:a", "64k",
            ]
            if use_subs:
                cmd += ["-c:s", "mov_text", "-metadata:s:s:0", f"language={iso_lang}"]
            cmd += ["-movflags", "+faststart", out_mp4]
        else:
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-fflags", "+genpts+igndts",
                "-i", in_ts,
            ]
            if use_subs:
                cmd += ["-i", sub_vtt, "-map", "0:v:0", "-map", "0:a:0?", "-map", "1:0"]
            cmd += ["-c", "copy", "-bsf:a", "aac_adtstoasc"]
            if use_subs:
                cmd += ["-c:s", "mov_text", "-metadata:s:s:0", f"language={iso_lang}"]
            cmd += ["-movflags", "+faststart", out_mp4]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            log("ffmpeg TS->MP4 excedió timeout (600s)", "WARN")
            return False
        if res.returncode != 0 and use_subs:
            log(f"ffmpeg remux con subtítulos falló ({res.stderr[:160]}), reintentando sin subtítulos...", "WARN")
            return self._remux_ts_to_mp4(in_ts, out_mp4, compress_height=compress_height, sub_vtt=None)
        if res.returncode == 0 and os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 1024:
            if Transcoder.get_duration(out_mp4) > 0:
                return True
            log("ffmpeg remux generó MP4 inválido (duration=0), descartando", "WARN")
            try:
                os.remove(out_mp4)
            except Exception:
                pass
            return False
        log(f"ffmpeg TS->MP4 falló ({res.returncode}): {res.stderr[:200]}", "WARN")
        return False

    @staticmethod
    def _resolve_videos_module_dir(videos_dest: str, m_idx: int, mod_title: str, total_modules: int) -> str:
        if total_modules > 1:
            return os.path.join(videos_dest, f"{m_idx:02d}_{mod_title}")
        return videos_dest

    def download_course(
        self,
        course_url: str,
        course_dest: str,
        info: Optional[Dict[str, Any]] = None,
        index_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if info is None or "modules" not in info:
            info = self.parse_course(course_url)
        course_id = info.get("course_id")
        course_title = info["title"]
        modules = info["modules"]

        videos_dest = os.path.join(course_dest, "VIDEOS")
        audios_dest = os.path.join(course_dest, "NOTEBOOKLM_AUDIOS")
        docs_dest = os.path.join(course_dest, "DOCS")
        if self.keep_videos:
            safe_makedirs(videos_dest)
        safe_makedirs(audios_dest)
        safe_makedirs(docs_dest)
        if index_data is not None:
            self._write_course_meta(course_dest, info, index_data)

        course_slug = Normalizer.sanitize_slug(course_title)
        stage_dir = os.path.join(self.staging_base, f"{course_slug}_{os.getpid()}")
        safe_makedirs(stage_dir)

        log(f"Curso Platzi: '{course_title}' ({len(modules)} módulos) -> {course_dest}", "ACTION")

        ok_videos = 0
        ok_audios = 0
        ok_docs = 0
        skipped = 0

        try:
            total_modules = len(modules)
            for m_idx, mod in enumerate(modules, start=1):
                if not isinstance(mod, dict):
                    continue
                mod_title = self._safe_folder(mod.get("title", f"Modulo_{m_idx}"))
                videos_mod_dest = self._resolve_videos_module_dir(videos_dest, m_idx, mod_title, total_modules)
                mod_materials = mod.get("materials", [])
                if self.keep_videos and any(m.get("material_type", "video") == "video" for m in mod_materials):
                    safe_makedirs(videos_mod_dest)
                for l_idx, mat in enumerate(mod_materials, start=1):
                    mat_type = mat.get("material_type", "video")
                    mat_title = self._safe_folder(mat.get("title", f"Clase_{l_idx}"))
                    mat_url = mat.get("url")
                    if not mat_url:
                        continue

                    base_name = f"{m_idx:02d}_{l_idx:02d}_{mat_title}"
                    final_mp4 = os.path.join(videos_mod_dest, f"{base_name}.mp4")
                    final_m4a = os.path.join(audios_dest, f"{base_name}.m4a")
                    doc_md = os.path.join(docs_dest, f"{base_name}.md")

                    if mat_type != "video":
                        if not self.recheck and os.path.exists(doc_md):
                            skipped += 1
                            continue
                        html_cache = None
                        joined_cache = None
                        if not os.path.exists(doc_md):
                            try:
                                time.sleep(0.35)
                                html_cache = self.fetch_html(mat_url)
                                joined_cache = self._decode_rsc(html_cache)
                            except Exception as ex:
                                log(f"[{m_idx:02d}.{l_idx:02d}] Aviso cargando HTML para recursos: {ex}", "WARN")
                        try:
                            ok_docs += self._save_lesson_resources(
                                mat_url, base_name, docs_dest,
                                course_id, mat.get("id"),
                                html_cache, joined_cache,
                            )
                        except Exception as ex:
                            log(f"[{m_idx:02d}.{l_idx:02d}] Aviso extrayendo recursos: {ex}", "WARN")
                        log(f"[{m_idx:02d}.{l_idx:02d}] Item '{mat_type}' (recursos guardados si aplica): {mat_title}", "INFO")
                        skipped += 1
                        continue

                    video_ready = (not self.keep_videos) or (
                        os.path.exists(final_mp4)
                        and os.path.getsize(final_mp4) > 1024
                        and Transcoder.get_duration(final_mp4) > 0
                    )
                    audio_ready = os.path.exists(final_m4a) and os.path.getsize(final_m4a) > 1024
                    if video_ready and audio_ready and not self.recheck:
                        log(f"[{m_idx:02d}.{l_idx:02d}] Ya existe: {base_name}", "INFO")
                        ok_videos += 1 if self.keep_videos else 0
                        ok_audios += 1
                        continue

                    html_cache = None
                    joined_cache = None
                    html_rate_limited = False
                    if (not os.path.exists(doc_md)) or (self.recheck and (not video_ready or not audio_ready)):
                        try:
                            time.sleep(0.35)
                            html_cache = self.fetch_html(mat_url)
                            joined_cache = self._decode_rsc(html_cache)
                        except Exception as ex:
                            if "429" in str(ex):
                                html_rate_limited = True
                            log(f"[{m_idx:02d}.{l_idx:02d}] Aviso cargando HTML para recursos: {ex}", "WARN")

                    try:
                        ok_docs += self._save_lesson_resources(
                            mat_url, base_name, docs_dest,
                            course_id, mat.get("id"),
                            html_cache, joined_cache,
                        )
                    except Exception as ex:
                        log(f"[{m_idx:02d}.{l_idx:02d}] Aviso extrayendo recursos: {ex}", "WARN")

                    if video_ready and audio_ready:
                        log(f"[{m_idx:02d}.{l_idx:02d}] Ya existe: {base_name}", "INFO")
                        ok_videos += 1 if self.keep_videos else 0
                        ok_audios += 1
                        continue

                    if self.keep_videos and video_ready and not audio_ready:
                        tmp_m4a = os.path.join(stage_dir, f"{base_name}.m4a")
                        if Transcoder.extract_m4a_speech(final_mp4, tmp_m4a):
                            safe_copy2(tmp_m4a, final_m4a)
                            os.remove(tmp_m4a)
                            ok_videos += 1
                            ok_audios += 1
                            continue

                    if html_rate_limited and html_cache is None:
                        log(f"[{m_idx:02d}.{l_idx:02d}] Saltando m3u8 tras HTTP 429 previo en HTML ({mat_title})", "WARN")
                        skipped += 1
                        continue

                    try:
                        master_m3u8 = self._extract_lesson_m3u8(mat_url, html=html_cache, joined=joined_cache)
                        if not master_m3u8:
                            log(f"[{m_idx:02d}.{l_idx:02d}] Sin stream m3u8: {mat_title}", "WARN")
                            skipped += 1
                            continue
                        low_m3u8, sub_url = self._select_hls_tracks(master_m3u8, sub_lang=self.sub_lang)
                    except Exception as ex:
                        log(f"[{m_idx:02d}.{l_idx:02d}] Error obteniendo stream m3u8 ({mat_title}): {ex}", "WARN")
                        skipped += 1
                        continue
                    tmp_ts = os.path.join(stage_dir, f"{base_name}.ts")
                    tmp_mp4 = os.path.join(stage_dir, f"{base_name}.mp4")
                    tmp_m4a = os.path.join(stage_dir, f"{base_name}.m4a")
                    tmp_vtt = os.path.join(stage_dir, f"{base_name}.{self.sub_lang or 'es'}.vtt")
                    tmp_srt = os.path.join(stage_dir, f"{base_name}.{self.sub_lang or 'es'}.srt")

                    if not self._download_hls_to_ts(low_m3u8, tmp_ts):
                        skipped += 1
                        continue

                    has_sub = False
                    if self.keep_videos and self.sub_lang and sub_url:
                        has_sub = self._download_subtitle_vtt(sub_url, tmp_vtt)
                        if has_sub:
                            log(f"[{m_idx:02d}.{l_idx:02d}] Subtítulos ({self.sub_lang}) descargados: {base_name}", "INFO")

                    # Extraer audio NotebookLM directo del .ts (inmune a broken MP4 headers)
                    if Transcoder.extract_m4a_speech(tmp_ts, tmp_m4a):
                        safe_copy2(tmp_m4a, final_m4a)
                        ok_audios += 1
                    else:
                        log(f"[{m_idx:02d}.{l_idx:02d}] Falló audio M4A: {base_name}", "WARN")

                    if self.keep_videos and self._remux_ts_to_mp4(
                        tmp_ts,
                        tmp_mp4,
                        compress_height=self.max_height,
                        sub_vtt=tmp_vtt if has_sub else None,
                        sub_lang=self.sub_lang or "es",
                    ):
                        safe_copy2(tmp_mp4, final_mp4)
                        ok_videos += 1
                        if has_sub and self._convert_vtt_to_srt(tmp_vtt, tmp_srt):
                            final_srt = os.path.join(videos_mod_dest, f"{base_name}.{self.sub_lang}.srt")
                            safe_copy2(tmp_srt, final_srt)

                    # Purga inmediata en localstorage para no acumular disco ni créditos Zerops
                    for tmpf in (tmp_ts, tmp_mp4, tmp_m4a, tmp_vtt, tmp_srt):
                        if os.path.exists(tmpf):
                            try:
                                os.remove(tmpf)
                            except Exception:
                                pass
        finally:
            shutil.rmtree(stage_dir, ignore_errors=True)

        report_path = os.path.join(course_dest, "README_REPORTE.txt")
        try:
            report_body = (
                f"REPORTE PLATZI - MEGA-DOWNLOADER v{VERSION}\n"
                f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"Curso: {course_title}\n"
                f"URL: {course_url}\n"
                f"Videos min-res (.mp4): {ok_videos}\n"
                f"Audios NotebookLM (.m4a 24k mono): {ok_audios}\n"
                f"Documentos/Recursos (DOCS/): {ok_docs}\n"
                f"Saltados/No-video: {skipped}\n"
            )
            safe_write_file(report_path, report_body)
        except Exception:
            pass

        log(f"✅ Curso '{course_title}': {ok_videos} videos min-res, {ok_audios} audios NotebookLM, {ok_docs} docs/recursos.", "INFO")
        if ok_audios > 0:
            try:
                AudioMerger.merge_course_audios(course_dest)
            except Exception as ex:
                log(f"Aviso consolidando audios NotebookLM ({course_title}): {ex}", "WARN")
        return {"title": course_title, "videos": ok_videos, "audios": ok_audios, "docs": ok_docs, "skipped": skipped}

    def run(self, url: str) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        path = urllib.parse.urlparse(url).path
        is_english_academy = path.rstrip("/") == "/english-academy"
        if is_english_academy:
            self.index_path = os.path.join(os.path.dirname(self.index_path), "platzi_english_index.json")
        index_data = self._load_index()
        existing_courses = self._scan_existing_courses(index_data)
        seen_in_run: set = set()

        url_to_cid: Dict[str, str] = {}
        for cid_k, cm in (index_data.get("courses") or {}).items():
            if isinstance(cm, dict) and cm.get("url"):
                u_path = urllib.parse.urlparse(cm["url"]).path.rstrip("/")
                if u_path:
                    url_to_cid[u_path] = str(cid_k)

        def _is_course_completed(course_dir: str) -> bool:
            return (
                not self.recheck
                and bool(course_dir)
                and os.path.isfile(os.path.join(course_dir, "README_REPORTE.txt"))
            )

        def _index_course_meta(c_url: str, embedded_meta: Optional[Dict[str, str]] = None) -> Tuple[str, Optional[Dict[str, Any]]]:
            norm_u = urllib.parse.urlparse(c_url).path.rstrip("/")
            if embedded_meta:
                cid_emb = str(embedded_meta.get("course_id") or "")
                cm_cached = (index_data.get("courses") or {}).get(cid_emb) or {}
                if self.catalog_only and cm_cached.get("year_month"):
                    c_info = dict(embedded_meta)
                    c_info["year_month"] = cm_cached["year_month"]
                    c_info["launch_date"] = cm_cached.get("launch_date", "")
                    return cid_emb, c_info
                if (embedded_meta.get("year_month") and self.catalog_only) or (cid_emb and cid_emb in existing_courses and _is_course_completed(existing_courses[cid_emb])):
                    c_info: Optional[Dict[str, Any]] = dict(embedded_meta)
                    return cid_emb, c_info
            if norm_u in url_to_cid:
                cid_cached = url_to_cid[norm_u]
                cm = index_data["courses"].get(cid_cached) or {}
                if (cm.get("year_month") and self.catalog_only) or (cid_cached in existing_courses and _is_course_completed(existing_courses[cid_cached])):
                    return cid_cached, {
                        "course_id": cid_cached,
                        "title": cm.get("title") or self._slug_to_title(c_url),
                        "year_month": cm.get("year_month") or "",
                        "launch_date": cm.get("launch_date") or "",
                        "url": c_url,
                    }
            if self.catalog_only:
                time.sleep(1.8)
            try:
                c_info = self.parse_course(c_url)
            except Exception as ex:
                if embedded_meta:
                    log(f"Aviso consultando metadata de {c_url} ({ex}); usando metadata base.", "WARN")
                    return str(embedded_meta.get("course_id") or ""), dict(embedded_meta)
                raise
            cid = str(c_info.get("course_id") or "")
            if cid:
                url_to_cid[norm_u] = cid
                existing_path = existing_courses.get(cid, "")
                prev = index_data["courses"].get(cid) or {}
                index_data["courses"][cid] = {
                    "path": existing_path or prev.get("path", ""),
                    "title": c_info.get("title", ""),
                    "launch_date": c_info.get("launch_date", ""),
                    "year_month": c_info.get("year_month", ""),
                    "url": c_url,
                }
            return cid, c_info

        def _process_course(c_url: str, parent_dir: Optional[str] = None) -> Optional[Dict[str, Any]]:
            cid, c_info = _index_course_meta(c_url)
            if self.catalog_only:
                return None
            if cid and cid in seen_in_run:
                if parent_dir and cid in existing_courses:
                    self._write_duplicate_pointer(parent_dir, c_info, existing_courses[cid])
                log(f"Curso ya procesado en esta corrida (id:{cid} '{c_info['title']}'), omitiendo duplicado.", "INFO")
                return None
            c_dest = self._resolve_course_dest(c_info, existing_courses, parent_dir=parent_dir)
            if parent_dir and cid and cid in existing_courses and os.path.abspath(os.path.dirname(c_dest)) != os.path.abspath(parent_dir):
                self._write_duplicate_pointer(parent_dir, c_info, c_dest)
                log(f"Curso ya descargado en otra ruta (id:{cid} -> {os.path.relpath(c_dest, self.dest_base)}), creado puntero.", "INFO")
                seen_in_run.add(cid)
                return None
            res = self.download_course(c_url, c_dest, info=c_info, index_data=index_data)
            if cid:
                seen_in_run.add(cid)
                existing_courses[cid] = c_dest
            return res

        if path.startswith("/cursos/"):
            canonical_url = self._normalize_course_url(url)
            res = _process_course(canonical_url, parent_dir=os.path.join(self.dest_base, "_CURSOS_SUELTOS"))
            if res:
                results.append(res)
            self._save_index(index_data)
            self._render_catalog_md(index_data)

        elif path.startswith("/ruta/"):
            ruta_title, courses, ruta_meta = self.parse_ruta_with_meta(url)
            ruta_dir = os.path.join(self.dest_base, "_RUTAS_SUELTAS", self._safe_folder(ruta_title))
            if self.limit_courses:
                courses = courses[: self.limit_courses]
            log(f"Ruta Platzi '{ruta_title}': {len(courses)} cursos -> {'solo catálogo' if self.catalog_only else ruta_dir}", "ACTION")
            ruta_cids: List[str] = []
            for c_url in courses:
                norm_p = urllib.parse.urlparse(c_url).path.rstrip("/")
                cid, c_info = _index_course_meta(c_url, embedded_meta=ruta_meta.get(norm_p))
                if cid:
                    ruta_cids.append(cid)
                    if c_info and (cid not in index_data["courses"] or (c_info.get("year_month") and not index_data["courses"][cid].get("year_month"))):
                        existing_entry = index_data["courses"].get(cid) or {}
                        index_data["courses"][cid] = {
                            "path": existing_entry.get("path") or existing_courses.get(cid, ""),
                            "title": c_info.get("title") or existing_entry.get("title") or f"Curso {cid}",
                            "launch_date": c_info.get("launch_date") or existing_entry.get("launch_date", ""),
                            "year_month": c_info.get("year_month") or existing_entry.get("year_month", ""),
                            "url": c_info.get("url") or existing_entry.get("url", c_url),
                        }
                if self.catalog_only:
                    continue
                if cid and (cid in seen_in_run or (cid in existing_courses and os.path.abspath(os.path.dirname(existing_courses[cid])) != os.path.abspath(ruta_dir))):
                    if cid in existing_courses:
                        self._write_duplicate_pointer(ruta_dir, c_info, existing_courses[cid])
                    log(f"Curso ya descargado en otra ruta (id:{cid} '{c_info['title']}'), saltando descarga.", "INFO")
                    seen_in_run.add(cid)
                    continue
                if cid and cid in existing_courses and _is_course_completed(existing_courses[cid]):
                    log(f"Curso ya completado (id:{cid} '{c_info['title']}'), saltando vía índice.", "INFO")
                    seen_in_run.add(cid)
                    continue
                c_dest = self._resolve_course_dest(c_info, existing_courses, parent_dir=ruta_dir)
                results.append(self.download_course(c_url, c_dest, info=c_info, index_data=index_data))
                if cid:
                    seen_in_run.add(cid)
                    existing_courses[cid] = c_dest
            index_data["catalog"].setdefault("Rutas Sueltas", {})[ruta_title] = ruta_cids
            self._save_index(index_data)
            self._render_catalog_md(index_data)

        elif path.startswith("/escuela/") or path.rstrip("/") in {"/home", "/english-academy"}:
            catalog_filename = "CATALOGO_ENGLISH_ACADEMY.md" if is_english_academy else "CATALOGO_PLATZI.md"
            escuelas = [url] if (path.startswith("/escuela/") or is_english_academy) else self.parse_home(url)
            log(f"Platzi {'English Academy' if is_english_academy else ('Escuela' if len(escuelas) == 1 else 'Home')}: {len(escuelas)} escuela(s){' (solo catálogo)' if self.catalog_only else ''}", "ACTION")
            done_courses = 0
            for esc_url in escuelas:
                esc_title, rutas = self.parse_escuela(esc_url)
                esc_dir = os.path.join(self.dest_base, self._safe_folder(esc_title))
                log(f"Escuela Platzi '{esc_title}': {len(rutas)} rutas", "ACTION")
                esc_map = index_data["catalog"].setdefault(esc_title, {})
                for r_idx, r_url in enumerate(rutas, start=1):
                    if self.catalog_only:
                        time.sleep(0.5)
                    r_title, courses, ruta_meta = self.parse_ruta_with_meta(r_url)
                    r_dir = os.path.join(esc_dir, f"{r_idx:02d}_{self._safe_folder(r_title)}")
                    ruta_cids: List[str] = [
                        str(ruta_meta[urllib.parse.urlparse(cu).path.rstrip("/")]["course_id"])
                        for cu in courses
                        if ruta_meta.get(urllib.parse.urlparse(cu).path.rstrip("/"), {}).get("course_id")
                    ]
                    if ruta_cids:
                        esc_map[r_title] = list(dict.fromkeys(ruta_cids))
                    resolved_cids: List[str] = []
                    for c_url in courses:
                        if self.limit_courses and done_courses >= self.limit_courses:
                            if resolved_cids:
                                esc_map[r_title] = list(dict.fromkeys(resolved_cids + ruta_cids))
                            self._save_index(index_data)
                            self._render_catalog_md(index_data, filename=catalog_filename, include_unlisted=not is_english_academy)
                            return results
                        norm_p = urllib.parse.urlparse(c_url).path.rstrip("/")
                        cid, c_info = _index_course_meta(c_url, embedded_meta=ruta_meta.get(norm_p))
                        if cid:
                            resolved_cids.append(cid)
                            if c_info and (cid not in index_data["courses"] or (c_info.get("year_month") and not index_data["courses"][cid].get("year_month"))):
                                existing_entry = index_data["courses"].get(cid) or {}
                                index_data["courses"][cid] = {
                                    "path": existing_entry.get("path") or existing_courses.get(cid, ""),
                                    "title": c_info.get("title") or existing_entry.get("title") or f"Curso {cid}",
                                    "launch_date": c_info.get("launch_date") or existing_entry.get("launch_date", ""),
                                    "year_month": c_info.get("year_month") or existing_entry.get("year_month", ""),
                                    "url": c_info.get("url") or existing_entry.get("url", c_url),
                                }
                        if self.catalog_only:
                            done_courses += 1
                            continue
                        if cid and (cid in seen_in_run or (cid in existing_courses and os.path.abspath(os.path.dirname(existing_courses[cid])) != os.path.abspath(r_dir))):
                            if cid in existing_courses:
                                self._write_duplicate_pointer(r_dir, c_info, existing_courses[cid])
                            log(f"Curso ya descargado en otra ruta/escuela (id:{cid} '{c_info['title']}'), saltando.", "INFO")
                            seen_in_run.add(cid)
                            continue
                        if cid and cid in existing_courses and _is_course_completed(existing_courses[cid]):
                            log(f"Curso ya completado (id:{cid} '{c_info['title']}'), saltando vía índice.", "INFO")
                            seen_in_run.add(cid)
                            done_courses += 1
                            continue
                        c_dest = self._resolve_course_dest(c_info, existing_courses, parent_dir=r_dir)
                        try:
                            results.append(self.download_course(c_url, c_dest, info=c_info, index_data=index_data))
                            if cid:
                                seen_in_run.add(cid)
                                existing_courses[cid] = c_dest
                        except Exception as ex:
                            log(f"Error procesando curso '{c_info.get('title', c_url)}': {ex}", "ERROR")
                        done_courses += 1
                    esc_map[r_title] = list(dict.fromkeys(resolved_cids or ruta_cids))
                    if self.catalog_only:
                        self._save_index(index_data)
                if self.catalog_only:
                    self._render_catalog_md(index_data, filename=catalog_filename, include_unlisted=not is_english_academy)
            self._save_index(index_data)
            self._render_catalog_md(index_data, filename=catalog_filename, include_unlisted=not is_english_academy)
        else:
            raise ValueError(f"URL de Platzi no reconocida (usa /home/, /escuela/, /ruta/ o /cursos/): {url}")

        return results

    def repair_docs(self, target_dir: str, dry_run: bool = False) -> Dict[str, Any]:
        """Audita carpetas DOCS/ existentes: repara PDFs sin extensión y reintenta recursos faltantes desde los .md."""
        if not os.path.isdir(target_dir):
            raise FileNotFoundError(f"Directorio no encontrado: {target_dir}")

        file_exts = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".csv", ".zip", ".rar", ".7z", ".txt", ".ipynb", ".py", ".json", ".sql"}
        skip_tokens = ("thumbnail", "default_thumb", "call_simulator", "/avatars/", "icon_", "/badges/", "/certificates/")
        link_re = re.compile(r'^- \[([^\]]*)\]\((https?://[^\s\)]+)\)\s*$')

        renamed = 0
        recovered = 0
        already_ok = 0
        dead: List[Tuple[str, str, str]] = []

        for root, dirs, files in os.walk(target_dir):
            if os.path.basename(root) != "DOCS":
                continue

            # 1. Reparar PDFs guardados sin extensión por truncado previo
            for fn in list(files):
                if os.path.splitext(fn)[1]:
                    continue
                fpath = os.path.join(root, fn)
                try:
                    if os.path.isfile(fpath) and os.path.getsize(fpath) > 10:
                        with open(fpath, "rb") as fh:
                            head = fh.read(16)
                        if b"%PDF-" in head:
                            fixed_name = f"{fn.rstrip(' .')}.pdf"
                            fixed_path = os.path.join(root, fixed_name)
                            if not os.path.exists(fixed_path):
                                log(f"Reparando extensión PDF: {fn} -> {fixed_name}", "ACTION")
                                if not dry_run:
                                    os.replace(fpath, fixed_path)
                                    files.append(fixed_name)
                                renamed += 1
                except Exception as ex:
                    log(f"Aviso inspeccionando '{fn}': {ex}", "WARN")

            files_set = set(files)
            mds = sorted(f for f in files if f.lower().endswith(".md"))
            for md_fn in mds:
                base_name = os.path.splitext(md_fn)[0]
                md_path = os.path.join(root, md_fn)
                try:
                    with open(md_path, "r", encoding="utf-8", errors="ignore") as mf:
                        lines = mf.readlines()
                except Exception as ex:
                    log(f"Aviso leyendo {md_path}: {ex}", "WARN")
                    continue

                in_section = False
                for ln in lines:
                    s = ln.strip()
                    if s == "## Recursos y enlaces adjuntos":
                        in_section = True
                        continue
                    if in_section and s == "---":
                        break
                    if not in_section:
                        continue
                    m = link_re.match(s)
                    if not m:
                        continue
                    label, f_url = m.group(1).strip(), m.group(2).strip()
                    u_low = f_url.lower()
                    if any(tok in u_low for tok in skip_tokens):
                        continue
                    parsed_path = urllib.parse.urlparse(f_url).path
                    url_base = urllib.parse.unquote(os.path.basename(parsed_path))
                    url_ext = os.path.splitext(url_base)[1].lower()
                    is_platzi_upload = "static.platzi.com/media/" in u_low and "/uploads/" in u_low
                    if not is_platzi_upload and url_ext not in file_exts:
                        continue

                    raw_name = label if label else url_base
                    if url_ext and not os.path.splitext(raw_name)[1]:
                        raw_name = f"{raw_name}{url_ext}"
                    expected_name = self._safe_resource_filename(base_name, raw_name)
                    expected_path = os.path.join(root, expected_name)

                    if expected_name in files_set and os.path.exists(expected_path) and os.path.getsize(expected_path) > 0:
                        already_ok += 1
                        continue

                    if dry_run:
                        log(f"[DRY-RUN] Faltante: {expected_name} <- {f_url}", "WARN")
                        continue
                    try:
                        if self._download_resource_file(f_url, label, base_name, root):
                            log(f"Recuperado: {expected_name}", "INFO")
                            files_set.add(expected_name)
                            recovered += 1
                    except Exception as ex:
                        log(f"No recuperable ({expected_name}): {ex}", "WARN")
                        dead.append((root, f_url, str(ex)))

        log(
            f"✅ Auditoría DOCS completada: {renamed} renombrados (.pdf), {recovered} recuperados, "
            f"{already_ok} ya OK, {len(dead)} caídos/irrecuperables.",
            "INFO",
        )
        return {"renamed": renamed, "recovered": recovered, "already_ok": already_ok, "dead": dead}


# =============================================================================
# 5. SOVEREIGN MEDIA PROCESSOR (Orquestador de Curso)
# =============================================================================

class CourseProcessor:
    def __init__(self, course_title: str, staging_dir: str, gdrive_dest: str, flat: bool = False):
        self.course_title = course_title
        self.staging_dir = staging_dir
        self.gdrive_dest = gdrive_dest
        self.flat = flat
        if flat:
            self.audios_dest = gdrive_dest
            self.docs_dest = gdrive_dest
        else:
            self.audios_dest = os.path.join(gdrive_dest, "NOTEBOOKLM_AUDIOS")
            self.docs_dest = os.path.join(gdrive_dest, "DOCS")

    def process(self) -> Dict[str, Any]:
        """
        Ejecuta el ciclo de vida completo:
        1. Descompresión de archivos.
        2. Extracción y transcodificación de audios a M4A Speech.
        3. Clasificación de documentos.
        4. Purga de videos pesados en NVMe.
        5. Promoción atómica a Google Drive SSoT.
        6. Purga final de staging local.
        """
        log(f"Iniciando procesamiento de '{self.course_title}'...", "ACTION")
        safe_makedirs(self.audios_dest)
        safe_makedirs(self.docs_dest)

        # Paso 1: Descompresión
        ArchiveExtractor.unpack_all(self.staging_dir)

        # Paso 1.5: Purga preventiva de volcados de subtítulos y WebVTT corruptos
        purged, freed = Sanitizer.purge_garbage_transcripts(self.staging_dir)
        if purged > 0:
            log(f"Purgados {purged} subtítulos/WebVTT basura ({freed / 1024:.1f} KB) del staging")

        # Paso 2: Escaneo de archivos
        media_files = []
        doc_files = []

        for root, _, files in os.walk(self.staging_dir):
            # Ignorar si ya estamos dentro de NOTEBOOKLM_AUDIOS
            if "NOTEBOOKLM_AUDIOS" in root:
                continue
            for f in sorted(files):
                ext = os.path.splitext(f)[1].lower()
                p = os.path.join(root, f)
                if ext in MEDIA_EXTENSIONS:
                    media_files.append((p, f, os.path.basename(root)))
                elif ext in DOC_EXTENSIONS and ext not in ARCHIVE_EXTENSIONS:
                    doc_files.append((p, f))

        converted_audios = 0
        preserved_docs = 0

        # Paso 3: Transcodificación de Audios
        for idx, (fpath, fname, parent) in enumerate(media_files, start=1):
            out_name = Normalizer.format_audio_name(parent, fname, idx)
            out_path = os.path.join(self.audios_dest, out_name)

            if os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
                log(f"Salteando audio ya existente: {out_name}")
                converted_audios += 1
                continue

            log(f"Transcodificando: {fname} -> {out_name}", "AUDIO")
            ext = os.path.splitext(fname)[1].lower()

            if ext == ".aac":
                success = Transcoder.remux_aac_to_m4a(fpath, out_path)
            else:
                success = Transcoder.extract_m4a_speech(fpath, out_path)

            if success:
                converted_audios += 1
                # Purga inmediata del video crudo en NVMe para liberar disco
                if ext in VIDEO_EXTENSIONS:
                    try:
                        os.remove(fpath)
                    except Exception:
                        pass

        # Paso 4: Preservación de Documentos
        for fpath, fname in doc_files:
            clean_name = f"DOC_{Normalizer.clean_title(fname)}{os.path.splitext(fname)[1]}"
            out_doc = os.path.join(self.docs_dest, clean_name)
            if not os.path.exists(out_doc):
                try:
                    safe_copy2(fpath, out_doc)
                    preserved_docs += 1
                except Exception:
                    pass

        # Paso 5: Reporte Per-Course
        report_path = os.path.join(self.gdrive_dest, "README_REPORTE.txt")
        try:
            report_txt = (
                f"REPORTE DE PROCESAMIENTO - MEGA-DOWNLOADER v{VERSION}\n"
                f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"Curso: {self.course_title}\n"
                f"Total Audios M4A Generados: {converted_audios}\n"
                f"Total Documentos Preservados: {preserved_docs}\n"
                "Estándar: M4A 24k mono AAC + faststart\n"
            )
            safe_write_file(report_path, report_txt)
        except Exception:
            pass

        # Paso 6: Purga del Staging NVMe
        try:
            shutil.rmtree(self.staging_dir, ignore_errors=True)
            log(f"Staging NVMe purgado exitosamente ({self.staging_dir})")
        except Exception as ex:
            log(f"Aviso al purgar staging: {ex}", "WARN")

        log(f"✅ Curso '{self.course_title}' completado: {converted_audios} audios, {preserved_docs} docs.", "INFO")
        if not self.flat and converted_audios > 0:
            try:
                AudioMerger.merge_course_audios(self.gdrive_dest)
            except Exception as ex:
                log(f"Aviso consolidando audios NotebookLM ({self.course_title}): {ex}", "WARN")
        return {
            "title": self.course_title,
            "audios": converted_audios,
            "docs": preserved_docs,
            "status": "COMPLETED"
        }


# =============================================================================
# 6. REPROCESSOR (Saneamiento Local de Cursos Existentes)
# =============================================================================

class Reprocessor:
    @staticmethod
    def reprocess_course(course_dir: str, purge_subs: bool = True) -> Dict[str, Any]:
        """
        Escanea un directorio de curso existente en Google Drive o NVMe:
        1. Purga subtítulos y volcados WebVTT corruptos (*-subtítulos.txt).
        2. Detecta archivos .aac y les hace remuxing instantáneo a .m4a con +faststart (-c copy).
        3. Detecta audios .mp3 y los optimiza a .m4a 24k mono AAC con +faststart.
        4. Detecta videos huérfanos (.mp4, .mkv) y extrae sus audios .m4a en NOTEBOOKLM_AUDIOS/.
        5. Mueve PDFs y documentos nobles dispersos a DOCS/.
        6. Respeta al 100% los audios que ya estén correctos e idempotentes.
        """
        if not os.path.exists(course_dir):
            log(f"Directorio no encontrado: {course_dir}", "ERROR")
            return {"status": "NOT_FOUND", "course": course_dir}

        course_title = os.path.basename(os.path.abspath(course_dir))
        log(f"Iniciando saneamiento local de '{course_title}'...", "ACTION")

        # Paso 0: Purga higiénica de subtítulos basura si está activada
        if purge_subs:
            purged, freed = Sanitizer.purge_garbage_transcripts(course_dir)
            if purged > 0:
                log(f"Purgados {purged} subtítulos/WebVTT basura ({freed / 1024:.1f} KB)")

        audios_dir = os.path.join(course_dir, "NOTEBOOKLM_AUDIOS")
        docs_dir = os.path.join(course_dir, "DOCS")
        safe_makedirs(audios_dir)
        safe_makedirs(docs_dir)

        # 1. Escanear inventario de medios
        aac_files = []
        mp3_files = []
        video_files = []
        doc_files = []

        for root, _, files in os.walk(course_dir):
            if root.startswith(audios_dir):
                continue
            for f in sorted(files):
                full_path = os.path.join(root, f)
                ext = os.path.splitext(f)[1].lower()

                if ext == ".aac":
                    aac_files.append((full_path, f, root))
                elif ext == ".mp3":
                    mp3_files.append((full_path, f, root))
                elif ext in VIDEO_EXTENSIONS:
                    video_files.append((full_path, f, root))
                elif ext in DOC_EXTENSIONS and ext not in ARCHIVE_EXTENSIONS:
                    if not root.startswith(docs_dir):
                        doc_files.append((full_path, f))

        log(f"Inventario: {len(aac_files)} AACs, {len(mp3_files)} MP3s, {len(video_files)} videos, {len(doc_files)} docs.")

        # Paso 1: Remuxing ultrarrápido de AACs a M4A con +faststart (-c copy)
        for aac_path, aac_name, aac_root in aac_files:
            m4a_name = os.path.splitext(aac_name)[0] + ".m4a"
            m4a_target = os.path.join(audios_dir, m4a_name)

            if os.path.exists(m4a_target) and Transcoder.get_duration(m4a_target) > 0:
                try:
                    os.remove(aac_path)
                except Exception:
                    pass
                continue

            log(f"Remuxing AAC a M4A faststart: {aac_name} -> {m4a_name}", "AUDIO")
            if Transcoder.remux_aac_to_m4a(aac_path, m4a_target):
                try:
                    os.remove(aac_path)
                except Exception:
                    pass

        # Paso 2: Transcodificación de MP3s a M4A 24k mono si no existen
        for idx, (mp3_path, mp3_name, mp3_root) in enumerate(mp3_files, start=1):
            m4a_name = Normalizer.format_audio_name(os.path.basename(mp3_root), mp3_name, idx)
            m4a_target = os.path.join(audios_dir, m4a_name)

            if os.path.exists(m4a_target) and Transcoder.get_duration(m4a_target) > 0:
                continue

            log(f"Transcodificando MP3 a M4A speech: {mp3_name} -> {m4a_name}", "AUDIO")
            Transcoder.extract_m4a_speech(mp3_path, m4a_target)

        # Paso 3: Extracción de audio de videos huérfanos
        for idx, (vpath, vname, vroot) in enumerate(video_files, start=1):
            m4a_name = Normalizer.format_audio_name(os.path.basename(vroot), vname, idx)
            m4a_target = os.path.join(audios_dir, m4a_name)

            if os.path.exists(m4a_target) and Transcoder.get_duration(m4a_target) > 0:
                continue

            log(f"Extrayendo audio de video: {vname} -> {m4a_name}", "AUDIO")
            Transcoder.extract_m4a_speech(vpath, m4a_target)

        # Paso 4: Mover documentos sueltos a DOCS/
        for dpath, dname in doc_files:
            target_doc = os.path.join(docs_dir, dname)
            if not os.path.exists(target_doc):
                try:
                    shutil.move(dpath, target_doc)
                except Exception:
                    pass

        log(f"✅ Saneamiento de '{course_title}' finalizado exitosamente.", "INFO")
        return {
            "course": course_title,
            "status": "COMPLETED",
            "aac_remuxed": len(aac_files),
            "mp3_converted": len(mp3_files),
            "video_extracted": len(video_files),
            "docs_moved": len(doc_files)
        }

    @staticmethod
    def reprocess_tree(parent_dir: str, purge_subs: bool = True) -> List[Dict[str, Any]]:
        """
        Sanea de manera secuencial múltiples cursos contenidos dentro de una carpeta padre.
        Aplica límites de I/O (nice 19 / ionice 3) para preservar la estabilidad del sistema.
        """
        if not os.path.exists(parent_dir):
            log(f"Carpeta contenedora no existe: {parent_dir}", "ERROR")
            return []

        log(f"Escaneando cursos para saneamiento por lotes en: {parent_dir}...", "ACTION")
        results = []

        # Determinar si la carpeta en sí es un curso (contiene archivos multimedia directamente)
        has_direct_media = any(
            os.path.splitext(f)[1].lower() in MEDIA_EXTENSIONS
            for f in os.listdir(parent_dir)
            if os.path.isfile(os.path.join(parent_dir, f))
        )

        if has_direct_media:
            return [Reprocessor.reprocess_course(parent_dir, purge_subs=purge_subs)]

        # Si es un contenedor de cursos (ej: CURSOS/MCV o CURSOS/CA)
        excluded_dir_names = {"Z_NON-MKTNG", "CATEGORIAS", "0.DWNL", "00. INCOMPLETOS"}
        subdirs = sorted([
            os.path.join(parent_dir, d) for d in os.listdir(parent_dir)
            if os.path.isdir(os.path.join(parent_dir, d))
            and not d.startswith((".", "_"))
            and d not in excluded_dir_names
            and not d.startswith("Z_NON")
        ])

        log(f"Encontrados {len(subdirs)} directorios para evaluar.")
        for sdir in subdirs:
            has_media = False
            for _, _, files in os.walk(sdir):
                if any(os.path.splitext(f)[1].lower() in MEDIA_EXTENSIONS for f in files):
                    has_media = True
                    break
            if has_media:
                res = Reprocessor.reprocess_course(sdir, purge_subs=purge_subs)
                results.append(res)
            else:
                log(f"Salteando carpeta sin medios: {os.path.basename(sdir)}")

        return results


# =============================================================================
# 7. MANIFEST & BATCH SCANNER (Modo 2: txt-mega y Colas)
# =============================================================================

class ManifestScanner:
    @staticmethod
    def scan_receipts(receipts_dir: str, output_manifest: str) -> List[Dict[str, Any]]:
        """Escanea una carpeta de recibos de compra y extrae enlaces y nombres de cursos."""
        if not os.path.exists(receipts_dir):
            log(f"Directorio de recibos no existe: {receipts_dir}", "ERROR")
            return []

        courses = []
        log(f"Escaneando recibos en {receipts_dir}...", "ACTION")

        for f in sorted(os.listdir(receipts_dir)):
            if not f.endswith((".txt", ".docx")):
                continue
            fpath = os.path.join(receipts_dir, f)

            content = ""
            if f.endswith(".txt"):
                for enc in ["utf-8", "latin-1", "cp1252"]:
                    try:
                        with open(fpath, "r", encoding=enc) as tf:
                            content = tf.read()
                        break
                    except Exception:
                        continue
            elif f.endswith(".docx"):
                try:
                    with zipfile.ZipFile(fpath) as z:
                        xml_content = z.read("word/document.xml")
                    root = ET.fromstring(xml_content)
                    texts = [n.text for n in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t") if n.text]
                    content = "\n".join(texts)
                except Exception:
                    pass

            urls = re.findall(r'https?://(?:www\.)?mega\.nz/[^\s\)\"\'>]+', content)
            if urls:
                c_title = os.path.splitext(f)[0]
                courses.append({
                    "title": c_title,
                    "url": urls[0],
                    "receipt_file": f,
                    "provider": "mega"
                })

        safe_makedirs(os.path.dirname(output_manifest))
        with open(output_manifest, "w", encoding="utf-8") as jf:
            json.dump(courses, jf, indent=2, ensure_ascii=False)

        log(f"✅ Manifiesto generado con {len(courses)} cursos en: {output_manifest}")
        return courses


# =============================================================================
# 8. CLI DISPATCHER & SELF-TEST SUITE
# =============================================================================

def run_tests() -> int:
    """Ejecuta el arnés de pruebas unitarias físicas embebido (meta-script & CoHaLo)."""
    print(f"\n{BOLD}{CYAN}=== EJECUTANDO ARNES DE PRUEBAS UNITARIAS: MEGA-DOWNLOADER ==={RESET}")

    # Test 1: Normalizer slug y clean title
    assert Normalizer.sanitize_slug("Clase 01 - Introducción al Funnel! (1080p)") == "Clase_01_Introducción_al_Funnel_1080p"
    assert Normalizer.clean_title("01 Clase 01 1080p x264.mp4") == "Clase_01"
    print(f"  {GREEN}✓{RESET} Normalizer: Limpieza de slugs y títulos correcta.")

    # Test 2: Audio Naming
    name = Normalizer.format_audio_name("Modulo 03 Ventas", "05 Clase 5 Cierre.mp4", 5)
    assert name == "MODULO-03_CLASE-05_Clase_5_Cierre.m4a"
    print(f"  {GREEN}✓{RESET} Normalizer: Formato de lecciones para NotebookLM verificado.")

    # Test 3: Detection of Multi-part Archives
    assert ArchiveExtractor.is_secondary_part("curso.part1.rar") is False
    assert ArchiveExtractor.is_secondary_part("curso.part2.rar") is True
    assert ArchiveExtractor.is_secondary_part("curso.part02.rar") is True
    print(f"  {GREEN}✓{RESET} ArchiveExtractor: Detección de partes secundarias validada.")

    # Test 4: Provider Detection
    assert ProviderDriver.detect_provider("https://mega.nz/folder/abc#123") == "mega"
    assert ProviderDriver.detect_provider("https://ln.sync.com/dl/xyz") == "sync"
    assert ProviderDriver.detect_provider("https://example.com/video.mp4") == "direct"
    print(f"  {GREEN}✓{RESET} ProviderDriver: Clasificación de proveedores verificada.")

    # Test 5: Sanitizer garbage detection and noble preservation
    assert Sanitizer.is_garbage_transcript("01. Embudos que no son embudos.mp4-subtítulos.txt") is True
    assert Sanitizer.is_garbage_transcript("Clase_02.mp4-subtitulo.txt") is True
    assert Sanitizer.is_garbage_transcript("03_video.mp4-subtítulo.txt") is True
    assert Sanitizer.is_garbage_transcript("caption.vtt") is True
    assert Sanitizer.is_garbage_transcript("README.txt") is False
    assert Sanitizer.is_garbage_transcript("notas.txt") is False
    assert Sanitizer.is_garbage_transcript("resumen.txt") is False
    print(f"  {GREEN}✓{RESET} Sanitizer: Detección y purga de subtítulos corruptos validada.")

    # Test 6: WebVTT text hygiene and deduplication
    vtt_sample = "WEBVTT\n\n00:00:01.000 --> 00:00:04.000\n<00:00:01.500><c> Hola</c> mundo\nHola mundo\n"
    cleaned = Sanitizer.clean_webvtt_text(vtt_sample)
    assert cleaned == "Hola mundo"
    print(f"  {GREEN}✓{RESET} Sanitizer: Limpieza higiénica de WebVTT y deduplicación verificada.")

    # Test 7: Sequential Mega choose-files parser & 403 quota detector
    sample_tree = (
        "\x1b[1m|--1. 01. Modulo Uno/\x1b[0m\n"
        "|  |--2. 01. Introduccion.mp4 (42.1 MiB)\n"
        "|  |--3. 01. Introduccion.mp4-subtítulos.txt (12.0 KiB)\n"
        "|  |--4. Guia_Modulo_1.pdf (1.2 MiB)\n"
        "|--5. Bonus_Raiz.mp4 (18.0 MiB)\n"
    )
    parsed = MegaSequentialDriver.parse_choose_files_tree(sample_tree)
    assert len(parsed) == 3, f"Expected 3 items, got {len(parsed)}"
    assert parsed[0]["idx"] == 2 and parsed[0]["parent_folder"] == "01. Modulo Uno" and parsed[0]["kind"] == "media"
    assert parsed[1]["idx"] == 4 and parsed[1]["kind"] == "doc"
    assert parsed[2]["idx"] == 5 and parsed[2]["parent_folder"] == "Modulo 01" and parsed[2]["kind"] == "media"
    assert MegaSequentialDriver.is_quota_exceeded_line("ERROR: Download failed: 403 Over Quota") is True
    assert MegaSequentialDriver.is_quota_exceeded_line("F video.mp4 (10.0 MiB)") is False
    print(f"  {GREEN}✓{RESET} MegaSequentialDriver: Parser de árbol --choose-files y detector 403 verificados.")

    # Test 8: safe_makedirs retry on transient FUSE EIO
    import tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp_root:
        target_sub = os.path.join(tmp_root, "a", "b")
        calls = {"n": 0}
        def flaky_makedirs(p, exist_ok=False):
            calls["n"] += 1
            if calls["n"] < 3:
                raise OSError(errno.EIO, "Input/output error", p)
            Path(p).mkdir(parents=True, exist_ok=exist_ok)
        with patch("os.makedirs", side_effect=flaky_makedirs):
            safe_makedirs(target_sub, retries=4, delay=0.01)
        assert calls["n"] == 3 and os.path.isdir(target_sub)
    print(f"  {GREEN}✓{RESET} safe_makedirs: Reintento resiliente ante EIO transitorio verificado.")

    # Test 9: PlatziDriver canonical YYYY-MM naming & course_id rename-resilient lookup
    with tempfile.TemporaryDirectory() as tmp_platzi:
        drv_stub = PlatziDriver.__new__(PlatziDriver)
        drv_stub.dest_base = tmp_platzi
        drv_stub.cursos_dir = os.path.join(tmp_platzi, "CURSOS")
        drv_stub.index_path = os.path.join(tmp_platzi, "platzi_index.json")
        idx_data = {"courses": {}, "catalog": {}}
        c_info = {"course_id": "2105", "title": "Curso de Educación Financiera", "year_month": "2020-12"}
        dest_new = drv_stub._resolve_course_dest(c_info, {})
        assert dest_new == os.path.join(tmp_platzi, "_CURSOS_SUELTOS", "2020-12_Curso de Educación Financiera")
        dest_ruta = drv_stub._resolve_course_dest(c_info, {}, parent_dir=os.path.join(tmp_platzi, "Finanzas", "01_Ruta"))
        assert dest_ruta == os.path.join(tmp_platzi, "Finanzas", "01_Ruta", "2020-12_Curso de Educación Financiera")
        renamed_dir = os.path.join(tmp_platzi, "MIS_CURSOS", "Finanzas Renombrado")
        os.makedirs(renamed_dir, exist_ok=True)
        with open(os.path.join(renamed_dir, ".platzi_course.json"), "w", encoding="utf-8") as mf:
            json.dump({"course_id": "2105", "title": "Curso de Educación Financiera"}, mf)
        found_map = drv_stub._scan_existing_courses(idx_data)
        assert found_map.get("2105") == renamed_dir
        assert drv_stub._resolve_course_dest(c_info, found_map) == renamed_dir
        assert PlatziDriver._resolve_videos_module_dir("/tmp/VIDEOS", 1, "Intro", 3) == "/tmp/VIDEOS/01_Intro"
        assert PlatziDriver._resolve_videos_module_dir("/tmp/VIDEOS", 1, "Intro", 1) == "/tmp/VIDEOS"
    # Test 9b: PlatziDriver.fetch_html retry on HTTP 429
    class _FakeResp:
        def __init__(self, code, text="", headers=None):
            self.status_code = code
            self.text = text
            self.headers = headers or {}
        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")
    drv_http = PlatziDriver.__new__(PlatziDriver)
    http_calls = {"n": 0}
    class _FakeSession:
        def get(self, *a, **kw):
            http_calls["n"] += 1
            if http_calls["n"] == 1:
                return _FakeResp(429, headers={"Retry-After": "0"})
            return _FakeResp(200, text="<html>ok</html>")
    drv_http.session = _FakeSession()
    with patch("time.sleep", return_value=None):
        assert drv_http.fetch_html("https://platzi.com/test") == "<html>ok</html>"
    assert http_calls["n"] == 2
    sample_rsc = '{"id":2166,"title":"Curso Intro","url":"/cursos/intro-finanzas/","content_duration":2,"launch_date":"2020-12-21T17:00:00-05:00"}'
    extracted = PlatziDriver._extract_ruta_courses_meta(sample_rsc)
    assert extracted["/cursos/intro-finanzas"]["course_id"] == "2166" and extracted["/cursos/intro-finanzas"]["year_month"] == "2020-12"

    # Test 9c: _safe_resource_filename preserves .pdf on >120-char names & no trailing spaces
    long_pdf = "Identificación de atributos para la\ngestión del branding semiótico de marcas\nautomotrices en la región transfronteriza Ciudad Juárez-El Paso.pdf"
    safe_pdf = PlatziDriver._safe_resource_filename("02_04_Los 5 pasos de Kotler hacia la decisión de compra", long_pdf)
    assert safe_pdf.endswith(".pdf"), f"Missing .pdf extension: {safe_pdf}"
    assert not safe_pdf[:-4].endswith(" "), f"Trailing space before .pdf: {safe_pdf}"
    assert len(safe_pdf) <= 210

    # Test 9d: _download_resource_file validates %PDF-, retries 429, infers ext, & skips default_thumb
    with tempfile.TemporaryDirectory() as tmp_docs:
        drv_res = PlatziDriver.__new__(PlatziDriver)
        drv_res.USER_AGENT = PlatziDriver.USER_AGENT
        class _FakeBinaryResp:
            def __init__(self, code, content=b"", headers=None):
                self.status_code = code
                self.content = content
                self.headers = headers or {}
                self.text = ""
        res_calls = {"n": 0}
        class _FakeBinarySession:
            def get(self, url, **kw):
                res_calls["n"] += 1
                if "bad_html" in url:
                    return _FakeBinaryResp(200, b"<html><body>Login</body></html>", {"Content-Type": "text/html"})
                if res_calls["n"] == 1:
                    return _FakeBinaryResp(429, b"", {"Retry-After": "0"})
                return _FakeBinaryResp(200, b"%PDF-1.4\n%fake-pdf\n", {"Content-Type": "application/pdf"})
        drv_res.session = _FakeBinarySession()
        with patch("time.sleep", return_value=None):
            ok_pdf = drv_res._download_resource_file("https://static.platzi.com/media/public/uploads/guia_123", "Guia sin ext", "01_01_Clase", tmp_docs)
            assert ok_pdf is True and res_calls["n"] == 2
            assert os.path.exists(os.path.join(tmp_docs, "01_01_Clase_Guia sin ext.pdf"))
            try:
                drv_res._download_resource_file("https://static.platzi.com/media/public/uploads/bad_html.pdf", "bad.pdf", "01_02_Clase", tmp_docs)
                assert False, "Expected RuntimeError for HTML pretending to be PDF"
            except RuntimeError:
                pass
        _, ext_urls = drv_res._extract_lesson_resources("", "https://static.platzi.com/media/uploads/default_thumb_fbd8569531.png https://static.platzi.com/media/public/uploads/real.pdf")
        assert ext_urls == ["https://static.platzi.com/media/public/uploads/real.pdf"]

    # Test 9e: _save_index atomic merge preserves concurrent entries
    with tempfile.TemporaryDirectory() as tmp_idx_dir:
        idx_file = os.path.join(tmp_idx_dir, "platzi_index.json")
        with open(idx_file, "w", encoding="utf-8") as f:
            json.dump({"courses": {"100": {"title": "Previo"}}, "catalog": {}}, f)
        drv_idx = PlatziDriver.__new__(PlatziDriver)
        drv_idx.index_path = idx_file
        drv_idx._save_index({"courses": {"200": {"title": "Nuevo"}}, "catalog": {}})
        merged_idx = json.load(open(idx_file, "r", encoding="utf-8"))
        assert "100" in merged_idx["courses"] and "200" in merged_idx["courses"]

    # Test 9f: _extract_lesson_m3u8 strips RSC chunk boundary artifact & _select_lowest_hls_variant falls back on 500
    drv_m3u8 = PlatziDriver.__new__(PlatziDriver)
    drv_m3u8.USER_AGENT = PlatziDriver.USER_AGENT
    rsc_dirty = 'prefix https://api.platzi.com/mdstrm/v1/video/abc123.m3u8?subtitles=W3t9XQ==b8:["$","div"]'
    clean_extracted = drv_m3u8._extract_lesson_m3u8("/cursos/x/y/", html="", joined=rsc_dirty)
    assert clean_extracted == "https://api.platzi.com/mdstrm/v1/video/abc123.m3u8?subtitles=W3t9XQ==", f"Got {clean_extracted}"

    class _FakeM3u8Resp:
        def __init__(self, code, text=""):
            self.status_code = code
            self.text = text
            self.headers = {}
        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")
    class _FakeM3u8Session:
        def get(self, url, **kw):
            if "subtitles=" in url:
                return _FakeM3u8Resp(500)
            return _FakeM3u8Resp(200, "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=300000,RESOLUTION=640x360\nlow.m3u8\n")
    drv_m3u8.session = _FakeM3u8Session()
    with patch("time.sleep", return_value=None):
        chosen_var = drv_m3u8._select_lowest_hls_variant("https://api.platzi.com/mdstrm/v1/video/abc123.m3u8?subtitles=bad")
    assert chosen_var == "https://api.platzi.com/mdstrm/v1/video/low.m3u8"

    # Test 9g: PlatziDriver.repair_docs renames truncated PDF and recovers missing PDF
    with tempfile.TemporaryDirectory() as tmp_rep:
        docs_sub = os.path.join(tmp_rep, "Curso_Test", "DOCS")
        os.makedirs(docs_sub, exist_ok=True)
        trunc_path = os.path.join(docs_sub, "01_01_Clase_Titulo largo ")
        with open(trunc_path, "wb") as tf:
            tf.write(b"%PDF-1.4\n%test\n")
        with open(os.path.join(docs_sub, "01_01_Clase.md"), "w", encoding="utf-8") as mf:
            mf.write("# 01_01_Clase\n\n## Recursos y enlaces adjuntos\n- [Guia.pdf](https://static.platzi.com/media/public/uploads/guia_ok.pdf)\n\n---\n")
        drv_rep = PlatziDriver.__new__(PlatziDriver)
        drv_rep.USER_AGENT = PlatziDriver.USER_AGENT
        class _FakeRepSession:
            def get(self, url, **kw):
                return _FakeBinaryResp(200, b"%PDF-1.4\n%recovered\n", {"Content-Type": "application/pdf"})
        drv_rep.session = _FakeRepSession()
        rep_res = drv_rep.repair_docs(tmp_rep)
        assert rep_res["renamed"] == 1 and rep_res["recovered"] == 1
        assert os.path.exists(os.path.join(docs_sub, "01_01_Clase_Titulo largo.pdf"))
        assert os.path.exists(os.path.join(docs_sub, "01_01_Clase_Guia.pdf"))

    # Test 9h: Subtítulos HLS en español (#EXT-X-MEDIA, query base64, remux mov_text y .srt)
    sub_b64 = base64.b64encode(json.dumps([
        {"lang": "en", "src": "https://cdn.example.com/en.vtt"},
        {"lang": "es-419", "src": "https://cdn.example.com/es.vtt"},
    ]).encode("utf-8")).decode("ascii")
    assert PlatziDriver._parse_subtitle_from_query(
        f"https://api.platzi.com/mdstrm/v1/video/abc.m3u8?subtitles={sub_b64}", "es"
    ) == "https://cdn.example.com/es.vtt"

    master_with_subs = (
        "#EXTM3U\n"
        '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="English",LANGUAGE="en",URI="subs/en.m3u8"\n'
        '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="Español",LANGUAGE="es",URI="subs/es.m3u8"\n'
        "#EXT-X-STREAM-INF:BANDWIDTH=300000,RESOLUTION=640x360\nlow.m3u8\n"
    )
    class _FakeSubM3u8Session:
        def get(self, url, **kw):
            return _FakeM3u8Resp(200, master_with_subs)
    drv_sub = PlatziDriver.__new__(PlatziDriver)
    drv_sub.USER_AGENT = PlatziDriver.USER_AGENT
    drv_sub.session = _FakeSubM3u8Session()
    v_url, s_url = drv_sub._select_hls_tracks("https://api.platzi.com/mdstrm/v1/video/abc.m3u8", sub_lang="es")
    assert v_url == "https://api.platzi.com/mdstrm/v1/video/low.m3u8"
    assert s_url == "https://api.platzi.com/mdstrm/v1/video/subs/es.m3u8"

    with tempfile.TemporaryDirectory() as tmp_sub:
        ts_in = os.path.join(tmp_sub, "sample.ts")
        vtt_in = os.path.join(tmp_sub, "sample.es.vtt")
        mp4_out = os.path.join(tmp_sub, "sample.mp4")
        srt_out = os.path.join(tmp_sub, "sample.es.srt")
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=black:s=160x90:d=2",
                "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                "-t", "2", "-c:v", "libx264", "-c:a", "aac", "-f", "mpegts", ts_in,
            ],
            check=True,
        )
        with open(vtt_in, "w", encoding="utf-8") as vf:
            vf.write("WEBVTT\n\n00:00:00.000 --> 00:00:01.500\nHola mundo\n")
        assert drv_sub._remux_ts_to_mp4(ts_in, mp4_out, sub_vtt=vtt_in, sub_lang="es")
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "s:0", "-show_entries", "stream=codec_name:stream_tags=language", "-of", "json", mp4_out],
            capture_output=True, text=True, check=True,
        )
        s_info = json.loads(probe.stdout)["streams"][0]
        assert s_info["codec_name"] == "mov_text"
        assert s_info["tags"]["language"] == "spa"
        assert drv_sub._convert_vtt_to_srt(vtt_in, srt_out)
        with open(srt_out, "r", encoding="utf-8") as sf:
            assert "Hola mundo" in sf.read()

    # Test 9i: parse_course soporta syllabusSections con claves previas a "concepts" (ej. "assessment")
    drv_parse = PlatziDriver.__new__(PlatziDriver)
    drv_parse.USER_AGENT = PlatziDriver.USER_AGENT
    rsc_assess = (
        '<script>self.rsc.push("1:{\\"course\\":{\\"course_id\\":999,\\"title\\":\\"Curso Test\\"},'
        '\\"launch_date\\":\\"2024-05-01T00:00:00Z\\",\\"syllabusSections\\":{\\"assessment\\":{\\"id\\":\\"\\"},'
        '\\"concepts\\":[{\\"id\\":1,\\"title\\":\\"Mod 1\\",\\"materials\\":[]}]}}")</script>'
    )
    drv_parse.fetch_html = lambda u: rsc_assess
    parsed_c = drv_parse.parse_course("/cursos/persuasion/")
    assert parsed_c["course_id"] == "999" and len(parsed_c["modules"]) == 1

    # Test 9j: parse_course soporta claves ordenadas alfabeticamente, RSC ref en syllabusSections.concepts y normalizacion de URL de clase
    assert PlatziDriver._normalize_course_url("https://platzi.com/cursos/jalisco-al-100/ingles-que-abre-puertas-en-la-industria/") == "https://platzi.com/cursos/jalisco-al-100/"
    rsc_ref = (
        '<script>self.rsc.push("1:{\\"course\\":{\\"access_tier\\":\\"1\\",\\"course_id\\":\\"13088\\",\\"title\\":\\"Tu Siguiente Nivel Jalisco al 100\\"},'
        '\\"concepts\\":[{\\"id\\":28207,\\"title\\":\\"Mod A\\",\\"materials\\":[]}],'
        '\\"syllabusSections\\":{\\"assessment\\":{\\"id\\":\\"\\"},\\"concepts\\":\\"$b8:props:concepts\\"}}")</script>'
    )
    drv_parse.fetch_html = lambda u: rsc_ref
    parsed_ref = drv_parse.parse_course("https://platzi.com/cursos/jalisco-al-100/ingles-que-abre-puertas-en-la-industria/")
    assert parsed_ref["course_id"] == "13088"
    assert parsed_ref["title"] == "Tu Siguiente Nivel Jalisco al 100"
    assert isinstance(parsed_ref["modules"], list) and len(parsed_ref["modules"]) == 1 and parsed_ref["modules"][0]["title"] == "Mod A"

    # Test 9k: /ruta/ con --catalog-only guarda titulo y year_month en index_data["courses"] y CATALOGO_PLATZI.md
    with tempfile.TemporaryDirectory() as tmp_ruta:
        drv_ruta = PlatziDriver(dest_base=tmp_ruta, index_path=os.path.join(tmp_ruta, "idx.json"), catalog_only=True)
        drv_ruta.parse_ruta_with_meta = lambda u: (
            "Portugués",
            ["/cursos/portugues/"],
            {"/cursos/portugues": {"course_id": "1477", "title": "Curso de Portugués para Hispanohablantes", "url": "/cursos/portugues/", "launch_date": "2019-01-31T19:00:00-05:00", "year_month": "2019-01"}},
        )
        drv_ruta.run("https://platzi.com/ruta/portugues/")
        with open(os.path.join(tmp_ruta, "CATALOGO_PLATZI.md"), "r", encoding="utf-8") as cf:
            cat_txt = cf.read()
        assert "Curso de Portugués para Hispanohablantes" in cat_txt and "[2019-01]" in cat_txt and "Curso 1477" not in cat_txt
        assert drv_ruta.sub_lang is None

    # Test 9l: download_course con recheck=True no re-consulta HTML si video, audio y doc_md ya existen
    with tempfile.TemporaryDirectory() as tmp_rec:
        drv_rec = PlatziDriver.__new__(PlatziDriver)
        drv_rec.USER_AGENT = PlatziDriver.USER_AGENT
        drv_rec.staging_base = tmp_rec
        drv_rec.keep_videos = False
        drv_rec.recheck = True
        drv_rec.max_height = None
        drv_rec.sub_lang = None
        drv_rec.dest_base = tmp_rec
        c_dest = os.path.join(tmp_rec, "CursoTest")
        os.makedirs(os.path.join(c_dest, "NOTEBOOKLM_AUDIOS"), exist_ok=True)
        os.makedirs(os.path.join(c_dest, "DOCS"), exist_ok=True)
        with open(os.path.join(c_dest, "NOTEBOOKLM_AUDIOS", "01_01_Clase 1.m4a"), "wb") as f:
            f.write(b"0" * 2048)
        with open(os.path.join(c_dest, "DOCS", "01_01_Clase 1.md"), "w", encoding="utf-8") as f:
            f.write("# ok")
        html_calls = []
        drv_rec.fetch_html = lambda u: html_calls.append(u) or ""
        drv_rec._save_lesson_resources = lambda *a, **kw: 0
        drv_rec.download_course(
            "https://platzi.com/cursos/demo/",
            c_dest,
            info={"course_id": "1", "title": "CursoTest", "modules": [{"title": "Mod", "materials": [{"id": 1, "title": "Clase 1", "material_type": "video", "url": "/cursos/demo/c1/"}]}]},
        )
        assert len(html_calls) == 0, f"Expected 0 HTML calls, got {html_calls}"

    print(f"  {GREEN}✓{RESET} PlatziDriver: Biblioteca CURSOS/YYYY-MM_, subcarpetas de módulo, retry 429, PDF shield y merge index verificados.")

    # Test 10: Verify ffprobe and ffmpeg availability
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        subprocess.run(["ffprobe", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        print(f"  {GREEN}✓{RESET} Binarios del sistema (ffmpeg, ffprobe) disponibles.")
    except Exception as ex:
        print(f"  {RED}✗ Error verificando binarios ffmpeg: {ex}{RESET}")
        return 1

    # Test 11: AudioMerger concatenates M4A without touching originals & respects limits
    with tempfile.TemporaryDirectory() as tmp_merge:
        c_dir = os.path.join(tmp_merge, "2024-01_Curso Demo")
        a_dir = os.path.join(c_dir, "NOTEBOOKLM_AUDIOS")
        os.makedirs(a_dir, exist_ok=True)
        for idx in (1, 2):
            out_a = os.path.join(a_dir, f"01_0{idx}_Clase_{idx}.m4a")
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "2", "-c:a", "aac", "-b:a", "24k", out_a],
                check=True,
            )
        m_res = AudioMerger.merge_course_audios(c_dir)
        assert m_res["parts"] == 1 and m_res["files"] == 2 and not m_res["skipped"]
        comp_dir = os.path.join(c_dir, "NOTEBOOKLM_COMPLETO")
        assert os.path.isfile(os.path.join(comp_dir, "2024-01_Curso Demo_COMPLETO.m4a"))
        assert os.path.isfile(os.path.join(comp_dir, "INDICE_TIMESTAMPS.txt"))
        assert Transcoder.get_duration(os.path.join(comp_dir, "2024-01_Curso Demo_COMPLETO.m4a")) >= 3.5
        # Idempotent skip
        m_skip = AudioMerger.merge_course_audios(c_dir)
        assert m_skip["skipped"] is True
        # Force multi-part split with tiny max_hours
        m_split = AudioMerger.merge_course_audios(c_dir, max_hours=0.0006, force=True)
        assert m_split["parts"] == 2
        assert len(os.listdir(a_dir)) == 2  # Individuales intactos
        print(f"  {GREEN}✓{RESET} AudioMerger: Consolidado NotebookLM Free, timestamps, idempotencia y split verificados.")

    print(f"\n{BOLD}{GREEN}TODAS LAS PRUEBAS UNITARIAS PASARON EXITOSAMENTE (Exit Code: 0).{RESET}\n")
    return 0


def main():
    parser = argparse.ArgumentParser(
        prog="mega-downloader",
        description="Motor Soberano Universal de Descarga, Conversión y Extracción de Medios para NotebookLM.",
        epilog="Desarrollado bajo Supreme Directive v8.5 & CoHaLo Engineering."
    )
    parser.add_argument("--version", "-v", action="version", version=f"mega-downloader v{VERSION}")

    subparsers = parser.add_subparsers(dest="command", help="Comandos disponibles")

    # Comando 1: url
    p_url = subparsers.add_parser("url", help="Descarga y procesa un enlace individual a Google Drive.")
    p_url.add_argument("link", help="URL de Mega, Sync.com o HTTP.")
    p_url.add_argument("--dest", "-d", required=True, help="Ruta de destino final en Google Drive (ej: /var/www/baiosfera/CURSOS/CENOF/CursoX).")
    p_url.add_argument("--title", "-t", help="Título explícito del curso.")
    p_url.add_argument("--flat", action="store_true", help="Deposita los audios y documentos directamente en la raíz de destino sin subcarpetas.")
    p_url.add_argument("--sequential", "--choose-files", action="store_true", dest="sequential", help="Descarga e ingesta ítem por ítem (--choose-files) con reanudación idempotente ante cuota 403.")

    # Comando 2: scan
    p_scan = subparsers.add_parser("scan", help="Escanea recibos de compra (.txt, .docx) y genera un manifiesto JSON.")
    p_scan.add_argument("dir", nargs="?", default=DEFAULT_RECEIPTS_DIR, help="Carpeta de recibos a escanear.")
    p_scan.add_argument("--output", "-o", default=DEFAULT_MANIFEST_PATH, help="Ruta de guardado del manifiesto JSON.")

    # Comando 3: reprocess
    p_reprocess = subparsers.add_parser("reprocess", help="Sanea un curso existente (remuxing AAC a M4A faststart, videos a speech).")
    p_reprocess.add_argument("course_dir", help="Directorio del curso a sanear en Google Drive o NVMe.")
    p_reprocess.add_argument("--no-purge-subs", action="store_true", help="No purgar subtítulos corruptos.")

    # Comando 4: reprocess-tree
    p_tree = subparsers.add_parser("reprocess-tree", help="Sanea recursivamente cursos contenidos dentro de una carpeta padre.")
    p_tree.add_argument("parent_dir", help="Carpeta contenedora de cursos (ej: CURSOS/MCV, DIGITALMARKETER).")
    p_tree.add_argument("--no-purge-subs", action="store_true", help="No purgar subtítulos corruptos.")

    # Comando 5: purge-subs
    p_purge = subparsers.add_parser("purge-subs", help="Purga físicamente volcados *-subtítulos.txt y WebVTT corruptos en un árbol.")
    p_purge.add_argument("dir", help="Directorio a escanear y purgar.")
    p_purge.add_argument("--dry-run", action="store_true", help="Simulación sin borrar archivos.")

    # Comando 6: status
    subparsers.add_parser("status", help="Muestra el estado del almacenamiento NVMe y Google Drive.")

    # Comando 7: platzi
    p_platzi = subparsers.add_parser("platzi", help="Descarga home, escuela, ruta o curso de Platzi deduplicado por course_id en CURSOS/YYYY-MM_<Título>.")
    p_platzi.add_argument("link", help="URL de Platzi (/home/, /escuela/..., /ruta/... o /cursos/...).")
    p_platzi.add_argument("--cookies", "-c", default=DEFAULT_PLATZI_COOKIES, help="Ruta a cookies.json de Platzi.")
    p_platzi.add_argument("--dest", "-d", default=DEFAULT_PLATZI_DEST, help="Carpeta raíz destino en OneDrive.")
    p_platzi.add_argument("--no-videos", action="store_true", help="Guardar solo audios NotebookLM (.m4a) sin conservar los .mp4.")
    p_platzi.add_argument("--max-height", type=int, default=None, help="Re-codifica el video a esta altura máxima (ej: 360) con libx264 -crf 28 para ahorrar más espacio.")
    p_platzi.add_argument("--limit", type=int, default=None, help="Límite de cursos a descargar (útil para piloto).")
    p_platzi.add_argument("--catalog-only", action="store_true", help="Genera CATALOGO_PLATZI.md y platzi_index.json sin descargar videos ni audios.")
    p_platzi.add_argument("--recheck", action="store_true", help="Fuerza re-verificación clase por clase en cursos ya completados.")
    p_platzi.add_argument("--sub-lang", default=None, help="Idioma de subtítulos HLS a embeber en .mp4 y guardar como .srt (ej: es para English Academy o Portugués; por defecto desactivado).")
    p_platzi.add_argument("--no-subs", action="store_true", help="Desactiva la descarga e incrustación de subtítulos en los videos.")

    # Comando 8: platzi-repair-docs
    p_rep = subparsers.add_parser("platzi-repair-docs", help="Audita DOCS/ existentes, repara PDFs sin extensión y reintenta recursos faltantes.")
    p_rep.add_argument("dir", nargs="*", help="Carpeta raíz o curso de Platzi a auditar.")
    p_rep.add_argument("--cookies", "-c", default=DEFAULT_PLATZI_COOKIES, help="Ruta a cookies.json de Platzi.")
    p_rep.add_argument("--dry-run", action="store_true", help="Solo reporta qué falta o se renombraría sin modificar archivos.")

    # Comando 9: merge-audios
    p_merge = subparsers.add_parser("merge-audios", help="Consolida NOTEBOOKLM_AUDIOS/ de cursos en 1 (o N) fuentes seguras para NotebookLM Free.")
    p_merge.add_argument("dir", nargs="*", help="Carpeta raíz o curso a consolidar.")
    p_merge.add_argument("--max-mb", type=int, default=AudioMerger.DEFAULT_MAX_MB, help="Peso máximo por parte en MB (default: 180).")
    p_merge.add_argument("--max-hours", type=float, default=AudioMerger.DEFAULT_MAX_HOURS, help="Duración máxima por parte en horas (default: 16.0).")
    p_merge.add_argument("--force", action="store_true", help="Regenera consolidados aunque ya existan.")

    # Flags globales de compatibilidad directa
    parser.add_argument("--test", action="store_true", help="Ejecuta el arnés de pruebas unitarias físicas embebido.")
    parser.add_argument("--reprocess-dir", help="Alias directo para --reprocess.")

    args = parser.parse_args()

    if args.test:
        sys.exit(run_tests())

    if args.reprocess_dir:
        Reprocessor.reprocess_course(args.reprocess_dir)
        sys.exit(0)

    if args.command == "url":
        provider = ProviderDriver.detect_provider(args.link)
        title = args.title or os.path.basename(args.dest.rstrip("/"))

        if provider == "platzi":
            driver = PlatziDriver(dest_base=args.dest)
            driver.run(args.link)
            sys.exit(0)

        if provider == "mega" and getattr(args, "sequential", False):
            rc = MegaSequentialDriver.process_sequential(
                args.link,
                args.dest,
                title,
                flat=getattr(args, "flat", False),
            )
            sys.exit(rc)

        staging_dir = os.path.join(DEFAULT_STAGING_BASE, ".staging", f"direct_{Normalizer.sanitize_slug(title)}")

        if provider == "mega":
            ok = ProviderDriver.download_mega(args.link, staging_dir)
        elif provider == "direct":
            ok = ProviderDriver.download_direct(args.link, staging_dir)
        else:
            log(f"Proveedor '{provider}' requiere autenticación dedicada.", "ERROR")
            sys.exit(1)

        if ok:
            processor = CourseProcessor(title, staging_dir, args.dest, flat=getattr(args, "flat", False))
            processor.process()
        else:
            log("Descarga fallida.", "ERROR")
            sys.exit(1)

    elif args.command == "scan":
        ManifestScanner.scan_receipts(args.dir, args.output)

    elif args.command == "reprocess":
        purge = not getattr(args, "no_purge_subs", False)
        Reprocessor.reprocess_course(args.course_dir, purge_subs=purge)

    elif args.command == "reprocess-tree":
        purge = not getattr(args, "no_purge_subs", False)
        Reprocessor.reprocess_tree(args.parent_dir, purge_subs=purge)

    elif args.command == "purge-subs":
        log(f"Iniciando purga de subtítulos en: {args.dir} (dry_run={args.dry_run})...", "ACTION")
        cnt, freed = Sanitizer.purge_garbage_transcripts(args.dir, dry_run=args.dry_run)
        action_word = "Simulados para purga" if args.dry_run else "Purgados físicamente"
        log(f"✅ {action_word}: {cnt} archivos ({freed / (1024 * 1024):.2f} MB liberados).", "INFO")

    elif args.command == "platzi":
        driver = PlatziDriver(
            cookies_path=args.cookies,
            dest_base=args.dest,
            keep_videos=not args.no_videos,
            limit_courses=args.limit,
            max_height=args.max_height,
            catalog_only=args.catalog_only,
            recheck=args.recheck,
            sub_lang=None if args.no_subs else args.sub_lang,
        )
        driver.run(args.link)

    elif args.command == "platzi-repair-docs":
        target_dir = " ".join(args.dir).strip() if args.dir else DEFAULT_PLATZI_DEST
        driver = PlatziDriver(cookies_path=args.cookies, dest_base=target_dir)
        driver.repair_docs(target_dir, dry_run=args.dry_run)

    elif args.command == "merge-audios":
        target_dir = " ".join(args.dir).strip() if args.dir else DEFAULT_PLATZI_DEST
        if os.path.isdir(os.path.join(target_dir, "NOTEBOOKLM_AUDIOS")):
            AudioMerger.merge_course_audios(target_dir, max_mb=args.max_mb, max_hours=args.max_hours, force=args.force)
        else:
            AudioMerger.merge_tree(target_dir, max_mb=args.max_mb, max_hours=args.max_hours, force=args.force)

    elif args.command == "status":
        print(f"\n{BOLD}{CYAN}=== ESTADO DEL ALMACENAMIENTO (FUSE SHIELD) ==={RESET}")
        try:
            st = os.statvfs(DEFAULT_STAGING_BASE)
            free_gb = (st.f_bavail * st.f_frsize) / (1024 ** 3)
            total_gb = (st.f_blocks * st.f_frsize) / (1024 ** 3)
            print(f"  {BOLD}NVMe Localstorage (/var/www/localstorage):{RESET} {free_gb:.1f} GB libres de {total_gb:.1f} GB")
        except Exception:
            pass
        print(f"  {BOLD}Directorio Base Google Drive:{RESET} {DEFAULT_GDRIVE_BASE}")
        print()

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
