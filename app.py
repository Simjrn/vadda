from __future__ import annotations

import html
import json
import re
from pathlib import Path

import streamlit as st
from streamlit_sortables import sort_items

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


def show_library() -> None:
    st.markdown('<div class="eyebrow">Your learning library</div>', unsafe_allow_html=True)
    st.title("Choose a course")
    st.caption("Follow a complete course with a reading, vocabulary pages, and interactive exercises.")
    courses = storage.list_courses()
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


def render_exercise(
    slug: str,
    lesson_id: str,
    page_index: int,
    exercise_index: int,
    exercise: dict,
) -> None:
    key = f"{slug}-{lesson_id}-{page_index}-{exercise_index}"
    kind = exercise["type"]
    st.divider()
    st.markdown(f"**Exercise {exercise_index + 1}**")
    audio = exercise.get("audio")
    if isinstance(audio, str):
        audio_path = (storage.course_directory(slug) / audio).resolve()
        course_dir = storage.course_directory(slug).resolve()
        if audio_path.is_relative_to(course_dir) and audio_path.is_file():
            play_audio(audio_path)
    if kind == "grammar_notes":
        st.markdown(exercise["content"])
        return
    if kind == "true_false":
        st.write(exercise["statement"])
        answer = st.radio("True or false?", ["True", "False"], key=f"true-false-{key}")
        is_correct = (answer == "True") == exercise["answer"]
    elif kind == "rearrange_words":
        st.write(exercise.get("prompt", "Put the words in the correct order."))
        st.caption("Drag the words to put them in the correct order.")
        token_to_word = {}
        for index, word in enumerate(exercise["words"]):
            token_to_word[word + ("\u2060" * (index + 1))] = word
        sortable_words = list(token_to_word)
        sorted_tokens = sort_items(
            sortable_words,
            key=f"rearrange-words-{key}",
        )
        answer = [token_to_word[token] for token in sorted_tokens]
        is_correct = answer == exercise["answer"]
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
    elif kind == "listen_choice":
        st.write(exercise.get("prompt", "Listen to the recording and choose what you hear."))
        options = exercise["options"]
        answer = st.radio(
            "What did you hear?",
            list(enumerate(options)),
            format_func=lambda option: option[1]["text"],
            key=f"listen-choice-{key}",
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


def make_content_id(title: str, existing_ids: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-") or "item"
    candidate = base
    suffix = 2
    while candidate in existing_ids:
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def new_lesson(course: dict, title: str = "New lesson") -> dict:
    existing_ids = {lesson["id"] for lesson in course.get("lessons", [])}
    lesson_id = make_content_id(title, existing_ids)
    return {
        "id": lesson_id,
        "title": title,
        "description": "",
        "reading": {
            "title": "In context",
            "paragraphs": ["Add a short text showing the language in context."],
        },
        "pages": [new_page("Page 1", course)],
    }


def new_page(title: str, course: dict) -> dict:
    existing_ids = {
        page["id"]
        for lesson in course.get("lessons", [])
        for page in lesson.get("pages", [])
    }
    return {
        "id": make_content_id(title, existing_ids),
        "title": title,
        "vocabulary": [],
        "exercises": [],
    }


def new_exercise(kind: str) -> dict:
    if kind == "grammar_notes":
        return {"type": kind, "content": ""}
    if kind == "true_false":
        return {"type": kind, "statement": "", "answer": True}
    if kind == "rearrange_words":
        return {"type": kind, "prompt": "", "words": [], "answer": []}
    if kind == "vocabulary_choice":
        return {
            "type": kind,
            "prompt": "",
            "options": [{"text": "Option 1"}, {"text": "Option 2"}],
            "correct": 0,
        }
    if kind == "listen_choice":
        return {
            "type": kind,
            "prompt": "",
            "options": [{"text": "Option 1"}, {"text": "Option 2"}],
            "correct": 0,
        }
    return {"type": "fill_blank", "prompt": "", "answer": ""}


def edit_exercise(
    exercise: dict,
    key: str,
    audio_uploads: dict[str, tuple[str, bytes]],
) -> None:
    exercise_names = {
        "grammar_notes": "Grammar notes",
        "true_false": "True or false",
        "rearrange_words": "Put words in order",
        "vocabulary_choice": "Choose an answer",
        "fill_blank": "Fill in the blank",
        "listen_choice": "Listen and choose what you hear",
    }
    if exercise.get("type") not in exercise_names:
        exercise["type"] = "fill_blank"
    exercise["type"] = st.selectbox(
        "Exercise type",
        list(exercise_names),
        format_func=exercise_names.get,
        index=list(exercise_names).index(exercise.get("type", "fill_blank")),
        key=f"{key}-type",
    )
    if exercise["type"] == "grammar_notes":
        exercise["content"] = st.text_area(
            "Grammar notes (Markdown supported)",
            value=exercise.get("content", ""),
            height=220,
            key=f"{key}-content",
        )
    elif exercise["type"] == "true_false":
        exercise["statement"] = st.text_input(
            "Question or statement",
            value=exercise.get("statement", ""),
            key=f"{key}-statement",
        )
        answer = st.selectbox(
            "Correct answer",
            ["True", "False"],
            index=0 if exercise.get("answer", True) else 1,
            key=f"{key}-answer",
        )
        exercise["answer"] = answer == "True"
    elif exercise["type"] == "rearrange_words":
        exercise["prompt"] = st.text_input(
            "Learner instruction",
            value=exercise.get("prompt", ""),
            key=f"{key}-prompt",
        )
        st.caption("Enter one word or phrase per line in both boxes.")
        words = st.text_area(
            "Words to arrange (one word or phrase per line)",
            value="\n".join(exercise.get("words", [])),
            key=f"{key}-words",
        )
        answer = st.text_area(
            "Correct order (one word or phrase per line)",
            value="\n".join(exercise.get("answer", [])),
            key=f"{key}-order",
        )
        exercise["words"] = [line.strip() for line in words.splitlines() if line.strip()]
        exercise["answer"] = [line.strip() for line in answer.splitlines() if line.strip()]
    elif exercise["type"] in {"vocabulary_choice", "listen_choice"}:
        exercise["prompt"] = st.text_input(
            "Question or instruction",
            value=exercise.get("prompt", ""),
            key=f"{key}-prompt",
        )
        options = exercise.get("options", [])
        option_text = st.text_area(
            "Answer choices (one per line)",
            value="\n".join(option.get("text", "") for option in options),
            key=f"{key}-options",
        )
        option_lines = [line.strip() for line in option_text.splitlines() if line.strip()]
        exercise["options"] = [
            {
                **(options[index] if index < len(options) else {}),
                "text": text,
            }
            for index, text in enumerate(option_lines)
        ]
        if len(option_lines) >= 2:
            correct = min(exercise.get("correct", 0), len(option_lines) - 1)
            correct_key = f"{key}-correct"
            if st.session_state.get(correct_key, 0) >= len(option_lines):
                st.session_state[correct_key] = correct
            exercise["correct"] = st.selectbox(
                "Which choice is correct?",
                range(len(option_lines)),
                index=correct,
                format_func=lambda index: option_lines[index],
                key=correct_key,
            )
        else:
            st.caption("Add at least two answer choices.")
    else:
        exercise["prompt"] = st.text_input(
            "Sentence or question with a blank",
            value=exercise.get("prompt", ""),
            key=f"{key}-prompt",
        )
        exercise["answer"] = st.text_input(
            "Correct answer",
            value=exercise.get("answer", ""),
            key=f"{key}-answer",
        )
    audio_label = (
        "Recording (required)"
        if exercise["type"] == "listen_choice"
        else "Audio (optional)"
        if exercise["type"] == "grammar_notes"
        else "Question audio (optional)"
    )
    audio_file = st.file_uploader(
        audio_label,
        type=["mp3", "wav", "ogg", "m4a", "aac", "flac"],
        key=f"{key}-audio",
    )
    if audio_file is not None:
        audio_name = f"{key.replace('-', '_')}-{Path(audio_file.name).name}"
        exercise["audio"] = f"audios/{audio_name}"
        audio_uploads[exercise["audio"]] = (audio_name, audio_file.getvalue())
    if exercise["type"] != "grammar_notes":
        has_explanation = st.checkbox(
            "Add an explanation for the answer",
            value=bool(exercise.get("explanation")),
            key=f"{key}-has-explanation",
        )
        if has_explanation:
            exercise["explanation"] = st.text_area(
                "Explanation shown after checking",
                value=exercise.get("explanation", ""),
                key=f"{key}-explanation",
            )
        else:
            exercise.pop("explanation", None)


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
    st.info("Build a course with forms—no code or course-file syntax required.")
    if not storage.github_persistence_configured():
        st.warning(
            "Course changes are only temporary until GitHub persistence is configured. "
            "Set VADDA_GITHUB_TOKEN and VADDA_GITHUB_REPOSITORY in the app's secrets."
        )
    courses = storage.list_courses()
    package_labels = ["Create a new course"] + [
        f"{course['title']} · {course['slug']}" for course in courses
    ]
    package_slugs = [None] + [course["slug"] for course in courses]
    package_tabs = st.tabs(package_labels, key="course-package-tabs")

    for slug, package_tab in zip(package_slugs, package_tabs):
        with package_tab:
            editor_id = slug or "new-course"
            state_key = f"course-editor-data-{editor_id}"
            if state_key not in st.session_state:
                course = storage.load_course(slug) if slug else empty_course()
                if "lessons" not in course:
                    old_pages = course.pop("pages", [])
                    course["lessons"] = [
                        {
                            "id": "lesson-1",
                            "title": "Lesson 1",
                            "description": "",
                            "pages": old_pages or [new_page("Page 1", course)],
                        }
                    ]
                st.session_state[state_key] = course
            course = st.session_state[state_key]
            if "lessons" not in course or not course["lessons"]:
                course["lessons"] = [new_lesson(course)]

            st.subheader("Course details")
            columns = st.columns(2)
            with columns[0]:
                course["title"] = st.text_input(
                    "Course title", value=course["title"], key=f"{editor_id}-title"
                )
                course["source_language"] = st.text_input(
                    "Language learners already know",
                    value=course["source_language"],
                    key=f"{editor_id}-source-language",
                )
                course["target_language"] = st.text_input(
                    "Language being learned",
                    value=course["target_language"],
                    key=f"{editor_id}-target-language",
                )
            with columns[1]:
                course["slug"] = st.text_input(
                    "Course identifier (lowercase, use hyphens)",
                    value=course["slug"],
                    key=f"{editor_id}-slug",
                    disabled=slug is not None,
                )
                course["description"] = st.text_area(
                    "Short course description",
                    value=course.get("description", ""),
                    key=f"{editor_id}-description",
                )
            with st.expander("Optional course introduction and audio"):
                reading = course.setdefault("reading", {"title": "Listen and read", "paragraphs": [""]})
                reading["title"] = st.text_input(
                    "Introduction heading",
                    value=reading.get("title", "Listen and read"),
                    key=f"{editor_id}-reading-title",
                )
                paragraphs = st.text_area(
                    "Introduction text (separate paragraphs with a blank line)",
                    value="\n\n".join(reading.get("paragraphs", [])),
                    key=f"{editor_id}-reading-paragraphs",
                )
                reading["paragraphs"] = [text.strip() for text in paragraphs.split("\n\n") if text.strip()]
                audio_files = st.file_uploader(
                    "Optional narration audio",
                    type=["mp3", "wav", "ogg", "m4a", "aac", "flac"],
                    accept_multiple_files=True,
                    key=f"{editor_id}-course-audio",
                )
                if audio_files:
                    reading["audio"] = f"audios/{audio_files[0].name}"
                flag_file = st.file_uploader(
                    "Optional course flag image",
                    type=["png", "jpg", "jpeg", "webp"],
                    key=f"{editor_id}-course-flag",
                )

            st.divider()
            st.subheader("Lessons")
            lessons = course["lessons"]
            lesson_by_id = {lesson["id"]: lesson for lesson in lessons}
            lesson_id = st.selectbox(
                "Choose a lesson to edit",
                list(lesson_by_id),
                format_func=lambda item_id: lesson_by_id[item_id]["title"],
                key=f"{editor_id}-lesson-choice",
            )
            selected_lesson = lesson_by_id[lesson_id]

            lesson_columns = st.columns([1, 1, 3])
            with lesson_columns[0]:
                if st.button("Add lesson", key=f"{editor_id}-add-lesson"):
                    lessons.append(new_lesson(course, f"Lesson {len(lessons) + 1}"))
                    st.rerun()
            with lesson_columns[1]:
                if len(lessons) > 1 and st.button(
                    "Remove last lesson", key=f"{editor_id}-remove-lesson"
                ):
                    lessons.pop()
                    st.rerun()

            selected_lesson["title"] = st.text_input(
                "Lesson title",
                value=selected_lesson["title"],
                key=f"{editor_id}-{lesson_id}-title",
            )
            selected_lesson["description"] = st.text_area(
                "What will learners learn?",
                value=selected_lesson.get("description", ""),
                key=f"{editor_id}-{lesson_id}-description",
            )
            lesson_reading = selected_lesson.setdefault(
                "reading",
                {
                    "title": "In context",
                    "paragraphs": list(course.get("reading", {}).get("paragraphs", [""])),
                },
            )
            lesson_reading["title"] = st.text_input(
                "Context text heading",
                value=lesson_reading.get("title", "In context"),
                key=f"{editor_id}-{lesson_id}-reading-title",
            )
            lesson_text = st.text_area(
                "Context text (separate paragraphs with a blank line)",
                value="\n\n".join(lesson_reading.get("paragraphs", [])),
                key=f"{editor_id}-{lesson_id}-reading-text",
            )
            lesson_reading["paragraphs"] = [
                text.strip() for text in lesson_text.split("\n\n") if text.strip()
            ]

            pages = selected_lesson["pages"]
            page_by_id = {page["id"]: page for page in pages}
            page_id = st.selectbox(
                "Choose a page",
                list(page_by_id),
                format_func=lambda item_id: page_by_id[item_id]["title"],
                key=f"{editor_id}-{lesson_id}-page-choice",
            )
            selected_page = page_by_id[page_id]
            page_columns = st.columns([1, 1, 3])
            with page_columns[0]:
                if st.button("Add page", key=f"{editor_id}-{lesson_id}-add-page"):
                    pages.append(new_page(f"Page {len(pages) + 1}", course))
                    st.rerun()
            with page_columns[1]:
                if len(pages) > 1 and st.button(
                    "Remove last page", key=f"{editor_id}-{lesson_id}-remove-page"
                ):
                    pages.pop()
                    st.rerun()

            selected_page["title"] = st.text_input(
                "Page title", value=selected_page["title"], key=f"{editor_id}-{page_id}-title"
            )
            st.markdown("#### Vocabulary")
            for item_index, item in enumerate(selected_page.setdefault("vocabulary", [])):
                with st.expander(f"Vocabulary item {item_index + 1}: {item.get('word', '')}"):
                    item["word"] = st.text_input(
                        "Word or phrase",
                        value=item.get("word", ""),
                        key=f"{editor_id}-{page_id}-word-{item_index}",
                    )
                    item["translation"] = st.text_input(
                        "Meaning",
                        value=item.get("translation", ""),
                        key=f"{editor_id}-{page_id}-translation-{item_index}",
                    )
                    item["example"] = st.text_input(
                        "Example sentence (optional)",
                        value=item.get("example", ""),
                        key=f"{editor_id}-{page_id}-example-{item_index}",
                    )
                    item["emoji"] = st.text_input(
                        "Picture or emoji (optional)",
                        value=item.get("emoji", ""),
                        key=f"{editor_id}-{page_id}-emoji-{item_index}",
                    )
            vocabulary_columns = st.columns([1, 1, 3])
            with vocabulary_columns[0]:
                if st.button("Add vocabulary", key=f"{editor_id}-{page_id}-add-word"):
                    selected_page["vocabulary"].append(
                        {"word": "", "translation": "", "example": "", "emoji": ""}
                    )
                    st.rerun()
            with vocabulary_columns[1]:
                if selected_page["vocabulary"] and st.button(
                    "Remove last word", key=f"{editor_id}-{page_id}-remove-word"
                ):
                    selected_page["vocabulary"].pop()
                    st.rerun()

            st.markdown("#### Exercises")
            upload_state_key = f"{state_key}-question-audio"
            question_audio_uploads = st.session_state.setdefault(upload_state_key, {})
            for exercise_index, exercise in enumerate(selected_page.setdefault("exercises", [])):
                with st.expander(f"Exercise {exercise_index + 1}"):
                    edit_exercise(
                        exercise,
                        f"{editor_id}-{page_id}-exercise-{exercise_index}",
                        question_audio_uploads,
                    )
            exercise_columns = st.columns([2, 1, 3])
            with exercise_columns[0]:
                exercise_names = {
                    "grammar_notes": "Grammar notes",
                    "true_false": "True or false",
                    "rearrange_words": "Put words in order",
                    "vocabulary_choice": "Choose an answer",
                    "fill_blank": "Fill in the blank",
                    "listen_choice": "Listen and choose what you hear",
                }
                exercise_type = st.selectbox(
                    "Add an exercise",
                    list(exercise_names),
                    format_func=exercise_names.get,
                    key=f"{editor_id}-{page_id}-new-exercise-type",
                )
            with exercise_columns[1]:
                if st.button("Add exercise", key=f"{editor_id}-{page_id}-add-exercise"):
                    selected_page["exercises"].append(new_exercise(exercise_type))
                    st.rerun()
            with exercise_columns[2]:
                if selected_page["exercises"] and st.button(
                    "Remove last exercise", key=f"{editor_id}-{page_id}-remove-exercise"
                ):
                    selected_page["exercises"].pop()
                    st.rerun()

            st.divider()
            if st.button(
                "Save course",
                key=f"{editor_id}-save",
                type="primary",
                width="stretch",
            ):
                try:
                    flag_upload = (flag_file.name, flag_file.getvalue()) if flag_file else None
                    uploads = [
                        *((file.name, file.getvalue()) for file in audio_files or []),
                        *question_audio_uploads.values(),
                    ]
                    saved_directory = storage.save_course_package(
                        course, audio_uploads=uploads, flag_upload=flag_upload
                    )
                except (json.JSONDecodeError, OSError, ValueError) as error:
                    st.error(f"Could not save course: {error}")
                else:
                    try:
                        commit_sha = storage.publish_course_package(saved_directory)
                    except (OSError, ValueError, KeyError) as error:
                        st.error(
                            f"Saved on this app instance, but could not persist the course to GitHub: {error}"
                        )
                    else:
                        st.success(
                            f"Published {saved_directory.name}/course.json to GitHub "
                            f"(commit {commit_sha[:7]})."
                        )


def show_home() -> None:
    inject_styles()
    if "navigate_to" in st.session_state:
        st.session_state.page = st.session_state.pop("navigate_to")

    with st.sidebar:
        st.markdown("# 🌿 Vadda")
        st.caption("Language learning, made together.")
        st.divider()
        page = st.radio(
            "Navigate",
            ["Course library", "Learn"],
            key="page",
            label_visibility="collapsed",
        )
        st.divider()
        st.caption("Made for curious learners.")

    if page == "Course library":
        show_library()
    else:
        show_lesson()


if __name__ == "__main__":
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
