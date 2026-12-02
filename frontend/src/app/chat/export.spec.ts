import { Conversation } from './conversations';
import { fileNameOf, toMarkdown } from './export';

const conversation: Conversation = {
  id: 'k3x9q0ab2m',
  title: 'Πόσος ΦΠΑ;',
  createdAt: '2026-12-02T14:05:00.000Z',
  updatedAt: '2026-12-02T14:06:00.000Z',
  messages: [
    { role: 'user', content: 'Πόσος ΦΠΑ;', tools: [], sources: [] },
    {
      role: 'assistant',
      content: 'Ο κανονικός συντελεστής είναι **24%** [1].',
      tools: [],
      sources: [
        {
          n: 1,
          document: 'fpa.txt',
          title: 'Κώδικας ΦΠΑ',
          url: 'https://www.aade.gr/fpa.pdf',
          position: 0,
          content: '',
          score: 1,
        },
        {
          n: 2,
          document: 'notes.md',
          title: 'Σημειώσεις',
          url: null,
          position: 0,
          content: '',
          score: 1,
        },
      ],
    },
  ],
};

describe('toMarkdown', () => {
  const md = toMarkdown(conversation);

  it('has the title, each question as a heading and the answer as written', () => {
    expect(md.startsWith('# Πόσος ΦΠΑ;')).toBe(true);
    expect(md).toContain('## Πόσος ΦΠΑ;');
    expect(md).toContain('Ο κανονικός συντελεστής είναι **24%** [1].');
  });

  it('lists the sources with their official links', () => {
    expect(md).toContain('- [1] [Κώδικας ΦΠΑ](https://www.aade.gr/fpa.pdf)');
    expect(md).toContain('- [2] Σημειώσεις');
  });

  it('reminds that it is not tax advice', () => {
    expect(md).toContain('δεν είναι φορολογική συμβουλή');
  });
});

describe('fileNameOf', () => {
  it('has the date and the id', () => {
    expect(fileNameOf(conversation)).toBe('taxassist-2026-12-02-k3x9q0ab2m.md');
  });
});
