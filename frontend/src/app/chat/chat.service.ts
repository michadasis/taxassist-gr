import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

import { ChatEvent, ChatMessage } from '../models';
import { readSse } from './sse';

export class HttpStatusError extends Error {
  constructor(readonly status: number) {
    super(`HTTP ${status}`);
  }
}

/**
 * Sends the conversation to the backend and streams back the agent's events.
 *
 * It returns an Observable: nothing is sent until someone subscribes, events arrive one by one,
 * and unsubscribing (e.g. the user presses "Stop" or leaves the page) aborts the HTTP request.
 */
@Injectable({ providedIn: 'root' })
export class ChatService {
  private readonly http = inject(HttpClient);

  /** 👍 / 👎 on an answer. Fire and forget: a failed rating is not worth an error message. */
  feedback(body: {
    rating: 'up' | 'down';
    question: string;
    answer: string;
    tools: string[];
  }): void {
    this.http.post('/api/feedback', body).subscribe({ error: () => undefined });
  }

  /** Example questions for the home screen, different on every call */
  suggestions(): Observable<string[]> {
    return this.http.get<{ questions: string[] }>('/api/suggestions').pipe(map((r) => r.questions));
  }

  stream(messages: ChatMessage[]): Observable<ChatEvent> {
    return new Observable<ChatEvent>((subscriber) => {
      const controller = new AbortController();

      (async () => {
        try {
          const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ messages }),
            signal: controller.signal,
          });
          if (!response.ok || !response.body) {
            throw new HttpStatusError(response.status);
          }
          for await (const event of readSse(response.body)) {
            subscriber.next(event);
          }
          subscriber.complete();
        } catch (err) {
          if (!controller.signal.aborted) subscriber.error(err);
        }
      })();

      return () => controller.abort(); // runs on unsubscribe
    });
  }
}
