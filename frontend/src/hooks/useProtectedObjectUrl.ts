import { useEffect, useState } from "react";

export const useProtectedObjectUrl = (sourceUrl: string | null | undefined, token: string | null | undefined) => {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!sourceUrl || !token) {
      setObjectUrl(null);
      return;
    }

    const controller = new AbortController();
    let active = true;
    let createdUrl: string | null = null;

    void (async () => {
      try {
        const response = await fetch(sourceUrl, {
          headers: {
            Authorization: `Bearer ${token}`,
          },
          signal: controller.signal,
        });
        if (!response.ok) {
          throw new Error("media_load_failed");
        }
        const contentType = (response.headers.get("content-type") || "").toLowerCase();
        if (!contentType.startsWith("image/")) {
          throw new Error("media_load_failed");
        }
        const blob = await response.blob();
        createdUrl = URL.createObjectURL(blob);
        if (active) {
          setObjectUrl(createdUrl);
        }
      } catch {
        if (active) {
          setObjectUrl(null);
        }
      }
    })();

    return () => {
      active = false;
      controller.abort();
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [sourceUrl, token]);

  return objectUrl;
};
