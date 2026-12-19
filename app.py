from __future__ import annotations

import html
import json
from pathlib import Path

import streamlit as st

from vadda import storage


st.set_page_config(
    page_title="Vadda — language learning",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded",
)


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
              <p>Learn with bite-sized lessons, listen closely, and build courses for the languages you love.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("### A learning space that grows with you")
        st.caption("Practice at your pace, or publish a course and share it with the community.")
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


def show_library(user: dict) -> None:
    st.markdown('<div class="eyebrow">Your learning library</div>', unsafe_allow_html=True)
    st.title("Choose your next lesson")
    st.caption("Pick up where you left off, or explore a course shared by the community.")
    courses = storage.list_courses(user["id"])
    owned = storage.list_owned_courses(user["id"])
    c1, c2, c3 = st.columns(3)
    for column, number, label in zip(
        (c1, c2, c3),
        (len(courses), len(owned), sum(len(u.get("items", [])) for course in courses for u in storage.load_course(course["slug"]).get("units", []))),
        ("Available courses", "Your courses", "Words to discover"),
    ):
        column.markdown(
            f'<div class="metric-card"><div class="number">{number}</div><div class="label">{label}</div></div>',
            unsafe_allow_html=True,
        )
    st.write("")
    if not courses:
        st.info("There are no courses yet. Start by creating one in the Course editor.")
        return
    columns = st.columns(2)
    for index, course in enumerate(courses):
        with columns[index % 2]:
            saved_course = storage.load_course(course["slug"])
            units = saved_course.get("units", [])
            word_count = sum(len(unit.get("items", [])) for unit in units)
            flag_path = course_flag(course["slug"])
            if flag_path:
                st.image(flag_path, width=56)
            title = html.escape(course["title"])
            source_language = html.escape(course["source_language"])
            target_language = html.escape(course["target_language"])
            description = html.escape(course["description"] or "A community-made language course.")
            owner_name = html.escape(course["owner_name"])
            st.markdown(
                f"""
                <div class="course-card">
                  <div class="course-flag">{'🌍' if not flag_path else ''}</div>
                  <h3 style="margin:.4rem 0">{title}</h3>
                  <div class="small-muted">{source_language} → {target_language} · {len(units)} lessons · {word_count} words</div>
                  <p>{description}</p>
                  <div class="small-muted">By {owner_name}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Open course", key=f"open-{course['slug']}", type="primary", width="stretch"):
                st.session_state.selected_course = course["slug"]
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
    units = course.get("units", [])
    if not units:
        st.info("This course has no lessons yet.")
        return
    unit_titles = [unit["title"] for unit in units]
    chosen_title = st.selectbox("Lesson", unit_titles)
    unit = units[unit_titles.index(chosen_title)]
    items = unit.get("items", [])
    if not items:
        st.info("This lesson is empty.")
        return
    st.caption(f"{len(items)} words in this lesson")
    st.subheader("Learn")
    for index, item in enumerate(items, start=1):
        with st.container(border=True):
            left, right = st.columns([3, 1])
            with left:
                st.markdown(f"**{index:02} · {item['word']}**")
                st.write(item["translation"])
                if item.get("example"):
                    st.caption(item["example"])
            with right:
                audio = item.get("audio")
                audio_path = storage.course_directory(slug) / audio if isinstance(audio, str) else None
                if audio_path:
                    course_dir = storage.course_directory(slug).resolve()
                    audio_path = audio_path.resolve()
                if audio_path and audio_path.is_relative_to(course_dir) and audio_path.is_file():
                    audio_format = {
                        ".mp3": "audio/mpeg",
                        ".wav": "audio/wav",
                        ".ogg": "audio/ogg",
                        ".m4a": "audio/mp4",
                        ".aac": "audio/aac",
                        ".flac": "audio/flac",
                    }.get(audio_path.suffix.lower(), "audio/wav")
                    st.audio(audio_path.read_bytes(), format=audio_format)
    if len(items) > 1:
        st.divider()
        st.subheader("Quick practice")
        practice_item = st.selectbox(
            "What does this word mean?",
            items,
            format_func=lambda item: item["word"],
            key=f"practice-word-{slug}-{chosen_title}",
        )
        choices = list(dict.fromkeys([practice_item["translation"], *[
            item["translation"] for item in items if item is not practice_item
        ]]))
        answer = st.radio("Choose the translation", choices, key=f"practice-answer-{slug}-{chosen_title}")
        if st.button("Check answer", key=f"check-{slug}-{chosen_title}"):
            if answer == practice_item["translation"]:
                st.success("Correct — nice work!")
            else:
                st.info(f"Not quite. **{practice_item['word']}** means **{practice_item['translation']}**.")


def read_editor_rows(slug: str | None, unit_title: str | None) -> list[dict]:
    if not slug or not unit_title:
        return [{"word": "", "translation": "", "example": "", "audio": None}]
    try:
        course = storage.load_course(slug)
        unit = next((unit for unit in course.get("units", []) if unit["title"] == unit_title), None)
        items = unit.get("items", []) if unit else []
        return items or [{"word": "", "translation": "", "example": "", "audio": None}]
    except (OSError, ValueError, json.JSONDecodeError):
        return [{"word": "", "translation": "", "example": "", "audio": None}]


def show_editor(user: dict) -> None:
    st.markdown('<div class="eyebrow">Build and share</div>', unsafe_allow_html=True)
    st.title("Course editor")
    st.caption("Create a course package with a JSON lesson file, an optional flag, and linked audio clips.")
    owned = storage.list_owned_courses(user["id"])
    labels = {"Create a new course": None}
    labels.update({f"Edit · {course['title']}": course["slug"] for course in owned})
    selected_label = st.selectbox("Course", list(labels))
    selected_slug = labels[selected_label]
    existing = storage.load_course(selected_slug) if selected_slug else {}
    existing_units = existing.get("units", [])
    unit_choice = st.selectbox(
        "Lesson to edit",
        [unit["title"] for unit in existing_units] + ["＋ Add lesson"],
        key=f"unit-choice-{selected_slug or 'new'}",
    )
    selected_unit_title = None if unit_choice == "＋ Add lesson" else unit_choice

    with st.form("course_details"):
        first, second = st.columns(2)
        with first:
            title = st.text_input("Course name", value=existing.get("title", ""), placeholder="Võro for English speakers")
            source = st.text_input("I speak", value=existing.get("source_language", ""), placeholder="English")
        with second:
            target = st.text_input("I want to learn", value=existing.get("target_language", ""), placeholder="Võro")
            folder_id = st.text_input(
                "Course folder ID",
                value=selected_slug or "",
                placeholder="vot-en (leave blank to use the course name)",
                help="This becomes the folder containing course.json and audios/.",
                disabled=bool(selected_slug),
            )
            existing_visibility = next(
                (course["is_public"] for course in owned if course["slug"] == selected_slug),
                1,
            )
            is_public = st.checkbox(
                "Share this course with the community",
                value=bool(existing_visibility),
            )
        description = st.text_area("Short description", value=existing.get("description", ""), max_chars=500)
        st.markdown("#### Lesson content")
        st.caption("Add words, translations and optional example sentences. Add rows with the plus button.")
        lesson_title = st.text_input(
            "Lesson title",
            value=selected_unit_title or "Getting started",
            key=f"lesson-title-{selected_slug or 'new'}-{selected_unit_title or 'new'}",
        )
        existing_items = read_editor_rows(selected_slug, selected_unit_title)
        edited_items = st.data_editor(
            existing_items,
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            column_config={
                "word": st.column_config.TextColumn("Word or phrase", required=True),
                "translation": st.column_config.TextColumn("Translation", required=True),
                "example": st.column_config.TextColumn("Example sentence"),
                "audio": st.column_config.TextColumn("Audio file", disabled=True),
            },
            key=f"editor-words-{selected_slug or 'new'}-{selected_unit_title or 'new'}",
        )
        uploads = st.file_uploader(
            "Add audio clips (MP3, WAV, OGG, M4A, AAC, FLAC)",
            type=["mp3", "wav", "ogg", "m4a", "aac", "flac"],
            accept_multiple_files=True,
            key=f"audio-{selected_slug or 'new'}",
        )
        uploaded_audio = list(uploads or [])
        audio_options = [f"upload:{index}" for index in range(len(uploaded_audio))]
        audio_labels = {
            f"upload:{index}": file.name for index, file in enumerate(uploaded_audio)
        }
        updated_items = []
        rows = edited_items.to_dict("records") if hasattr(edited_items, "to_dict") else list(edited_items)
        for index, item in enumerate(rows):
            word = str(item.get("word", "")).strip()
            if not word and not str(item.get("translation", "")).strip():
                continue
            current_audio = item.get("audio")
            choices = ["No audio", *audio_options]
            if current_audio and current_audio not in choices:
                choices.append(current_audio)
                audio_labels[current_audio] = Path(current_audio).name
            selected_audio = st.selectbox(
                f"Audio for “{word or f'new word {index + 1}'}”",
                choices,
                index=choices.index(current_audio) if current_audio in choices else 0,
                format_func=lambda choice: audio_labels.get(choice, choice),
                key=f"audio-map-{selected_slug or 'new'}-{selected_unit_title or 'new'}-{index}",
                help="Upload clips above, then link one to this word.",
            )
            updated_items.append(
                {
                    "word": item.get("word", ""),
                    "translation": item.get("translation", ""),
                    "example": item.get("example", ""),
                    "audio": None if selected_audio == "No audio" else selected_audio,
                }
            )
        flag = st.file_uploader(
            "Course flag or icon (PNG, JPG, WEBP)",
            type=["png", "jpg", "jpeg", "webp"],
            key=f"flag-{selected_slug or 'new'}",
        )
        save = st.form_submit_button("Save course", type="primary", width="stretch")

    if save:
        try:
            flag_upload = (flag.name, flag.getvalue()) if flag else None
            save_items = []
            lesson_index = next(
                (index for index, unit in enumerate(existing_units) if unit["title"] == selected_unit_title),
                len(existing_units),
            )
            audio_uploads = {}
            for index, item in enumerate(updated_items):
                audio = item.get("audio")
                if isinstance(audio, str) and audio.startswith("upload:"):
                    upload_index = int(audio.split(":", 1)[1])
                    if upload_index >= len(uploaded_audio):
                        raise ValueError("An uploaded audio clip is no longer available. Please select it again.")
                    file = uploaded_audio[upload_index]
                    audio_uploads[f"{lesson_index}:{index}"] = (file.name, file.getvalue())
                    audio = None
                save_items.append({**item, "audio": audio})
            if not lesson_title.strip():
                raise ValueError("Lesson title is required.")
            if any(
                unit["title"] == lesson_title.strip() and unit["title"] != selected_unit_title
                for unit in existing_units
            ):
                raise ValueError("Each lesson needs a unique title.")
            new_unit = {"title": lesson_title.strip(), "items": save_items}
            updated_units = []
            replaced = False
            for unit in existing_units:
                if selected_unit_title and unit["title"] == selected_unit_title:
                    updated_units.append(new_unit)
                    replaced = True
                else:
                    updated_units.append(unit)
            if not replaced:
                updated_units.append(new_unit)
            saved_slug, saved_course = storage.save_course(
                owner_id=user["id"],
                title=title,
                folder_id=folder_id.strip() or None,
                source_language=source,
                target_language=target,
                description=description,
                units=updated_units,
                is_public=is_public,
                existing_slug=selected_slug,
                flag=flag_upload,
                audio_uploads={
                    key: (filename, content)
                    for key, (filename, content) in audio_uploads.items()
                },
            )
            st.success(f"Saved {saved_course['title']} to courses/{saved_slug}/course.json")
            st.download_button(
                "Download course.json",
                data=json.dumps(saved_course, ensure_ascii=False, indent=2),
                file_name="course.json",
                mime="application/json",
            )
        except (OSError, ValueError) as error:
            st.error(str(error))

    if selected_slug:
        st.divider()
        course = storage.load_course(selected_slug)
        st.download_button(
            "Download course.json",
            data=json.dumps(course, ensure_ascii=False, indent=2),
            file_name="course.json",
            mime="application/json",
            key=f"download-{selected_slug}",
        )
        with st.expander("Delete this course"):
            st.warning("This permanently removes the course package and its uploaded audio.")
            if st.button("Delete course", key=f"delete-{selected_slug}"):
                try:
                    storage.delete_course(selected_slug, user["id"])
                    st.success("Course deleted.")
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))


def main() -> None:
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
            ["My courses", "Learn", "Course editor"],
            key="page",
            label_visibility="collapsed",
        )
        st.divider()
        st.caption("A community for curious learners.")
        if st.button("Sign out", width="stretch"):
            st.session_state.pop("user", None)
            st.session_state.pop("selected_course", None)
            st.rerun()

    if page == "My courses":
        show_library(user)
    elif page == "Learn":
        show_lesson()
    else:
        show_editor(user)


if __name__ == "__main__":
    main()
