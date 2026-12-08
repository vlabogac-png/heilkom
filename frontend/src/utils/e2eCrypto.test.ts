import { describe, expect, it } from "vitest";
import { arrayBufferToBase64, base64ToArrayBuffer } from "./base64";
import {
  decryptAttachmentBlob,
  decryptAttachmentMetadata,
  encryptAttachmentFile,
  encryptPlaintextBody,
  importChannelKey,
} from "./e2eCrypto";

describe("e2eCrypto attachment helpers", () => {
  it("encrypts and decrypts attachment content and metadata", async () => {
    const rawKey = crypto.getRandomValues(new Uint8Array(32));
    const channelKey = await importChannelKey(arrayBufferToBase64(rawKey.buffer));
    const input = new TextEncoder().encode("geheimer inhalt");
    const file = {
      name: "befund.pdf",
      type: "application/pdf",
      size: input.byteLength,
      lastModified: Date.now(),
      arrayBuffer: async () => input.buffer.slice(0) as ArrayBuffer,
    } as File;

    const encrypted = await encryptAttachmentFile(file, channelKey);

    expect(encrypted.blob.size).toBeGreaterThan(0);
    expect(encrypted.encryptedMetadata).toContain("encrypted");
    expect(encrypted.sha256).toHaveLength(64);

    const metadata = await decryptAttachmentMetadata(encrypted.encryptedMetadata, channelKey);
    expect(metadata.filename).toBe("befund.pdf");
    expect(metadata.mimeType).toBe("application/pdf");
    expect(metadata.sizeBytes).toBe(file.size);

    const encryptedBlob = {
      arrayBuffer: async () => {
        const encryptedBody = await encryptPlaintextBody("geheimer inhalt", channelKey);
        const payload = JSON.parse(encryptedBody) as { payload: string };
        return base64ToArrayBuffer(payload.payload);
      },
    } as Blob;
    const decryptedBlob = await decryptAttachmentBlob(encryptedBlob, channelKey, metadata.mimeType);
    expect(decryptedBlob.type).toBe("application/pdf");
    expect(decryptedBlob.size).toBeGreaterThan(0);
  });
});
