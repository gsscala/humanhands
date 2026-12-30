import { inflateSync } from "node:zlib";

const NEWLINE = 10;

/** Read recordings: one line of JSON, then compressed numbers. */
export function unpack(base64: string): { header: any; view: DataView } {
  const bytes = Buffer.from(base64, "base64");
  const end = bytes.indexOf(NEWLINE);
  const { buffer, byteOffset, byteLength } = inflateSync(bytes.subarray(end + 1));
  return {
    header: JSON.parse(bytes.toString("utf8", 0, end)),
    view: new DataView(buffer, byteOffset, byteLength),
  };
}

/** Do something the first time it is needed, and then remember the result. */
export function once<T>(make: () => T): () => T {
  let made: { value: T } | undefined;
  return () => {
    made ??= { value: make() };
    return made.value;
  };
}
