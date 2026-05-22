/**
 * 反馈 API 客户端
 *
 * 详见 docs/v4/04-反馈闭环.md §3.2
 */

export interface FeedbackPayload {
  trace_id: string;
  session_id: string;
  feedback_type: "rating" | "comment" | "thumbs" | "pain_point";
  rating?: 1 | 2 | 3 | 4 | 5;
  thumbs?: "up" | "down";
  comment?: string;
  pain_point?: Record<string, unknown>;
}

export interface SubmitFeedbackOptions {
  apiBaseUrl: string;
  apiKey: string;
  payload: FeedbackPayload;
  signal?: AbortSignal;
}

export async function submitFeedback(options: SubmitFeedbackOptions): Promise<void> {
  const { apiBaseUrl, apiKey, payload, signal } = options;
  const resp = await fetch(`${apiBaseUrl}/v1/feedback`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${apiKey}`,
    },
    body: JSON.stringify(payload),
    signal,
  });
  if (!resp.ok) {
    throw new Error(`Feedback submission failed: HTTP ${resp.status}`);
  }
}
