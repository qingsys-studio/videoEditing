<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "../../i18n";

defineProps<{
  workspaceOpened: boolean;
  llmConfigured: boolean;
  sending: boolean;
}>();

const emit = defineEmits<{
  (e: "quick-start", prompt: string): void;
  (e: "send", prompt: string): void;
  (e: "open-settings"): void;
  (e: "open-assets"): void;
}>();

const { dict } = useI18n();

const starterCards = computed(() => [
  {
    icon: "✨",
    badge: dict.value.hero.card1Badge,
    title: dict.value.hero.card1Title,
    desc: dict.value.hero.card1Desc,
    prompt: "用零素材纯程序化方式制作一条 20 秒创意短片：用 3D 体素积木搭建工位、黑金 3D 地球大圆航线与逻辑图解展现科技想象力，搭配多种动效字幕花样",
  },
  {
    icon: "🖼",
    badge: dict.value.hero.card2Badge,
    title: dict.value.hero.card2Title,
    desc: dict.value.hero.card2Desc,
    prompt: "分析当前素材，为我策划一条 20 秒电影级产品宣发大片，把核心卖点用去 PPT 化的镜头语言与多花样字幕演活",
  },
  {
    icon: "📚",
    badge: dict.value.hero.card3Badge,
    title: dict.value.hero.card3Title,
    desc: dict.value.hero.card3Desc,
    prompt: "策划一条 20 秒高质感知识科普短片，采用暖米白手稿画布、逻辑节点连线与卡点动效字幕，节奏明快克制",
  },
]);

function handleCardClick(prompt: string, opened: boolean) {
  if (opened) {
    emit("send", prompt);
  } else {
    emit("quick-start", prompt);
  }
}
</script>

<template>
  <div class="hero-wrap">
    <div v-if="!llmConfigured" class="setup-banner">
      <span>👋 {{ dict.hero.setupBanner }}</span>
      <button type="button" class="btn-setup-go" @click="emit('open-settings')">{{ dict.hero.setupBtn }}</button>
    </div>

    <div class="hero-head">
      <div class="hero-badges">
        <span class="h-badge">{{ dict.hero.badgeNoTimeline }}</span>
        <span class="h-badge">{{ dict.hero.badgeZeroMedia }}</span>
        <span class="h-badge">{{ dict.hero.badgePartialFix }}</span>
      </div>
      <h2 class="hero-title">{{ dict.hero.title }}</h2>
      <p class="hero-sub">
        {{ workspaceOpened ? dict.hero.subOpened : dict.hero.subClosed }}
      </p>
    </div>

    <div class="starter-grid">
      <button
        v-for="card in starterCards"
        :key="card.title"
        type="button"
        class="starter-card"
        :disabled="sending"
        @click="handleCardClick(card.prompt, workspaceOpened)"
      >
        <div class="sc-top">
          <span class="sc-icon">{{ card.icon }}</span>
          <span class="sc-badge">{{ card.badge }}</span>
        </div>
        <strong class="sc-title">{{ card.title }}</strong>
        <p class="sc-desc">{{ card.desc }}</p>
      </button>
    </div>

    <div class="flow-strip">
      <div class="flow-item"><span class="fn">1</span> {{ dict.hero.flow1 }}</div>
      <span class="flow-arr">→</span>
      <button type="button" class="flow-item link" @click="emit('open-assets')">
        <span class="fn">2</span> {{ dict.hero.flow2 }}
      </button>
      <span class="flow-arr">→</span>
      <div class="flow-item"><span class="fn">3</span> {{ dict.hero.flow3 }}</div>
      <span class="flow-arr">→</span>
      <div class="flow-item"><span class="fn">4</span> {{ dict.hero.flow4 }}</div>
    </div>
  </div>
</template>

<style scoped>
.hero-wrap {
  margin: auto 0;
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  max-width: 760px;
  align-self: center;
  width: 100%;
}

.setup-banner {
  width: 100%;
  padding: 10px 14px;
  border-radius: 10px;
  background: rgba(245, 158, 11, 0.14);
  border: 1px solid rgba(245, 158, 11, 0.4);
  color: #fde68a;
  font-size: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.btn-setup-go {
  flex-shrink: 0;
  background: #f59e0b;
  color: #1c1002;
  border: none;
  border-radius: 6px;
  padding: 5px 12px;
  font-size: 11.5px;
  font-weight: 800;
  cursor: pointer;
}

.hero-head {
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.hero-badges {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px;
}

.h-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(56, 189, 248, 0.12);
  border: 1px solid rgba(56, 189, 248, 0.28);
  color: #7dd3fc;
}

.hero-title {
  margin: 2px 0 0;
  font-size: 21px;
  font-weight: 800;
  color: var(--text-primary);
}

.hero-sub {
  margin: 0;
  font-size: 12.5px;
  color: var(--text-secondary);
}

.starter-grid {
  width: 100%;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.starter-card {
  text-align: left;
  padding: 13px 14px;
  border-radius: 11px;
  background: rgba(15, 23, 42, 0.72);
  border: 1px solid var(--border-subtle);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 7px;
  transition: border-color 0.15s ease, transform 0.15s ease, background 0.15s ease;
}

.starter-card:hover:not(:disabled) {
  border-color: var(--accent);
  background: rgba(30, 41, 59, 0.85);
  transform: translateY(-2px);
}

.sc-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.sc-icon {
  font-size: 18px;
}

.sc-badge {
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.16);
  color: #cbd5e1;
}

.sc-title {
  font-size: 13px;
  color: var(--text-primary);
}

.sc-desc {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--text-muted);
}

.flow-strip {
  width: 100%;
  padding: 9px 12px;
  border-radius: 9px;
  background: rgba(15, 23, 42, 0.48);
  border: 1px dashed rgba(148, 163, 184, 0.25);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 8px;
  font-size: 11px;
  color: var(--text-secondary);
}

.flow-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.flow-item.link {
  background: transparent;
  border: none;
  color: var(--accent);
  font-size: 11px;
  cursor: pointer;
  padding: 0;
}

.fn {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: rgba(56, 189, 248, 0.2);
  color: #7dd3fc;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
}

.flow-arr {
  color: var(--text-muted);
}
</style>
