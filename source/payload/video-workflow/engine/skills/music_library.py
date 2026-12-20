"""多情绪内置免费 BGM 曲库 + 用户本地曲库目录扫描与单首上传管理。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
import math
import struct
import wave

from engine.storage.config_store import load_studio_settings

AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}


@dataclass(frozen=True)
class MusicTrackInfo:
    track_id: str
    title: str
    mood: str
    bpm: int
    source: str  # "builtin" | "local_library" | "uploaded"
    file_path: str
    tags: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


BUILTIN_MUSIC_SPECS: List[Dict[str, Any]] = [
    {
        "track_id": "lofi_whiteboard_calm",
        "title": "白板轻律 · 温暖 Lo-Fi",
        "mood": "calm_explainer",
        "bpm": 92,
        "tags": ["白板图解", "科普", "Lo-Fi", "轻松"],
        "chords": [(261.63, 329.63, 392.00), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66)],
        "pulse_gain": 0.12,
    },
    {
        "track_id": "tech_pulse_drive",
        "title": "科技脉冲 · 现代宣发",
        "mood": "tech_kinetic",
        "bpm": 118,
        "tags": ["科技", "产品宣发", "电子脉冲", "节奏"],
        "chords": [(220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66), (164.81, 196.00, 246.94)],
        "pulse_gain": 0.22,
    },
    {
        "track_id": "anime_upbeat_spark",
        "title": "次元跃动 · 轻快琶音",
        "mood": "anime_upbeat",
        "bpm": 132,
        "tags": ["二次元", "漫画", "轻快", "高能"],
        "chords": [(293.66, 369.99, 440.00), (246.94, 293.66, 369.99), (196.00, 246.94, 293.66), (220.00, 277.18, 329.63)],
        "pulse_gain": 0.25,
    },
    {
        "track_id": "editorial_piano_warm",
        "title": "叙事微光 · 温暖钢琴",
        "mood": "warm_editorial",
        "bpm": 84,
        "tags": ["人文", "故事", "极简", "温暖"],
        "chords": [(261.63, 329.63, 392.00), (196.00, 246.94, 293.66), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63)],
        "pulse_gain": 0.08,
    },
]


def _synthesize_musical_loop_wav(out_path: Path, bpm: int, chords: List[tuple], pulse_gain: float, duration_sec: float = 12.0) -> None:
    """使用纯 Python 合成多和弦进行 + 柔和律动节拍的无缝循环 WAV（48kHz 立体声，零外部依赖）。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sr = 48000
    total_frames = int(sr * duration_sec)
    beat_sec = 60.0 / max(60, bpm)
    chord_sec = duration_sec / max(1, len(chords))
    frames_bytes = bytearray()

    for n in range(total_frames):
        t = n / sr
        c_idx = min(len(chords) - 1, int(t / chord_sec))
        chord = chords[c_idx]
        c_local = t - c_idx * chord_sec
        pad_env = min(1.0, c_local / 0.18) * min(1.0, max(0.0, (chord_sec - c_local) / 0.22))

        # 柔和三和弦铺底 + 八度轻琶音
        pad = sum(math.sin(2.0 * math.pi * f * t) for f in chord) / 3.0 * 0.14 * pad_env
        arp_idx = int(t / (beat_sec * 0.5)) % len(chord)
        arp_local = (t % (beat_sec * 0.5)) / (beat_sec * 0.5)
        arp = math.sin(2.0 * math.pi * chord[arp_idx] * 2.0 * t) * math.exp(-arp_local * 5.0) * 0.07

        # 柔和低频节拍脉冲
        b_local = t % beat_sec
        kick = math.sin(2.0 * math.pi * (95.0 - 45.0 * min(1.0, b_local / 0.12)) * b_local) * math.exp(-b_local * 18.0) * pulse_gain

        # 首尾 0.05s 淡入淡出实现无缝循环
        edge = min(1.0, t / 0.05) * min(1.0, (duration_sec - t) / 0.05)
        val_l = max(-0.85, min(0.85, (pad + arp + kick) * edge))
        val_r = max(-0.85, min(0.85, (pad + arp * 0.85 + kick) * edge))
        frames_bytes.extend(struct.pack("<hh", int(val_l * 32767), int(val_r * 32767)))

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames_bytes))


def ensure_builtin_music_library(workflow_root: Path) -> List[MusicTrackInfo]:
    """确保内置 4 首多情绪免版权曲目存在于 runtime/music/。"""
    music_dir = workflow_root / "runtime" / "music"
    music_dir.mkdir(parents=True, exist_ok=True)
    tracks: List[MusicTrackInfo] = []
    for sp in BUILTIN_MUSIC_SPECS:
        wav_path = music_dir / f"{sp['track_id']}.wav"
        if not wav_path.is_file() or wav_path.stat().st_size < 1024:
            _synthesize_musical_loop_wav(wav_path, bpm=int(sp["bpm"]), chords=sp["chords"], pulse_gain=float(sp["pulse_gain"]))
        tracks.append(
            MusicTrackInfo(
                track_id=str(sp["track_id"]),
                title=str(sp["title"]),
                mood=str(sp["mood"]),
                bpm=int(sp["bpm"]),
                source="builtin",
                file_path=str(wav_path.resolve()),
                tags=list(sp["tags"]),
            )
        )
    return tracks


def list_all_music_tracks(workflow_root: Path, workspace_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """汇总内置免费曲库 + 全局导入曲库 + 用户绑定本地曲库目录 + 当前工作区上传曲目。"""
    results: List[Dict[str, Any]] = [t.to_dict() for t in ensure_builtin_music_library(workflow_root)]
    global_custom = workflow_root / "runtime" / "music" / "custom"
    if global_custom.is_dir():
        for entry in sorted(global_custom.iterdir()):
            if entry.is_file() and entry.suffix.lower() in AUDIO_EXTS:
                results.append(
                    MusicTrackInfo(
                        track_id=f"imported:{entry.stem}",
                        title=f"{entry.stem} (导入)",
                        mood="imported",
                        bpm=0,
                        source="imported",
                        file_path=str(entry.resolve()),
                        tags=["导入曲库"],
                    ).to_dict()
                )
    st = load_studio_settings(workflow_root)
    custom_dir_str = str(st.get("custom_music_dir") or "").strip()
    if custom_dir_str and Path(custom_dir_str).is_dir():
        for entry in sorted(Path(custom_dir_str).rglob("*")):
            if entry.is_file() and entry.suffix.lower() in AUDIO_EXTS:
                results.append(
                    MusicTrackInfo(
                        track_id=f"local:{entry.stem}",
                        title=entry.stem,
                        mood="custom",
                        bpm=0,
                        source="local_library",
                        file_path=str(entry.resolve()),
                        tags=["本地曲库"],
                    ).to_dict()
                )
    if workspace_root is not None:
        up_dir = workspace_root / "video-workflow" / "production" / "bgm-uploads"
        if up_dir.is_dir():
            for entry in sorted(up_dir.iterdir()):
                if entry.is_file() and entry.suffix.lower() in AUDIO_EXTS:
                    results.append(
                        MusicTrackInfo(
                            track_id=f"uploaded:{entry.name}",
                            title=f"{entry.stem} (已上传)",
                            mood="uploaded",
                            bpm=0,
                            source="uploaded",
                            file_path=str(entry.resolve()),
                            tags=["工作区上传"],
                        ).to_dict()
                    )
    return results


def resolve_bgm_for_brief(workflow_root: Path, workspace_root: Path, brief: Dict[str, Any]) -> Optional[Path]:
    """根据 brief.audio 配置或风格自动解析最终使用的 BGM 文件路径。"""
    audio_cfg = brief.get("audio") if isinstance(brief.get("audio"), dict) else {}
    if audio_cfg.get("bgm_disabled"):
        return None
    explicit = str(audio_cfg.get("bgm_path") or "").strip()
    if explicit and Path(explicit).is_file():
        return Path(explicit).resolve()

    tracks = ensure_builtin_music_library(workflow_root)
    req_id = str(audio_cfg.get("bgm_track_id") or "").strip()
    if req_id:
        for t in list_all_music_tracks(workflow_root, workspace_root):
            if t["track_id"] == req_id and Path(t["file_path"]).is_file():
                return Path(t["file_path"])

    fx_raw = str((brief.get("editing") or {}).get("fx_style") or "").lower()
    if "anime" in fx_raw or "kids" in fx_raw:
        target = "anime_upbeat_spark"
    elif "lifestyle" in fx_raw:
        target = "editorial_piano_warm"
    elif "tech" in fx_raw or "industrial" in fx_raw:
        target = "tech_pulse_drive"
    else:
        target = "lofi_whiteboard_calm"
    for t in tracks:
        if t.track_id == target:
            return Path(t.file_path)
    return Path(tracks[0].file_path) if tracks else None
