import { DecimalPipe, JsonPipe } from '@angular/common';
import {
  Component,
  ElementRef,
  OnDestroy,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { Subscription } from 'rxjs';

import { ChatEvent, UiMessage } from '../models';
import { ChatService, HttpStatusError } from './chat.service';
import { formatAnswer, toolLabel } from './format';

@Component({
  selector: 'app-chat',
  imports: [JsonPipe, DecimalPipe],
  templateUrl: './chat.html',
  styleUrl: './chat.css',
})
export class Chat implements OnDestroy {
  private readonly chat = inject(ChatService);
  private subscription?: Subscription;
  private readonly scroller = viewChild<ElementRef<HTMLElement>>('scroller');

  // State as signals: when one changes, Angular updates only the parts of the page that read it
  readonly messages = signal<UiMessage[]>([]);
  readonly draft = signal('');
  readonly busy = signal(false);
  readonly canSend = computed(() => this.draft().trim().length > 0 && !this.busy());

  readonly examples = [
    'Πόσος είναι ο φόρος για εισόδημα 25.000 € το 2026;',
    'Πότε γεννάται η υποχρέωση ΦΠΑ στην παράδοση αγαθών;',
    'Τι πρόστιμο έχει η εκπρόθεσμη υποβολή δήλωσης;',
    'Πόσο ΦΠΑ έχει ένα τιμολόγιο 1.240 € με ΦΠΑ;',
  ];

  // Plain functions the template can call
  readonly format = formatAnswer;
  readonly toolLabel = toolLabel;

  send(text = this.draft()): void {
    const question = text.trim();
    if (!question || this.busy()) return;

    // Only role + content go to the server; the whole conversation each time (the server is stateless)
    const history = [
      ...this.messages(),
      { role: 'user' as const, content: question, tools: [], sources: [] },
    ];
    const payload = history
      .map(({ role, content }) => ({ role, content }))
      .filter((m) => m.content);

    this.messages.set([
      ...history,
      { role: 'assistant', content: '', tools: [], sources: [], streaming: true },
    ]);
    this.draft.set('');
    this.busy.set(true);
    this.scrollDown();

    this.subscription = this.chat.stream(payload).subscribe({
      next: (event) => this.apply(event),
      error: (err) =>
        this.finish(
          err instanceof HttpStatusError && err.status === 429
            ? 'Πολλές ερωτήσεις σε λίγο χρόνο. Δοκίμασε ξανά σε ένα λεπτό.'
            : 'Δεν ήταν δυνατή η σύνδεση με τον server.',
        ),
      complete: () => this.finish(),
    });
  }

  stop(): void {
    this.subscription?.unsubscribe(); // aborts the fetch, see ChatService
    this.finish();
  }

  ngOnDestroy(): void {
    this.subscription?.unsubscribe();
  }

  /** One event from the stream changes the last (assistant) message */
  private apply(event: ChatEvent): void {
    switch (event.type) {
      case 'token':
        this.updateLast((m) => ({ ...m, content: m.content + event.text }));
        this.scrollDown();
        break;
      case 'tool_call':
        this.updateLast((m) => ({
          ...m,
          tools: [...m.tools, { name: event.name, arguments: event.arguments }],
        }));
        break;
      case 'sources':
        this.updateLast((m) => ({ ...m, sources: event.sources }));
        break;
      case 'error':
        this.updateLast((m) => ({ ...m, error: event.message }));
        break;
      case 'done':
        break;
    }
  }

  private finish(error?: string): void {
    this.updateLast((m) => ({ ...m, streaming: false, error: error ?? m.error }));
    this.busy.set(false);
  }

  // Signals hold immutable values: we build a new array instead of changing the old one
  private updateLast(change: (m: UiMessage) => UiMessage): void {
    this.messages.update((list) => list.map((m, i) => (i === list.length - 1 ? change(m) : m)));
  }

  private scrollDown(): void {
    queueMicrotask(() => {
      const el = this.scroller()?.nativeElement;
      if (el) el.scrollTop = el.scrollHeight;
    });
  }
}
