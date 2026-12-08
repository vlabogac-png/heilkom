import type {
  AuthConfig,
  BreachIncident,
  BootstrapConversationEncryptionRequest,
  ChannelKeyInfo,
  EncryptionDeviceKey,
  ConversationChannelKey,
  ConversationDetail,
  ConversationSummary,
  DsarExport,
  Invitation,
  InvitationResolveResponse,
  InvitationStatus,
  MessageAttachment,
  MessageItem,
  Page,
  RetentionTask,
  SecurityEvent,
  SetupEncryptionRequest,
  StoreChannelKeyRequest,
  TenantBranding,
  UserEncryptionKey,
  UserProfile,
  UserPublicKey,
  UserSessionItem,
  VerifyRegistrationResponse,
  WsSession
} from "../types/domain";

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string) {
    super(code);
    this.status = status;
    this.code = code;
  }
}

export type AttachmentUploadItem = {
  file: File;
  encrypted?: boolean;
  encryptedMetadata?: string;
};

export type RepairConversationEncryptionRequest = {
  deviceKeyId: string;
  rawKey: string;
};

const request = async <T>(path: string, init: RequestInit = {}, token?: string): Promise<T> => {
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
    "Content-Type": "application/json"
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, {
    ...init,
    headers
  });

  let payload: { data?: T; error?: string } = {};
  try {
    payload = (await response.json()) as { data?: T; error?: string };
  } catch {
    payload = {};
  }

  if (!response.ok) {
    throw new ApiClientError(response.status, payload.error ?? "request_failed");
  }

  return payload.data as T;
};

const requestMultipart = async <T>(path: string, init: RequestInit = {}, token?: string): Promise<T> => {
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, {
    ...init,
    headers
  });

  let payload: { data?: T; error?: string } = {};
  try {
    payload = (await response.json()) as { data?: T; error?: string };
  } catch {
    payload = {};
  }

  if (!response.ok) {
    throw new ApiClientError(response.status, payload.error ?? "request_failed");
  }

  return payload.data as T;
};

const withQuery = (path: string, params: Record<string, string | number | undefined>): string => {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") {
      query.set(key, String(value));
    }
  });
  const suffix = query.toString();
  return suffix ? `${path}?${suffix}` : path;
};

const enc = (value: string) => encodeURIComponent(value);

export const apiClient = {
  getAuthConfig: () => request<AuthConfig>("/v1/auth/config"),

  getMe: (token: string) => request<UserProfile>("/v1/users/me", {}, token),

  patchMe: (
    token: string,
    payload: {
      displayName?: string;
      firstName?: string;
      lastName?: string;
    }
  ) =>
    request<{
      userId: string;
      displayName: string;
      firstName?: string | null;
      lastName?: string | null;
      updatedAt: string;
    }>(
      "/v1/users/me",
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
      token
    ),

  uploadMeAvatar: (token: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return requestMultipart<{ avatarUrl: string }>(
      "/v1/users/me/avatar",
      {
        method: "PUT",
        body: formData,
      },
      token
    );
  },

  meAvatarUrl: () => "/v1/users/me/avatar",

  deleteMeAvatar: (token: string) =>
    request<{ deleted: boolean; deletedAt: string }>(
      "/v1/users/me/avatar",
      {
        method: "DELETE",
      },
      token
    ),

  authLogin: (payload: { email: string; password: string }) =>
    request<{ step: "code_sent"; devCode?: string }>(
      "/v1/auth/login",
      {
        method: "POST",
        body: JSON.stringify(payload)
      }
    ),

  authVerifyCode: (payload: { email: string; code: string }) =>
    request<{ accessToken: string; refreshToken: string }>(
      "/v1/auth/verify-code",
      {
        method: "POST",
        body: JSON.stringify(payload)
      }
    ),

  authRefresh: (payload: { refreshToken: string }) =>
    request<{ accessToken: string; refreshToken: string }>(
      "/v1/auth/refresh",
      {
        method: "POST",
        body: JSON.stringify(payload)
      }
    ),

  changePassword: (token: string, payload: { currentPassword: string; newPassword: string }) =>
    request<{ success: boolean; message: string }>(
      "/v1/auth/change-password",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    ),

  resolvePublicInvitation: (payload: { token: string }) =>
    request<InvitationResolveResponse>(
      "/v1/public/invitations/resolve",
      {
        method: "POST",
        body: JSON.stringify(payload)
      }
    ),

  startInvitationRegistration: (payload: { token: string; newPassword: string }) =>
    request<VerifyRegistrationResponse>(
      "/v1/public/invitations/start-registration",
      {
        method: "POST",
        body: JSON.stringify(payload)
      }
    ),

  createWsSession: (token: string) =>
    request<WsSession>(
      "/v1/ws/session",
      {
        method: "POST",
        body: JSON.stringify({})
      },
      token
    ),

  listConversations: (token: string, params: { limit?: number; cursor?: string; patientId?: string; classification?: string }) =>
    request<Page<ConversationSummary>>(withQuery("/v1/conversations", params), {}, token),

  getConversation: (token: string, conversationId: string) =>
    request<ConversationDetail>(`/v1/conversations/${enc(conversationId)}`, {}, token),

  listMessages: (token: string, conversationId: string, params: { limit?: number; cursor?: string }) =>
    request<Page<MessageItem>>(withQuery(`/v1/conversations/${enc(conversationId)}/messages`, params), {}, token),

  markConversationRead: (token: string, conversationId: string) =>
    request<{ conversationId: string; messageIds: string[]; readAt: string; readerId: string }>(
      `/v1/conversations/${enc(conversationId)}/read`,
      {
        method: "POST",
        body: JSON.stringify({}),
      },
      token
    ),

  createConversation: (token: string, payload: { conversationId: string; patientId: string }) =>
    request<ConversationSummary>(
      "/v1/conversations",
      {
        method: "POST",
        body: JSON.stringify(payload)
      },
      token
    ),

  addMessage: (
    token: string,
    conversationId: string,
    payload: { messageId: string; body: string; allowEmptyBody?: boolean }
  ) =>
    request<{ id: string; conversationId: string; createdAt: string }>(
      `/v1/conversations/${enc(conversationId)}/messages`,
      {
        method: "POST",
        body: JSON.stringify(payload)
      },
      token
    ),

  uploadAttachments: (
    token: string,
    conversationId: string,
    messageId: string,
    files: AttachmentUploadItem[]
  ) => {
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file.file);
      if (file.encrypted) {
        formData.append(
          "metadata",
          JSON.stringify({
            encrypted: true,
            encryptedMetadata: file.encryptedMetadata ?? null,
          })
        );
      } else {
        formData.append("metadata", JSON.stringify({ encrypted: false }));
      }
    }
    return requestMultipart<{ items: MessageAttachment[] }>(
      `/v1/conversations/${enc(conversationId)}/messages/${enc(messageId)}/attachments`,
      {
        method: "POST",
        body: formData
      },
      token
    );
  },

  promoteToRecord: (token: string, messageId: string) =>
    request<{ idempotent: boolean }>(
      `/v1/messages/${enc(messageId)}/promote-to-record`,
      {
        method: "POST",
        body: JSON.stringify({})
      },
      token
    ),

  setLegalHold: (token: string, conversationId: string, payload: { active: boolean; reason: string }) =>
    request<{ legalHold: boolean }>(
      `/v1/conversations/${enc(conversationId)}/legal-hold`,
      {
        method: "POST",
        body: JSON.stringify(payload)
      },
      token
    ),

  listRetentionTasks: (token: string) => request<RetentionTask[]>("/v1/retention/tasks", {}, token),

  runRetention: (token: string) =>
    request<{ deletedConversations: number; deletedRecordEntries: number; executedAt: string }>(
      "/v1/retention/run",
      {
        method: "POST",
        body: JSON.stringify({})
      },
      token
    ),

  listMySessions: (token: string) => request<UserSessionItem[]>("/v1/users/me/sessions", {}, token),

  exportMyData: (token: string) => request<DsarExport>("/v1/users/me/privacy-export", {}, token),

  requestMyDeletion: (token: string, confirmation = "DELETE_MY_ACCOUNT") =>
    request<{
      deletionRequestedAt: string;
      deletionScheduledAt: string;
      canCancelUntil: string;
    }>(
      "/v1/users/me/request-deletion",
      {
        method: "POST",
        body: JSON.stringify({ confirmation }),
      },
      token
    ),

  cancelMyDeletion: (token: string) =>
    request<{ cancelled: boolean; cancelledAt: string }>(
      "/v1/users/me/cancel-deletion",
      {
        method: "POST",
        body: JSON.stringify({}),
      },
      token
    ),

  dsarExport: (token: string, patientId: string) => request<DsarExport>(withQuery("/v1/privacy/export", { patientId }), {}, token),

  listInvitations: (token: string, params: { status?: InvitationStatus; limit?: number }) =>
    request<Invitation[]>(withQuery("/v1/invitations", params), {}, token),

  createInvitation: (
    token: string,
    payload: {
      patientEmail: string;
      patientId?: string;
      patientDisplayName?: string;
      firstName?: string;
      lastName?: string;
      birthDate?: string;
      expiresInDays?: number;
    }
  ) =>
    request<Invitation>(
      "/v1/invitations",
      {
        method: "POST",
        body: JSON.stringify(payload)
      },
      token
    ),

  revokeInvitation: (token: string, invitationId: string) =>
    request<Invitation>(
      `/v1/invitations/${enc(invitationId)}/revoke`,
      {
        method: "POST",
        body: JSON.stringify({})
      },
      token
    ),

  issueInvitationLink: (token: string, invitationId: string) =>
    request<{ invitationId: string; inviteUrl: string; expiresAt: string }>(
      `/v1/invitations/${enc(invitationId)}/issue-link`,
      {
        method: "POST",
        body: JSON.stringify({})
      },
      token
    ),

  getTenantBranding: (token: string) => request<TenantBranding>("/v1/tenants/me/branding", {}, token),

  patchTenantBranding: (
    token: string,
    payload: {
      primaryColor?: string;
      accentColor?: string;
    }
  ) =>
    request<TenantBranding>(
      "/v1/tenants/me/branding",
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
      token
    ),

  uploadTenantLogo: (token: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return requestMultipart<{ logoUrl: string }>(
      "/v1/tenants/me/branding/logo",
      {
        method: "PUT",
        body: formData,
      },
      token
    );
  },

  tenantLogoUrl: () => "/v1/tenants/me/branding/logo",

  deleteTenantLogo: (token: string) =>
    request<{ deleted: boolean; deletedAt: string }>(
      "/v1/tenants/me/branding/logo",
      {
        method: "DELETE",
      },
      token
    ),

  resetTenantBranding: (token: string) =>
    request<TenantBranding>(
      "/v1/tenants/me/branding/reset",
      {
        method: "POST",
        body: JSON.stringify({}),
      },
      token
    ),

  deleteAttachment: (token: string, attachmentId: string) =>
    request<{ id: string; deletedAt: string }>(
      `/v1/attachments/${enc(attachmentId)}`,
      {
        method: "DELETE",
      },
      token
    ),

  attachmentUrl: (attachmentId: string) => `/v1/attachments/${enc(attachmentId)}`,

  listSecurityEvents: (token: string, params?: { eventType?: string; severity?: string; limit?: number; cursor?: string }) =>
    request<{ items: SecurityEvent[]; nextCursor?: string }>(
      withQuery("/v1/security/events", params || {}),
      {},
      token
    ),

  listBreachIncidents: (token: string, params?: { status?: string; limit?: number; cursor?: string }) =>
    request<{ items: BreachIncident[]; nextCursor?: string }>(
      withQuery("/v1/security/incidents", params || {}),
      {},
      token
    ),

  setupEncryption: (token: string, data: SetupEncryptionRequest) =>
    request<UserEncryptionKey>("/v1/encryption/keys", { method: "POST", body: JSON.stringify(data) }, token),

  listMyEncryptionKeys: (token: string) =>
    request<EncryptionDeviceKey[]>("/v1/encryption/keys/me", {}, token),

  getUserPublicKey: (token: string, actorId: string) =>
    request<UserPublicKey>(`/v1/encryption/keys/${actorId}`, {}, token),

  getChannelKeys: (token: string, conversationId: string) =>
    request<ChannelKeyInfo[]>(`/v1/conversations/${conversationId}/encryption/keys`, {}, token),

  storeChannelKey: (token: string, conversationId: string, data: StoreChannelKeyRequest) =>
    request<ConversationChannelKey>(`/v1/conversations/${conversationId}/encryption/keys`, {
      method: "POST",
      body: JSON.stringify(data),
    }, token),

  getChannelKeyForUser: (token: string, conversationId: string, actorId: string) =>
    request<ChannelKeyInfo>(`/v1/conversations/${conversationId}/encryption/keys/${actorId}`, {}, token),

  bootstrapConversationEncryption: (
    token: string,
    conversationId: string,
    data: BootstrapConversationEncryptionRequest
  ) =>
    request<ChannelKeyInfo>(
      `/v1/conversations/${enc(conversationId)}/encryption/bootstrap`,
      {
        method: "POST",
        body: JSON.stringify(data),
      },
      token
    ),

  repairConversationEncryption: (
    token: string,
    conversationId: string,
    data: RepairConversationEncryptionRequest
  ) =>
    request<ChannelKeyInfo>(
      `/v1/conversations/${enc(conversationId)}/encryption/repair`,
      {
        method: "POST",
        body: JSON.stringify(data),
      },
      token
    ),
};
