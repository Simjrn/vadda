# Vadda

Vadda is a Streamlit language-learning app with public, app-authored courses. Learners can browse courses and lessons without signing in. The learner site lists packages shipped in `courses/`; learners cannot publish community courses. The course authoring screen lives at the separate `/editor` URL and is hidden from learner navigation.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
VADDA_EDITOR_PASSWORD='set-a-long-random-passcode' streamlit run app.py
```

No learner account is needed. The separate course editor remains passcode-protected: set `VADDA_EDITOR_PASSWORD` to a strong passcode and share it only with course creators; the editor remains locked if the variable is unset. Opening `/editor` prompts for the passcode, while the learner navigation does not link to the editor. The visual editor lets creators add lessons, contextual readings, pages, vocabulary, and true/false, word-order, multiple-choice, and fill-in-the-blank exercises without editing course files. Changes are saved when the creator selects **Save course**.

On Streamlit Community Cloud, open the app's **Settings → Secrets** and add:

```toml
VADDA_EDITOR_PASSWORD = "your-long-random-passcode"
VADDA_GITHUB_TOKEN = "github-token-with-contents-write-access"
VADDA_GITHUB_REPOSITORY = "Simjrn/vadda"
VADDA_GITHUB_BRANCH = "main"
```

Use a fine-grained GitHub token with **Contents: read and write** permission for the selected repository, and configure a branch that allows direct commits. Course saves are committed to the configured branch, so they survive app restarts and redeployments. Save the settings and let the app restart, then visit `/editor` and enter the editor passcode. Locally, you can set these environment variables in the same terminal before starting Streamlit:

```bash
export VADDA_EDITOR_PASSWORD='your-long-random-passcode'
export VADDA_GITHUB_TOKEN='github-token-with-contents-write-access'
export VADDA_GITHUB_REPOSITORY='Simjrn/vadda'
export VADDA_GITHUB_BRANCH='main'
streamlit run app.py
```

Set `VADDA_COURSES_DIR` to change where built-in course packages are written. Deployments that need course edits to persist must use writable persistent storage and include those changes in the app's course repository.

## Course package layout

Each package has its own folder and a JSON course file:

```text
courses/
└── es-en/
    ├── course.json
    ├── flag.png                 # optional; a flag emoji can be used instead
    └── audios/
        ├── reading.mp3
        └── vocabulary-hello.ogg
```

`courses/es-en/course.json` is the included English-to-Spanish practice course. Each lesson has its own short contextual reading before its pages, showing the language in a situation. In the learner app, this text is the first numbered lesson tab, followed by the page tabs. Lesson readings can use their own paragraphs and audio; if lesson audio is omitted, the course reading audio is used. Each lesson contains ordered pages with vocabulary and exercises. Add lesson recordings in `/editor` alongside the lesson text.

## Course JSON format

Course files use `schema_version: 2` and include course metadata, a reading, ordered lessons, and ordered pages within each lesson. Each page can contain vocabulary and any combination of the supported exercise types: `true_false`, `rearrange_words`, `vocabulary_choice` (with emoji/image choices), `fill_blank`, `grammar_notes` (Markdown content), and `listen_choice` (an audio recording, answer options, and the correct option index). For `rearrange_words`, enter each word or phrase on its own line in both the scrambled words and correct-order fields; learners drag the words into place. Any exercise can include an optional `audio` path to play its recording or prompt before the learner responds; `listen_choice` requires one.

```json
{
  "schema_version": 2,
  "slug": "es-en",
  "title": "Spanish for English Speakers",
  "source_language": "English",
  "target_language": "Spanish",
  "description": "A structured beginner course.",
  "flag_emoji": "🇪🇸",
  "flag": null,
  "reading": {
    "title": "Listen and read",
    "audio": "audios/reading.mp3",
    "paragraphs": ["Hola, me llamo Ana."]
  },
  "lessons": [
    {
      "id": "greetings",
      "title": "Greetings",
      "description": "Learn basic greetings.",
      "reading": {
        "title": "In context · Meeting someone",
        "paragraphs": ["Ana greets her new neighbor and introduces herself."]
      },
      "pages": [
        {
          "id": "hello",
          "title": "Hello",
          "vocabulary": [
            {
              "word": "Hola",
              "translation": "Hello",
              "example": "Hola, me llamo Ana.",
              "emoji": "👋"
            }
          ],
          "exercises": [
            {
              "type": "true_false",
              "statement": "«Hola» means “Hello.”",
              "answer": true
            }
          ]
        }
      ]
    }
  ]
}
```

Media references are relative to the course folder. Audio files belong under `audios/`; course flags use a filename in the course root. The editor checks course structure and prevents media paths from escaping their package.

Run the storage and package tests with:

```bash
python -m unittest discover -s tests
```
