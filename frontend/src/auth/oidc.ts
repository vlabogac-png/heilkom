import type { AuthConfig } from "../types/domain";

const randomString = (length = 64): string => {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  const bytes = new Uint8Array(length);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (value) => alphabet[value % alphabet.length]).join("");
};

const toBase64Url = (buffer: ArrayBuffer): string =>
  btoa(String.fromCharCode(...new Uint8Array(buffer)))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/g, "");

const sha256 = async (value: string): Promise<string> => {
  const encoded = new TextEncoder().encode(value);
  const digest = await crypto.subtle.digest("SHA-256", encoded);
  return toBase64Url(digest);
};

export type OidcFlowState = {
  state: string;
  verifier: string;
};

export type OidcTokenResult = {
  accessToken: string;
  refreshToken?: string;
};

export const createPkceState = async (): Promise<OidcFlowState> => {
  const verifier = randomString(96);
  return {
    state: randomString(32),
    verifier
  };
};

export const buildAuthorizeUrl = async (config: AuthConfig, flow: OidcFlowState): Promise<string> => {
  const challenge = await sha256(flow.verifier);
  const query = new URLSearchParams({
    client_id: config.clientId,
    response_type: "code",
    scope: config.scopes,
    redirect_uri: config.redirectUri,
    audience: config.audience,
    state: flow.state,
    code_challenge: challenge,
    code_challenge_method: "S256"
  });
  return `${config.issuer.replace(/\/$/, "")}/protocol/openid-connect/auth?${query.toString()}`;
};

export const exchangeCodeForToken = async (config: AuthConfig, code: string, verifier: string): Promise<OidcTokenResult> => {
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    client_id: config.clientId,
    code,
    redirect_uri: config.redirectUri,
    code_verifier: verifier
  });
  const response = await fetch(`${config.issuer.replace(/\/$/, "")}/protocol/openid-connect/token`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded"
    },
    body
  });
  const payload = (await response.json().catch(() => ({}))) as { access_token?: string; refresh_token?: string; error?: string };
  if (!response.ok || !payload.access_token) {
    throw new Error(payload.error ?? "oidc_code_exchange_failed");
  }
  return { accessToken: payload.access_token, refreshToken: payload.refresh_token };
};

export const refreshAccessToken = async (config: AuthConfig, refreshToken: string): Promise<OidcTokenResult> => {
  const body = new URLSearchParams({
    grant_type: "refresh_token",
    client_id: config.clientId,
    refresh_token: refreshToken
  });

  const response = await fetch(`${config.issuer.replace(/\/$/, "")}/protocol/openid-connect/token`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded"
    },
    body
  });

  const payload = (await response.json().catch(() => ({}))) as { access_token?: string; refresh_token?: string; error?: string };
  if (!response.ok || !payload.access_token) {
    throw new Error(payload.error ?? "oidc_refresh_failed");
  }

  return {
    accessToken: payload.access_token,
    refreshToken: payload.refresh_token
  };
};
