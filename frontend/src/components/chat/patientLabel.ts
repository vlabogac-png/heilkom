export function formatPatientLabel(value: string): string {
  const raw = value.trim();
  if (!raw) {
    return "";
  }

  // Remove long timestamp-style suffixes used in smoke/e2e fixtures.
  const withoutNumericSuffix = raw.replace(/[-_]\d{6,}$/, "");

  if (!/[-_]/.test(withoutNumericSuffix)) {
    return raw;
  }

  const parts = withoutNumericSuffix.split(/[-_]+/).filter(Boolean);
  if (!parts.length) {
    return raw;
  }

  return parts
    .map((part) => {
      if (/^\d+$/.test(part)) {
        return part;
      }
      if (part.length <= 3) {
        return part.toUpperCase();
      }
      return `${part[0]?.toUpperCase() ?? ""}${part.slice(1).toLowerCase()}`;
    })
    .join(" ");
}

export function initialsFromLabel(label: string): string {
  const parts = label.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    const first = parts[0]?.[0] ?? "";
    const second = parts[1]?.[0] ?? "";
    if (first || second) {
      return `${first}${second}`.toUpperCase();
    }
  }
  return label.slice(0, 2).toUpperCase();
}
