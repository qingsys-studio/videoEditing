"""3D 灵感与模型资产仓库（Three.js Reference & Asset Vault）：
支持预置高质量 3D 技法参考卡，以及用户导入优秀 Three.js/GLSL 源码作品或 .glb/.gltf/.hdr 模型资产。
导入时自动提炼结构化「技法基因卡」（光照材质、着色器算法、运镜曲线），供 AI 导演融合借鉴而非机械照搬。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
import io
import re
import uuid
import zipfile

from engine.storage.atomic_io import atomic_write_yaml, safe_read_yaml

VAULT_ALLOWED_CODE_EXTS = {".js", ".mjs", ".ts", ".tsx", ".glsl", ".frag", ".vert", ".html"}
VAULT_ALLOWED_MODEL_EXTS = {".glb", ".gltf", ".hdr", ".exr"}


@dataclass
class ThreeVaultItem:
    """单个 3D 灵感作品或模型资产的技法基因卡。"""

    item_id: str
    title: str
    kind: str  # "three_code" | "glb_model" | "builtin_ref"
    source: str  # "builtin" | "user_imported"
    summary: str
    techniques: List[str] = field(default_factory=list)
    lighting_dna: str = ""
    camera_dna: str = ""
    moods: List[str] = field(default_factory=list)
    asset_files: List[str] = field(default_factory=list)
    code_excerpt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


BUILTIN_VAULT_ITEMS: List[ThreeVaultItem] = [
    ThreeVaultItem(
        item_id="ref_interstellar_lensing",
        title="引力透镜黑洞与炽热吸积盘 (GLSL Raymarching)",
        kind="builtin_ref",
        source="builtin",
        summary="借鉴广义相对论光线弯曲、相对论多普勒增亮与 ACES 电影级高动态色调映射，适合宏观宇宙与震撼开场。",
        techniques=["GLSL Raymarching", "Gravitational Lensing", "Doppler Beaming", "ACES Filmic ToneMapping", "Crisp Hash Starfield"],
        lighting_dna="中心炽白→金橙→暗红径向衰减 + 极深冷靛夜空强对比",
        camera_dna="缓慢公转低俯角 + 呼吸微推，禁止急促晃动",
        moods=["震撼科幻", "宏大开场", "深空史诗"],
    ),
    ThreeVaultItem(
        item_id="ref_heartfelt_rain_bokeh",
        title="雨夜玻璃水滴折射与城市散景 (Heartfelt GLSL)",
        kind="builtin_ref",
        source="builtin",
        summary="借鉴多层网格雨滴 SDF、凸透镜法线折射与动态散景光斑（Bokeh），适合情感叙事、都市夜景与克制留白。",
        techniques=["Multi-Layer Drop SDF", "Normal-Based Lens Refraction", "Circular City Bokeh", "Specular Micro-Highlights"],
        lighting_dna="暖琥珀/玫红/冰蓝虚化点光源 + 湿润冷蓝暗场",
        camera_dna="极静定焦或微弱漂移，突出水滴滑落的细腻质感",
        moods=["电影氛围", "都市夜景", "情感留白"],
    ),
    ThreeVaultItem(
        item_id="ref_apple_product_stage",
        title="苹果级极简 PBR 金属光影与微距运镜",
        kind="builtin_ref",
        source="builtin",
        summary="借鉴极简深色工作室布光、柔和轮廓边缘光（Rim Light）、弹簧阻尼微距推镜与玻璃扫光，零廉价几何感。",
        techniques=["Studio Rim Lighting", "Soft Specular Sweep", "Spring Damped Macro Dolly", "Z-Axis UI Pop-out"],
        lighting_dna="深灰黑无边界影棚 + 单侧冷白轮廓主光 + 极克制环境反射",
        camera_dna="弹簧阻尼丝滑推近并稳稳刹停，杜绝线性匀速",
        moods=["高端产品发布", "极简科技", "交互特写"],
    ),
]


def get_vault_root(workflow_root: Path) -> Path:
    root = workflow_root / "runtime" / "three-vault"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _static_extract_techniques(code_text: str, filename: str) -> Dict[str, Any]:
    """零网络/离线确定性源码技法基因静态分析（解析 Three.js / GLSL 关键技法）。"""
    lower = code_text.lower()
    techs: List[str] = []
    checks = [
        ("ShaderMaterial / 自定义 GLSL", r"shadermaterial|gl_fragcolor|uniform\s+float"),
        ("Raymarching 光线步进", r"raymarch|sd[a-z]+\(|sdf|march"),
        ("GPU 粒子流场 (Points / InstancedMesh)", r"instancedmesh|three\.points|gl_pointsize|curlnoise"),
        ("PBR 物理材质 / 环境光贴图 (HDRI)", r"meshphysicalmaterial|meshstandardmaterial|envmap|rgbeloader|pmrem"),
        ("后期合成 (Bloom / Bokeh / Film)", r"effectcomposer|unrealbloom|bokehpass|chromaticaberration|acesfilmic"),
        ("法线折射 / 菲涅尔边缘光", r"fresnel|refract\(|transmission|ior"),
        ("流体 / 噪声顶点位移", r"fbm\(|snoise|simplex|perlin|displacement"),
        ("GLTF/GLB 外部 3D 模型加载", r"gltfloader|dracoloader|\.glb|\.gltf"),
    ]
    for label, pat in checks:
        if re.search(pat, lower):
            techs.append(label)
    if not techs:
        techs = ["Three.js 3D 空间构图", "自定义光影与动画曲线"]

    lighting = "工作室多点光影与高对比层次"
    if "acesfilmic" in lower or "bloom" in lower:
        lighting = "电影级 ACES 色调映射 + 受控高光泛光"
    elif "fresnel" in lower or "transmission" in lower:
        lighting = "玻璃折射与菲涅尔边缘轮廓光"

    return {
        "techniques": techs[:6],
        "lighting_dna": lighting,
        "camera_dna": "参考原作品的平滑阻尼摄影机轨迹与空间景深，融入当前视频节奏而非机械照搬",
        "summary": f"从用户导入的 {filename} 中提炼的 3D 视觉技法基因（含 {', '.join(techs[:3])}），供 AI 导演二次融合创作。",
        "moods": ["自定义 3D 灵感", "电影级质感"],
    }


def list_vault_items(workflow_root: Path) -> List[Dict[str, Any]]:
    """列出全部内置 + 用户导入的 3D 灵感参考与模型资产。"""
    items: List[Dict[str, Any]] = [it.to_dict() for it in BUILTIN_VAULT_ITEMS]
    root = get_vault_root(workflow_root)
    for meta_file in sorted(root.glob("*/technique-card.yaml")):
        raw = safe_read_yaml(meta_file, default=None)
        if isinstance(raw, dict) and raw.get("item_id"):
            items.append(raw)
    return items


def import_vault_asset(
    workflow_root: Path,
    *,
    filename: str,
    raw_bytes: bytes,
    title: str = "",
    notes: str = "",
) -> Dict[str, Any]:
    """导入 Three.js 源码文件/ZIP 或 .glb/.gltf/.hdr 模型，自动提炼技法基因卡落盘。"""
    safe_name = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", Path(filename).name).strip("._") or "three_work.js"
    ext = Path(safe_name).suffix.lower()
    item_id = f"vault_{uuid.uuid4().hex[:8]}"
    item_dir = get_vault_root(workflow_root) / item_id
    item_dir.mkdir(parents=True, exist_ok=True)

    saved_files: List[str] = []
    collected_code: List[str] = []
    kind = "three_code"

    if ext == ".zip":
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                m_name = Path(member.filename).name
                m_ext = Path(m_name).suffix.lower()
                if m_ext not in (VAULT_ALLOWED_CODE_EXTS | VAULT_ALLOWED_MODEL_EXTS):
                    continue
                data = zf.read(member.filename)
                if len(data) > 25 * 1024 * 1024:
                    continue
                out_f = item_dir / m_name
                out_f.write_bytes(data)
                saved_files.append(str(out_f.resolve()))
                if m_ext in VAULT_ALLOWED_MODEL_EXTS:
                    kind = "glb_model"
                elif m_ext in VAULT_ALLOWED_CODE_EXTS and len("".join(collected_code)) < 16000:
                    collected_code.append(data.decode("utf-8", errors="ignore")[:6000])
        if not saved_files:
            raise ValueError("ZIP 中未找到支持的 Three.js 源码 (.js/.ts/.tsx/.glsl) 或 3D 模型 (.glb/.gltf/.hdr)")
    elif ext in VAULT_ALLOWED_MODEL_EXTS:
        kind = "glb_model"
        out_f = item_dir / safe_name
        out_f.write_bytes(raw_bytes)
        saved_files.append(str(out_f.resolve()))
    elif ext in VAULT_ALLOWED_CODE_EXTS:
        out_f = item_dir / safe_name
        out_f.write_bytes(raw_bytes)
        saved_files.append(str(out_f.resolve()))
        collected_code.append(raw_bytes.decode("utf-8", errors="ignore")[:12000])
    else:
        raise ValueError(f"不支持的文件格式 {ext}，请上传 .tsx/.js/.glsl/.zip 或 .glb/.gltf/.hdr")

    full_code = "\n".join(collected_code)
    if kind == "glb_model" and not full_code.strip():
        extracted = {
            "techniques": ["外部精致 3D 模型资产 (.glb/.gltf)", "PBR 真实材质与 HDRI 环境反射"],
            "lighting_dna": "三点影棚柔光 + 环境贴图反射，突出真实建模细节",
            "camera_dna": "360° 缓动环绕与微距特写推镜",
            "summary": notes.strip() or f"用户导入的 3D 模型资产 {safe_name}，供 AI 导演在 3D 舞台中结合光影运镜调用。",
            "moods": ["精致 3D 模型", "商业大片"],
        }
    else:
        extracted = _static_extract_techniques(full_code, safe_name)
        if notes.strip():
            extracted["summary"] = f"{notes.strip()}（{extracted['summary']}）"

    item = ThreeVaultItem(
        item_id=item_id,
        title=title.strip() or Path(safe_name).stem,
        kind=kind,
        source="user_imported",
        summary=extracted["summary"],
        techniques=extracted["techniques"],
        lighting_dna=extracted["lighting_dna"],
        camera_dna=extracted["camera_dna"],
        moods=extracted["moods"],
        asset_files=saved_files,
        code_excerpt=full_code[:1800],
    )
    atomic_write_yaml(item_dir / "technique-card.yaml", item.to_dict())
    return item.to_dict()


def delete_vault_item(workflow_root: Path, item_id: str) -> bool:
    """删除用户导入的 3D 仓库条目（禁止删除内置条目）。"""
    clean_id = re.sub(r"[^A-Za-z0-9_\-]+", "", item_id or "")
    if not clean_id or not clean_id.startswith("vault_"):
        return False
    target = get_vault_root(workflow_root) / clean_id
    if not target.is_dir():
        return False
    import shutil
    shutil.rmtree(target, ignore_errors=True)
    return True


def build_three_vault_prompt_block(workflow_root: Path, selected_ids: Optional[List[str]] = None) -> str:
    """将用户勾选（或默认）的 3D 灵感技法基因卡组装为 AI 导演参考提示词（严禁机械照搬）。"""
    all_items = list_vault_items(workflow_root)
    chosen = [it for it in all_items if selected_ids and it.get("item_id") in selected_ids]
    if not chosen:
        chosen = all_items[:3]
    lines = [
        "【3D 视觉灵感参考仓库（重要原则：只吸收其中的灯光材质、着色器算法与运镜思维进行二次融合创新，严禁机械照搬或套用低级默认几何体）】：",
    ]
    for it in chosen[:5]:
        tech_str = " / ".join(it.get("techniques") or [])
        lines.append(
            f"- [{it.get('item_id')}] {it.get('title')}（{it.get('kind')}）：{it.get('summary')}\n"
            f"  技法基因：{tech_str} | 光影：{it.get('lighting_dna')} | 运镜：{it.get('camera_dna')}"
        )
    return "\n".join(lines)
