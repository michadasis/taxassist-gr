// The shapes of the data the backend sends (they mirror backend/app/schemas.py and agent.py)

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface Source {
  n: number; // the number the answer cites as [n]
  document: string;
  title: string; // e.g. the law and which version of it
  url: string | null; // the official PDF, when known
  position: number;
  content: string;
  score: number;
}

// One Server-Sent Event from POST /api/chat. The "type" field tells which one it is
// (a discriminated union: after checking `type`, TypeScript knows the other fields).
export type ChatEvent =
  | { type: 'token'; text: string }
  | { type: 'tool_call'; name: string; arguments: Record<string, unknown> }
  | { type: 'sources'; sources: Source[] }
  | { type: 'done'; stats?: AnswerStats }
  | { type: 'error'; message: string };

// What one answer cost (backend/app/agent.py, class Stats)
export interface AnswerStats {
  seconds: number;
  model_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  tools: string[];
}

export interface DocumentInfo {
  id: number;
  name: string;
  chunks: number;
  created_at: string;
  title?: string | null; // the law and its version, when the document has a header
  url?: string | null; // the official PDF
}

// A message as the chat screen shows it: the text plus what happened while it was written
export interface UiMessage extends ChatMessage {
  tools: { name: string; arguments: Record<string, unknown> }[];
  sources: Source[];
  error?: string;
  streaming?: boolean;
  stats?: AnswerStats;
  rating?: 'up' | 'down';
}
