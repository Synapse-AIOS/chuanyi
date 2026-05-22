<script setup lang="ts">
/**
 * FeedbackBar —— 一行反馈控件（👍 👎 ⭐ 💬）
 *
 * 自动调 POST /v1/feedback。
 * 如果父组件已经接管反馈逻辑，可以不监听 emit，自己拦截。
 */
import { ref } from "vue";

interface Props {
  apiBaseUrl: string;
  apiKey: string;
  app: string;
  traceId: string;
  sessionId?: string;
  toolCallId?: number;
  /** 启用哪些（默认全开） */
  enableThumb?: boolean;
  enableRating?: boolean;
  enableComment?: boolean;
}

const props = withDefaults(defineProps<Props>(), {
  enableThumb: true,
  enableRating: true,
  enableComment: true,
});

const emit = defineEmits<{
  (e: "submitted", payload: { kind: string; value: unknown }): void;
}>();

const submitting = ref(false);
const submittedKind = ref<string | null>(null);
const showRating = ref(false);
const ratingValue = ref<number | null>(null);
const showComment = ref(false);
const commentValue = ref("");

async function send(kind: string, body: Record<string, unknown>) {
  submitting.value = true;
  try {
    const res = await fetch(props.apiBaseUrl.replace(/\/$/, "") + "/v1/feedback", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${props.apiKey}`,
      },
      body: JSON.stringify({
        app: props.app,
        trace_id: props.traceId,
        session_id: props.sessionId,
        tool_call_id: props.toolCallId,
        kind,
        ...body,
      }),
    });
    if (!res.ok) {
      console.warn("feedback failed", res.status);
      return;
    }
    submittedKind.value = kind;
    emit("submitted", { kind, value: body });
  } catch (err) {
    console.warn("feedback error", err);
  } finally {
    submitting.value = false;
  }
}

function thumbUp() { send("thumb", { thumb: "up" }); }
function thumbDown() { send("thumb", { thumb: "down" }); }
function pickRating(n: number) {
  ratingValue.value = n;
  send("rating", { rating: n });
  showRating.value = false;
}
function submitComment() {
  if (!commentValue.value.trim()) return;
  send("comment", { comment: commentValue.value.trim() });
  showComment.value = false;
  commentValue.value = "";
}
</script>

<template>
  <div class="cy-fbbar">
    <button
      v-if="enableThumb"
      type="button"
      :class="['cy-fb-btn', { active: submittedKind === 'thumb' }]"
      :disabled="submitting"
      title="赞"
      @click="thumbUp"
    >👍</button>
    <button
      v-if="enableThumb"
      type="button"
      :class="['cy-fb-btn']"
      :disabled="submitting"
      title="踩"
      @click="thumbDown"
    >👎</button>

    <button
      v-if="enableRating"
      type="button"
      class="cy-fb-btn"
      :disabled="submitting"
      title="打分"
      @click="showRating = !showRating; showComment = false"
    >⭐</button>

    <button
      v-if="enableComment"
      type="button"
      class="cy-fb-btn"
      :disabled="submitting"
      title="评论"
      @click="showComment = !showComment; showRating = false"
    >💬</button>

    <span v-if="submittedKind" class="cy-fb-thanks">已记录 ✓</span>

    <!-- 打分浮层 -->
    <div v-if="showRating" class="cy-fb-popover">
      <span style="margin-right:6px;font-size:12px;color:#666;">打几分？</span>
      <button
        v-for="n in 5"
        :key="n"
        type="button"
        class="cy-fb-star"
        :class="{ active: (ratingValue || 0) >= n }"
        @click="pickRating(n)"
      >★</button>
    </div>

    <!-- 评论 -->
    <div v-if="showComment" class="cy-fb-popover" style="display:flex;flex-direction:column;gap:6px;align-items:stretch;">
      <textarea
        v-model="commentValue"
        rows="2"
        placeholder="写点反馈…"
        style="width: 240px; font-family: inherit; font-size: 12px; border: 1px solid #e5e7eb; border-radius: 4px; padding: 6px;"
      />
      <div style="text-align:right;">
        <button
          type="button"
          class="cy-fb-btn"
          :disabled="!commentValue.trim() || submitting"
          @click="submitComment"
        >提交</button>
      </div>
    </div>
  </div>
</template>

<style>
.cy-fbbar {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  position: relative;
  font-size: 13px;
}
.cy-fb-btn {
  background: transparent;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: 999px;
  padding: 2px 8px;
  cursor: pointer;
  font-size: 13px;
  line-height: 1.2;
  color: var(--cy-text, #1f2937);
  transition: all 0.12s;
}
.cy-fb-btn:hover:not(:disabled) {
  background: var(--cy-bg-secondary, #f3f4f6);
  border-color: var(--cy-primary, #2563eb);
}
.cy-fb-btn.active {
  background: color-mix(in srgb, var(--cy-primary, #2563eb) 15%, transparent);
  border-color: var(--cy-primary, #2563eb);
}
.cy-fb-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.cy-fb-thanks {
  font-size: 11.5px;
  color: var(--cy-color-success, #10b981);
  margin-left: 6px;
}
.cy-fb-popover {
  position: absolute;
  top: 100%;
  left: 0;
  margin-top: 6px;
  background: #fff;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: 6px;
  box-shadow: 0 4px 12px rgba(0,0,0,0.08);
  padding: 8px 10px;
  z-index: 10;
  display: flex;
  align-items: center;
}
.cy-fb-star {
  font-size: 18px;
  color: #d1d5db;
  background: transparent;
  border: none;
  cursor: pointer;
  padding: 0 2px;
}
.cy-fb-star.active {
  color: #f59e0b;
}
</style>
