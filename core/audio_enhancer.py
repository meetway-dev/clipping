"""
ClipForge Studio - Audio Voice Clarifier & Color Grading Engine.
Provides broadcast-grade voice enhancement (FFT denoising, EQ, dynamic compression,
EBU R128 loudness normalization) and cinematic color grading filters.
100% Free and powered by native FFmpeg DSP.
"""

from typing import Optional, Dict

class MediaEnhancer:
    """Handles audio voice enhancement, broadcast loudness normalization, and visual color grading."""

    COLOR_PRESETS = {
        "none": {
            "name": "Natural (Original Colors)",
            "filter": None
        },
        "cinematic_pop": {
            "name": "Cinematic Pop (Vibrant Contrast)",
            "filter": "eq=contrast=1.08:brightness=0.02:saturation=1.18,unsharp=5:5:0.6:5:5:0.0"
        },
        "moody_studio": {
            "name": "Moody Studio (Dramatic Shadows)",
            "filter": "eq=contrast=1.12:brightness=-0.02:saturation=0.92"
        },
        "clean_crisp": {
            "name": "Clean Crisp (Sharpened Daylight)",
            "filter": "unsharp=5:5:0.8:5:5:0.0,eq=contrast=1.04:brightness=0.01:saturation=1.06"
        },
        "warm_golden": {
            "name": "Warm Golden (Studio Amber Glow)",
            "filter": "colorbalance=rs=0.08:gs=0.02:bs=-0.06,eq=saturation=1.10"
        }
    }

    PITCH_PRESETS = {
        "none": {
            "name": "Natural (Original Pitch)",
            "pitch": 1.0,
            "tempo": 1.0,
            "description": "Original audio pitch and speed."
        },
        "pace_up": {
            "name": "Original Voice, 3% Faster",
            "pitch": 1.0,
            "tempo": 1.03,
            "description": "Voice untouched, slightly quicker pace. Most natural shield."
        },
        "pace_calm": {
            "name": "Original Voice, Calmer Pace",
            "pitch": 1.0,
            "tempo": 0.97,
            "description": "Voice untouched, slightly slower and more relaxed."
        },
        "micro_up": {
            "name": "Barely Higher (+1.5% Pitch)",
            "pitch": 1.015,
            "tempo": 1.0,
            "description": "Quarter-semitone lift. Sounds like the original voice."
        },
        "micro_down": {
            "name": "Barely Warmer (-1.5% Pitch)",
            "pitch": 0.985,
            "tempo": 1.0,
            "description": "Quarter-semitone drop for a touch of warmth."
        },
        "shield_subtle_up": {
            "name": "Subtle Shield (+3% Pitch)",
            "pitch": 1.03,
            "tempo": 1.0,
            "description": "Subtle pitch raise (+0.5 semitone) to bypass acoustic fingerprinting while keeping voice completely natural."
        },
        "shield_subtle_down": {
            "name": "Deeper Voice (-3% Pitch)",
            "pitch": 0.97,
            "tempo": 1.0,
            "description": "Subtle pitch lower (-0.5 semitone) for a deeper, authoritative podcast voice that bypasses fingerprinting."
        },
        "stealth_cloak": {
            "name": "Stealth Cloak (+4% Pitch & 1.02x Tempo)",
            "pitch": 1.04,
            "tempo": 1.02,
            "description": "Dual pitch & micro-tempo time-stretch: breaks fixed-tempo and frequency constellation matchers without noticeable distortion."
        },
        "deep_radio": {
            "name": "Deep Radio Host (-6% Pitch)",
            "pitch": 0.94,
            "tempo": 1.0,
            "description": "Pronounced deeper broadcast voice."
        }
    }

    @classmethod
    def get_color_filter(cls, preset_key: Optional[str]) -> Optional[str]:
        """Returns the FFmpeg video filter for the selected color grading preset."""
        if not preset_key or preset_key not in cls.COLOR_PRESETS:
            return None
        return cls.COLOR_PRESETS[preset_key]["filter"]

    @classmethod
    def get_audio_filter_chain(
        cls,
        enable_clarifier: bool = True,
        enable_loudnorm: bool = True,
        pitch_preset: Optional[str] = "none",
        custom_pitch: Optional[float] = None,
        custom_tempo: Optional[float] = None
    ) -> Optional[str]:
        """
        Builds a multi-stage studio audio filter chain:
        1. Highpass 80Hz: Removes microphone table thumps, AC rumble, and wind puffing.
        2. Lowpass 12000Hz: Eliminates harsh digital sizzle/hiss.
        3. afftdn: Fast FFT spectral noise suppressor to strip ambient fan and background room noise.
        4. equalizer: Vocal presence boost at 3000Hz for crisp speech clarity.
        5. acompressor: Smooth voice compression to balance whisper-to-shout speech levels.
        6. rubberband: Studio-grade pitch shifting and micro-tempo stretch with preserved formants
           for anti-copyright acoustic fingerprint evasion.
        7. loudnorm: Broadcast standard EBU R128 (-14 LUFS) for optimal loudness on TikTok, Reels & Shorts.
        """
        parts = []
        if enable_clarifier:
            # Stage 1: Clean voice frequencies & remove room rumble
            parts.append("highpass=f=80,lowpass=f=12000")
            # Stage 2: FFT spectral noise suppression (subtle & artifact-free)
            parts.append("afftdn=nr=10:nf=-30")
            # Stage 3: Vocal clarity & presence boost (3kHz)
            parts.append("equalizer=f=3000:width_type=o:width=1.5:g=2.5")
            # Stage 4: Smooth voice leveling compression
            parts.append("acompressor=threshold=-18dB:ratio=3:attack=20:release=250")

        # Stage 5: Pitch shift & anti-copyright fingerprint evasion
        pitch = 1.0
        tempo = 1.0
        if pitch_preset and pitch_preset in cls.PITCH_PRESETS:
            preset = cls.PITCH_PRESETS[pitch_preset]
            pitch = preset.get("pitch", 1.0)
            tempo = preset.get("tempo", 1.0)

        if custom_pitch is not None and 0.8 <= custom_pitch <= 1.25:
            pitch = custom_pitch
        if custom_tempo is not None and 0.8 <= custom_tempo <= 1.25:
            tempo = custom_tempo

        if abs(pitch - 1.0) > 0.001:
            parts.append(
                f"rubberband=pitch={pitch:.4f}:tempo={tempo:.4f}:formant=preserved"
                ":pitchq=quality:transients=mixed:detector=soft:channels=together"
            )
        elif abs(tempo - 1.0) > 0.001:
            parts.append(f"atempo={tempo:.4f}")

        if enable_loudnorm:
            # Stage 6: Broadcast standard EBU R128 loudness target (-14 LUFS, LRA 7, True Peak -1.5)
            parts.append("loudnorm=I=-14:LRA=7:tp=-1.5")

        if not parts:
            return None
        return ",".join(parts)

    @classmethod
    def get_watermark_filter(
        cls,
        text: Optional[str] = None,
        position: str = "top_right",
        opacity: float = 0.85
    ) -> Optional[str]:
        """
        Generates FFmpeg drawtext expression for a clean, professional channel handle
        or creator watermark (e.g. '@podcastmaster').
        Positions: top_right, top_left, bottom_right, bottom_left
        """
        if not text or not text.strip():
            return None

        clean_text = text.strip().replace("'", "").replace(":", "")
        op = max(0.2, min(1.0, opacity))

        # Coordinates for 1080x1920 portrait canvas
        pos_map = {
            "top_right": "x=w-tw-50:y=60",
            "top_left": "x=50:y=60",
            "bottom_right": "x=w-tw-50:y=h-th-80",
            "bottom_left": "x=50:y=h-th-80"
        }
        coords = pos_map.get(position, pos_map["top_right"])

        return (
            f"drawtext=text='{clean_text}':font='Arial':fontsize=28:fontcolor=white@{op:.2f}:"
            f"box=1:boxcolor=black@{op*0.6:.2f}:boxborderw=8:{coords}"
        )
