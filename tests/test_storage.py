import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.patcher = patch.dict(os.environ, {"VADDA_DATA_DIR": self.temp.name})
        self.patcher.start()
        from vadda import storage

        self.storage = storage
        storage.DATA_DIR = Path(self.temp.name)
        storage.COURSES_DIR = storage.DATA_DIR / "courses"
        storage.DATABASE_PATH = storage.DATA_DIR / "vadda.sqlite3"
        storage.initialize_database()

    def tearDown(self):
        self.patcher.stop()
        self.temp.cleanup()

    def test_password_authentication_and_username_validation(self):
        user_id = self.storage.create_user("learner-1", "this-is-a-long-password")
        self.assertEqual(self.storage.authenticate_user("learner-1", "this-is-a-long-password")["id"], user_id)
        self.assertIsNone(self.storage.authenticate_user("learner-1", "wrong-password"))
        with self.assertRaises(ValueError):
            self.storage.create_user("x", "short")

    def test_save_course_writes_course_json_and_audio_link(self):
        user_id = self.storage.create_user("learner-2", "another-long-password")
        slug, course = self.storage.save_course(
            owner_id=user_id,
            title="Võro for English",
            folder_id="vot-en",
            source_language="English",
            target_language="Võro",
            description="A starter course",
            units=[
                {
                    "title": "Greetings",
                    "items": [
                        {
                            "word": "Tere",
                            "translation": "Hello",
                            "example": "",
                            "audio": None,
                        }
                    ],
                },
                {
                    "title": "Goodbyes",
                    "items": [
                        {
                            "word": "Nägemist",
                            "translation": "Goodbye",
                            "example": "",
                            "audio": None,
                        }
                    ],
                },
            ],
            is_public=True,
            flag=("flag.png", b"sample image"),
            audio_uploads={"1:0": ("goodbye.wav", b"sample audio")},
        )
        self.assertEqual(slug, "vot-en")
        course_path = self.storage.course_directory(slug) / "course.json"
        saved = json.loads(course_path.read_text(encoding="utf-8"))
        audio = saved["units"][1]["items"][0]["audio"]
        self.assertEqual(audio, course["units"][1]["items"][0]["audio"])
        self.assertTrue((course_path.parent / audio).is_file())
        self.assertTrue((course_path.parent / "flag.png").is_file())
        self.assertEqual([unit["title"] for unit in saved["units"]], ["Greetings", "Goodbyes"])
        self.assertEqual(self.storage.load_course(slug)["title"], "Võro for English")

    def test_user_cannot_overwrite_another_users_folder(self):
        owner = self.storage.create_user("owner", "owner-password-long")
        other_user = self.storage.create_user("another", "another-password-long")
        self.storage.save_course(
            owner_id=owner,
            title="Shared name",
            source_language="English",
            target_language="Võro",
            description="",
            units=[{"title": "One", "items": [{"word": "Tere", "translation": "Hello"}]}],
            is_public=True,
        )
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.storage.save_course(
                owner_id=other_user,
                title="Shared name",
                source_language="English",
                target_language="Võro",
                description="",
                units=[{"title": "One", "items": [{"word": "Wrong", "translation": "Changed"}]}],
                is_public=True,
                audio_uploads={"0:0": ("overwrite.wav", b"not written")},
            )
        saved = self.storage.load_course("shared-name")
        self.assertEqual(saved["units"][0]["items"][0]["word"], "Tere")
        self.assertEqual(list((self.storage.course_directory("shared-name") / "audios").iterdir()), [])

    def test_private_course_is_only_visible_to_owner(self):
        owner = self.storage.create_user("owner", "owner-password-long")
        visitor = self.storage.create_user("visitor", "visitor-password-long")
        self.storage.save_course(
            owner_id=owner,
            title="Private course",
            source_language="English",
            target_language="Võro",
            description="",
            units=[{"title": "One", "items": [{"word": "Tere", "translation": "Hello"}]}],
            is_public=False,
        )
        self.assertEqual(len(self.storage.list_owned_courses(owner)), 1)
        self.assertEqual(self.storage.list_owned_courses(visitor), [])

    def test_builtin_course_schema_and_audio_paths(self):
        course = json.loads(
            (self.storage.ROOT / "courses" / "es-en" / "course.json").read_text(encoding="utf-8")
        )
        self.storage.validate_course_package(course)
        self.assertEqual(course["slug"], "es-en")
        self.assertEqual(
            {
                exercise["type"]
                for lesson in course["lessons"]
                for page in lesson["pages"]
                for exercise in page["exercises"]
            },
            {"true_false", "rearrange_words", "vocabulary_choice", "fill_blank"},
        )
        self.assertTrue(all(lesson["pages"] for lesson in course["lessons"]))
        lesson_readings = [lesson["reading"]["paragraphs"] for lesson in course["lessons"]]
        self.assertEqual(len(lesson_readings), 3)
        self.assertEqual(len({paragraphs[0] for paragraphs in lesson_readings}), 3)
        self.assertTrue(
            (self.storage.ROOT / "courses" / course["slug"] / course["reading"]["audio"]).is_file()
        )
        with patch.object(self.storage, "COURSES_DIR", self.storage.ROOT / "courses"):
            self.assertEqual(
                [item["slug"] for item in self.storage.list_courses()],
                ["es-en", "vot-en"],
            )
        votic_course = json.loads(
            (self.storage.ROOT / "courses" / "vot-en" / "course.json").read_text(
                encoding="utf-8"
            )
        )
        self.storage.validate_course_package(votic_course)

    def test_lesson_must_contain_at_least_one_page(self):
        course = json.loads(
            (self.storage.ROOT / "courses" / "es-en" / "course.json").read_text(encoding="utf-8")
        )
        course["lessons"][0]["pages"] = []
        with self.assertRaisesRegex(ValueError, "needs at least one page"):
            self.storage.validate_course_package(course)

    def test_lesson_reading_requires_context_text(self):
        course = json.loads(
            (self.storage.ROOT / "courses" / "es-en" / "course.json").read_text(encoding="utf-8")
        )
        course["lessons"][0]["reading"]["paragraphs"] = []
        with self.assertRaisesRegex(ValueError, "reading section with non-empty paragraphs"):
            self.storage.validate_course_package(course)

    def test_validate_grammar_notes_and_listen_choice_exercises(self):
        course = json.loads(
            (self.storage.ROOT / "courses" / "es-en" / "course.json").read_text(encoding="utf-8")
        )
        exercises = course["lessons"][0]["pages"][0]["exercises"]
        exercises.extend(
            [
                {"type": "grammar_notes", "content": "**Ser** is used for identity."},
                {
                    "type": "listen_choice",
                    "audio": "audios/question.wav",
                    "prompt": "Choose the phrase you hear.",
                    "options": [{"text": "Hola"}, {"text": "Adiós"}],
                    "correct": 0,
                },
            ]
        )
        self.storage.validate_course_package(course)

        exercises[-1]["audio"] = None
        with self.assertRaisesRegex(ValueError, "need a recording"):
            self.storage.validate_course_package(course)

        exercises[-1]["audio"] = "audios/question.wav"
        exercises[-2]["content"] = " "
        with self.assertRaisesRegex(ValueError, "need Markdown text"):
            self.storage.validate_course_package(course)

    def test_rearrange_exercise_words_and_answer_must_match(self):
        course = json.loads(
            (self.storage.ROOT / "courses" / "es-en" / "course.json").read_text(encoding="utf-8")
        )
        exercise = next(
            exercise
            for lesson in course["lessons"]
            for page in lesson["pages"]
            for exercise in page["exercises"]
            if exercise["type"] == "rearrange_words"
        )
        exercise["answer"][0] = "not in the word list"
        with self.assertRaisesRegex(ValueError, "same words and phrases"):
            self.storage.validate_course_package(course)

    def test_uploaded_question_audio_is_rewritten_in_lesson_page(self):
        course = json.loads(
            (self.storage.ROOT / "courses" / "es-en" / "course.json").read_text(encoding="utf-8")
        )
        course["slug"] = "audio-question-test"
        exercise = {
            "type": "listen_choice",
            "audio": "audios/question recording.wav",
            "prompt": "Choose the phrase you hear.",
            "options": [{"text": "Hola"}, {"text": "Adiós"}],
            "correct": 0,
        }
        course["lessons"][0]["pages"][0]["exercises"].append(exercise)
        directory = self.storage.save_course_package(
            course, audio_uploads=[("question recording.wav", b"sample audio")]
        )
        saved = json.loads((directory / "course.json").read_text(encoding="utf-8"))
        audio_path = saved["lessons"][0]["pages"][0]["exercises"][-1]["audio"]
        self.assertEqual(audio_path, "audios/question-recording.wav")
        self.assertTrue((directory / audio_path).is_file())

    def test_publish_course_package_commits_files_and_removes_stale_assets(self):
        course_dir = self.storage.COURSES_DIR / "persistent-course"
        course_dir.mkdir(parents=True)
        (course_dir / "course.json").write_text(
            json.dumps({"slug": "persistent-course", "title": "Persistent course"}),
            encoding="utf-8",
        )
        responses = {
            ("GET", "/repos/Simjrn/vadda/git/ref/heads/main"): {
                "object": {"sha": "commit-old"}
            },
            ("GET", "/repos/Simjrn/vadda/git/commits/commit-old"): {
                "tree": {"sha": "tree-old"}
            },
            ("GET", "/repos/Simjrn/vadda/git/trees/tree-old?recursive=1"): {
                "tree": [
                    {"path": "courses/persistent-course/course.json", "type": "blob"},
                    {"path": "courses/persistent-course/old.wav", "type": "blob"},
                ]
            },
            ("POST", "/repos/Simjrn/vadda/git/blobs"): {"sha": "blob-new"},
            ("POST", "/repos/Simjrn/vadda/git/trees"): {"sha": "tree-new"},
            ("POST", "/repos/Simjrn/vadda/git/commits"): {"sha": "commit-new"},
            ("PATCH", "/repos/Simjrn/vadda/git/refs/heads/main"): {
                "object": {"sha": "commit-new"}
            },
        }
        calls = []

        def fake_github_api(token, endpoint, *, method="GET", payload=None):
            calls.append((method, endpoint, payload))
            if method == "POST" and endpoint.endswith("/git/trees"):
                self.assertEqual(payload["base_tree"], "tree-old")
                self.assertEqual(
                    [entry["path"] for entry in payload["tree"]],
                    ["courses/persistent-course/course.json", "courses/persistent-course/old.wav"],
                )
                self.assertIsNone(payload["tree"][1]["sha"])
            return responses[(method, endpoint)]

        with patch.dict(
            os.environ,
            {
                "VADDA_GITHUB_TOKEN": "test-token",
                "VADDA_GITHUB_REPOSITORY": "Simjrn/vadda",
                "VADDA_GITHUB_BRANCH": "main",
            },
        ), patch.object(self.storage, "_github_api", side_effect=fake_github_api):
            commit_sha = self.storage.publish_course_package(course_dir)

        self.assertEqual(commit_sha, "commit-new")
        self.assertEqual(calls[-1][2], {"sha": "commit-new", "force": False})

    def test_publish_course_package_requires_github_persistence_config(self):
        course_dir = self.storage.COURSES_DIR / "persistent-course"
        course_dir.mkdir(parents=True)
        with patch.dict(
            os.environ,
            {"VADDA_GITHUB_TOKEN": "", "VADDA_GITHUB_REPOSITORY": ""},
        ), self.assertRaisesRegex(ValueError, "GitHub persistence is not configured"):
            self.storage.publish_course_package(course_dir)

    def test_editor_passcode_works_without_a_learner_account(self):
        with patch.dict(os.environ, {"VADDA_EDITOR_PASSWORD": "course-creator-secret"}):
            self.assertTrue(self.storage.editor_password_configured())
            self.assertTrue(self.storage.authenticate_editor("course-creator-secret"))
            self.assertFalse(self.storage.authenticate_editor("wrong-passcode"))
        with patch.dict(os.environ, {"VADDA_EDITOR_PASSWORD": ""}):
            self.assertFalse(self.storage.editor_password_configured())
            self.assertFalse(self.storage.authenticate_editor("course-creator-secret"))

    def test_editor_passcode_can_be_read_from_streamlit_secrets(self):
        with patch.dict(os.environ, {"VADDA_EDITOR_PASSWORD": ""}), patch.object(
            self.storage.st, "secrets", {"VADDA_EDITOR_PASSWORD": "hosted-secret"}
        ):
            self.assertTrue(self.storage.authenticate_editor("hosted-secret"))
            self.assertFalse(self.storage.authenticate_editor("wrong-secret"))

    def test_save_course_package_rewrites_uploaded_audio_reference(self):
        course = {
            "schema_version": 2,
            "slug": "sample-course",
            "title": "Sample",
            "source_language": "English",
            "target_language": "Spanish",
            "description": "",
            "reading": {
                "title": "Read",
                "audio": "audios/my reading.wav",
                "paragraphs": ["Hola."],
            },
            "pages": [
                {
                    "id": "page-one",
                    "title": "Page one",
                    "vocabulary": [{"word": "Hola", "translation": "Hello"}],
                    "exercises": [],
                }
            ],
        }
        directory = self.storage.save_course_package(
            course, audio_uploads=[("my reading.wav", b"sample audio")]
        )
        saved = json.loads((directory / "course.json").read_text(encoding="utf-8"))
        audio_path = saved["reading"]["audio"]
        self.assertEqual(audio_path, "audios/my-reading.wav")
        self.assertTrue((directory / audio_path).is_file())

    def test_reject_course_assets_that_escape_package(self):
        course = {
            "schema_version": 2,
            "slug": "sample-course",
            "title": "Sample",
            "source_language": "English",
            "target_language": "Spanish",
            "reading": {
                "title": "Read",
                "audio": "../private.mp3",
                "paragraphs": ["Hola."],
            },
            "pages": [{"id": "page-one", "title": "Page one", "vocabulary": [], "exercises": []}],
        }
        with self.assertRaisesRegex(ValueError, "Invalid course media path"):
            self.storage.validate_course_package(course)


if __name__ == "__main__":
    unittest.main()
