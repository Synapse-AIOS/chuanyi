<script setup lang="ts">
/**
 * 侧边栏布局：左主区（iframe 嵌入业务页面）+ 右对话面板。
 * 这是 v4 §6.4 推荐的"对话 + 业务数据并排"模式。
 */
defineProps<{ embedUrl?: string }>();
</script>

<template>
  <div class="cy-sidebar-layout">
    <main class="cy-main">
      <iframe
        v-if="embedUrl"
        :src="embedUrl"
        sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
        frameborder="0"
        class="cy-embed-iframe"
      ></iframe>
      <div v-else class="cy-main-placeholder">
        <slot name="main">
          <div class="cy-empty">
            <p>等待对话产生 EmbedAction…</p>
            <p style="opacity:0.6;font-size:12px">业务页面会嵌入到这里</p>
          </div>
        </slot>
      </div>
    </main>
    <aside class="cy-aside">
      <slot name="chat" />
    </aside>
  </div>
</template>

<style>
.cy-sidebar-layout {
  display: flex;
  height: 100%;
  width: 100%;
}
.cy-main {
  flex: 1;
  overflow: hidden;
  position: relative;
}
.cy-embed-iframe {
  width: 100%;
  height: 100%;
  border: 0;
}
.cy-main-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--cy-text-muted, #6b7280);
}
.cy-aside {
  width: 380px;
  flex-shrink: 0;
  border-left: 1px solid var(--cy-border, #e5e7eb);
  display: flex;
  flex-direction: column;
}
.cy-empty {
  text-align: center;
  padding: 24px;
}
</style>
