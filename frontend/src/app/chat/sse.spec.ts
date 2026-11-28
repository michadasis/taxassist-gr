import { parseEvent, readSse } from './sse';

/** A ReadableStream that delivers the given strings as separate pieces, like a slow network */
function streamOf(...pieces: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      pieces.forEach((p) => controller.enqueue(encoder.encode(p)));
      controller.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>) {
  const events = [];
  for await (const e of readSse(stream)) events.push(e);
  return events;
}

describe('readSse', () => {
  it('reads several events from one piece', async () => {
    const events = await collect(
      streamOf('data: {"type":"token","text":"Γεια"}\n\ndata: {"type":"done"}\n\n'),
    );
    expect(events).toEqual([{ type: 'token', text: 'Γεια' }, { type: 'done' }]);
  });

  it('joins an event that was split across pieces', async () => {
    const events = await collect(streamOf('data: {"type":"tok', 'en","text":"α"}\n', '\n'));
    expect(events).toEqual([{ type: 'token', text: 'α' }]);
  });

  it('reads a last event without the closing blank line', async () => {
    expect(await collect(streamOf('data: {"type":"done"}'))).toEqual([{ type: 'done' }]);
  });
});

describe('parseEvent', () => {
  it('ignores comments and empty events', () => {
    expect(parseEvent(': keep-alive')).toBeNull();
    expect(parseEvent('')).toBeNull();
  });
});
