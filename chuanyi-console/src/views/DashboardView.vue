<script setup lang="ts">
import { NCard, NSpace, NTag } from "naive-ui";
</script>
<template>
  <NSpace vertical :size="24">
    <h2>仪表盘</h2>
    <NCard title="服务状态">
      <NTag type="success">运行中</NTag>
      <p style="margin-top: 16px; color: #6b7280;">Phase 1 进行中。后续 Sprint 增量填充指标。</p>
    </NCard>
  </NSpace>
</template>
