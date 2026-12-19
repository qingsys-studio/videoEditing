#!/usr/bin/env python3
"""ClipForge Studio 自动化视觉冒烟门禁（Visual Smoke Gate）：
调用真实 .NET 10 离屏 WebView2 无损 PNG 管道渲染固定夹具（高精 .glb PBR 3D + mask_wipe + Sharp 2D UI + 多皮肤字幕），
自动执行 4 项硬视觉断言（非纯黑、非过曝、帧间真实位移、bt709 & 内存红线）并输出 3 联画联系表供人工一眼验真。
"""

from __future__ import annotations

from pathlib import Path
import argparse
import json
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
HOST_EXE = REPO_ROOT / "desktop-shell" / "bin" / "Release" / "net10.0-windows" / "ClipForgeStudio.exe"
STAGE_DIST = REPO_ROOT / "stage-runtime" / "dist"


def _build_smoke_fixture() -> dict:
    return {
        "sceneKind": "world_spec",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "durationInFrames": 90,
        "worldSpec": {
            "schema_version": "2.1",
            "mode": "world_multicam",
            "canvas": {"width": 1920, "height": 1080, "fps": 30, "background": "#090e18"},
            "scenes": [
                {
                    "id": "sc_smoke_gltf_pbr",
                    "lookdev": {
                        "pipeline": "industrial_pbr",
                        "internal_resolution": [1920, 1080],
                        "profile_rig": "LookDevHost",
                    },
                    "entities": [
                        {
                            "id": "pedestal_base",
                            "actor_type": "mesh_gltf",
                            "transform": {"pos": [0, 0.0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1]},
                            "props": {"shape": "pedestal", "color": "#38bdf8", "anim": "none"},
                        },
                        {
                            "id": "hero_helmet",
                            "actor_type": "mesh_gltf",
                            "transform": {"pos": [0, 1.78, 0], "rot": [0, 0.25, 0], "scale": [1, 1, 1]},
                            "props": {"gltf_url": "DamagedHelmet.glb", "target_size": 2.35, "anim": "hero_float"},
                        },
                        {
                            "id": "side_bevel",
                            "actor_type": "voxel_3d",
                            "transform": {"pos": [-2.7, 0.9, -0.6], "rot": [0.2, 0.5, 0], "scale": [0.72, 0.72, 0.72]},
                            "props": {"shape": "rounded_box", "color": "#f59e0b", "material_preset": "brushed_titanium", "anim": "bob"},
                        },
                    ],
                },
                {
                    "id": "sc_smoke_sharp_ui",
                    "lookdev": {
                        "pipeline": "sharp_2d",
                        "internal_resolution": [1920, 1080],
                        "profile_rig": "Sharp2DRigProfile",
                    },
                    "entities": [
                        {
                            "id": "ui_smoke",
                            "actor_type": "ui_sequence",
                            "props": {
                                "title": "Visual Smoke Gate · 高清 2D ROI 聚焦验真",
                                "badge": "VISUAL SMOKE GATE · SHARP 2D",
                                "focus_bbox": [0.26, 0.20, 0.48, 0.40],
                                "accent_color": "#34d399",
                            },
                        }
                    ],
                },
            ],
            "cuts": [
                {"cut_id": "S01", "scene_id": "sc_smoke_gltf_pbr", "t_start": 0.0, "t_end": 1.6, "trajectory": "orbit"},
                {"cut_id": "S02", "scene_id": "sc_smoke_sharp_ui", "t_start": 1.6, "t_end": 3.0, "transition_in": "mask_wipe"},
            ],
            "overlay_tracks": [
                {
                    "track_type": "subtitle",
                    "t_start": 0.1,
                    "t_end": 1.55,
                    "style_id": "neon_glow",
                    "props": {"text": "WP4 视觉冒烟：高精 PBR .glb 模型 + 倒角发光展台 + HDRI 无损直出"},
                },
                {
                    "track_type": "subtitle",
                    "t_start": 1.65,
                    "t_end": 2.95,
                    "style_id": "anime_pop",
                    "props": {"text": "WP4 视觉冒烟：mask_wipe 转场 + 高清 2D 锐利字幕零回退！"},
                },
            ],
        },
    }


def _extract_gray_320x180(png_path: Path) -> bytes:
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(png_path),
            "-vf",
            "scale=320:180,format=gray",
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "pipe:1",
        ],
        capture_output=True,
        check=True,
    )
    return proc.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="ClipForge Studio 自动化视觉冒烟门禁")
    parser.add_argument("--out-dir", default=str(REPO_ROOT / "dist" / "visual-smoke"), help="冒烟产物输出目录")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not HOST_EXE.is_file():
        print(f"[FAIL] 找不到宿主可执行文件: {HOST_EXE}")
        return 1
    if not (STAGE_DIST / "index.html").is_file():
        print(f"[FAIL] 找不到 stage-runtime 静态产物: {STAGE_DIST}")
        return 1

    spec_path = out_dir / "smoke_spec.json"
    mp4_path = out_dir / "visual_smoke.mp4"
    report_path = out_dir / "smoke_report.json"
    spec_path.write_text(json.dumps(_build_smoke_fixture(), ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== ClipForge Studio Visual Smoke Gate (WP4) ===")
    proc = subprocess.run(
        [
            str(HOST_EXE),
            "--render-spec",
            "--stage-dist",
            str(STAGE_DIST),
            "--spec-file",
            str(spec_path),
            "--out",
            str(mp4_path),
            "--ffmpeg",
            "ffmpeg",
            "--frames",
            "90",
            "--fps",
            "30",
            "--width",
            "1920",
            "--height",
            "1080",
            "--report",
            str(report_path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not report_path.is_file():
        print(f"[FAIL] 离屏渲染失败 (code={proc.returncode}): {proc.stderr}")
        return 1

    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not report.get("ok"):
        print(f"[FAIL] 离屏渲染报告报错: {report}")
        return 1
    peak_mb = float(report.get("host_peak_working_set_mb", 0))
    if peak_mb > 1536.0:
        print(f"[FAIL] 离屏峰值内存超标: {peak_mb:.1f} MB > 1536 MB")
        return 1

    # ffprobe 校验分辨率与 bt709 色彩空间
    probe_raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,color_space,nb_frames",
            "-of",
            "json",
            str(mp4_path),
        ],
        text=True,
    )
    stream = json.loads(probe_raw)["streams"][0]
    if stream.get("width") != 1920 or stream.get("height") != 1080 or stream.get("color_space") != "bt709":
        print(f"[FAIL] ffprobe 校验不通过: {stream}")
        return 1

    # 抽取关键帧（含相邻帧 f19/f20 用于帧间位移校验）
    frames = {"f19": 19, "f20": 20, "f51": 51, "f75": 75}
    for name, idx in frames.items():
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(mp4_path),
                "-vf",
                f"select=eq(n\\,{idx})",
                "-vframes",
                "1",
                str(out_dir / f"{name}.png"),
            ],
            check=True,
        )

    # 断言 1~2：亮度非纯黑、非大面积死白过曝
    gray_map = {k: _extract_gray_320x180(out_dir / f"{k}.png") for k in frames}
    for name in ("f20", "f51", "f75"):
        buf = gray_map[name]
        mean_luma = sum(buf) / max(1, len(buf))
        if mean_luma < 8.0 or mean_luma > 240.0:
            print(f"[FAIL] 关键帧 {name} 平均亮度异常: {mean_luma:.2f}")
            return 1
        print(f"[PASS] {name}.png 亮度健康: mean_luma={mean_luma:.2f}")

    # 断言 3：相邻帧存在真实像素位移（防 frameloop="demand" 卡死在首帧）
    b19, b20 = gray_map["f19"], gray_map["f20"]
    mean_diff = sum(abs(a - b) for a, b in zip(b19, b20)) / max(1, len(b19))
    if mean_diff < 0.25:
        print(f"[FAIL] 相邻帧 f19->f20 疑似卡死无位移: mean_diff={mean_diff:.4f}")
        return 1
    print(f"[PASS] 相邻帧连续运动验真: f19->f20 mean_diff={mean_diff:.3f}")

    # 拼接 3 联画联系表 + 100% 原寸高精模型局部放大图
    contact_sheet = out_dir / "visual-smoke-contact-sheet.png"
    crop100 = out_dir / "hero_helmet_crop100.png"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(out_dir / "f20.png"),
            "-i",
            str(out_dir / "f51.png"),
            "-i",
            str(out_dir / "f75.png"),
            "-filter_complex",
            "[0:v]scale=640:360[v0];[1:v]scale=640:360[v1];[2:v]scale=640:360[v2];[v0][v1][v2]hstack=inputs=3[out]",
            "-map",
            "[out]",
            str(contact_sheet),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(out_dir / "f20.png"),
            "-vf",
            "crop=640:480:640:200",
            str(crop100),
        ],
        check=True,
    )

    print(f"[PASS] 离屏峰值内存: {peak_mb:.2f} MB | 总耗时: {report.get('total_elapsed_sec')}s")
    print(f"[PASS] 联系表已生成: {contact_sheet}")
    print(f"[PASS] 100% 原寸放大图: {crop100}")
    print("VISUAL_SMOKE_GATE = PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
