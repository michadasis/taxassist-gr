/**
 * The model's answer -> safe HTML: **bold**, line breaks, and [1] citations as badges.
 *
 * The text comes from an LLM, so it is untrusted: we escape every HTML character FIRST,
 * then add only our own tags. (Angular's [innerHTML] sanitizes too; this is a second layer.)
 */
export function formatAnswer(text: string): string {
  const escaped = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
  return escaped
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\[(\d+)\]/g, '<span class="cite">$1</span>')
    .replace(/\n/g, '<br>');
}

const TOOL_LABELS: Record<string, string> = {
  search_documents: 'Αναζήτηση στα έγγραφα',
  calculate_income_tax: 'Υπολογισμός φόρου εισοδήματος',
  calculate_vat: 'Υπολογισμός ΦΠΑ',
};

export function toolLabel(name: string): string {
  return TOOL_LABELS[name] ?? name;
}
