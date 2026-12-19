from __future__ import annotations

import base64
from collections import Counter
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
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("VADDA_DATA_DIR", ROOT / "data"))
COURSES_DIR = Path(os.environ.get("VADDA_COURSES_DIR", ROOT / "courses"))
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


def list_courses() -> list[dict[str, Any]]:
    courses = []
    COURSES_DIR.mkdir(parents=True, exist_ok=True)
    for path in sorted(COURSES_DIR.glob("*/course.json")):
        try:
            course = json.loads(path.read_text(encoding="utf-8"))
            slug = path.parent.name
            if course.get("slug") != slug:
                continue
            courses.append(
                {
                    "slug": slug,
                    "title": course["title"],
                    "source_language": course["source_language"],
                    "target_language": course["target_language"],
                    "description": course.get("description", ""),
                }
            )
        except (OSError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
            continue
    return courses


def github_persistence_configured() -> bool:
    return bool(
        _github_setting("VADDA_GITHUB_TOKEN")
        and _github_setting("VADDA_GITHUB_REPOSITORY")
    )


def _github_setting(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value is not None:
        return value.strip()
    try:
        return str(st.secrets.get(name, default)).strip()
    except FileNotFoundError:
        return default


def _github_api(
    token: str,
    endpoint: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        f"https://api.github.com{endpoint}",
        data=body,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Vadda-course-editor",
            **({"Content-Type": "application/json"} if body is not None else {}),
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise OSError(f"GitHub API returned HTTP {error.code}: {detail}") from error


def publish_course_package(course_dir: Path) -> str:
    token = _github_setting("VADDA_GITHUB_TOKEN")
    repository = _github_setting("VADDA_GITHUB_REPOSITORY")
    branch = _github_setting("VADDA_GITHUB_BRANCH", "main")
    if not token or not repository:
        raise ValueError(
            "GitHub persistence is not configured. Set VADDA_GITHUB_TOKEN and "
            "VADDA_GITHUB_REPOSITORY to keep course updates after app restarts."
        )
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("VADDA_GITHUB_REPOSITORY must use the owner/repository format.")
    if not branch:
        raise ValueError("VADDA_GITHUB_BRANCH must name the deployment branch.")

    courses_root = COURSES_DIR.resolve()
    course_dir = course_dir.resolve()
    if course_dir.parent != courses_root or not course_dir.is_dir():
        raise ValueError("Only a course package inside the configured courses directory can be published.")
    slug = course_dir.name
    encoded_branch = quote(branch, safe="")
    api_root = f"/repos/{repository}"
    ref = _github_api(token, f"{api_root}/git/ref/heads/{encoded_branch}")
    head_sha = ref["object"]["sha"]
    head_commit = _github_api(token, f"{api_root}/git/commits/{head_sha}")
    base_tree_sha = head_commit["tree"]["sha"]
    remote_tree_response = _github_api(
        token, f"{api_root}/git/trees/{base_tree_sha}?recursive=1"
    )
    if remote_tree_response.get("truncated"):
        raise OSError("GitHub returned an incomplete repository tree; the course was not published.")
    remote_tree = remote_tree_response["tree"]
    package_prefix = f"courses/{slug}/"

    files = {
        f"{package_prefix}{path.relative_to(course_dir).as_posix()}": path.read_bytes()
        for path in course_dir.rglob("*")
        if path.is_file() and not path.is_symlink()
    }
    entries = []
    for path, content in sorted(files.items()):
        blob = _github_api(
            token,
            f"{api_root}/git/blobs",
            method="POST",
            payload={"content": base64.b64encode(content).decode("ascii"), "encoding": "base64"},
        )
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    for entry in remote_tree:
        if (
            entry.get("type") == "blob"
            and entry.get("path", "").startswith(package_prefix)
            and entry["path"] not in files
        ):
            entries.append({"path": entry["path"], "mode": "100644", "type": "blob", "sha": None})

    tree = _github_api(
        token,
        f"{api_root}/git/trees",
        method="POST",
        payload={"base_tree": base_tree_sha, "tree": entries},
    )
    course = json.loads((course_dir / "course.json").read_text(encoding="utf-8"))
    commit = _github_api(
        token,
        f"{api_root}/git/commits",
        method="POST",
        payload={
            "message": f"Update course: {course['title']}",
            "tree": tree["sha"],
            "parents": [head_sha],
        },
    )
    _github_api(
        token,
        f"{api_root}/git/refs/heads/{encoded_branch}",
        method="PATCH",
        payload={"sha": commit["sha"], "force": False},
    )
    return commit["sha"]


def list_owned_courses(user_id: int) -> list[dict[str, Any]]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM courses WHERE owner_id = ? ORDER BY title COLLATE NOCASE",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_editor_password() -> str:
    password = os.environ.get("VADDA_EDITOR_PASSWORD", "")
    if password:
        return password
    try:
        return str(st.secrets.get("VADDA_EDITOR_PASSWORD", ""))
    except FileNotFoundError:
        return ""


def editor_password_configured() -> bool:
    return bool(get_editor_password())


def authenticate_editor(password: str) -> bool:
    configured_password = get_editor_password()
    return bool(configured_password) and hmac.compare_digest(password, configured_password)


def validate_course_package(course: dict[str, Any]) -> None:
    if not isinstance(course, dict) or course.get("schema_version") != 2:
        raise ValueError("Course JSON must use schema_version 2.")
    slug = course.get("slug")
    if not isinstance(slug, str) or len(slug) > 60 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Course slug must contain lowercase letters, numbers, and hyphens.")
    for field in ("title", "source_language", "target_language"):
        if not isinstance(course.get(field), str) or not course[field].strip():
            raise ValueError(f"Course field '{field}' is required.")
    reading = course.get("reading")
    if not isinstance(reading, dict) or not isinstance(reading.get("paragraphs"), list) or not reading["paragraphs"]:
        raise ValueError("Course needs a reading section with at least one paragraph.")
    if not all(isinstance(text, str) and text.strip() for text in reading["paragraphs"]):
        raise ValueError("Reading paragraphs must be non-empty text.")
    asset_paths = []
    if reading.get("audio"):
        asset_paths.append(reading["audio"])
    flag = course.get("flag")
    if flag:
        asset_paths.append(flag)
    if "lessons" in course:
        lessons = course["lessons"]
        if not isinstance(lessons, list) or not lessons:
            raise ValueError("Course needs at least one lesson.")
        lesson_ids: set[str] = set()
        pages = []
        for lesson in lessons:
            if (
                not isinstance(lesson, dict)
                or not isinstance(lesson.get("title"), str)
                or not lesson["title"].strip()
            ):
                raise ValueError("Every lesson needs a title.")
            if "description" in lesson and not isinstance(lesson["description"], str):
                raise ValueError(f"Description on lesson '{lesson['title']}' must be text.")
            lesson_reading = lesson.get("reading")
            if lesson_reading is not None:
                if (
                    not isinstance(lesson_reading, dict)
                    or not isinstance(lesson_reading.get("paragraphs"), list)
                    or not lesson_reading["paragraphs"]
                    or not all(
                        isinstance(text, str) and text.strip()
                        for text in lesson_reading["paragraphs"]
                    )
                ):
                    raise ValueError(
                        f"Lesson '{lesson['title']}' needs a reading section with non-empty paragraphs."
                    )
                if lesson_reading.get("audio"):
                    asset_paths.append(lesson_reading["audio"])
            lesson_id = lesson.get("id")
            if (
                not isinstance(lesson_id, str)
                or not re.fullmatch(r"[a-z0-9-]+", lesson_id)
                or lesson_id in lesson_ids
            ):
                raise ValueError("Every lesson needs a unique lowercase id.")
            lesson_ids.add(lesson_id)
            lesson_pages = lesson.get("pages")
            if not isinstance(lesson_pages, list) or not lesson_pages:
                raise ValueError(f"Lesson '{lesson['title']}' needs at least one page.")
            pages.extend(lesson_pages)
    else:
        pages = course.get("pages")
        if not isinstance(pages, list) or not pages:
            raise ValueError("Course needs at least one lesson with a learning page.")
    seen_page_ids: set[str] = set()
    supported_exercises = {
        "true_false",
        "rearrange_words",
        "vocabulary_choice",
        "fill_blank",
        "grammar_notes",
        "listen_choice",
    }
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("title"), str) or not page["title"].strip():
            raise ValueError("Every page needs a title.")
        page_id = page.get("id")
        if not isinstance(page_id, str) or not re.fullmatch(r"[a-z0-9-]+", page_id) or page_id in seen_page_ids:
            raise ValueError("Every page needs a unique lowercase id.")
        seen_page_ids.add(page_id)
        vocabulary = page.get("vocabulary", [])
        if not isinstance(vocabulary, list):
            raise ValueError(f"Vocabulary on '{page['title']}' must be a list.")
        for item in vocabulary:
            if not isinstance(item, dict) or not all(
                isinstance(item.get(field), str) and item[field].strip()
                for field in ("word", "translation")
            ):
                raise ValueError(f"Every vocabulary item on '{page['title']}' needs a word and translation.")
            if item.get("audio"):
                asset_paths.append(item["audio"])
        exercises = page.get("exercises", [])
        if not isinstance(exercises, list):
            raise ValueError(f"Exercises on '{page['title']}' must be a list.")
        for exercise in exercises:
            if not isinstance(exercise, dict) or exercise.get("type") not in supported_exercises:
                raise ValueError(f"Unsupported exercise type on '{page['title']}'.")
            kind = exercise["type"]
            if kind == "grammar_notes" and (
                not isinstance(exercise.get("content"), str)
                or not exercise["content"].strip()
            ):
                raise ValueError("Grammar notes need Markdown text.")
            if kind == "true_false" and (
                not isinstance(exercise.get("statement"), str)
                or not isinstance(exercise.get("answer"), bool)
            ):
                raise ValueError("True/false exercises need a statement and boolean answer.")
            if kind == "rearrange_words" and (
                not isinstance(exercise.get("words"), list)
                or not isinstance(exercise.get("answer"), list)
                or not exercise["words"]
            ):
                raise ValueError("Rearrange exercises need words and an answer sequence.")
            if kind == "rearrange_words" and (
                not all(isinstance(word, str) and word.strip() for word in exercise["words"])
                or not all(isinstance(word, str) and word.strip() for word in exercise["answer"])
                or Counter(exercise["words"]) != Counter(exercise["answer"])
            ):
                raise ValueError(
                    "Rearrange exercises need the same words and phrases in both lists."
                )
            if kind == "vocabulary_choice" and (
                not isinstance(exercise.get("options"), list)
                or len(exercise["options"]) < 2
                or type(exercise.get("correct")) is not int
                or not 0 <= exercise["correct"] < len(exercise["options"])
            ):
                raise ValueError("Vocabulary choice exercises need options and a valid correct index.")
            if kind == "vocabulary_choice" and not all(
                isinstance(option, dict) and isinstance(option.get("text"), str)
                for option in exercise["options"]
            ):
                raise ValueError("Vocabulary choices need text labels.")
            if kind == "listen_choice" and (
                not isinstance(exercise.get("options"), list)
                or len(exercise["options"]) < 2
                or type(exercise.get("correct")) is not int
                or not 0 <= exercise["correct"] < len(exercise["options"])
            ):
                raise ValueError("Listen-and-choose exercises need at least two options and a valid answer.")
            if kind == "listen_choice" and not all(
                isinstance(option, dict) and isinstance(option.get("text"), str)
                and option["text"].strip()
                for option in exercise["options"]
            ):
                raise ValueError("Listen-and-choose options need text labels.")
            if kind == "listen_choice" and not (
                isinstance(exercise.get("audio"), str) and exercise["audio"].strip()
            ):
                raise ValueError("Listen-and-choose exercises need a recording.")
            if kind == "fill_blank" and (
                not isinstance(exercise.get("prompt"), str)
                or not isinstance(exercise.get("answer"), str)
            ):
                raise ValueError("Fill-in-the-blank exercises need a prompt and answer.")
            if exercise.get("audio"):
                asset_paths.append(exercise["audio"])
    for asset in asset_paths:
        if not isinstance(asset, str):
            raise ValueError("Course media paths must be strings.")
        parts = Path(asset).parts
        if (
            Path(asset).is_absolute()
            or ".." in parts
            or (asset.startswith("audios/") and Path(asset).suffix.lower() not in ALLOWED_AUDIO_EXTENSIONS)
            or (not asset.startswith("audios/") and Path(asset).name != asset)
        ):
            raise ValueError(f"Invalid course media path: {asset}")


def save_course_package(
    course: dict[str, Any],
    *,
    audio_uploads: list[tuple[str, bytes]] | None = None,
    flag_upload: tuple[str, bytes] | None = None,
) -> Path:
    validate_course_package(course)
    slug = course["slug"]
    course_dir = course_directory(slug)
    audio_dir = course_dir / "audios"
    audio_dir.mkdir(parents=True, exist_ok=True)

    uploads = audio_uploads or []
    for filename, content in uploads:
        if Path(filename).suffix.lower() not in ALLOWED_AUDIO_EXTENSIONS:
            raise ValueError(f"{filename}: unsupported audio format.")
        if len(content) > MAX_AUDIO_BYTES:
            raise ValueError(f"{filename}: audio clips must be 15 MB or smaller.")
    if flag_upload is not None:
        filename, content = flag_upload
        if Path(filename).suffix.lower() not in ALLOWED_FLAG_EXTENSIONS:
            raise ValueError("Use a PNG, JPG, JPEG, or WEBP image for the course flag.")
        if len(content) > MAX_FLAG_BYTES:
            raise ValueError("Course flag images must be 3 MB or smaller.")

    uploaded_paths: dict[str, str] = {}
    for filename, content in uploads:
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(filename).name).strip(".-")
        if not safe_name or safe_name in {".", ".."}:
            raise ValueError(f"{filename}: invalid audio filename.")
        if safe_name in uploaded_paths.values():
            raise ValueError(f"Two audio uploads resolve to the same filename: {safe_name}")
        (audio_dir / safe_name).write_bytes(content)
        uploaded_paths[filename] = f"audios/{safe_name}"

    def update_uploaded_references(value: Any) -> None:
        if isinstance(value, dict):
            audio = value.get("audio")
            if isinstance(audio, str):
                for original_name, saved_path in uploaded_paths.items():
                    if audio == f"audios/{original_name}":
                        value["audio"] = saved_path
                        break
            for child in value.values():
                update_uploaded_references(child)
        elif isinstance(value, list):
            for child in value:
                update_uploaded_references(child)

    update_uploaded_references(course)
    if flag_upload:
        filename, content = flag_upload
        extension = Path(filename).suffix.lower()
        flag_name = f"flag{extension}"
        (course_dir / flag_name).write_bytes(content)
        course["flag"] = flag_name

    temporary_path = course_dir / "course.json.tmp"
    temporary_path.write_text(json.dumps(course, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary_path.replace(course_dir / "course.json")
    return course_dir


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
