/**
 * The model's answer (a small subset of Markdown) -> safe HTML.
 *
 * Supported: headings (#, ##, ###), bullet lists (- or *), numbered lists, **bold**, *italic*,
 * quotes (> ...), horizontal rules (---), and [1] citations as badges.
 *
 * The text comes from an LLM, so it is untrusted: we escape every HTML character FIRST,
 * then add only our own tags. (Angular's [innerHTML] sanitizes too; this is a second layer.)
 */
export function formatAnswer(text: string): string {
  const lines = escapeHtml(text).split('\n');
  const html: string[] = [];
  let list: 'ul' | 'ol' | null = null;

  const closeList = () => {
    if (list) html.push(`</${list}>`);
    list = null;
  };

  for (const raw of lines) {
    const line = raw.trimEnd();
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    const quote = line.match(/^&gt;\s?(.*)$/); // ">" was escaped above

    if (bullet || numbered) {
      const kind = bullet ? 'ul' : 'ol';
      if (list !== kind) {
        closeList();
        html.push(`<${kind}>`);
        list = kind;
      }
      html.push(`<li>${inline((bullet ?? numbered)![1])}</li>`);
      continue;
    }
    closeList();
    if (heading) {
      html.push(`<h4>${inline(heading[2])}</h4>`);
    } else if (quote) {
      html.push(`<blockquote>${inline(quote[1])}</blockquote>`);
    } else if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
      html.push('<hr>');
    } else if (line.trim() === '') {
      html.push('<br>');
    } else {
      html.push(`${inline(line)}<br>`);
    }
  }
  closeList();
  // No line break right before or after a block element
  return html
    .join('')
    .replace(/(<br>)+(?=<(ul|ol|h4|hr|blockquote))/g, '')
    .replace(/(<\/(ul|ol|h4|blockquote)>|<hr>)(<br>)+/g, '$1')
    .replace(/(<br>)+$/, '');
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/** Bold, italic and citations inside one line */
function inline(text: string): string {
  return (
    text
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[^*])\*([^*\s][^*]*?)\*(?!\*)/g, '$1<em>$2</em>')
      // [1] and also [1, 2] or [1][2]: one badge per source number
      .replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (_, numbers: string) =>
        numbers
          .split(',')
          .map((n) => `<span class="cite">${n.trim()}</span>`)
          .join(''),
      )
  );
}

const TOOL_LABELS: Record<string, string> = {
  search_documents: 'Αναζήτηση στα έγγραφα',
  calculate_income_tax: 'Υπολογισμός φόρου εισοδήματος',
  get_income_tax_scale: 'Κλίμακα φόρου εισοδήματος',
  calculate_vat: 'Υπολογισμός ΦΠΑ',
  calculate_inheritance_tax: 'Υπολογισμός φόρου κληρονομιάς / δωρεάς',
};

export function toolLabel(name: string): string {
  return TOOL_LABELS[name] ?? name;
}
