import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';

import { CONVERSATION_STORAGE, Conversation, ConversationStore } from './conversations';
import { FakeStorage } from './fake-storage';
import { ConversationSidebar, groupByDay } from './sidebar';

function conversation(id: string, updatedAt: string): Conversation {
  return { id, title: `q ${id}`, createdAt: updatedAt, updatedAt, messages: [] };
}

describe('groupByDay', () => {
  it('puts conversations under Σήμερα, Χθες, Παλαιότερες and leaves out empty groups', () => {
    const now = new Date('2026-12-02T15:00:00');
    const groups = groupByDay(
      [
        conversation('a', '2026-12-02T09:00:00'),
        conversation('b', '2026-12-01T22:00:00'),
        conversation('c', '2026-11-20T10:00:00'),
        conversation('d', '2026-11-19T10:00:00'),
      ],
      now,
    );
    expect(groups.map((g) => [g.label, g.conversations.map((c) => c.id)])).toEqual([
      ['Σήμερα', ['a']],
      ['Χθες', ['b']],
      ['Παλαιότερες', ['c', 'd']],
    ]);
    expect(groupByDay([conversation('a', '2026-12-02T09:00:00')], now).map((g) => g.label)).toEqual(
      ['Σήμερα'],
    );
  });
});

describe('ConversationSidebar', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [ConversationSidebar],
      providers: [
        provideRouter([]),
        { provide: CONVERSATION_STORAGE, useValue: new FakeStorage() },
      ],
    });
    const store = TestBed.inject(ConversationStore);
    const now = new Date().toISOString();
    store.save(conversation('a', now));
    store.save(conversation('b', now));
  });

  it('lists the conversations and highlights the open one', async () => {
    const fixture = TestBed.createComponent(ConversationSidebar);
    fixture.componentRef.setInput('activeId', 'a');
    await fixture.whenStable();
    const items = [...(fixture.nativeElement as HTMLElement).querySelectorAll('li')];
    expect(items.map((li) => li.querySelector('a')?.textContent?.trim())).toEqual(['q b', 'q a']);
    expect(items.filter((li) => li.classList.contains('active')).length).toBe(1);
  });

  it('deleting the open conversation goes back to a new one', async () => {
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    const fixture = TestBed.createComponent(ConversationSidebar);
    fixture.componentRef.setInput('activeId', 'a');
    await fixture.whenStable();
    fixture.componentInstance.remove('b');
    expect(navigate).not.toHaveBeenCalled();
    fixture.componentInstance.remove('a');
    expect(navigate).toHaveBeenCalledWith(['/']);
    expect(TestBed.inject(ConversationStore).all()).toEqual([]);
  });
});
