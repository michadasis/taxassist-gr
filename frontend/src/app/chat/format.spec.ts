import { formatAnswer, toolLabel } from './format';

describe('formatAnswer', () => {
  it('escapes HTML from the model before adding its own tags', () => {
    expect(formatAnswer('<img src=x onerror=alert(1)>')).toBe('&lt;img src=x onerror=alert(1)&gt;');
  });

  it('turns **bold**, *italic*, citations and new lines into HTML', () => {
    expect(formatAnswer('**4.200 €** [1]\n*σημείωση*')).toBe(
      '<strong>4.200 €</strong> <span class="cite">1</span><br><em>σημείωση</em>',
    );
  });

  it('groups bullet lines into one list', () => {
    expect(formatAnswer('Συντελεστές:\n* 24%\n- 13%\nτέλος')).toBe(
      'Συντελεστές:<ul><li>24%</li><li>13%</li></ul>τέλος',
    );
  });

  it('renders quotes', () => {
    expect(formatAnswer('κείμενο\n> *Σημείωση:* έλεγξε')).toBe(
      'κείμενο<blockquote><em>Σημείωση:</em> έλεγξε</blockquote>',
    );
  });

  it('renders headings, numbered lists and rules', () => {
    expect(formatAnswer('### ΦΠΑ\n1. ένα\n2. δύο\n---\nτέλος')).toBe(
      '<h4>ΦΠΑ</h4><ol><li>ένα</li><li>δύο</li></ol><hr>τέλος',
    );
  });
});

describe('toolLabel', () => {
  it('has Greek names for the known tools and falls back to the raw name', () => {
    expect(toolLabel('calculate_vat')).toBe('Υπολογισμός ΦΠΑ');
    expect(toolLabel('something_else')).toBe('something_else');
  });

  it('turns a list of citations [1, 2] into one badge each', () => {
    expect(formatAnswer('ΙΒΑΝ [1, 2].')).toBe(
      'ΙΒΑΝ <span class="cite">1</span><span class="cite">2</span>.',
    );
  });
});
