<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import type { ChartAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: ChartAction }>();

const containerRef = ref<HTMLDivElement | null>(null);
let instance: any = null;
let resizeObserver: ResizeObserver | null = null;

/**
 * Build ECharts option from ChartAction.
 *
 * Convention:
 * - action.config 已是接近 ECharts option 的结构（title/x_axis/y_axis/series/options）
 * - chart_type 决定 series.type，donut 特殊处理为 pie + radius
 */
function buildOption(action: ChartAction): Record<string, unknown> {
  const cfg = action.config || {};
  const title = (cfg.title as string) || action.title;
  const opt: Record<string, unknown> = {
    title: title ? { text: title, left: "left", textStyle: { fontSize: 14 } } : undefined,
    tooltip: { trigger: action.chart_type === "pie" || action.chart_type === "donut" ? "item" : "axis" },
    grid: { left: 40, right: 16, top: title ? 36 : 16, bottom: 32 },
  };

  // axes
  if (cfg.x_axis) opt.xAxis = cfg.x_axis;
  if (cfg.y_axis) opt.yAxis = cfg.y_axis;

  // series
  const rawSeries = (cfg.series as Array<Record<string, unknown>>) || [];
  let seriesType: string = action.chart_type;
  let extraSeriesProps: Record<string, unknown> = {};
  if (action.chart_type === "donut") {
    seriesType = "pie";
    extraSeriesProps = { radius: ["45%", "70%"] };
  } else if (action.chart_type === "area") {
    seriesType = "line";
    extraSeriesProps = { areaStyle: {} };
  }
  opt.series = rawSeries.map((s) => ({
    type: seriesType,
    smooth: seriesType === "line",
    ...extraSeriesProps,
    ...s,
  }));

  // pie/donut: 默认放大居中
  if (action.chart_type === "pie" || action.chart_type === "donut") {
    delete opt.grid;
    delete opt.xAxis;
    delete opt.yAxis;
  }

  // legend：series 多于 1 时显示
  if (rawSeries.length > 1) {
    opt.legend = { bottom: 0 };
    opt.grid = { ...(opt.grid as object), bottom: 40 };
  }

  // 透传用户附加 options
  if (cfg.options && typeof cfg.options === "object") {
    Object.assign(opt, cfg.options);
  }

  return opt;
}

async function initChart() {
  if (!containerRef.value) return;
  const echarts = await import("echarts");
  if (!instance) {
    instance = echarts.init(containerRef.value);
    if (typeof ResizeObserver !== "undefined") {
      resizeObserver = new ResizeObserver(() => instance && instance.resize());
      resizeObserver.observe(containerRef.value);
    }
  }
  instance.setOption(buildOption(props.action), true);
}

onMounted(() => {
  initChart();
});

watch(
  () => props.action,
  () => initChart(),
  { deep: true },
);

onBeforeUnmount(() => {
  if (resizeObserver) resizeObserver.disconnect();
  if (instance) {
    instance.dispose();
    instance = null;
  }
});
</script>

<template>
  <div class="cy-chart-card">
    <div ref="containerRef" class="cy-chart-canvas"></div>
    <div v-if="action.summary" class="cy-chart-summary">{{ action.summary }}</div>
  </div>
</template>

<style>
.cy-chart-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cy-chart-canvas {
  width: 100%;
  height: 280px;
  min-height: 240px;
}
.cy-chart-summary {
  font-size: 12px;
  color: var(--cy-text-muted, #6b7280);
  border-top: 1px dashed var(--cy-border, #e5e7eb);
  padding-top: 8px;
}
</style>
