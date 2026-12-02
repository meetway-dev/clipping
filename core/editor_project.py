import copy
import math
from typing import Any, Dict


EDITOR_SCHEMA_VERSION = 2
MAX_EDITOR_CLIPS = 1000
MAX_EDITOR_TRACKS = 16
MAX_TIMELINE_SECONDS = 24 * 60 * 60


DEFAULT_TRACKS = [
    {"id": "video-main", "type": "video", "name": "Generated clips", "order": 0, "visible": True, "muted": False, "locked": False, "clips": []},
    {"id": "captions", "type": "caption", "name": "Subtitles", "order": 1, "visible": True, "muted": False, "locked": False, "clips": []},
    {"id": "hooks", "type": "text", "name": "Hooks", "order": 2, "visible": True, "muted": False, "locked": False, "clips": []},
    {"id": "audio", "type": "audio", "name": "Source audio", "order": 3, "visible": True, "muted": False, "locked": False, "clips": []},
]


def _number(value: Any, label: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number") from None
    if not math.isfinite(parsed):
        raise ValueError(f"{label} must be finite")
    return parsed


def normalize_editor_project(document: Dict[str, Any], source_duration: float) -> Dict[str, Any]:
    """Validate and migrate an editor document to the current source/timeline model."""
    if not isinstance(document, dict):
        raise ValueError("editor_project must be an object")

    media_duration = _number(source_duration, "Source duration")
    if media_duration <= 0:
        raise ValueError("Source video duration is unavailable")

    version = document.get("schemaVersion", 1)
    if version not in (1, EDITOR_SCHEMA_VERSION):
        raise ValueError(f"Unsupported editor project version: {version}")

    clips = document.get("clips", [])
    if not isinstance(clips, list):
        raise ValueError("editor_project.clips must be a list")
    if len(clips) > MAX_EDITOR_CLIPS:
        raise ValueError(f"An editor project can contain at most {MAX_EDITOR_CLIPS} clips")

    tracks = document.get("tracks")
    if tracks is None:
        tracks = copy.deepcopy(DEFAULT_TRACKS)
    if not isinstance(tracks, list) or len(tracks) > MAX_EDITOR_TRACKS:
        raise ValueError(f"editor_project.tracks must contain at most {MAX_EDITOR_TRACKS} tracks")
    if any(not isinstance(track, dict) for track in tracks):
        raise ValueError("Each editor track must be an object")

    fps = _number(document.get("fps", 30), "fps")
    if fps < 1 or fps > 120:
        raise ValueError("fps must be between 1 and 120")

    mode = document.get("mode", "individual")
    if mode not in ("individual", "sequence"):
        raise ValueError("mode must be 'individual' or 'sequence'")

    normalized = copy.deepcopy(document)
    normalized_clips = []
    timeline_cursor = 0.0
    frame_tolerance = 1.0 / fps

    for index, raw_clip in enumerate(clips):
        if not isinstance(raw_clip, dict):
            raise ValueError(f"Clip {index + 1} must be an object")
        clip = copy.deepcopy(raw_clip)
        source_start = _number(
            clip.get("sourceInSec", clip.get("sourceStartSec", clip.get("start", clip.get("start_sec")))),
            f"Clip {index + 1} source start",
        )
        source_end = _number(
            clip.get("sourceOutSec", clip.get("sourceEndSec", clip.get("end", clip.get("end_sec")))),
            f"Clip {index + 1} source end",
        )
        if source_start < 0:
            raise ValueError(f"Clip {index + 1} source start cannot be negative")
        if source_end <= source_start:
            raise ValueError(f"Clip {index + 1} source end must be after its source start")
        if source_end > media_duration + frame_tolerance:
            raise ValueError(f"Clip {index + 1} exceeds the source video duration")

        source_end = min(source_end, media_duration)
        duration = source_end - source_start
        if duration < 1.0 / fps:
            raise ValueError(f"Clip {index + 1} must be at least one frame long")

        timeline_start = _number(
            clip.get("timelineStartSec", clip.get("timelineStart", timeline_cursor)),
            f"Clip {index + 1} timeline position",
        )
        if timeline_start < 0 or timeline_start + duration > MAX_TIMELINE_SECONDS:
            raise ValueError(f"Clip {index + 1} has an invalid timeline position")

        clip_id = clip.get("id") or f"clip_{index + 1}"
        clip.update({
            "id": str(clip_id),
            "start": source_start,
            "end": source_end,
            "sourceInSec": source_start,
            "sourceOutSec": source_end,
            "timelineStartSec": timeline_start,
            "timelineDurationSec": duration,
            "title": str(clip.get("title") or clip.get("topic") or clip.get("name") or f"Clip {index + 1}"),
        })
        if "audioVolume" in clip:
            audio_volume = _number(clip["audioVolume"], f"Clip {index + 1} audio volume")
            if audio_volume < 0 or audio_volume > 2:
                raise ValueError(f"Clip {index + 1} audio volume must be between 0 and 2")
            clip["audioVolume"] = audio_volume
        normalized_clips.append(clip)
        timeline_cursor = max(timeline_cursor, timeline_start + duration)

    normalized.update({
        "schemaVersion": EDITOR_SCHEMA_VERSION,
        "mode": mode,
        "fps": fps,
        "tracks": tracks,
        "clips": normalized_clips,
        "timelineDurationSec": timeline_cursor,
        "sourceDurationSec": media_duration,
    })
    return normalized
