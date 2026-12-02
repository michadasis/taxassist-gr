import { Conversation } from './conversations';

/**
 * A conversation as a Markdown file, to keep or to send to an accountant: every question, its answer,
 * and the sources with their official links. Markdown reads fine as plain text too.
 */
export function toMarkdown(c: Conversation): string {
  const when = new Date(c.createdAt).toLocaleString('el-GR', {
    dateStyle: 'long',
    timeStyle: 'short',
  });
  const lines = [`# ${c.title}`, '', `_TaxAssist GR · ${when}_`, ''];
  for (const m of c.messages) {
    if (m.role === 'user') {
      lines.push(`## ${m.content}`, '');
      continue;
    }
    lines.push(m.content || m.error || '(χωρίς απάντηση)', '');
    if (m.sources.length) {
      lines.push('**Πηγές**', '');
      for (const s of m.sources)
        lines.push(`- [${s.n}] ${s.url ? `[${s.title}](${s.url})` : s.title}`);
      lines.push('');
    }
  }
  lines.push(
    '---',
    '',
    '_Οι απαντήσεις δεν είναι φορολογική συμβουλή: επιβεβαίωσέ τες με λογιστή ή την ΑΑΔΕ._',
    '',
  );
  return lines.join('\n');
}

export function fileNameOf(c: Conversation): string {
  return `taxassist-${c.createdAt.slice(0, 10)}-${c.id}.md`;
}

/** Asks the browser to download the conversation as a file */
export function downloadMarkdown(c: Conversation): void {
  const url = URL.createObjectURL(
    new Blob([toMarkdown(c)], { type: 'text/markdown;charset=utf-8' }),
  );
  const link = Object.assign(document.createElement('a'), { href: url, download: fileNameOf(c) });
  link.click();
  URL.revokeObjectURL(url);
}
