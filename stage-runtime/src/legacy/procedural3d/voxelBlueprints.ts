/**
 * 数据驱动 3D 体素 / 场景构件蓝图库（voxelBlueprints.ts）
 * 支持内置 3 大高精细度场景蓝图 + 消费 AI 动态输出的自定义体素数组：
 * 1. voxel_cat_desk：对标 Vibe-Motion 标杆的 3D 体素橘猫 + 电脑桌 + 机械键盘 + 显示器 + 墙面书架绿植
 * 2. expo_booth_assembly：3D 品牌展台拔地搭建（展厅地台 + 铝合金桁架 + 立体展墙 + 接待台 + 顶光射灯）
 * 3. city_block_rise：立体微缩建筑群自下而上拔地生长
 */

export interface VoxelBlock {
  x: number;
  y: number;
  z: number;
  sx?: number;
  sy?: number;
  sz?: number;
  color: string;
  emissive?: string;
  emissiveIntensity?: number;
  roughness?: number;
  metalness?: number;
  delay: number; // 0..1 归一化入场延迟
  fromOffset: [number, number, number]; // 飞入起始偏移
  layer: "structure" | "hero" | "prop";
}

function hash01(seed: number): number {
  const s = Math.sin(seed * 12.9898 + 78.233) * 43758.5453;
  return s - Math.floor(s);
}

function flyOffset(idx: number, y: number, spread = 4.2): [number, number, number] {
  const a = hash01(idx * 3.17) * Math.PI * 2;
  const r = 1.6 + hash01(idx * 7.41) * spread;
  const dy = 2.2 + hash01(idx * 5.13) * 3.8 + Math.max(0, y) * 0.4;
  return [Math.cos(a) * r, dy, Math.sin(a) * r];
}

/** 1. 标杆体素橘猫敲键盘工位（对标 Vibe-Motion 经典积木猫场景） */
export function buildVoxelCatDeskBlueprint(): VoxelBlock[] {
  const blocks: VoxelBlock[] = [];
  const u = 0.16; // 单体素边长
  let seq = 1;

  const pushVox = (
    gx: number,
    gy: number,
    gz: number,
    color: string,
    layer: "structure" | "hero" | "prop" = "hero",
    delayBase = 0.12,
  ) => {
    const x = gx * u;
    const y = gy * u;
    const z = gz * u;
    const delay = Math.min(0.86, delayBase + (gy + 6) * 0.022 + hash01(seq) * 0.08);
    blocks.push({
      x,
      y,
      z,
      sx: u * 0.96,
      sy: u * 0.96,
      sz: u * 0.96,
      color,
      roughness: 0.48,
      metalness: 0.05,
      delay,
      fromOffset: flyOffset(seq++, y, 3.8),
      layer,
    });
  };

  // --- 黑色电脑桌与桌腿（structure 层最先落位） ---
  blocks.push({
    x: 0,
    y: -0.58,
    z: 0.25,
    sx: 4.4,
    sy: 0.12,
    sz: 1.85,
    color: "#1e2430",
    roughness: 0.35,
    metalness: 0.2,
    delay: 0.02,
    fromOffset: [0, -2.5, 0],
    layer: "structure",
  });
  for (const lx of [-1.95, 1.95]) {
    blocks.push({
      x: lx,
      y: -1.35,
      z: 0.25,
      sx: 0.12,
      sy: 1.48,
      sz: 1.5,
      color: "#151922",
      roughness: 0.4,
      metalness: 0.35,
      delay: 0.04,
      fromOffset: [lx * 0.4, -2.8, 0],
      layer: "structure",
    });
  }

  // --- 橘猫身体与白肚皮（gy: -3..1） ---
  for (let gy = -3; gy <= 0; gy++) {
    for (let gx = -3; gx <= 3; gx++) {
      for (let gz = -2; gz <= 2; gz++) {
        if (Math.abs(gx) === 3 && Math.abs(gz) === 2) continue;
        const isBelly = gz >= 1 && Math.abs(gx) <= 1;
        pushVox(gx, gy, gz, isBelly ? "#f4f1ea" : "#e68a5c", "hero", 0.12);
      }
    }
  }

  // --- 橘猫大圆头（gy: 1..7, gx: -4..4, gz: -3..3） ---
  for (let gy = 1; gy <= 7; gy++) {
    for (let gx = -4; gx <= 4; gx++) {
      for (let gz = -3; gz <= 3; gz++) {
        const corner = (Math.abs(gx) === 4 && Math.abs(gz) >= 2) || (gy === 7 && (Math.abs(gx) >= 3 || Math.abs(gz) >= 2));
        if (corner) continue;
        // 脸上半橘色带虎斑条纹，下巴与脸颊纯白
        let col = "#e88b5a";
        if (gy <= 3 && gz >= 1) col = "#f7f4ee";
        if (gy === 4 && Math.abs(gx) <= 1 && gz >= 2) col = "#f7f4ee";
        if (gy >= 6 && (gx === -2 || gx === 0 || gx === 2)) col = "#c96a3b"; // 虎斑纹
        // 黑眼睛 + 白高光
        if (gz === 3 && gy === 4 && (gx === -2 || gx === 2)) col = "#111827";
        // 粉红小鼻子
        if (gz === 3 && gy === 3 && gx === 0) col = "#ec4899";
        pushVox(gx, gy, gz, col, "hero", 0.16);
      }
    }
  }

  // --- 两只尖耳朵（gy: 8..10） ---
  for (const side of [-1, 1]) {
    for (let h = 0; h < 3; h++) {
      for (let dx = 0; dx < 3 - h; dx++) {
        const gx = side * (4 - dx - Math.floor(h * 0.5));
        const isInner = h === 0 && dx === 1;
        pushVox(gx, 8 + h, 0, isInner ? "#f472b6" : "#d97748", "hero", 0.34);
        pushVox(gx, 8 + h, -1, "#d97748", "hero", 0.34);
      }
    }
  }

  // --- 两只敲键盘的小白爪（前伸至桌面） ---
  for (const side of [-1, 1]) {
    for (let gz = 2; gz <= 5; gz++) {
      pushVox(side * 2, -2, gz, gz >= 4 ? "#f7f4ee" : "#e68a5c", "hero", 0.38);
      pushVox(side * 3, -2, gz, gz >= 4 ? "#f7f4ee" : "#e68a5c", "hero", 0.38);
    }
  }

  // --- 猫咪左右白色小胡须（精致点睛细节） ---
  for (const side of [-1, 1]) {
    for (const wy of [2.6, 3.3]) {
      blocks.push({
        x: side * 0.86,
        y: wy * u,
        z: 0.34,
        sx: 0.38,
        sy: 0.032,
        sz: 0.032,
        color: "#f8fafc",
        roughness: 0.3,
        delay: 0.44,
        fromOffset: [side * 2.4, 1.4, 1.2],
        layer: "hero",
      });
    }
  }

  // --- 机械键盘 + 独立微凸键帽阵列 + 鼠标垫（prop 层） ---
  blocks.push({
    x: -0.22,
    y: -0.48,
    z: 0.85,
    sx: 1.55,
    sy: 0.08,
    sz: 0.48,
    color: "#1e2433",
    roughness: 0.38,
    metalness: 0.22,
    delay: 0.48,
    fromOffset: [0, 1.8, 1.6],
    layer: "prop",
  });
  for (let kr = 0; kr < 3; kr++) {
    for (let kc = 0; kc < 9; kc++) {
      blocks.push({
        x: -0.86 + kc * 0.16,
        y: -0.42,
        z: 0.7 + kr * 0.14,
        sx: 0.11,
        sy: 0.05,
        sz: 0.1,
        color: (kr + kc) % 4 === 0 ? "#475569" : "#334155",
        roughness: 0.42,
        delay: 0.52 + kc * 0.01,
        fromOffset: [0, 1.9, 1.6],
        layer: "prop",
      });
    }
  }
  // 左侧显示器 + 发光猫头剪影
  blocks.push({
    x: -1.55,
    y: 0.12,
    z: 0.52,
    sx: 0.12,
    sy: 1.05,
    sz: 1.35,
    color: "#181e29",
    roughness: 0.3,
    metalness: 0.4,
    delay: 0.52,
    fromOffset: [-2.8, 1.4, 0.8],
    layer: "prop",
  });
  blocks.push({
    x: -1.48,
    y: 0.12,
    z: 0.52,
    sx: 0.03,
    sy: 0.28,
    sz: 0.32,
    color: "#f8fafc",
    emissive: "#e2e8f0",
    emissiveIntensity: 0.65,
    delay: 0.62,
    fromOffset: [-2.4, 1.6, 0.8],
    layer: "prop",
  });

  // --- 背后墙面书架 + 彩色小书 + 绿植盆栽（最后弹出！） ---
  blocks.push({
    x: 0.25,
    y: 1.42,
    z: -1.25,
    sx: 2.35,
    sy: 0.1,
    sz: 0.42,
    color: "#5c4033",
    roughness: 0.7,
    delay: 0.64,
    fromOffset: [0, 2.2, -2.2],
    layer: "prop",
  });
  const bookColors = ["#38bdf8", "#f59e0b", "#f43f5e", "#10b981", "#a78bfa"];
  bookColors.forEach((bc, bi) => {
    blocks.push({
      x: -0.62 + bi * 0.2,
      y: 1.65,
      z: -1.25,
      sx: 0.14,
      sy: 0.34 + (bi % 2) * 0.08,
      sz: 0.28,
      color: bc,
      roughness: 0.55,
      delay: 0.68 + bi * 0.03,
      fromOffset: [0, 2.5, -1.8],
      layer: "prop",
    });
  });
  // 绿植盆栽
  blocks.push({
    x: -0.95,
    y: -0.38,
    z: 0.15,
    sx: 0.28,
    sy: 0.26,
    sz: 0.28,
    color: "#c27850",
    roughness: 0.75,
    delay: 0.66,
    fromOffset: [-1.2, 2.0, 0],
    layer: "prop",
  });
  for (let pi = 0; pi < 5; pi++) {
    blocks.push({
      x: -0.95 + (pi % 2 === 0 ? -0.07 : 0.07),
      y: -0.16 + pi * 0.07,
      z: 0.15 + (pi % 3 === 0 ? 0.06 : -0.06),
      sx: 0.18,
      sy: 0.16,
      sz: 0.18,
      color: pi % 2 === 0 ? "#22c55e" : "#15803d",
      roughness: 0.65,
      delay: 0.70 + pi * 0.02,
      fromOffset: [-1.2, 2.6, 0.2],
      layer: "prop",
    });
  }

  return blocks;
}

/** 2. 3D 品牌展台拔地搭建（适配 QingSys 等 2D/3D 空间展陈/产品设计主题） */
export function buildExpoBoothBlueprint(accentColor = "#e5a952"): VoxelBlock[] {
  const blocks: VoxelBlock[] = [];
  let seq = 1;

  // 地台模块矩阵（自内而外铺展）
  for (let ix = -3; ix <= 3; ix++) {
    for (let iz = -2; iz <= 2; iz++) {
      const dist = Math.hypot(ix, iz);
      blocks.push({
        x: ix * 0.72,
        y: -1.15,
        z: iz * 0.72,
        sx: 0.68,
        sy: 0.12,
        sz: 0.68,
        color: (ix + iz) % 2 === 0 ? "#1e293b" : "#243247",
        roughness: 0.45,
        metalness: 0.25,
        delay: 0.02 + dist * 0.04,
        fromOffset: [ix * 0.4, -2.2, iz * 0.4],
        layer: "structure",
      });
    }
  }

  // 四根铝合金桁架立柱（自下而上生长）
  for (const px of [-2.1, 2.1]) {
    for (const pz of [-1.25, -0.35]) {
      for (let seg = 0; seg < 5; seg++) {
        blocks.push({
          x: px,
          y: -0.82 + seg * 0.56,
          z: pz,
          sx: 0.14,
          sy: 0.52,
          sz: 0.14,
          color: "#94a3b8",
          roughness: 0.28,
          metalness: 0.72,
          delay: 0.16 + seg * 0.045,
          fromOffset: [px * 0.4, 3.2, pz],
          layer: "structure",
        });
      }
    }
  }

  // 顶部横梁 + 3 盏工业射灯（琥珀暖金微光，绝不过曝）
  for (let bx = -2; bx <= 2; bx++) {
    blocks.push({
      x: bx * 0.88,
      y: 1.72,
      z: -0.8,
      sx: 0.82,
      sy: 0.16,
      sz: 0.24,
      color: "#cbd5e1",
      roughness: 0.25,
      metalness: 0.75,
      delay: 0.42 + Math.abs(bx) * 0.03,
      fromOffset: [0, 3.8, -0.8],
      layer: "structure",
    });
  }
  for (const lx of [-1.25, 0, 1.25]) {
    blocks.push({
      x: lx,
      y: 1.56,
      z: -0.35,
      sx: 0.22,
      sy: 0.14,
      sz: 0.24,
      color: "#334155",
      emissive: accentColor,
      emissiveIntensity: 0.55,
      delay: 0.62,
      fromOffset: [lx, 3.6, 0.5],
      layer: "prop",
    });
  }

  // 立体主背板模块拼装（15 块模块化灯箱砖从空中飞入咬合）
  for (let gx = -2; gx <= 2; gx++) {
    for (let gy = 0; gy < 3; gy++) {
      blocks.push({
        x: gx * 0.72,
        y: -0.45 + gy * 0.68,
        z: -0.95,
        sx: 0.68,
        sy: 0.64,
        sz: 0.16,
        color: "#334155",
        roughness: 0.4,
        metalness: 0.35,
        delay: 0.26 + gy * 0.08 + Math.abs(gx) * 0.04,
        fromOffset: flyOffset(seq++, gy, 4.4),
        layer: "hero",
      });
    }
  }

  // 前台立体接待台 + 侧翼展架
  blocks.push({
    x: -1.15,
    y: -0.68,
    z: 0.72,
    sx: 1.25,
    sy: 0.82,
    sz: 0.52,
    color: "#e2e8f0",
    roughness: 0.42,
    metalness: 0.1,
    delay: 0.56,
    fromOffset: [-2.4, 2.2, 2.2],
    layer: "prop",
  });
  blocks.push({
    x: -1.15,
    y: -0.24,
    z: 0.72,
    sx: 1.32,
    sy: 0.08,
    sz: 0.58,
    color: accentColor,
    roughness: 0.32,
    metalness: 0.45,
    delay: 0.62,
    fromOffset: [-2.4, 2.8, 2.2],
    layer: "prop",
  });

  return blocks;
}

/** 3. 立体微缩建筑群拔地生长（通用无素材纯创意场景） */
export function buildCityBlockRiseBlueprint(accentColor = "#38bdf8"): VoxelBlock[] {
  const blocks: VoxelBlock[] = [];
  let seq = 1;
  for (let ix = -3; ix <= 3; ix++) {
    for (let iz = -3; iz <= 3; iz++) {
      const dist = Math.hypot(ix, iz);
      const floors = Math.max(1, Math.round(5.5 - dist * 0.9 + hash01(ix * 13 + iz * 7) * 2.5));
      for (let fy = 0; fy < floors; fy++) {
        const isTop = fy === floors - 1;
        blocks.push({
          x: ix * 0.58,
          y: -1.2 + fy * 0.42,
          z: iz * 0.58,
          sx: 0.48,
          sy: 0.38,
          sz: 0.48,
          color: isTop ? "#e2e8f0" : (fy % 2 === 0 ? "#1e293b" : "#334155"),
          emissive: isTop && hash01(seq * 5) > 0.55 ? accentColor : undefined,
          emissiveIntensity: 0.45,
          roughness: 0.42,
          metalness: 0.28,
          delay: 0.05 + dist * 0.06 + fy * 0.05,
          fromOffset: [ix * 0.25, 3.6 + fy * 0.4, iz * 0.25],
          layer: isTop ? "prop" : "hero",
        });
        seq++;
      }
    }
  }
  return blocks;
}

export function resolveVoxelBlueprint(preset: string, accentColor: string): VoxelBlock[] {
  const key = String(preset || "voxel_cat_desk").toLowerCase();
  if (key.includes("expo") || key.includes("booth") || key.includes("stage")) {
    return buildExpoBoothBlueprint(accentColor);
  }
  if (key.includes("city") || key.includes("architect") || key.includes("server")) {
    return buildCityBlockRiseBlueprint(accentColor);
  }
  return buildVoxelCatDeskBlueprint();
}
