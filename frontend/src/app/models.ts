// The shapes of the data the backend sends (they mirror backend/app/schemas.py and agent.py)

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface Source {
  n: number; // the number the answer cites as [n]
  document: string;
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
  | { type: 'done' }
  | { type: 'error'; message: string };

export interface DocumentInfo {
  id: number;
  name: string;
  chunks: number;
  created_at: string;
}

// A message as the chat screen shows it: the text plus what happened while it was written
export interface UiMessage extends ChatMessage {
  tools: { name: string; arguments: Record<string, unknown> }[];
  sources: Source[];
  error?: string;
  streaming?: boolean;
}
