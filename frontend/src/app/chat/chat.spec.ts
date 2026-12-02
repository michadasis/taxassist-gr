import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { Observable, from, of } from 'rxjs';

import { ChatEvent } from '../models';
import { Chat } from './chat';
import { ChatService } from './chat.service';
import { CONVERSATION_STORAGE, ConversationStore } from './conversations';
import { FakeStorage } from './fake-storage';

/** A ChatService that answers every question with "24%" and records what it was sent */
class FakeChatService {
  sent: { role: string; content: string }[][] = [];
  suggestions() {
    return of(['Πόσος ΦΠΑ;']);
  }
  feedback() {}
  stream(messages: { role: string; content: string }[]): Observable<ChatEvent> {
    this.sent.push(messages);
    return from([{ type: 'token', text: '24%' }, { type: 'done' }] as ChatEvent[]);
  }
}

describe('Chat', () => {
  let service: FakeChatService;

  beforeEach(() => {
    service = new FakeChatService();
    TestBed.configureTestingModule({
      imports: [Chat],
      providers: [
        provideRouter([]),
        { provide: ChatService, useValue: service },
        { provide: CONVERSATION_STORAGE, useValue: new FakeStorage() },
      ],
    });
  });

  it('on the home screen, the first question becomes a saved conversation with its own link', async () => {
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    const fixture = TestBed.createComponent(Chat);
    await fixture.whenStable();

    fixture.componentInstance.send('Πόσος ΦΠΑ;');

    const [saved] = TestBed.inject(ConversationStore).all();
    expect(saved.pending).toBe(true);
    expect(saved.messages[0].content).toBe('Πόσος ΦΠΑ;');
    expect(navigate).toHaveBeenCalledWith(['/c', saved.id]);
    expect(service.sent).toEqual([]); // asked by the conversation's page, not here
  });

  it('a conversation link asks the pending question and saves the answer', async () => {
    const store = TestBed.inject(ConversationStore);
    const now = new Date().toISOString();
    store.save({
      id: 'abc',
      title: 'Πόσος ΦΠΑ;',
      createdAt: now,
      updatedAt: now,
      messages: [{ role: 'user', content: 'Πόσος ΦΠΑ;', tools: [], sources: [] }],
      pending: true,
    });
    const fixture = TestBed.createComponent(Chat);
    fixture.componentRef.setInput('id', 'abc');
    await fixture.whenStable();

    expect(service.sent).toEqual([[{ role: 'user', content: 'Πόσος ΦΠΑ;' }]]);
    const saved = store.get('abc')!;
    expect(saved.pending).toBe(false);
    expect(saved.messages.map((m) => m.content)).toEqual(['Πόσος ΦΠΑ;', '24%']);
  });

  it('an unknown link says so', async () => {
    const fixture = TestBed.createComponent(Chat);
    fixture.componentRef.setInput('id', 'nope');
    await fixture.whenStable();
    expect(fixture.componentInstance.notFound()).toBe(true);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Δεν βρέθηκε');
  });
});
