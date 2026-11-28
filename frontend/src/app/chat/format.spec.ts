import { formatAnswer, toolLabel } from './format';

describe('formatAnswer', () => {
  it('escapes HTML from the model before adding its own tags', () => {
    expect(formatAnswer('<img src=x onerror=alert(1)>')).toBe('&lt;img src=x onerror=alert(1)&gt;');
  });

  it('turns **bold**, citations and new lines into HTML', () => {
    expect(formatAnswer('**4.200 €** [1]\nτέλος')).toBe(
      '<strong>4.200 €</strong> <span class="cite">1</span><br>τέλος',
    );
  });
});

describe('toolLabel', () => {
  it('has Greek names for the known tools and falls back to the raw name', () => {
    expect(toolLabel('calculate_vat')).toBe('Υπολογισμός ΦΠΑ');
    expect(toolLabel('something_else')).toBe('something_else');
  });
});
