import { ChatEvent } from '../models';

/**
 * Reads a Server-Sent Events stream and yields one parsed event at a time.
 *
 * The browser's EventSource only does GET requests, and our chat is a POST with a body,
 * so we read the response of fetch() ourselves. The bytes arrive in random-sized pieces:
 * an event can be split over two pieces, or one piece can hold three events.
 * We keep a buffer and only parse up to the last complete event ("\n\n" ends an event).
 */
export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split('\n\n');
      buffer = events.pop() ?? ''; // the last part may be incomplete: keep it for the next piece
      for (const raw of events) {
        const event = parseEvent(raw);
        if (event) yield event;
      }
    }
    const last = parseEvent(buffer);
    if (last) yield last;
  } finally {
    reader.releaseLock();
  }
}

/** "data: {...}" lines of one event -> the JSON object, or null for comments and empty events */
export function parseEvent(raw: string): ChatEvent | null {
  const data = raw
    .split('\n')
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart())
    .join('\n');
  return data ? (JSON.parse(data) as ChatEvent) : null;
}
