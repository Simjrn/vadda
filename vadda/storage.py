from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("VADDA_DATA_DIR", ROOT / "data"))
COURSES_DIR = DATA_DIR / "courses"
DATABASE_PATH = DATA_DIR / "vadda.sqlite3"
PASSWORD_ITERATIONS = 310_000
MAX_AUDIO_BYTES = 15 * 1024 * 1024
MAX_FLAG_BYTES = 3 * 1024 * 1024
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac"}
ALLOWED_FLAG_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database() -> None:
    with connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS courses (
                slug TEXT PRIMARY KEY,
                owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                source_language TEXT NOT NULL,
                target_language TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                is_public INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )


def _password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )


def create_user(username: str, password: str) -> int:
    normalized = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", normalized):
        raise ValueError("Username must be 3–30 letters, numbers, dots, dashes, or underscores.")
    if len(password) < 10:
        raise ValueError("Use a password with at least 10 characters.")

    salt = secrets.token_bytes(16)
    try:
        with connect() as connection:
            cursor = connection.execute(
                "INSERT INTO users (username, password_hash, password_salt) VALUES (?, ?, ?)",
                (
                    normalized,
                    _password_digest(password, salt).hex(),
                    salt.hex(),
                ),
            )
            return int(cursor.lastrowid)
    except sqlite3.IntegrityError as error:
        raise ValueError("That username is already taken.") from error


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    with connect() as connection:
        user = connection.execute(
            "SELECT id, username, password_hash, password_salt FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
    if user is None:
        return None

    candidate = _password_digest(password, bytes.fromhex(user["password_salt"]))
    if not hmac.compare_digest(candidate.hex(), user["password_hash"]):
        return None
    return {"id": user["id"], "username": user["username"]}


def course_slug(title: str) -> str:
    normalized = unicodedata.normalize("NFKD", title)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")
    if not slug or len(slug) > 60:
        raise ValueError("Course name must produce a slug of 1–60 characters.")
    return slug


def list_courses(user_id: int) -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT c.*, u.username AS owner_name
            FROM courses c JOIN users u ON u.id = c.owner_id
            WHERE c.is_public = 1 OR c.owner_id = ?
            ORDER BY c.updated_at DESC, c.title COLLATE NOCASE
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_owned_courses(user_id: int) -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM courses WHERE owner_id = ? ORDER BY title COLLATE NOCASE",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_course(
    *,
    owner_id: int,
    title: str,
    folder_id: str | None = None,
    source_language: str,
    target_language: str,
    description: str,
    units: list[dict[str, Any]],
    is_public: bool,
    existing_slug: str | None = None,
    flag: tuple[str, bytes] | None = None,
    audio_uploads: dict[str, tuple[str, bytes]] | None = None,
) -> tuple[str, dict[str, Any]]:
    title = title.strip()
    source_language = source_language.strip()
    target_language = target_language.strip()
    if not title or not source_language or not target_language:
        raise ValueError("Course title and both language names are required.")
    if not units or not any(unit.get("items") for unit in units):
        raise ValueError("Add at least one vocabulary item before saving.")

    slug = existing_slug or folder_id or course_slug(title)
    if len(slug) > 60 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Invalid course identifier.")
    with connect() as connection:
        owner = connection.execute(
            "SELECT owner_id FROM courses WHERE slug = ?", (slug,)
        ).fetchone()
        if owner and (existing_slug != slug or owner["owner_id"] != owner_id):
            raise ValueError("That course name is already in use.")

    unit_titles: set[str] = set()
    has_complete_item = False
    for unit in units:
        unit_title = str(unit.get("title", "")).strip()
        if unit_title and unit_title in unit_titles:
            raise ValueError("Each lesson needs a unique title.")
        if unit_title:
            unit_titles.add(unit_title)
        for item in unit.get("items", []):
            word = str(item.get("word", "")).strip()
            translation = str(item.get("translation", "")).strip()
            if bool(word) != bool(translation):
                raise ValueError("Every vocabulary item needs both a word and a translation.")
            has_complete_item |= bool(word and translation)
    if not has_complete_item:
        raise ValueError("Add at least one complete vocabulary item.")

    uploads = audio_uploads or {}
    for filename, content in uploads.values():
        if Path(filename).suffix.lower() not in ALLOWED_AUDIO_EXTENSIONS:
            raise ValueError(f"{filename}: unsupported audio format.")
        if len(content) > MAX_AUDIO_BYTES:
            raise ValueError(f"{filename}: audio clips must be 15 MB or smaller.")
    if flag is not None:
        filename, content = flag
        if Path(filename).suffix.lower() not in ALLOWED_FLAG_EXTENSIONS:
            raise ValueError("Use a PNG, JPG, JPEG, or WEBP image for the course flag.")
        if len(content) > MAX_FLAG_BYTES:
            raise ValueError("Course flag images must be 3 MB or smaller.")

    course_dir = COURSES_DIR / slug
    audio_dir = course_dir / "audios"
    audio_dir.mkdir(parents=True, exist_ok=True)
    audio_paths: dict[str, str] = {}
    for key, (filename, content) in uploads.items():
        extension = Path(filename).suffix.lower()
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(filename).name).strip(".-")
        if not safe_name:
            raise ValueError(f"{filename}: invalid audio filename.")
        destination = f"{secrets.token_hex(4)}-{safe_name}"
        (audio_dir / destination).write_bytes(content)
        audio_paths[key] = f"audios/{destination}"

    if flag is not None:
        filename, content = flag
        extension = Path(filename).suffix.lower()
        flag_name = f"flag{extension}"
        (course_dir / flag_name).write_bytes(content)
    else:
        previous = load_course(slug) if existing_slug else None
        flag_name = previous.get("flag") if previous else None

    cleaned_units: list[dict[str, Any]] = []
    for unit_index, unit in enumerate(units):
        cleaned_items = []
        for item_index, item in enumerate(unit.get("items", [])):
            word = str(item.get("word", "")).strip()
            translation = str(item.get("translation", "")).strip()
            example = str(item.get("example", "")).strip()
            if not word and not translation:
                continue
            audio_key = f"{unit_index}:{item_index}"
            audio = audio_paths.get(audio_key) or item.get("audio")
            cleaned_items.append(
                {
                    "word": word,
                    "translation": translation,
                    "example": example,
                    "audio": audio,
                }
            )
        if cleaned_items:
            cleaned_units.append(
                {"title": str(unit.get("title", "")).strip() or f"Lesson {unit_index + 1}", "items": cleaned_items}
            )
    if not cleaned_units:
        raise ValueError("Add at least one complete vocabulary item.")

    course = {
        "schema_version": 1,
        "slug": slug,
        "title": title,
        "source_language": source_language,
        "target_language": target_language,
        "description": description.strip(),
        "flag": flag_name,
        "units": cleaned_units,
    }

    with connect() as connection:
        connection.execute(
            """
            INSERT INTO courses (slug, owner_id, title, source_language, target_language, description, is_public)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                title = excluded.title,
                source_language = excluded.source_language,
                target_language = excluded.target_language,
                description = excluded.description,
                is_public = excluded.is_public,
                updated_at = CURRENT_TIMESTAMP
            """,
            (slug, owner_id, title, source_language, target_language, description.strip(), int(is_public)),
        )

    temporary_path = course_dir / "course.json.tmp"
    temporary_path.write_text(
        json.dumps(course, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary_path.replace(course_dir / "course.json")
    return slug, course


def load_course(slug: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Invalid course identifier.")
    path = COURSES_DIR / slug / "course.json"
    course = json.loads(path.read_text(encoding="utf-8"))
    if course.get("slug") != slug:
        raise ValueError("Course file does not match its course identifier.")
    return course


def course_directory(slug: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Invalid course identifier.")
    return COURSES_DIR / slug


def delete_course(slug: str, owner_id: int) -> None:
    with connect() as connection:
        cursor = connection.execute(
            "DELETE FROM courses WHERE slug = ? AND owner_id = ?", (slug, owner_id)
        )
        if cursor.rowcount == 0:
            raise ValueError("Course not found or you do not own it.")
    import shutil

    directory = course_directory(slug)
    if directory.exists():
        shutil.rmtree(directory)
