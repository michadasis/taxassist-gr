import { TestBed } from '@angular/core/testing';

import {
  CONVERSATION_STORAGE,
  Conversation,
  ConversationStore,
  MAX_CONVERSATIONS,
  titleOf,
} from './conversations';
import { FakeStorage } from './fake-storage';

function conversation(id: string, text = 'Πόσος φόρος;'): Conversation {
  const now = new Date().toISOString();
  return {
    id,
    title: titleOf(text),
    createdAt: now,
    updatedAt: now,
    messages: [{ role: 'user', content: text, tools: [], sources: [] }],
  };
}

function storeWith(storage: Storage): ConversationStore {
  TestBed.resetTestingModule();
  TestBed.configureTestingModule({
    providers: [{ provide: CONVERSATION_STORAGE, useValue: storage }],
  });
  return TestBed.inject(ConversationStore);
}

describe('ConversationStore', () => {
  it('saves, finds and lists the most recently used first', () => {
    const store = storeWith(new FakeStorage());
    store.save(conversation('a'));
    store.save(conversation('b'));
    store.save({ ...conversation('a'), title: 'again' }); // using "a" again moves it to the top
    expect(store.all().map((c) => c.id)).toEqual(['a', 'b']);
    expect(store.get('a')?.title).toBe('again');
  });

  it('keeps the conversations in the storage, for the next visit', () => {
    const storage = new FakeStorage();
    storeWith(storage).save(conversation('a'));
    expect(storeWith(storage).get('a')).toBeTruthy();
  });

  it(`keeps at most ${MAX_CONVERSATIONS}`, () => {
    const store = storeWith(new FakeStorage());
    for (let i = 0; i < MAX_CONVERSATIONS + 5; i++) store.save(conversation(`c${i}`));
    expect(store.all().length).toBe(MAX_CONVERSATIONS);
    expect(store.get('c0')).toBeUndefined();
    expect(store.get(`c${MAX_CONVERSATIONS + 4}`)).toBeTruthy();
  });

  it('drops the oldest when the browser storage is full, never the one being saved', () => {
    const one = JSON.stringify([conversation('x', 'q'.repeat(300))]).length;
    const store = storeWith(new FakeStorage(one * 2.5)); // room for two of them
    for (const id of ['a', 'b', 'c', 'd']) store.save(conversation(id, 'q'.repeat(300)));
    expect(store.all().map((c) => c.id)).toEqual(['d', 'c']);
  });

  it('deletes', () => {
    const store = storeWith(new FakeStorage());
    store.save(conversation('a'));
    store.remove('a');
    expect(store.all()).toEqual([]);
  });

  it('ignores damaged data instead of breaking', () => {
    const storage = new FakeStorage();
    storage.setItem('taxassist.conversations.v1', '{not json');
    expect(storeWith(storage).all()).toEqual([]);
  });

  it('makes different ids', () => {
    const store = storeWith(new FakeStorage());
    const ids = new Set(Array.from({ length: 100 }, () => store.newId()));
    expect(ids.size).toBe(100);
  });
});

describe('titleOf', () => {
  it('is the question on one line, shortened to 70 characters', () => {
    expect(titleOf('  Πόσος\n φόρος;  ')).toBe('Πόσος φόρος;');
    const long = titleOf('α'.repeat(100));
    expect(long.length).toBe(70);
    expect(long.endsWith('…')).toBe(true);
  });
});
