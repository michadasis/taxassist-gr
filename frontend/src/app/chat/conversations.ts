import { Injectable, InjectionToken, inject, signal } from '@angular/core';

import { UiMessage } from '../models';

/**
 * Conversations are kept in the user's own browser (localStorage), never on the server: the API stays
 * stateless, and nobody else can read them. Each one has an id, which is its link: /c/<id>.
 */
export interface Conversation {
  id: string;
  title: string; // the first question, shortened
  createdAt: string; // ISO date
  updatedAt: string;
  messages: UiMessage[];
  // The last question still needs its answer. Set by the home screen, which saves the question and
  // goes to /c/<id>; the chat there asks it. (Asking first would be cut off by the navigation.)
  pending?: boolean;
}

/** Where conversations are stored: localStorage, replaced by a fake in the tests */
export const CONVERSATION_STORAGE = new InjectionToken<Storage | null>('conversation storage', {
  providedIn: 'root',
  factory: () => (typeof localStorage === 'undefined' ? null : localStorage),
});

const KEY = 'taxassist.conversations.v1';
export const MAX_CONVERSATIONS = 50;

@Injectable({ providedIn: 'root' })
export class ConversationStore {
  private readonly storage = inject(CONVERSATION_STORAGE);

  /** All conversations, the most recently used first. A signal: the list on the home screen follows it. */
  readonly all = signal<Conversation[]>(this.read());

  get(id: string): Conversation | undefined {
    return this.all().find((c) => c.id === id);
  }

  /**
   * Adds or updates a conversation and moves it to the top. Keeps the newest MAX_CONVERSATIONS; if the
   * browser is out of space (about 5 MB), the oldest ones go first, never the one being saved.
   */
  save(conversation: Conversation): void {
    const others = this.all().filter((c) => c.id !== conversation.id);
    let list = [{ ...conversation, updatedAt: new Date().toISOString() }, ...others].slice(
      0,
      MAX_CONVERSATIONS,
    );
    while (!this.write(list) && list.length > 1) list = list.slice(0, -1);
    this.all.set(list);
  }

  remove(id: string): void {
    const list = this.all().filter((c) => c.id !== id);
    this.write(list);
    this.all.set(list);
  }

  /** A short random id for the link, e.g. "k3x9q0ab2m" */
  newId(): string {
    const bytes = crypto.getRandomValues(new Uint8Array(8));
    return (
      [...bytes].map((b) => (b % 36).toString(36)).join('') + Date.now().toString(36).slice(-2)
    );
  }

  private read(): Conversation[] {
    try {
      const list = JSON.parse(this.storage?.getItem(KEY) ?? '[]');
      return Array.isArray(list) ? list : [];
    } catch {
      return []; // damaged data: start over rather than break the app
    }
  }

  /** false if the browser refuses to store it (QuotaExceededError) */
  private write(list: Conversation[]): boolean {
    if (!this.storage) return true;
    try {
      this.storage.setItem(KEY, JSON.stringify(list));
      return true;
    } catch {
      return false;
    }
  }
}

/** The title of a conversation: its first question, on one line, at most 70 characters */
export function titleOf(question: string): string {
  const text = question.trim().replace(/\s+/g, ' ');
  return text.length > 70 ? `${text.slice(0, 69)}…` : text;
}
