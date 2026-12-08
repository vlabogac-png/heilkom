export type Role = "PRACTITIONER" | "PATIENT" | "PRACTICE_ADMIN" | "DPO_AUDITOR";
export type Purpose = "treatment" | "compliance" | "dsar";

export type DataClassification = "UNCLASSIFIED" | "RECORD_RELEVANT" | "NON_RECORD";

export type AuthSession = {
  token: string;
  tenantId: string;
  actorId: string;
  displayName?: string;
  avatarUrl?: string | null;
  authMethod?: "local" | "oidc";
  sessionId?: string;
  role: Role;
  purpose: Purpose;
  exp: number;
};

export type DeletionStatus = "PENDING_DELETION" | null;

export type UserProfile = {
  userId: string;
  tenantId: string;
  actorId: string;
  email: string;
  displayName: string;
  firstName?: string | null;
  lastName?: string | null;
  role: Role;
  purpose: Purpose;
  authMethod: "local" | "oidc";
  avatarUrl?: string | null;
  consentGivenAt?: string | null;
  deletionStatus?: DeletionStatus;
  deletionRequestedAt?: string | null;
  deletionScheduledAt?: string | null;
  createdAt: string;
  updatedAt: string;
};

export type TenantBranding = {
  tenantId: string;
  primaryColor: string;
  accentColor: string;
  logoUrl?: string | null;
  updatedAt?: string | null;
  updatedBy?: string | null;
};

export type UserSessionItem = {
  id: string;
  createdAt: string;
  expiresAt: string;
  label?: string | null;
  isCurrent: boolean;
};

export type ConversationSummary = {
  id: string;
  tenantId: string;
  patientId: string;
  patientDisplayName?: string | null;
  classification: DataClassification;
  lastMessageAt: string;
  lastMessagePreview?: string | null;
  unreadCount?: number;
  legalHold: boolean;
};

export type ConversationDetail = ConversationSummary & {
  counterpartActorId?: string | null;
  counterpartDisplayName?: string | null;
  counterpartAvatarUrl?: string | null;
  classificationReason: string | null;
  classifiedAt: string | null;
  classifiedBy: string | null;
  retentionUntil: string | null;
  legalHoldReason: string | null;
  legalHoldSetBy: string | null;
  createdAt: string;
};

export type MessageAttachment = {
  id: string;
  filename: string;
  mimeType: string;
  sizeBytes: number;
  createdAt: string;
  encrypted?: boolean;
  encryptedMetadata?: string | null;
};

export type MessageItem = {
  id: string;
  conversationId: string;
  senderId: string;
  body: string;
  createdAt: string;
  promotedToRecord: boolean;
  messageType: "TEXT";
  readBy: string[];
  attachments?: MessageAttachment[];
};

export type RetentionTask = {
  id: string;
  conversation_id: string;
  task_type: string;
  due_at: string;
  status: string;
  created_at: string;
};

export type DsarExport = {
  tenantId: string;
  patientId: string;
  conversations?: Array<Record<string, unknown>>;
  attachments?: Array<Record<string, unknown>>;
  messageReads?: Array<Record<string, unknown>>;
  invitations?: Array<Record<string, unknown>>;
  auditEvents?: Array<Record<string, unknown>>;
  messages: Array<{
    id: string;
    conversation_id: string;
    sender_id: string;
    body: string;
    created_at: string;
    promoted_to_record: number;
  }>;
  records: Array<{
    id: string;
    source_message_id: string;
    source_conversation_id: string;
    created_at: string;
    retention_until: string;
    content_snapshot: string;
  }>;
};

export type Page<T> = {
  items: T[];
  nextCursor?: string;
};

export type AuthConfig = {
  issuer: string;
  clientId: string;
  audience: string;
  scopes: string;
  redirectUri: string;
  logoutRedirectUri: string;
  provider?: string;
  devTokenLogin?: boolean;
};

export type WsSession = {
  ticket: string;
  expiresAt: string;
};

export type WsEvent =
  | {
      type: "new_message";
      conversationId: string;
      messageId: string;
      senderId?: string;
      body?: string;
      promotedToRecord?: boolean;
      messageType?: "TEXT";
      readBy?: string[];
      attachments?: MessageAttachment[];
      createdAt?: string;
    }
  | {
      type: "message_attachments";
      conversationId: string;
      messageId: string;
      attachments: MessageAttachment[];
    }
  | { type: "message_read"; conversationId: string; messageId: string; readBy: string[]; readAt: string }
  | { type: "conversation_update"; conversationId: string; classification?: DataClassification; retentionUntil?: string }
  | { type: "legal_hold_update"; conversationId: string; legalHold?: boolean }
  | { type: "presence"; status: string; actorId?: string; at?: string }
  | { type: "pong"; at: string }
  | { type: "error"; error: string }
  | { type: "subscribed"; conversationId: string }
  | { type: "unsubscribed"; conversationId: string };

export type InvitationStatus = "OPEN" | "REVOKED" | "EXPIRED" | "ACCEPTED";
export type InvitationDeliveryStatus = "PENDING" | "SENT" | "FAILED";

export type Invitation = {
  id: string;
  tenantId: string;
  patientId?: string | null;
  patientEmail: string;
  firstName?: string | null;
  lastName?: string | null;
  birthDate?: string | null;
  patientDisplayName: string | null;
  status: InvitationStatus;
  createdAt: string;
  createdBy: string;
  expiresAt: string;
  revokedAt: string | null;
  acceptedAt?: string | null;
  acceptedUserId?: string | null;
  deliveryStatus?: InvitationDeliveryStatus;
  statusReason?: string | null;
  mailSent?: boolean;
  inviteToken?: string;
  inviteUrl?: string;
  idempotent?: boolean;
};

export type InvitationResolveResponse = {
  invitationId: string;
  tenantLabel: string;
  firstName?: string | null;
  lastName?: string | null;
  birthDateRequired: boolean;
  invitedEmail: string;
  invitedEmailMasked: string;
  expiresAt: string;
};

export type RegistrationChallengeResponse = {
  step: "otp_sent" | "otp_resent";
  challengeId?: string;
  otpExpiresAt: string;
  devCode?: string;
};

export type VerifyRegistrationResponse = {
  accessToken: string;
  refreshToken: string;
  conversationId?: string;
};

export type SecurityEvent = {
  id: string;
  tenantId: string;
  eventType: string;
  severity: string;
  actorId?: string | null;
  ipAddress?: string | null;
  resourceType?: string | null;
  resourceId?: string | null;
  details: Record<string, unknown>;
  createdAt: string;
};

export type BreachIncident = {
  id: string;
  tenantId: string;
  title: string;
  description: string;
  severity: string;
  status: string;
  affectedDataCategories: string[];
  affectedPatientsCount: number;
  detectedAt: string;
  notificationDueAt?: string | null;
  notifiedAt?: string | null;
  resolvedAt?: string | null;
  createdAt: string;
  updatedAt: string;
};

export type UserEncryptionKey = {
  keyId: string;
  publicKeyPem: string;
  hasPrivateKey: boolean;
  createdAt: string;
};

export type EncryptionDeviceKey = {
  keyId: string;
  publicKeyPem: string;
  createdAt: string;
};

export type UserPublicKey = {
  actorId: string;
  publicKeyPem: string;
  keyId: string;
  createdAt: string;
};

export type ChannelKeyInfo = {
  keyId: string;
  encryptedKey: string;
  recipientType: string;
  recipientId: string;
  version: number;
  createdAt: string;
};

export type ConversationChannelKey = {
  keyId: string;
  encryptedKey: string;
  recipientType: string;
  recipientId: string;
  version: number;
  createdAt: string;
};

export type StoreChannelKeyRequest = {
  encryptedKey: string;
  recipientType: string;
  recipientId: string;
  keyId?: string;
};

export type SetupEncryptionRequest = {
  keyId?: string;
  publicKeyPem: string;
  encryptedPrivateKey?: string;
  salt?: string;
};

export type BootstrapConversationEncryptionRequest = {
  deviceKeyId: string;
};
