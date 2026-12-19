# Vadda

Vadda is a Streamlit language-learning app with accounts, self-paced vocabulary lessons, and a course editor. Course packages are stored on disk as:

```text
data/
├── courses/
│   └── vot-en/
│       ├── course.json
│       ├── flag.png
│       └── audios/
│           └── <uploaded clips>
└── vadda.sqlite3
```

The JSON course file contains course metadata and lessons. Vocabulary entries can link to clips with relative paths such as `audios/abc123-greeting.mp3`. Courses are public by default; unshared courses are visible only to their owner. Account passwords are stored as salted PBKDF2 hashes.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The first account is created from the sign-in screen. Course files and the SQLite database are written to `data/` by default; set `VADDA_DATA_DIR` to use a different persistent location. When creating a course, enter a folder ID such as `vot-en` to choose its package path; leave it blank to derive the ID from the course name.

This starter app is intended for a single trusted deployment. Before exposing it publicly, deploy behind HTTPS and add operational controls such as rate limiting, backups, and managed persistent storage.

## Course JSON shape

```json
{
  "schema_version": 1,
  "slug": "voro-for-english",
  "title": "Võro for English",
  "source_language": "English",
  "target_language": "Võro",
  "description": "A starter course",
  "flag": "flag.png",
  "units": [
    {
      "title": "Getting started",
      "items": [
        {
          "word": "Tere",
          "translation": "Hello",
          "example": "",
          "audio": "audios/abc123-greeting.mp3"
        }
      ]
    }
  ]
}
```

Run the storage tests with `python -m unittest discover -s tests`.
