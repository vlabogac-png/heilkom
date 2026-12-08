const decodeBase64Url = (value: string): string => {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized.padEnd(normalized.length + ((4 - (normalized.length % 4)) % 4), "=");
  return atob(padded);
};

export const decodeCursor = (cursor: string): { createdAt: string; rowId: string } => {
  if (!cursor) {
    throw new Error("Cursor fehlt");
  }
  let raw: string;
  try {
    raw = decodeBase64Url(cursor);
  } catch {
    throw new Error("Cursor ungültig");
  }

  const [createdAt, rowId] = raw.split("|", 2);
  if (!createdAt || !rowId) {
    throw new Error("Cursor ungültig");
  }
  if (Number.isNaN(Date.parse(createdAt))) {
    throw new Error("Cursor-Zeit ungültig");
  }
  return { createdAt, rowId };
};

export const encodeCursor = (createdAt: string, rowId: string): string => {
  const raw = `${createdAt}|${rowId}`;
  return btoa(raw).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};
