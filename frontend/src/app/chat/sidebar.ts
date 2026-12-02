import { Component, computed, inject, input, output } from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { Conversation, ConversationStore } from './conversations';

export interface ConversationGroup {
  label: string;
  conversations: Conversation[];
}

/** "Σήμερα", "Χθες", "Παλαιότερες": the saved conversations by the day they were last used */
export function groupByDay(conversations: Conversation[], now = new Date()): ConversationGroup[] {
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startOfYesterday = startOfToday - 24 * 60 * 60 * 1000;
  const groups: ConversationGroup[] = [
    { label: 'Σήμερα', conversations: [] },
    { label: 'Χθες', conversations: [] },
    { label: 'Παλαιότερες', conversations: [] },
  ];
  for (const c of conversations) {
    const t = new Date(c.updatedAt).getTime();
    groups[t >= startOfToday ? 0 : t >= startOfYesterday ? 1 : 2].conversations.push(c);
  }
  return groups.filter((g) => g.conversations.length);
}

/**
 * The list of saved conversations on the left. On a phone it is hidden and slides in when `open` is true;
 * it emits `closed` when the user picks a conversation or taps outside it.
 */
@Component({
  selector: 'app-conversation-sidebar',
  imports: [RouterLink],
  templateUrl: './sidebar.html',
  styleUrl: './sidebar.css',
  host: { '[class.open]': 'open()' },
})
export class ConversationSidebar {
  private readonly store = inject(ConversationStore);
  private readonly router = inject(Router);

  readonly activeId = input<string>(); // the conversation on screen, highlighted in the list
  readonly open = input(false); // only matters on narrow screens
  readonly closed = output<void>();

  readonly groups = computed(() => groupByDay(this.store.all()));

  remove(id: string): void {
    this.store.remove(id);
    if (id === this.activeId()) this.router.navigate(['/']); // its page would show "not found"
  }
}
