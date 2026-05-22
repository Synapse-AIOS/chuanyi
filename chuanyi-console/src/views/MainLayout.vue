<script setup lang="ts">
import { computed, h } from "vue";
import { NLayout, NLayoutHeader, NLayoutSider, NLayoutContent, NMenu, NMessageProvider } from "naive-ui";
import { RouterLink, RouterView, useRoute } from "vue-router";

const route = useRoute();

const menuOptions = [
  {
    key: "dashboard",
    label: () => h(RouterLink, { to: { name: "dashboard" } }, () => "仪表盘"),
  },
  {
    key: "setup",
    label: () => h(RouterLink, { to: { name: "setup" } }, () => "🧙 模型配置"),
  },
  {
    key: "apps",
    label: () => h(RouterLink, { to: { name: "apps-list" } }, () => "App 管理"),
  },
  {
    key: "playground",
    label: () => h(RouterLink, { to: { name: "playground" } }, () => "Playground"),
  },
  {
    key: "logs",
    label: () => h(RouterLink, { to: { name: "logs" } }, () => "调用日志"),
  },
  {
    key: "insights",
    label: () => h(RouterLink, { to: { name: "insights" } }, () => "📊 Insights"),
  },
  {
    key: "advisor",
    label: () => h(RouterLink, { to: { name: "advisor" } }, () => "🩺 Advisor"),
  },
  {
    key: "scripts",
    label: () => h(RouterLink, { to: { name: "scripts" } }, () => "🐍 Python 脚本"),
  },
];

const activeKey = computed(() => {
  if (route.name === "app-detail" || route.name === "apps-list") return "apps";
  return String(route.name || "dashboard");
});
</script>
<template>
  <NMessageProvider>
    <NLayout has-sider style="height: 100vh">
      <NLayoutSider :width="220" bordered>
        <div style="padding: 16px; font-weight: bold; font-size: 18px;">ChuanYi</div>
        <NMenu :options="menuOptions" :value="activeKey" />
      </NLayoutSider>
      <NLayout>
        <NLayoutHeader bordered style="height: 56px; padding: 0 24px; display: flex; align-items: center;">
          <span style="font-weight: 500;">管理控制台</span>
        </NLayoutHeader>
        <NLayoutContent style="padding: 24px;">
          <RouterView />
        </NLayoutContent>
      </NLayout>
    </NLayout>
  </NMessageProvider>
</template>
