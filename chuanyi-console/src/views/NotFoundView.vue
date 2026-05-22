<script setup lang="ts">
import { NResult, NButton } from "naive-ui";
import { useRouter } from "vue-router";
const router = useRouter();
</script>
<template>
  <NResult status="404" title="页面不存在" description="走错地方了">
    <template #footer>
      <NButton @click="router.push('/')">返回首页</NButton>
    </template>
  </NResult>
</template>
