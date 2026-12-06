"""Wrapper para scripts ffmpeg-skill instalados em ~/.claude/skills/ffmpeg-skill/scripts/"""

import subprocess
from pathlib import Path
from typing import Optional, List


class FFmpegSkillAdapter:
    """Wrapper para scripts ffmpeg-skill instalados em ~/.claude/skills/ffmpeg-skill/scripts/"""

    SKILL_ROOT = Path.home() / ".claude" / "skills" / "ffmpeg-skill" / "scripts"

    @staticmethod
    def _run(script: str, args: List[str], dry_run: bool = False) -> subprocess.CompletedProcess:
        cmd = ["python3", str(FFmpegSkillAdapter.SKILL_ROOT / script)] + args
        if dry_run:
            cmd.append("--dry-run")
        result = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg skill script '{script}' failed (exit {result.returncode}):\n{result.stderr}"
            )
        return result

    # CUT
    @staticmethod
    def cut(
        input_mp4: Path,
        output_mp4: Path,
        start: str = None,
        end: str = None,
        segments: str = None,
        remove: str = None,
        snap: str = None,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(input_mp4), "-o", str(output_mp4)]
        if start:
            args += ["--start", start]
        if end:
            args += ["--end", end]
        if segments:
            args += ["--segments", segments]
        if remove:
            args += ["--remove", remove]
        if snap:
            args += ["--snap", snap]
        return FFmpegSkillAdapter._run("cut.py", args, dry_run)

    # CAPTION
    @staticmethod
    def caption(
        input_mp4: Path,
        output_mp4: Path,
        srt: Path = None,
        text: Path = None,
        transcribe: bool = False,
        language: str = "en",
        animate: str = None,
        karaoke: bool = False,
        max_lines: int = None,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(input_mp4), "-o", str(output_mp4)]
        if srt:
            args += ["--srt", str(srt)]
        if text:
            args += ["--text", str(text)]
        if transcribe:
            args += ["--transcribe", "--language", language]
        if animate:
            args += ["--animate", animate]
        if karaoke:
            args += ["--karaoke"]
        if max_lines:
            args += ["--max-lines", str(max_lines)]
        return FFmpegSkillAdapter._run("caption.py", args, dry_run)

    # OVERLAY
    @staticmethod
    def overlay(
        input_mp4: Path,
        output_mp4: Path,
        image: Path = None,
        video: Path = None,
        position: str = "top-right",
        scale: int = None,
        chromakey: str = None,
        replace_audio: bool = False,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(input_mp4), "-o", str(output_mp4)]
        if image:
            args += ["--image", str(image), "--position", position]
            if scale:
                args += ["--scale", str(scale)]
        if video:
            args += ["--video", str(video), "--position", position]
        if chromakey:
            args += ["--chromakey", chromakey]
        if replace_audio:
            args += ["--replace-audio"]
        return FFmpegSkillAdapter._run("overlay.py", args, dry_run)

    # LOUDNESS
    @staticmethod
    def loudness(
        input_mp4: Path,
        output_mp4: Path,
        target: float = -14.0,
        tp: float = -1.5,
        lra: float = 11.0,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [
            str(input_mp4),
            "-o",
            str(output_mp4),
            "--target",
            str(target),
            "--tp",
            str(tp),
            "--lra",
            str(lra),
        ]
        return FFmpegSkillAdapter._run("loudness.py", args, dry_run)

    # AUDIO
    @staticmethod
    def audio(
        input_mp4: Path,
        output_mp4: Path,
        voice: bool = False,
        denoise: bool = False,
        music: Path = None,
        duck: bool = False,
        music_start: float = None,
        effects: Path = None,
        effects_start: float = None,
        mute: bool = False,
        fade_in: float = None,
        fade_out: float = None,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(input_mp4), "-o", str(output_mp4)]
        if voice:
            args += ["--voice"]
        if denoise:
            args += ["--denoise"]
        if music:
            args += ["--music", str(music)]
        if duck:
            args += ["--duck"]
        if music_start is not None:
            args += ["--music-start", str(music_start)]
        if effects:
            args += ["--effects", str(effects)]
        if effects_start is not None:
            args += ["--effects-start", str(effects_start)]
        if mute:
            args += ["--mute"]
        if fade_in is not None:
            args += ["--fade-in", str(fade_in)]
        if fade_out is not None:
            args += ["--fade-out", str(fade_out)]
        return FFmpegSkillAdapter._run("audio.py", args, dry_run)

    # FIT
    @staticmethod
    def fit(
        input_mp4: Path,
        output_mp4: Path,
        aspect: str = None,
        width: int = None,
        fit: str = None,
        duration: float = None,
        method: str = None,
        fade_in: float = None,
        fade_out: float = None,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(input_mp4), "-o", str(output_mp4)]
        if aspect:
            args += ["--aspect", aspect]
        if width:
            args += ["--width", str(width)]
        if fit:
            args += ["--fit", fit]
        if duration is not None:
            args += ["--duration", str(duration)]
        if method:
            args += ["--method", method]
        if fade_in is not None:
            args += ["--fade-in", str(fade_in)]
        if fade_out is not None:
            args += ["--fade-out", str(fade_out)]
        return FFmpegSkillAdapter._run("fit.py", args, dry_run)

    # RENDER (template delivery)
    @staticmethod
    def render(
        input_mp4: Path,
        output_mp4: Path,
        template: str,
        cues: Path = None,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(input_mp4), "-o", str(output_mp4), "--template", template]
        if cues:
            args += ["--cues", str(cues)]
        return FFmpegSkillAdapter._run("render.py", args, dry_run)

    # EXPORT
    @staticmethod
    def export(
        input_mp4: Path,
        output_mp4: Path,
        preset: str,
        repair: bool = False,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(input_mp4), "-o", str(output_mp4), "--preset", preset]
        if repair:
            args += ["--repair"]
        return FFmpegSkillAdapter._run("export.py", args, dry_run)

    # SYNC
    @staticmethod
    def sync(
        video_mp4: Path,
        audio_wav: Path,
        output_mp4: Path,
        replace_audio: bool = True,
        fix_drift: bool = False,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = [str(video_mp4), str(audio_wav), "-o", str(output_mp4)]
        if replace_audio:
            args += ["--replace-audio"]
        if fix_drift:
            args += ["--fix-drift"]
        return FFmpegSkillAdapter._run("sync.py", args, dry_run)

    # SEAMS
    @staticmethod
    def seams(
        clip_json: Path,
        output_json: Path,
        dry_run: bool = False,
    ) -> subprocess.CompletedProcess:
        args = ["--clip", str(clip_json), "--out", str(output_json)]
        return FFmpegSkillAdapter._run("seams.py", args, dry_run)