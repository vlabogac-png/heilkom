import { arrayBufferToBase64, base64ToArrayBuffer } from "./base64";

export type StoredDeviceKeyRecord = {
  deviceKeyId: string;
  publicKeyPem: string;
  privateKeyJwk: JsonWebKey;
  createdAt: string;
};

export type DecryptedAttachmentMetadata = {
  filename: string;
  mimeType: string;
  sizeBytes: number;
};

const RSA_HASH = "SHA-256";

export async function generateStoredDeviceKeyRecord(): Promise<StoredDeviceKeyRecord> {
  const pair = (await crypto.subtle.generateKey(
    {
      name: "RSA-OAEP",
      modulusLength: 2048,
      publicExponent: new Uint8Array([1, 0, 1]),
      hash: RSA_HASH,
    },
    true,
    ["encrypt", "decrypt"]
  )) as CryptoKeyPair;

  const publicSpki = await crypto.subtle.exportKey("spki", pair.publicKey);
  const privateKeyJwk = (await crypto.subtle.exportKey("jwk", pair.privateKey)) as JsonWebKey;

  return {
    deviceKeyId: `dev_${crypto.randomUUID().replace(/-/g, "")}`.slice(0, 48),
    publicKeyPem: formatPem(arrayBufferToBase64(publicSpki), "PUBLIC KEY"),
    privateKeyJwk,
    createdAt: new Date().toISOString(),
  };
}

export async function importStoredPrivateKey(privateKeyJwk: JsonWebKey): Promise<CryptoKey> {
  return crypto.subtle.importKey(
    "jwk",
    privateKeyJwk,
    { name: "RSA-OAEP", hash: RSA_HASH },
    false,
    ["decrypt"]
  );
}

export async function importChannelKey(rawKeyBase64: string): Promise<CryptoKey> {
  const rawKeyBytes = new Uint8Array(base64ToArrayBuffer(rawKeyBase64));
  return crypto.subtle.importKey(
    "raw",
    rawKeyBytes,
    { name: "AES-GCM" },
    false,
    ["encrypt", "decrypt"]
  );
}

export async function decryptWrappedChannelKey(
  encryptedKeyBase64: string,
  privateKey: CryptoKey
): Promise<string> {
  const decrypted = await crypto.subtle.decrypt(
    { name: "RSA-OAEP" },
    privateKey,
    base64ToArrayBuffer(encryptedKeyBase64)
  );
  return arrayBufferToBase64(decrypted);
}

export async function encryptPlaintextBody(plaintext: string, channelKey: CryptoKey): Promise<string> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encoded = new TextEncoder().encode(plaintext);
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, channelKey, encoded);
  return JSON.stringify({
    encrypted: true,
    payload: serializeEncryptedPayload(iv, ciphertext),
  });
}

export async function decryptEncryptedBody(body: string, channelKey: CryptoKey): Promise<string> {
  const parsed = JSON.parse(body) as { encrypted?: boolean; payload?: string };
  if (!parsed.encrypted || !parsed.payload) {
    return body;
  }

  const { iv, ciphertext } = deserializeEncryptedPayload(parsed.payload);
  const ivBytes = new Uint8Array(iv.byteLength);
  ivBytes.set(iv);
  const decrypted = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: ivBytes },
    channelKey,
    new Uint8Array(ciphertext)
  );
  return new TextDecoder().decode(decrypted);
}

export function isEncryptedMessageBody(body: string): boolean {
  if (!body) {
    return false;
  }
  try {
    const parsed = JSON.parse(body) as { encrypted?: boolean; payload?: unknown };
    return parsed.encrypted === true && typeof parsed.payload === "string";
  } catch {
    return false;
  }
}

export async function encryptAttachmentFile(
  file: File,
  channelKey: CryptoKey
): Promise<{
  blob: Blob;
  encryptedMetadata: string;
  sha256: string;
  ciphertextSizeBytes: number;
}> {
  const input = await file.arrayBuffer();
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, channelKey, input);
  const encryptedPayload = serializeEncryptedPayload(iv, ciphertext);
  const cipherBytes = base64ToArrayBuffer(encryptedPayload);
  const blob = new Blob([cipherBytes], { type: "application/octet-stream" });
  const sha256 = await sha256Hex(cipherBytes);
  const encryptedMetadata = await encryptPlaintextBody(
    JSON.stringify({
      filename: file.name,
      mimeType: file.type || "application/octet-stream",
      sizeBytes: file.size,
    }),
    channelKey
  );

  return {
    blob,
    encryptedMetadata,
    sha256,
    ciphertextSizeBytes: blob.size,
  };
}

export async function decryptAttachmentMetadata(
  encryptedMetadata: string,
  channelKey: CryptoKey
): Promise<DecryptedAttachmentMetadata> {
  const plaintext = await decryptEncryptedBody(encryptedMetadata, channelKey);
  return JSON.parse(plaintext) as DecryptedAttachmentMetadata;
}

export async function decryptAttachmentBlob(
  encryptedBlob: Blob,
  channelKey: CryptoKey,
  mimeType: string
): Promise<Blob> {
  const payload = await encryptedBlob.arrayBuffer();
  const { iv, ciphertext } = deserializeEncryptedPayloadBuffer(payload);
  const ivBytes = new Uint8Array(iv.byteLength);
  ivBytes.set(iv);
  const decrypted = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: ivBytes },
    channelKey,
    new Uint8Array(ciphertext)
  );
  return new Blob([decrypted], { type: mimeType });
}

async function sha256Hex(buffer: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new Uint8Array(buffer));
  return Array.from(new Uint8Array(digest))
    .map((value) => value.toString(16).padStart(2, "0"))
    .join("");
}

function serializeEncryptedPayload(iv: Uint8Array, ciphertext: ArrayBuffer): string {
  const cipherBytes = new Uint8Array(ciphertext);
  const result = new Uint8Array(4 + iv.byteLength + 8 + cipherBytes.byteLength);
  const view = new DataView(result.buffer);

  view.setUint32(0, iv.byteLength);
  result.set(iv, 4);

  const ctOffset = 4 + iv.byteLength;
  const ctLength = cipherBytes.byteLength;
  const high = Math.floor(ctLength / 0x1_0000_0000);
  const low = ctLength >>> 0;
  view.setUint32(ctOffset, high);
  view.setUint32(ctOffset + 4, low);
  result.set(cipherBytes, ctOffset + 8);

  return arrayBufferToBase64(result.buffer);
}

function deserializeEncryptedPayload(payloadBase64: string): {
  iv: Uint8Array;
  ciphertext: ArrayBuffer;
} {
  return deserializeEncryptedPayloadBuffer(base64ToArrayBuffer(payloadBase64));
}

function deserializeEncryptedPayloadBuffer(buffer: ArrayBuffer): {
  iv: Uint8Array;
  ciphertext: ArrayBuffer;
} {
  const bytes = new Uint8Array(buffer);
  const view = new DataView(buffer);
  const ivLength = view.getUint32(0);
  const iv = bytes.slice(4, 4 + ivLength);
  const ctOffset = 4 + ivLength;
  const high = view.getUint32(ctOffset);
  const low = view.getUint32(ctOffset + 4);
  const ctLength = high * 0x1_0000_0000 + low;
  const ciphertextBytes = bytes.slice(ctOffset + 8, ctOffset + 8 + ctLength);
  return { iv, ciphertext: ciphertextBytes.buffer.slice(0) as ArrayBuffer };
}

function formatPem(base64: string, label: string): string {
  const chunks = base64.match(/.{1,64}/g) ?? [];
  return `-----BEGIN ${label}-----\n${chunks.join("\n")}\n-----END ${label}-----`;
}
