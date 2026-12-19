from __future__ import annotations

import html
import json
from pathlib import Path

import streamlit as st

from vadda import storage


def inject_styles() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');
        :root { --ink:#172b24; --muted:#75847b; --green:#245c47; --lime:#d8f36a; --paper:#f6f7f2; }
        html, body, [class*="css"] { font-family:'DM Sans',sans-serif; color:var(--ink); }
        .stApp { background:var(--paper); }
        [data-testid="stSidebar"] { background:#edf0e8; border-right:1px solid #e1e6dc; }
        [data-testid="stSidebar"] h1 { font-family:Manrope,sans-serif; font-size:1.75rem; letter-spacing:-.06em; }
        h1,h2,h3 { font-family:Manrope,sans-serif; letter-spacing:-.045em; }
        h1 { font-size:2.55rem; }
        .hero { background:#245c47; color:white; border-radius:24px; padding:2.2rem 2.4rem; margin:.2rem 0 1.6rem; }
        .hero h1 { color:white; font-size:2.5rem; margin:.2rem 0 .65rem; }
        .hero p { color:#d5e5dc; max-width:650px; font-size:1.05rem; }
        .eyebrow { color:#bcd38a; font-size:.75rem; letter-spacing:.16em; font-weight:700; text-transform:uppercase; }
        .metric-card { background:white; border:1px solid #e9ece5; border-radius:18px; padding:1.15rem 1.3rem; min-height:110px; }
        .metric-card .number { font:800 1.9rem Manrope,sans-serif; color:#245c47; }
        .metric-card .label { font-size:.86rem; color:#75847b; }
        .course-card { background:white; border:1px solid #e9ece5; border-radius:18px; padding:1.2rem; min-height:150px; }
        .course-flag { font-size:2rem; }
        .small-muted { color:#75847b; font-size:.88rem; }
        div.stButton > button[kind="primary"] { background:#245c47; border-color:#245c47; border-radius:12px; }
        div.stButton > button { border-radius:12px; }
        div[data-testid="stForm"] { background:white; border:1px solid #e9ece5; padding:1.2rem; border-radius:18px; }
        .stProgress > div > div { background:#245c47; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_auth() -> None:
    left, right = st.columns([1.05, 0.95], gap="large")
    with left:
        st.markdown(
            """
            <div class="hero" style="min-height:390px;display:flex;flex-direction:column;justify-content:center">
              <div class="eyebrow">Small steps. Real fluency.</div>
              <h1>Make a little room<br>for a new language.</h1>
              <p>Learn through bite-sized lessons, listen closely, and build fluency a little at a time.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("### A learning space that grows with you")
        st.caption("Follow structured courses built by the Vadda teaching team.")
    with right:
        st.write("")
        st.write("")
        mode = st.radio("Welcome", ["Sign in", "Create account"], horizontal=True)
        with st.form("auth_form", clear_on_submit=False):
            username = st.text_input("Username", placeholder="your-name")
            password = st.text_input("Password", type="password")
            if mode == "Create account":
                confirm = st.text_input("Confirm password", type="password")
                st.caption("Usernames are public. Passwords must be at least 10 characters.")
            else:
                confirm = None
            submitted = st.form_submit_button(
                "Create account" if mode == "Create account" else "Sign in",
                type="primary",
                width="stretch",
            )
        if submitted:
            try:
                if mode == "Create account":
                    if password != confirm:
                        raise ValueError("The passwords do not match.")
                    user_id = storage.create_user(username, password)
                    st.session_state.user = {"id": user_id, "username": username.strip()}
                    st.success("Your account is ready.")
                    st.rerun()
                user = storage.authenticate_user(username, password)
                if not user:
                    st.error("Those sign-in details don't match an account.")
                else:
                    st.session_state.user = user
                    st.rerun()
            except ValueError as error:
                st.error(str(error))


def course_flag(slug: str) -> Path | None:
    directory = storage.course_directory(slug)
    flag = storage.load_course(slug).get("flag")
    flag_path = directory / flag if flag and Path(flag).name == flag else None
    return flag_path if flag_path and flag_path.is_file() else None


def play_audio(path: Path) -> None:
    audio_formats = {
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".ogg": "audio/ogg",
        ".m4a": "audio/mp4",
        ".aac": "audio/aac",
        ".flac": "audio/flac",
    }
    st.audio(path.read_bytes(), format=audio_formats.get(path.suffix.lower(), "audio/wav"))


def show_library(user: dict) -> None:
    st.markdown('<div class="eyebrow">Your learning library</div>', unsafe_allow_html=True)
    st.title("Choose a course")
    st.caption("Follow a complete course with a reading, vocabulary pages, and interactive exercises.")
    courses = storage.list_courses(user["id"])
    if not courses:
        st.info("There are no built-in courses yet.")
        return
    columns = st.columns(2)
    for index, course in enumerate(courses):
        with columns[index % 2]:
            saved_course = storage.load_course(course["slug"])
            lessons = saved_course.get("lessons")
            if lessons is None:
                pages = saved_course.get("pages", [])
                lesson_count = 1 if pages else 0
            else:
                pages = [page for lesson in lessons for page in lesson.get("pages", [])]
                lesson_count = len(lessons)
            word_count = sum(len(page.get("vocabulary", [])) for page in pages)
            flag_path = course_flag(course["slug"])
            if flag_path:
                st.image(flag_path, width=56)
            title = html.escape(course["title"])
            source_language = html.escape(course["source_language"])
            target_language = html.escape(course["target_language"])
            description = html.escape(course["description"] or "A guided course by the Vadda team.")
            st.markdown(
                f"""
                <div class="course-card">
                  <div class="course-flag">{html.escape(saved_course.get('flag_emoji', '🌍')) if not flag_path else ''}</div>
                  <h3 style="margin:.4rem 0">{title}</h3>
                  <div class="small-muted">{source_language} → {target_language} · {lesson_count} lessons · {len(pages)} pages · {word_count} words</div>
                  <p>{description}</p>
                  <div class="small-muted">Structured course · reading, vocabulary and exercises</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Open course", key=f"open-{course['slug']}", type="primary", width="stretch"):
                st.session_state.selected_course = course["slug"]
                st.session_state.pop("selected_lesson", None)
                st.session_state.navigate_to = "Learn"
                st.rerun()
            st.write("")


def show_lesson() -> None:
    slug = st.session_state.get("selected_course")
    if not slug:
        st.info("Choose a course from your library to get started.")
        return
    try:
        course = storage.load_course(slug)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        st.error(f"Could not open this course: {error}")
        return
    st.markdown(
        f'<div class="eyebrow">{html.escape(course["source_language"])} → {html.escape(course["target_language"])}</div>',
        unsafe_allow_html=True,
    )
    flag_path = course_flag(slug)
    if flag_path:
        st.image(flag_path, width=64)
    st.title(course["title"])
    st.caption(course.get("description", ""))
    lessons = course.get("lessons")
    if lessons is None:
        lessons = [{"id": "course-pages", "title": "Course pages", "pages": course.get("pages", [])}]
    if not lessons:
        st.info("This course has no lessons yet.")
        return
    selected_lesson_id = st.session_state.get("selected_lesson")
    selected_lesson = next(
        (lesson for lesson in lessons if lesson["id"] == selected_lesson_id),
        None,
    )

    if selected_lesson is None:
        st.session_state.pop("selected_lesson", None)
        st.subheader("Choose a lesson")
        columns = st.columns(2)
        for index, lesson in enumerate(lessons):
            with columns[index % 2]:
                with st.container(border=True):
                    st.markdown(f"### {lesson['title']}")
                    if lesson.get("description"):
                        st.write(lesson["description"])
                    st.caption(f"{len(lesson.get('pages', []))} pages")
                    if st.button(
                        "Start lesson",
                        key=f"start-lesson-{slug}-{lesson['id']}",
                        type="primary",
                        width="stretch",
                    ):
                        st.session_state.selected_lesson = lesson["id"]
                        st.rerun()
        return

    if st.button("← All lessons", key=f"back-to-lessons-{slug}"):
        st.session_state.pop("selected_lesson", None)
        st.rerun()
    st.subheader(selected_lesson["title"])
    if selected_lesson.get("description"):
        st.caption(selected_lesson["description"])
    reading = selected_lesson.get("reading", course.get("reading", {}))
    st.subheader(reading.get("title", "Listen and read"))
    reading_audio = reading.get("audio") or course.get("reading", {}).get("audio")
    if reading_audio:
        audio_path = storage.course_directory(slug) / reading_audio
        course_dir = storage.course_directory(slug).resolve()
        audio_path = audio_path.resolve()
        if audio_path.is_relative_to(course_dir) and audio_path.is_file():
            play_audio(audio_path)
    else:
        st.caption("Reading audio will appear here when the course clip is added.")
    for paragraph in reading.get("paragraphs", []):
        st.write(paragraph)

    pages = selected_lesson.get("pages", [])
    if not pages:
        st.info("This lesson has no pages yet.")
        return
    page_titles = [page["title"] for page in pages]
    page_tabs = st.tabs(page_titles, key=f"course-pages-{slug}-{selected_lesson['id']}")
    for page_index, (page, page_tab) in enumerate(zip(pages, page_tabs)):
        with page_tab:
            st.progress((page_index + 1) / len(pages), text=f"Page {page_index + 1} of {len(pages)}")
            st.header(page["title"])
            vocabulary = page.get("vocabulary", [])
            if vocabulary:
                st.subheader("Vocabulary")
                for item_index, item in enumerate(vocabulary):
                    with st.container(border=True):
                        left, right = st.columns([3, 1])
                        with left:
                            st.markdown(f"**{item.get('emoji', '📖')} {item['word']}**")
                            st.write(item["translation"])
                            if item.get("example"):
                                st.caption(item["example"])
                        with right:
                            audio = item.get("audio")
                            if isinstance(audio, str):
                                audio_path = (storage.course_directory(slug) / audio).resolve()
                                course_dir = storage.course_directory(slug).resolve()
                                if audio_path.is_relative_to(course_dir) and audio_path.is_file():
                                    play_audio(audio_path)
            for exercise_index, exercise in enumerate(page.get("exercises", [])):
                render_exercise(slug, selected_lesson["id"], page_index, exercise_index, exercise)


def render_exercise(slug: str, lesson_id: str, page_index: int, exercise_index: int, exercise: dict) -> None:
    key = f"{slug}-{lesson_id}-{page_index}-{exercise_index}"
    kind = exercise["type"]
    st.divider()
    st.markdown(f"**Exercise {exercise_index + 1}**")
    if kind == "true_false":
        st.write(exercise["statement"])
        answer = st.radio("True or false?", ["True", "False"], key=f"true-false-{key}")
        is_correct = (answer == "True") == exercise["answer"]
    elif kind == "rearrange_words":
        st.write(exercise.get("prompt", "Put the words in the correct order."))
        answer = st.text_input("Write the complete sentence", key=f"rearrange-{key}")
        expected = " ".join(exercise["answer"])
        is_correct = " ".join(answer.split()).casefold() == expected.casefold()
        st.caption("Words: " + " · ".join(exercise["words"]))
    elif kind == "vocabulary_choice":
        st.write(exercise["prompt"])
        options = exercise["options"]
        answer = st.radio(
            "Choose the matching meaning",
            list(enumerate(options)),
            format_func=lambda option: f"{option[1].get('emoji', '🖼️')} {option[1]['text']}",
            key=f"vocabulary-choice-{key}",
        )
        is_correct = answer[0] == exercise["correct"]
    else:
        st.write(exercise["prompt"])
        answer = st.text_input("Fill in the blank", key=f"fill-blank-{key}")
        is_correct = answer.strip().casefold() == exercise["answer"].strip().casefold()
    if st.button("Check answer", key=f"check-{key}"):
        if is_correct:
            st.success("Correct — ¡muy bien!")
        else:
            st.error("Not quite. Try again.")
        if exercise.get("explanation"):
            st.caption(exercise["explanation"])


def empty_course() -> dict:
    return {
        "schema_version": 2,
        "slug": "new-course",
        "title": "New course",
        "source_language": "English",
        "target_language": "Spanish",
        "description": "",
        "flag": None,
        "reading": {
            "title": "Listen and read",
            "audio": None,
            "paragraphs": ["Add the course reading here."],
        },
        "lessons": [
            {
                "id": "lesson-1",
                "title": "Lesson 1",
                "description": "",
                "pages": [
                    {
                        "id": "page-1",
                        "title": "Page 1",
                        "vocabulary": [],
                        "exercises": [],
                    }
                ],
            }
        ],
    }


def show_editor_route() -> None:
    if not st.session_state.get("editor_authenticated"):
        st.title("Course editor")
        if not storage.editor_password_configured():
            st.error("The editor is locked. Set VADDA_EDITOR_PASSWORD to enable creator access.")
            return
        with st.form("editor_access"):
            password = st.text_input("Editor passcode", type="password")
            submitted = st.form_submit_button("Unlock editor", type="primary")
        if submitted:
            if storage.authenticate_editor(password):
                st.session_state.editor_authenticated = True
                st.rerun()
            else:
                st.error("That passcode is not correct.")
        return

    st.markdown('<div class="eyebrow">Vadda course authoring</div>', unsafe_allow_html=True)
    st.title("Course editor")
    if st.button("Lock editor", key="lock-editor"):
        st.session_state.pop("editor_authenticated", None)
        st.rerun()
    st.caption("This authoring URL is protected by the shared editor passcode.")
    st.info("Edit the JSON directly. Link narration with `reading.audio: \"audios/clip.mp3\"`; upload that clip below.")
    courses = storage.list_courses(user_id=0)
    package_labels = ["Create a new course"] + [
        f"{course['title']} · {course['slug']}" for course in courses
    ]
    package_slugs = [None] + [course["slug"] for course in courses]
    package_tabs = st.tabs(package_labels, key="course-package-tabs")

    for slug, package_tab in zip(package_slugs, package_tabs):
        with package_tab:
            original = storage.load_course(slug) if slug else empty_course()
            initial_json = json.dumps(original, ensure_ascii=False, indent=2)

            with st.form(f"package_editor-{slug or 'new'}"):
                course_json = st.text_area(
                    "Course JSON",
                    value=initial_json,
                    height=560,
                    help="Edit the complete structured course. See README.md for the schema and exercise types.",
                    key=f"course-json-{slug or 'new'}",
                )
                audio_files = st.file_uploader(
                    "Upload audio clips referenced by the JSON (MP3, WAV, OGG, M4A, AAC, FLAC)",
                    type=["mp3", "wav", "ogg", "m4a", "aac", "flac"],
                    accept_multiple_files=True,
                    key=f"course-audio-{slug or 'new'}",
                )
                flag_file = st.file_uploader(
                    "Course flag image (PNG, JPG, WEBP)",
                    type=["png", "jpg", "jpeg", "webp"],
                    key=f"course-flag-{slug or 'new'}",
                )
                save = st.form_submit_button("Save built-in course", type="primary", width="stretch")

            if save:
                try:
                    course = json.loads(course_json)
                    flag_upload = (flag_file.name, flag_file.getvalue()) if flag_file else None
                    uploads = [(file.name, file.getvalue()) for file in audio_files or []]
                    saved_directory = storage.save_course_package(
                        course, audio_uploads=uploads, flag_upload=flag_upload
                    )
                    st.success(f"Saved built-in course package: {saved_directory.name}/course.json")
                except (json.JSONDecodeError, OSError, ValueError) as error:
                    st.error(f"Could not save course: {error}")


def show_home() -> None:
    storage.initialize_database()
    inject_styles()
    user = st.session_state.get("user")
    if not user:
        show_auth()
        return

    if "navigate_to" in st.session_state:
        st.session_state.page = st.session_state.pop("navigate_to")

    with st.sidebar:
        st.markdown("# 🌿 Vadda")
        st.caption("Language learning, made together.")
        st.divider()
        st.markdown(f"**{user['username']}**")
        page = st.radio(
            "Navigate",
            ["My courses", "Learn"],
            key="page",
            label_visibility="collapsed",
        )
        st.divider()
        st.caption("Made for curious learners.")
        if st.button("Sign out", width="stretch"):
            st.session_state.pop("user", None)
            st.session_state.pop("selected_course", None)
            st.rerun()

    if page == "My courses":
        show_library(user)
    else:
        show_lesson()


if __name__ == "__main__":
    storage.initialize_database()
    st.set_page_config(
        page_title="Vadda — language learning",
        page_icon="🌿",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.navigation(
        [
            st.Page(show_home, title="Vadda", default=True),
            st.Page("pages/editor.py", title="Course editor", url_path="editor"),
        ],
        position="hidden",
    ).run()
