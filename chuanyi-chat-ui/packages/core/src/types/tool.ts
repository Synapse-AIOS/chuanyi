/**
 * Tool 类型（用于 Playground / Admin 列出工具）
 */

export interface ToolPublic {
  operation_id: string;
  description: string;
  parameters: Record<string, unknown>;
}
