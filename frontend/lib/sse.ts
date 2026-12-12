/**
 * Incremental parser for a server-sent event stream. Feed it decoded chunks as
 * they arrive; it returns the complete JSON payloads and keeps any partial
 * event for the next call.
 */
export function createSseParser<T>() {
  let buffer = "";
  return (chunk: string): T[] => {
    buffer += chunk;
    const events: T[] = [];
    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const raw = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      for (const line of raw.split("\n")) {
        if (line.startsWith("data: ")) {
          events.push(JSON.parse(line.slice(6)) as T);
        }
      }
      boundary = buffer.indexOf("\n\n");
    }
    return events;
  };
}
