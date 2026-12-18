import glob
import shutil
import sqlite3
import json
import time
import uuid
from pathlib import Path
from typing import List, Dict, Any, Optional

from .config import STORAGE_DIR, OUTPUTS_DIR, UPLOADS_DIR

DB_PATH = STORAGE_DIR / "clipforge_v2.db"

class HistoryManager:
    """
    Manages persistent project and clip history using SQLite.
    Organizes clips by source video/podcast episode so users can easily
    identify, search, and manage outputs across multiple videos.
    """

    @classmethod
    def _get_connection(cls) -> sqlite3.Connection:
        conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000;")
        return conn

    _ready_path: Optional[str] = None

    @classmethod
    def init_db(cls):
        """Initializes database tables if they do not exist."""
        if cls._ready_path == str(DB_PATH) and DB_PATH.exists():
            return
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA journal_mode = WAL;")
            # Projects Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_identifier TEXT,
                source_video TEXT DEFAULT '',
                thumbnail_url TEXT,
                duration REAL DEFAULT 0,
                created_at REAL NOT NULL
            )
            """)

            # Clips Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS clips (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                title TEXT NOT NULL,
                hook TEXT,
                virality_score INTEGER DEFAULT 90,
                hook_score INTEGER DEFAULT 90,
                story_score INTEGER DEFAULT 90,
                conclusion_score INTEGER DEFAULT 90,
                duration REAL DEFAULT 30.0,
                start_sec REAL DEFAULT 0.0,
                end_sec REAL DEFAULT 0.0,
                subtitle_style TEXT DEFAULT 'hormozi',
                layout_mode TEXT DEFAULT 'speaker_focus',
                social_kit TEXT DEFAULT '',
                full_transcript TEXT,
                part_info TEXT DEFAULT '',
                series_id TEXT DEFAULT '',
                created_at REAL NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS quiz_projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                raw_input TEXT DEFAULT '',
                quiz_json TEXT DEFAULT '',
                settings_json TEXT DEFAULT '',
                exports_json TEXT DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """)

            # Safe column additions if existing DB
            for alter_sql in [
                "ALTER TABLE projects ADD COLUMN source_video TEXT DEFAULT ''",
                "ALTER TABLE projects ADD COLUMN timeline_json TEXT DEFAULT ''",
                "ALTER TABLE projects ADD COLUMN summary_json TEXT DEFAULT ''",
                "ALTER TABLE projects ADD COLUMN transcript_json TEXT DEFAULT ''",
                "ALTER TABLE projects ADD COLUMN editor_json TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN part_info TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN series_id TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN start_sec REAL DEFAULT 0.0",
                "ALTER TABLE clips ADD COLUMN end_sec REAL DEFAULT 0.0",
                "ALTER TABLE clips ADD COLUMN layout_mode TEXT DEFAULT 'speaker_focus'",
                "ALTER TABLE clips ADD COLUMN social_kit TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN words_json TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN top_padding REAL DEFAULT 0.0",
                "ALTER TABLE clips ADD COLUMN bottom_padding REAL DEFAULT 0.0",
                "ALTER TABLE clips ADD COLUMN cover TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN covers_json TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN folder_name TEXT DEFAULT ''",
                "ALTER TABLE clips ADD COLUMN top_caption TEXT DEFAULT ''"
            ]:
                try:
                    cursor.execute(alter_sql)
                except Exception:
                    pass

            cursor.execute("CREATE INDEX IF NOT EXISTS idx_clips_project_id ON clips(project_id)")
            conn.commit()
        cls._ready_path = str(DB_PATH)

    @classmethod
    def save_project_with_clips(
        cls,
        project_id: str,
        title: str,
        source_type: str,
        source_identifier: str,
        thumbnail_url: str,
        duration: float,
        clips: List[Dict[str, Any]],
        source_video: str = "",
        virality_timeline: Optional[List[Dict[str, Any]]] = None,
        podcast_summary: Optional[Dict[str, Any]] = None,
        transcript_segments: Optional[List[Dict[str, Any]]] = None
    ):
        """Saves a completed clipping project and its child clips."""
        cls.init_db()
        now = time.time()
        timeline_json = json.dumps(virality_timeline) if virality_timeline else ""
        summary_json = json.dumps(podcast_summary) if podcast_summary else ""
        transcript_json = json.dumps(transcript_segments) if transcript_segments else ""

        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO projects (
                id, title, source_type, source_identifier, source_video,
                thumbnail_url, duration, timeline_json, summary_json, transcript_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (project_id, title, source_type, source_identifier, source_video, thumbnail_url, duration, timeline_json, summary_json, transcript_json, now))

            # Insert clips
            for idx, c in enumerate(clips):
                clip_id = c.get("id") or f"{project_id}_clip_{idx + 1}"
                breakdown = c.get("narrative_breakdown") or {}
                raw_sk = c.get("social_kit")
                sk_json = json.dumps(raw_sk) if isinstance(raw_sk, dict) else (raw_sk or "")
                raw_words = c.get("words")
                words_json = json.dumps(raw_words) if isinstance(raw_words, list) else ""
                raw_covers = c.get("covers") or []
                covers_json = json.dumps(raw_covers) if isinstance(raw_covers, list) else ""
                cover_val = c.get("cover") or (raw_covers[0] if raw_covers else "")
                folder_val = c.get("folder_name") or ""
                top_caption_val = c.get("top_caption") or (raw_sk.get("top_caption", "") if isinstance(raw_sk, dict) else "")

                cursor.execute("""
                INSERT OR REPLACE INTO clips (
                    id, project_id, filename, title, hook, top_caption, virality_score,
                    hook_score, story_score, conclusion_score, duration,
                    start_sec, end_sec, subtitle_style, layout_mode,
                    social_kit, full_transcript, part_info, series_id, words_json,
                    top_padding, bottom_padding, cover, covers_json, folder_name, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    clip_id,
                    project_id,
                    c.get("filename", ""),
                    c.get("title", f"Viral Clip {idx + 1}"),
                    c.get("hook", ""),
                    top_caption_val,
                    int(c.get("virality_score", 90)),
                    int(breakdown.get("hook_score", 90)),
                    int(breakdown.get("story_score", 90)),
                    int(breakdown.get("conclusion_score", 90)),
                    float(c.get("duration", 30.0)),
                    float(c.get("start", c.get("start_sec", 0.0))),
                    float(c.get("end", c.get("end_sec", 0.0))),
                    c.get("subtitle_style", "hormozi"),
                    c.get("layout_mode", "speaker_focus"),
                    sk_json,
                    c.get("full_transcript", c.get("hook", "")),
                    c.get("part_info", ""),
                    c.get("series_id", ""),
                    words_json,
                    float(c.get("top_padding", 0.0)),
                    float(c.get("bottom_padding", 0.0)),
                    cover_val,
                    covers_json,
                    folder_val,
                    now
                ))
            conn.commit()


    @classmethod
    def get_all_projects(cls, light: bool = False) -> List[Dict[str, Any]]:
        """Returns all projects with their associated clips, newest first. light skips words and transcripts."""
        cls.init_db()
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM projects ORDER BY created_at DESC")
            project_rows = cursor.fetchall()
            cursor.execute("SELECT * FROM clips ORDER BY created_at ASC")
            clips_by_project: Dict[str, List[Any]] = {}
            for row in cursor.fetchall():
                clips_by_project.setdefault(row["project_id"], []).append(row)

            result = []
            for p in project_rows:
                p_dict = dict(p)
                # Parse timeline_json if available
                raw_tl = p_dict.get("timeline_json")
                if raw_tl and isinstance(raw_tl, str):
                    try:
                        p_dict["virality_timeline"] = json.loads(raw_tl)
                    except Exception:
                        p_dict["virality_timeline"] = []
                else:
                    p_dict["virality_timeline"] = []

                # Parse summary_json if available
                raw_sm = p_dict.get("summary_json")
                if raw_sm and isinstance(raw_sm, str):
                    try:
                        p_dict["podcast_summary"] = json.loads(raw_sm)
                    except Exception:
                        p_dict["podcast_summary"] = None
                else:
                    p_dict["podcast_summary"] = None

                # Parse transcript_json if available
                raw_tr = p_dict.get("transcript_json")
                if light:
                    p_dict["has_transcript"] = bool(raw_tr)
                    p_dict.pop("transcript_json", None)
                elif raw_tr and isinstance(raw_tr, str):
                    try:
                        p_dict["transcript_segments"] = json.loads(raw_tr)
                    except Exception:
                        p_dict["transcript_segments"] = []
                else:
                    p_dict["transcript_segments"] = []

                raw_editor = p_dict.get("editor_json")
                if raw_editor and isinstance(raw_editor, str):
                    try:
                        p_dict["editor_project"] = json.loads(raw_editor)
                    except Exception:
                        p_dict["editor_project"] = None
                else:
                    p_dict["editor_project"] = None

                # Fetch clips for this project
                clip_rows = clips_by_project.get(p["id"], [])
                clips_list = []
                for c in clip_rows:
                    c_dict = dict(c)
                    c_dict["narrative_breakdown"] = {
                        "hook_score": c_dict.get("hook_score", 90),
                        "story_score": c_dict.get("story_score", 90),
                        "conclusion_score": c_dict.get("conclusion_score", 90)
                    }
                    # Parse social_kit JSON if available
                    raw_sk = c_dict.get("social_kit")
                    if raw_sk and isinstance(raw_sk, str):
                        try:
                            c_dict["social_kit"] = json.loads(raw_sk)
                        except Exception:
                            pass

                    # Parse words_json if available
                    raw_w = c_dict.get("words_json")
                    if light:
                        c_dict.pop("words_json", None)
                    elif raw_w and isinstance(raw_w, str):
                        try:
                            c_dict["words"] = json.loads(raw_w)
                        except Exception:
                            c_dict["words"] = []
                    else:
                        c_dict["words"] = []

                    c_dict["top_padding"] = float(c_dict.get("top_padding") or 0.0)
                    c_dict["bottom_padding"] = float(c_dict.get("bottom_padding") or 0.0)
                    if not c_dict.get("top_caption") and isinstance(c_dict.get("social_kit"), dict):
                        c_dict["top_caption"] = c_dict["social_kit"].get("top_caption", "")

                    clips_list.append(c_dict)

                p_dict["clips"] = clips_list
                p_dict["clip_count"] = len(clips_list)
                result.append(p_dict)

            return result

    @classmethod
    def get_project_by_id(cls, project_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single project by ID with its associated clips and transcripts."""
        cls.init_db()
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
            p = cursor.fetchone()
            if not p:
                return None
            p_dict = dict(p)

            # Parse timeline_json if available
            raw_tl = p_dict.get("timeline_json")
            if raw_tl and isinstance(raw_tl, str):
                try:
                    p_dict["virality_timeline"] = json.loads(raw_tl)
                except Exception:
                    p_dict["virality_timeline"] = []
            else:
                p_dict["virality_timeline"] = []

            # Parse summary_json if available
            raw_sm = p_dict.get("summary_json")
            if raw_sm and isinstance(raw_sm, str):
                try:
                    p_dict["podcast_summary"] = json.loads(raw_sm)
                except Exception:
                    p_dict["podcast_summary"] = None
            else:
                p_dict["podcast_summary"] = None

            # Parse transcript_json if available
            raw_tr = p_dict.get("transcript_json")
            if raw_tr and isinstance(raw_tr, str):
                try:
                    p_dict["transcript_segments"] = json.loads(raw_tr)
                except Exception:
                    p_dict["transcript_segments"] = []
            else:
                p_dict["transcript_segments"] = []

            raw_editor = p_dict.get("editor_json")
            if raw_editor and isinstance(raw_editor, str):
                try:
                    p_dict["editor_project"] = json.loads(raw_editor)
                except Exception:
                    p_dict["editor_project"] = None
            else:
                p_dict["editor_project"] = None

            # Fetch clips for this project
            cursor.execute("SELECT * FROM clips WHERE project_id = ? ORDER BY created_at ASC", (project_id,))
            clip_rows = cursor.fetchall()
            clips_list = []
            for c in clip_rows:
                c_dict = dict(c)
                c_dict["narrative_breakdown"] = {
                    "hook_score": c_dict.get("hook_score", 90),
                    "story_score": c_dict.get("story_score", 90),
                    "conclusion_score": c_dict.get("conclusion_score", 90)
                }
                raw_sk = c_dict.get("social_kit")
                if raw_sk and isinstance(raw_sk, str):
                    try:
                        c_dict["social_kit"] = json.loads(raw_sk)
                    except Exception:
                        pass

                raw_w = c_dict.get("words_json")
                if raw_w and isinstance(raw_w, str):
                    try:
                        c_dict["words"] = json.loads(raw_w)
                    except Exception:
                        c_dict["words"] = []
                else:
                    c_dict["words"] = []
                if not c_dict.get("top_caption") and isinstance(c_dict.get("social_kit"), dict):
                    c_dict["top_caption"] = c_dict["social_kit"].get("top_caption", "")

                clips_list.append(c_dict)

            p_dict["clips"] = clips_list
            p_dict["clip_count"] = len(clips_list)
            return p_dict

    @classmethod
    def get_clip_by_id(cls, clip_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single clip with its parent project information."""
        cls.init_db()
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT c.*, p.title as project_title, p.source_video, p.source_type, p.source_identifier
            FROM clips c
            LEFT JOIN projects p ON c.project_id = p.id
            WHERE c.id = ?
            """, (clip_id,))
            row = cursor.fetchone()
            if not row:
                return None
            c_dict = dict(row)
            c_dict["narrative_breakdown"] = {
                "hook_score": c_dict.get("hook_score", 90),
                "story_score": c_dict.get("story_score", 90),
                "conclusion_score": c_dict.get("conclusion_score", 90)
            }
            raw_sk = c_dict.get("social_kit")
            if raw_sk and isinstance(raw_sk, str):
                try:
                    c_dict["social_kit"] = json.loads(raw_sk)
                except Exception:
                    pass
            raw_w = c_dict.get("words_json")
            if raw_w and isinstance(raw_w, str):
                try:
                    c_dict["words"] = json.loads(raw_w)
                except Exception:
                    c_dict["words"] = []
            else:
                c_dict["words"] = []
            if not c_dict.get("top_caption") and isinstance(c_dict.get("social_kit"), dict):
                c_dict["top_caption"] = c_dict["social_kit"].get("top_caption", "")
            c_dict["top_padding"] = float(c_dict.get("top_padding") or 0.0)
            c_dict["bottom_padding"] = float(c_dict.get("bottom_padding") or 0.0)

            # Parse covers_json if available
            raw_cvs = c_dict.get("covers_json")
            if raw_cvs and isinstance(raw_cvs, str):
                try:
                    c_dict["covers"] = json.loads(raw_cvs)
                except Exception:
                    c_dict["covers"] = []
            else:
                c_dict["covers"] = []
            if not c_dict.get("cover") and c_dict.get("covers"):
                c_dict["cover"] = c_dict["covers"][0]

            return c_dict

    @classmethod
    def get_clip_by_filename(cls, filename: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single clip by its output filename."""
        cls.init_db()
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT c.*, p.title as project_title, p.source_video, p.source_type, p.source_identifier
            FROM clips c
            LEFT JOIN projects p ON c.project_id = p.id
            WHERE c.filename = ?
            ORDER BY c.created_at DESC LIMIT 1
            """, (filename,))
            row = cursor.fetchone()
            if not row:
                return None
            c_dict = dict(row)
            c_dict["narrative_breakdown"] = {
                "hook_score": c_dict.get("hook_score", 90),
                "story_score": c_dict.get("story_score", 90),
                "conclusion_score": c_dict.get("conclusion_score", 90)
            }
            raw_sk = c_dict.get("social_kit")
            if raw_sk and isinstance(raw_sk, str):
                try:
                    c_dict["social_kit"] = json.loads(raw_sk)
                except Exception:
                    pass
            return c_dict

    @classmethod
    def update_clip(cls, clip_id: str, updates: Dict[str, Any]) -> bool:
        """Updates specific fields of a clip."""
        cls.init_db()
        allowed = [
            "filename", "title", "hook", "top_caption", "virality_score", "duration",
            "start_sec", "end_sec", "subtitle_style", "layout_mode",
            "social_kit", "full_transcript", "part_info", "words_json",
            "top_padding", "bottom_padding", "cover", "covers_json", "folder_name"
        ]
        set_clauses = []
        values = []
        for k, v in updates.items():
            if k in allowed:
                set_clauses.append(f"{k} = ?")
                if k == "social_kit" and isinstance(v, dict):
                    values.append(json.dumps(v))
                else:
                    values.append(v)

        if not set_clauses:
            return False

        values.append(clip_id)
        sql = f"UPDATE clips SET {', '.join(set_clauses)} WHERE id = ?"
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, tuple(values))
            conn.commit()
            return True


    @classmethod
    def add_single_clip(cls, clip_data: Dict[str, Any]) -> bool:
        """Saves a single new or custom clip to the database."""
        cls.init_db()
        now = time.time()
        raw_sk = clip_data.get("social_kit")
        sk_json = json.dumps(raw_sk) if isinstance(raw_sk, dict) else (raw_sk or "")
        raw_words = clip_data.get("words")
        words_json = json.dumps(raw_words) if isinstance(raw_words, list) else ""
        breakdown = clip_data.get("narrative_breakdown") or {}

        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO clips (
                id, project_id, filename, title, hook, virality_score,
                hook_score, story_score, conclusion_score, duration,
                start_sec, end_sec, subtitle_style, layout_mode,
                social_kit, full_transcript, part_info, series_id, words_json,
                top_padding, bottom_padding, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                clip_data.get("id"),
                clip_data.get("project_id"),
                clip_data.get("filename", ""),
                clip_data.get("title", "Custom Clip"),
                clip_data.get("hook", ""),
                int(clip_data.get("virality_score", 90)),
                int(breakdown.get("hook_score", 90)),
                int(breakdown.get("story_score", 90)),
                int(breakdown.get("conclusion_score", 90)),
                float(clip_data.get("duration", 30.0)),
                float(clip_data.get("start", clip_data.get("start_sec", 0.0))),
                float(clip_data.get("end", clip_data.get("end_sec", 0.0))),
                clip_data.get("subtitle_style", "hormozi"),
                clip_data.get("layout_mode", "speaker_focus"),
                sk_json,
                clip_data.get("full_transcript", ""),
                clip_data.get("part_info", ""),
                clip_data.get("series_id", ""),
                words_json,
                float(clip_data.get("top_padding", 0.0)),
                float(clip_data.get("bottom_padding", 0.0)),
                now
            ))
            conn.commit()
            return True

    @classmethod
    def delete_project(cls, project_id: str, delete_source: bool = False) -> bool:
        """Deletes a project, its database records, its clip files and, if asked, its unshared source upload."""
        cls.init_db()
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            rows = cursor.execute("SELECT filename, folder_name FROM clips WHERE project_id = ?", (project_id,)).fetchall()
            proj = cursor.execute("SELECT source_video FROM projects WHERE id = ?", (project_id,)).fetchone()
            cursor.execute("DELETE FROM clips WHERE project_id = ?", (project_id,))
            cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.commit()
            cls._purge_clip_files(cursor, rows)
            if delete_source and proj and proj["source_video"]:
                cls._purge_source_upload(cursor, proj["source_video"])
            return True

    @classmethod
    def delete_single_clip(cls, clip_id: str) -> bool:
        """Deletes a single clip from database and disk (video, covers and clip folder)."""
        cls.init_db()
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            rows = cursor.execute("SELECT filename, folder_name FROM clips WHERE id = ?", (clip_id,)).fetchall()
            cursor.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
            conn.commit()
            cls._purge_clip_files(cursor, rows)
            return True

    @staticmethod
    def _remove_path(p: Path):
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
        except OSError:
            pass

    @classmethod
    def _purge_clip_files(cls, cursor, rows):
        root = OUTPUTS_DIR.resolve()
        for r in rows:
            fn, folder = r["filename"] or "", r["folder_name"] or ""
            stem = Path(fn).stem
            if stem and not cursor.execute("SELECT 1 FROM clips WHERE filename = ?", (fn,)).fetchone():
                for p in [OUTPUTS_DIR / f"{stem}.mp4", OUTPUTS_DIR / f"{stem}.jpg", *OUTPUTS_DIR.glob(f"{glob.escape(stem)}_thumb_*.jpg")]:
                    cls._remove_path(p)
            d = (OUTPUTS_DIR / folder).resolve() if folder else None
            if d and d.parent == root and d.is_dir() and not cursor.execute("SELECT 1 FROM clips WHERE folder_name = ?", (folder,)).fetchone():
                cls._remove_path(d)

    @classmethod
    def _purge_source_upload(cls, cursor, source_video: str):
        root = UPLOADS_DIR.resolve()
        src = Path(source_video).resolve()
        if root not in src.parents:
            return
        top = root / src.relative_to(root).parts[0]
        for r in cursor.execute("SELECT source_video FROM projects").fetchall():
            other = Path(r["source_video"] or "").resolve() if r["source_video"] else None
            if other and (other == top or top in other.parents):
                return
        cls._remove_path(top)

    @classmethod
    def storage_refs(cls) -> Dict[str, Any]:
        cls.init_db()
        with cls._get_connection() as conn:
            projects = conn.execute("SELECT id, source_video FROM projects").fetchall()
            clips = conn.execute("SELECT filename, folder_name FROM clips").fetchall()
            quiz = conn.execute("SELECT exports_json FROM quiz_projects").fetchall()
        quiz_paths = []
        for r in quiz:
            try:
                exports = json.loads(r["exports_json"] or "[]")
            except (TypeError, ValueError):
                exports = []
            for e in exports if isinstance(exports, list) else []:
                if isinstance(e, dict):
                    quiz_paths += [str(e[k]) for k in ("path", "thumbnail") if e.get(k)]
        return {
            "project_ids": [r["id"] for r in projects],
            "sources": [r["source_video"] for r in projects if r["source_video"]],
            "filenames": [r["filename"] for r in clips if r["filename"]],
            "folders": [r["folder_name"] for r in clips if r["folder_name"]],
            "quiz_paths": quiz_paths,
        }

    @classmethod
    def save_editor_project(cls, project_id: str, editor_project: Dict[str, Any], title: Optional[str] = None) -> bool:
        """Persists the normalized studio document without replacing rendered clips."""
        cls.init_db()
        serialized = json.dumps(editor_project, ensure_ascii=False)
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE projects SET editor_json = ?, title = COALESCE(?, title) WHERE id = ?",
                (serialized, title, project_id)
            )
            conn.commit()
            return cursor.rowcount > 0

    @classmethod
    def save_project_transcript(cls, project_id: str, transcript_segments: List[Dict[str, Any]]) -> bool:
        """Persists word-timed transcript segments for captions in the timeline editor."""
        cls.init_db()
        serialized = json.dumps(transcript_segments, ensure_ascii=False)
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE projects SET transcript_json = ? WHERE id = ?",
                (serialized, project_id)
            )
            conn.commit()
            return cursor.rowcount > 0

    @classmethod
    def _quiz_row(cls, row: sqlite3.Row) -> Dict[str, Any]:
        def load(value, default):
            try:
                return json.loads(value) if value else default
            except (TypeError, ValueError):
                return default
        return {
            "id": row["id"],
            "title": row["title"],
            "raw_input": row["raw_input"] or "",
            "quiz": load(row["quiz_json"], None),
            "settings": load(row["settings_json"], {}),
            "exports": load(row["exports_json"], []),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @classmethod
    def save_quiz_project(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        cls.init_db()
        now = time.time()
        quiz_id = str(data.get("id") or uuid.uuid4().hex)
        title = str(data.get("title") or "Untitled quiz").strip()[:200] or "Untitled quiz"
        with cls._get_connection() as conn:
            existing = conn.execute("SELECT created_at, exports_json FROM quiz_projects WHERE id = ?", (quiz_id,)).fetchone()
            exports = data.get("exports")
            exports_json = json.dumps(exports, ensure_ascii=False) if isinstance(exports, list) else (existing["exports_json"] if existing else "[]")
            conn.execute("""
            INSERT OR REPLACE INTO quiz_projects (id, title, raw_input, quiz_json, settings_json, exports_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                quiz_id, title, str(data.get("raw_input") or ""),
                json.dumps(data.get("quiz"), ensure_ascii=False) if data.get("quiz") is not None else "",
                json.dumps(data.get("settings") or {}, ensure_ascii=False),
                exports_json,
                existing["created_at"] if existing else now, now,
            ))
            conn.commit()
        return cls.get_quiz_project(quiz_id)

    @classmethod
    def get_quiz_project(cls, quiz_id: str) -> Optional[Dict[str, Any]]:
        cls.init_db()
        with cls._get_connection() as conn:
            row = conn.execute("SELECT * FROM quiz_projects WHERE id = ?", (quiz_id,)).fetchone()
        return cls._quiz_row(row) if row else None

    @classmethod
    def _quiz_kind(cls, questions: List[Dict[str, Any]]) -> str:
        if any(q.get("grid") for q in questions):
            return "odd"
        if any(q.get("kind") == "math" for q in questions):
            return "math"
        if any(q.get("type") == "open" and "_" in str(q.get("question") or "") for q in questions):
            return "word"
        return "quiz"

    @classmethod
    def list_quiz_projects(cls) -> List[Dict[str, Any]]:
        cls.init_db()
        with cls._get_connection() as conn:
            rows = conn.execute("SELECT * FROM quiz_projects ORDER BY updated_at DESC").fetchall()
        out = []
        for row in rows:
            item = cls._quiz_row(row)
            questions = (item["quiz"] or {}).get("questions") or []
            out.append({k: item[k] for k in ("id", "title", "created_at", "updated_at")} | {
                "question_count": len(questions), "export_count": len(item["exports"]),
                "template": (item["settings"] or {}).get("template"),
                "kind": cls._quiz_kind(questions)
            })
        return out

    @classmethod
    def add_quiz_export(cls, quiz_id: str, export: Dict[str, Any]) -> bool:
        project = cls.get_quiz_project(quiz_id)
        if not project:
            return False
        exports = (project["exports"] + [export])[-20:]
        with cls._get_connection() as conn:
            conn.execute("UPDATE quiz_projects SET exports_json = ? WHERE id = ?", (json.dumps(exports, ensure_ascii=False), quiz_id))
            conn.commit()
        return True

    @classmethod
    def delete_quiz_project(cls, quiz_id: str) -> bool:
        cls.init_db()
        with cls._get_connection() as conn:
            cur = conn.execute("DELETE FROM quiz_projects WHERE id = ?", (quiz_id,))
            conn.commit()
            return cur.rowcount > 0

    @classmethod
    def replace_project_clips(cls, project_id: str, new_clips: List[Dict[str, Any]]) -> bool:
        """Replaces all clips for a project with newly rendered clips and updates project clip count."""
        cls.init_db()
        now = time.time()
        with cls._get_connection() as conn:
            cursor = conn.cursor()
            # Clean up old clips from DB
            cursor.execute("DELETE FROM clips WHERE project_id = ?", (project_id,))

            for idx, c in enumerate(new_clips):
                clip_id = c.get("id") or str(uuid.uuid4())
                raw_sk = c.get("social_kit")
                sk_json = json.dumps(raw_sk) if isinstance(raw_sk, dict) else (raw_sk or "")
                raw_words = c.get("words")
                words_json = json.dumps(raw_words) if isinstance(raw_words, list) else ""
                breakdown = c.get("narrative_breakdown") or {}
                raw_cvs = c.get("covers") or []
                covers_json = json.dumps(raw_cvs) if isinstance(raw_cvs, list) else ""
                cover_val = c.get("cover") or (raw_cvs[0] if raw_cvs else "")
                folder_val = c.get("folder_name") or ""

                cursor.execute("""
                INSERT INTO clips (
                    id, project_id, filename, title, hook, virality_score,
                    hook_score, story_score, conclusion_score, duration,
                    start_sec, end_sec, subtitle_style, layout_mode,
                    social_kit, full_transcript, part_info, series_id, words_json,
                    top_padding, bottom_padding, cover, covers_json, folder_name, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    clip_id,
                    project_id,
                    c.get("filename", ""),
                    c.get("title", f"Viral Clip {idx + 1}"),
                    c.get("hook", ""),
                    int(c.get("virality_score", 90)),
                    int(breakdown.get("hook_score", 90)),
                    int(breakdown.get("story_score", 90)),
                    int(breakdown.get("conclusion_score", 90)),
                    float(c.get("duration", 30.0)),
                    float(c.get("start", c.get("start_sec", 0.0))),
                    float(c.get("end", c.get("end_sec", 0.0))),
                    c.get("subtitle_style", "hormozi"),
                    c.get("layout_mode", "speaker_focus"),
                    sk_json,
                    c.get("full_transcript", c.get("hook", "")),
                    c.get("part_info", ""),
                    c.get("series_id", ""),
                    words_json,
                    float(c.get("top_padding", 0.0)),
                    float(c.get("bottom_padding", 0.0)),
                    cover_val,
                    covers_json,
                    folder_val,
                    now
                ))

            conn.commit()
            return True

    # Alias for backwards compatibility with all call sites
    delete_clip = delete_single_clip
