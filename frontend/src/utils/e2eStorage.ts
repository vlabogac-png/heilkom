import type { StoredDeviceKeyRecord } from "./e2eCrypto";

const storageKey = (tenantId: string, actorId: string): string =>
  `heilkom:e2e:device:${tenantId}:${actorId}`;

export function loadStoredDeviceKeyRecord(
  tenantId: string,
  actorId: string
): StoredDeviceKeyRecord | null {
  try {
    const raw = window.localStorage.getItem(storageKey(tenantId, actorId));
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as Partial<StoredDeviceKeyRecord>;
    if (
      typeof parsed.deviceKeyId !== "string" ||
      typeof parsed.publicKeyPem !== "string" ||
      typeof parsed.createdAt !== "string" ||
      !parsed.privateKeyJwk ||
      typeof parsed.privateKeyJwk !== "object"
    ) {
      return null;
    }
    return {
      deviceKeyId: parsed.deviceKeyId,
      publicKeyPem: parsed.publicKeyPem,
      privateKeyJwk: parsed.privateKeyJwk as JsonWebKey,
      createdAt: parsed.createdAt,
    };
  } catch {
    return null;
  }
}

export function saveStoredDeviceKeyRecord(
  tenantId: string,
  actorId: string,
  record: StoredDeviceKeyRecord
): void {
  window.localStorage.setItem(storageKey(tenantId, actorId), JSON.stringify(record));
}

export function clearStoredDeviceKeyRecord(tenantId: string, actorId: string): void {
  window.localStorage.removeItem(storageKey(tenantId, actorId));
}
