<script setup lang="ts">
defineProps<{ visible: boolean }>();
const emit = defineEmits<{ (e: "close"): void }>();

const steps = [
  {
    num: "01",
    title: "创建或打开项目",
    desc: "点击左侧「+ 一键新建项目」即可立刻开始。有截图或录屏直接拖进素材区；没有任何素材也可以直接留空，用纯文字想法生成 3D 创意视频。",
  },
  {
    num: "02",
    title: "挑选风格与配乐（可选）",
    desc: "打开右上角「📦 资产库」，像点菜一样自由勾选画面积木、动效字幕花样、配音音色与背景音乐；也可以直接交给 AI 根据内容全权搭配。",
  },
  {
    num: "03",
    title: "对话策划并确认分镜",
    desc: "在中间对话框直接说出你想拍的主题、风格和大致时长。AI 导演会为你规划完整分镜方案，确认满意后点击开始制作即可自动出片。",
  },
  {
    num: "04",
    title: "预览成片与局部秒改",
    desc: "成片生成后直接在右侧播放预览。如果某几秒不满意，无需整条重做——直接点击视频下方「可视化镜头时间条」里的对应色块，一句话精调并快速重渲这一段。",
  },
];
</script>

<template>
  <div v-if="visible" class="guide-backdrop" @click.self="emit('close')">
    <div class="guide-dialog">
      <div class="guide-head">
        <div>
          <h3>四步上手指南</h3>
          <p class="guide-sub">免学复杂时间轴，说话就能出电影级与 3D 动态大片</p>
        </div>
        <button type="button" class="btn-x" @click="emit('close')">✕</button>
      </div>

      <div class="steps-grid">
        <div v-for="s in steps" :key="s.num" class="step-card">
          <div class="step-num">STEP {{ s.num }}</div>
          <h4>{{ s.title }}</h4>
          <p>{{ s.desc }}</p>
        </div>
      </div>

      <div class="guide-tip">
        <strong>💡 小贴士：</strong>首次使用前，请先点击右上角「⚙ 设置」填入一个 AI 模型 Key，保存即可立即开启创作。
      </div>

      <div class="guide-foot">
        <button type="button" class="btn-ok" @click="emit('close')">我知道了，开始创作</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.guide-backdrop {
  position: fixed;
  inset: 0;
  z-index: 95;
  background: rgba(2, 6, 23, 0.72);
  backdrop-filter: blur(5px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.guide-dialog {
  width: min(680px, 95vw);
  border-radius: 14px;
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  box-shadow: 0 28px 70px rgba(0, 0, 0, 0.55);
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.guide-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.guide-head h3 {
  margin: 0;
  font-size: 18px;
}

.guide-sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--text-muted);
}

.btn-x {
  background: transparent;
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  border-radius: 6px;
  width: 28px;
  height: 28px;
  cursor: pointer;
}

.steps-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.step-card {
  padding: 13px 14px;
  border-radius: 10px;
  background: rgba(15, 23, 42, 0.65);
  border: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.step-num {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  color: var(--accent);
  letter-spacing: 0.08em;
}

.step-card h4 {
  margin: 0;
  font-size: 14px;
  color: var(--text-primary);
}

.step-card p {
  margin: 0;
  font-size: 12px;
  line-height: 1.55;
  color: var(--text-secondary);
}

.guide-tip {
  padding: 10px 12px;
  border-radius: 8px;
  background: rgba(56, 189, 248, 0.1);
  border: 1px solid rgba(56, 189, 248, 0.25);
  font-size: 12px;
  color: #bae6fd;
}

.guide-foot {
  display: flex;
  justify-content: flex-end;
}

.btn-ok {
  background: var(--accent);
  color: #04131f;
  border: none;
  border-radius: 8px;
  padding: 8px 18px;
  font-size: 12.5px;
  font-weight: 800;
  cursor: pointer;
}
</style>
