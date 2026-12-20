import { computed, ref } from "vue";
import { resolveApiUrl } from "../api/studio";
import { enUS } from "./en-US";
import { zhCN, type I18nDict } from "./zh-CN";

export type UiLocale = "zh-CN" | "en-US";

const STORAGE_KEY = "clipforge_ui_locale";
const initialRaw = typeof window !== "undefined" ? window.localStorage.getItem(STORAGE_KEY) : null;
const currentLocale = ref<UiLocale>(initialRaw === "en-US" ? "en-US" : "zh-CN");

const dicts: Record<UiLocale, I18nDict> = {
  "zh-CN": zhCN,
  "en-US": enUS,
};

export function useI18n() {
  const dict = computed<I18nDict>(() => dicts[currentLocale.value] || zhCN);

  function setLocale(next: UiLocale, persistBackend = true) {
    const normalized: UiLocale = next === "en-US" ? "en-US" : "zh-CN";
    currentLocale.value = normalized;
    if (typeof window !== "undefined") {
      window.localStorage.setItem(STORAGE_KEY, normalized);
    }
    if (persistBackend) {
      fetch(resolveApiUrl("/api/settings"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ui_locale: normalized }),
      }).catch(() => {});
    }
  }

  function toggleLocale() {
    setLocale(currentLocale.value === "zh-CN" ? "en-US" : "zh-CN", true);
  }

  return {
    locale: currentLocale,
    dict,
    setLocale,
    toggleLocale,
  };
}
