<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import {
  NAlert,
  NCard,
  NEmpty,
  NRadioButton,
  NRadioGroup,
  NSelect,
  NSpace,
  NSpin,
  NStatistic,
  NTag,
  useMessage,
} from "naive-ui";
import { AppsApi, type AppDetail } from "@/api/apps";
import { AdvisorApi, type AdvisorResponse, type Suggestion } from "@/api/advisor";

const message = useMessage();

const apps = ref<AppDetail[]>([]);
const selectedApp = ref<string | null>(null);
const period = ref<"7d" | "30d">("7d");
const data = ref<AdvisorResponse | null>(null);
const loading = ref(false);

const appOptions = computed(() => [
  { label: "全部 App", value: null },
  ...apps.value.map((a) => ({ label: a.name, value: a.name })),
]);

async function loadApps() {
  try { apps.value = await AppsApi.list(); } catch (_) { /* ignore */ }
}

async function loadAdvisor() {
  loading.value = true;
  try {
    data.value = await AdvisorApi.suggestions({
      app: selectedApp.value || undefined,
      period: period.value,
    });
  } catch (err: any) {
    message.error(err.uiMessage || "加载建议失败");
  } finally {
    loading.value = false;
  }
}

watch([selectedApp, period], () => loadAdvisor());

onMounted(async () => {
  await loadApps();
  await loadAdvisor();
});

function severityType(s: Suggestion["severity"]): "info" | "warning" | "error" {
  return s === "critical" ? "error" : s === "warning" ? "warning" : "info";
}
function severityIcon(s: Suggestion["severity"]): string {
  return s === "critical" ? "🔥" : s === "warning" ? "⚠️" : "ℹ️";
}
</script>

<template>
  <div>
    <NSpace justify="space-between" align="center" style="margin-bottom: 16px;">
      <h2 style="margin: 0; font-size: 20px;">🩺 Advisor 改进建议</h2>
      <NSpace>
        <NSelect
          v-model:value="selectedApp"
          :options="appOptions"
          placeholder="App"
          style="width: 180px;"
        />
        <NRadioGroup v-model:value="period">
          <NRadioButton value="7d">7d</NRadioButton>
          <NRadioButton value="30d">30d</NRadioButton>
        </NRadioGroup>
      </NSpace>
    </NSpace>

    <NSpin :show="loading">
      <NSpace
        v-if="data && data.summary.total > 0"
        :size="12"
        style="margin-bottom: 16px;"
      >
        <NCard :bordered="false" style="min-width: 140px;">
          <NStatistic label="🔥 紧急" :value="data.summary.critical" />
        </NCard>
        <NCard :bordered="false" style="min-width: 140px;">
          <NStatistic label="⚠️ 警告" :value="data.summary.warning" />
        </NCard>
        <NCard :bordered="false" style="min-width: 140px;">
          <NStatistic label="ℹ️ 提示" :value="data.summary.info" />
        </NCard>
      </NSpace>

      <NEmpty
        v-if="data && data.suggestions.length === 0"
        description="目前一切正常，没有需要关注的项 ✓"
      />

      <NCard
        v-for="(s, i) in data?.suggestions || []"
        :key="i"
        :bordered="false"
        style="margin-bottom: 12px;"
      >
        <NSpace align="start">
          <span style="font-size: 22px;">{{ severityIcon(s.severity) }}</span>
          <div style="flex: 1;">
            <div style="display:flex; align-items:center; gap: 6px; margin-bottom: 6px;">
              <NTag :type="severityType(s.severity)" size="small">
                {{ s.severity }}
              </NTag>
              <NTag size="small">{{ s.kind }}</NTag>
              <NTag size="small" type="default">{{ s.target }}</NTag>
            </div>
            <h3 style="margin: 0 0 6px; font-size: 15px;">{{ s.title }}</h3>
            <div style="font-size: 13px; color: #555; line-height: 1.6;">
              <strong>原因：</strong>{{ s.rationale }}
            </div>
            <div style="font-size: 13px; color: #2563eb; line-height: 1.6; margin-top: 6px; white-space: pre-wrap;">
              <strong>建议：</strong>{{ s.suggested_action }}
            </div>
            <div
              v-if="Object.keys(s.metrics).length"
              style="font-size: 11.5px; color: #999; margin-top: 6px;"
            >
              {{ Object.entries(s.metrics).map(([k,v]) => `${k}=${v}`).join(' · ') }}
            </div>
          </div>
        </NSpace>
      </NCard>

      <div
        v-if="data"
        style="font-size: 11.5px; color: #999; margin-top: 12px; text-align: right;"
      >
        生成于：{{ data.generated_at?.replace('T', ' ').slice(0, 19) }}
      </div>
    </NSpin>
  </div>
</template>
