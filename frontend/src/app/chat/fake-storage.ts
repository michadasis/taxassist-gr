// Test helper: an in-memory Storage instead of the browser's localStorage

/** An in-memory Storage; with a size limit it throws like a full browser storage does */
export class FakeStorage implements Storage {
  private data = new Map<string, string>();
  constructor(private readonly limit = Infinity) {}
  get length() {
    return this.data.size;
  }
  clear() {
    this.data.clear();
  }
  getItem(key: string) {
    return this.data.get(key) ?? null;
  }
  key(i: number) {
    return [...this.data.keys()][i] ?? null;
  }
  removeItem(key: string) {
    this.data.delete(key);
  }
  setItem(key: string, value: string) {
    if (value.length > this.limit) throw new DOMException('full', 'QuotaExceededError');
    this.data.set(key, value);
  }
}
