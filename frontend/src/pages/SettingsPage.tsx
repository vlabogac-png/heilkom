import { ChangeEvent, FormEvent, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { TenantBranding, UserProfile } from "../types/domain";
import { Badge } from "../components/ui/badge";
import { BrandLogo } from "../components/branding/BrandLogo";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "../components/ui/dialog";
import { Input } from "../components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useThemeMode, type ThemeMode } from "../hooks/useThemeMode";
import { SESSION_TIMEOUT_OPTIONS, useSessionTimeout } from "../hooks/useSessionTimeout";
import { useProtectedObjectUrl } from "../hooks/useProtectedObjectUrl";
import { applyBranding, colorHexToToken, DEFAULT_BRANDING, toHslDisplay, tokenToColorHex } from "../branding/theme";
import { initialsFromLabel } from "../components/chat/patientLabel";
import { toFriendlyError, type FriendlyError } from "../utils/errorMessages";

const ROLE_LABELS: Record<string, string> = {
  PRACTITIONER: "Heilpraktiker",
  PATIENT: "Patient",
  PRACTICE_ADMIN: "Praxis-Admin",
  DPO_AUDITOR: "Datenschutz / Audit",
};

const PURPOSE_LABELS: Record<string, string> = {
  treatment: "Behandlung",
  compliance: "Compliance",
  dsar: "Datenauskunft",
};

const formatDateTime = (value?: string | null): string => {
  if (!value) {
    return "-";
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString("de-DE");
};

const parseHexFromToken = (value: string, fallbackHex: string): string => tokenToColorHex(value, fallbackHex);

const PASSWORD_WEAK_RE = [/[A-Z]/, /[a-z]/, /\d/];
const AVATAR_CROP_SIZE = 256;

const validatePassword = (value: string): string | null => {
  if (value.trim().length < 12) {
    return "Passwort muss mindestens 12 Zeichen lang sein.";
  }
  if (!PASSWORD_WEAK_RE.every((pattern) => pattern.test(value))) {
    return "Passwort muss Groß-/Kleinbuchstaben und eine Zahl enthalten.";
  }
  if (new Set(value).size <= 2) {
    return "Passwort ist zu schwach. Bitte wählen Sie ein sichereres Passwort.";
  }
  return null;
};

const InlineError = ({ error }: { error: FriendlyError | null }) => {
  if (!error) {
    return null;
  }
  return (
    <div className="rounded-md border border-destructive/25 bg-destructive/10 px-3 py-2">
      <p className="text-sm font-medium text-destructive">{error.message}</p>
      {error.code && <p className="mt-0.5 text-[11px] text-destructive/80">Code: {error.code}</p>}
    </div>
  );
};

export const SettingsPage = () => {
  const { session, signOut, updateSessionProfile } = useAuth();
  const navigate = useNavigate();
  useDocumentTitle("Einstellungen");

  const settingsScope = session ? `${session.tenantId}:${session.actorId}` : "anonymous";
  const sessionToken = session?.token ?? null;
  const { mode, setMode } = useThemeMode(settingsScope);
  const { timeoutMinutes, setTimeoutMinutes } = useSessionTimeout(settingsScope);

  const [activeTab, setActiveTab] = useState<string>("profile");

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileError, setProfileError] = useState<FriendlyError | null>(null);
  const [profileInfo, setProfileInfo] = useState<string | null>(null);

  const [displayName, setDisplayName] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [showProfileActions, setShowProfileActions] = useState(false);
  const [showProfileEditForm, setShowProfileEditForm] = useState(false);
  const [showAvatarActions, setShowAvatarActions] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newPasswordRepeat, setNewPasswordRepeat] = useState("");
  const [showPasswordChangeForm, setShowPasswordChangeForm] = useState(false);
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [passwordError, setPasswordError] = useState<FriendlyError | null>(null);
  const [passwordInfo, setPasswordInfo] = useState<string | null>(null);

  const [avatarBusy, setAvatarBusy] = useState(false);
  const [avatarCropOpen, setAvatarCropOpen] = useState(false);
  const [avatarCropSource, setAvatarCropSource] = useState<string | null>(null);
  const [avatarCropFile, setAvatarCropFile] = useState<File | null>(null);
  const [avatarImageSize, setAvatarImageSize] = useState<{ width: number; height: number } | null>(null);
  const [avatarZoom, setAvatarZoom] = useState(1);
  const [avatarOffsetX, setAvatarOffsetX] = useState(0);
  const [avatarOffsetY, setAvatarOffsetY] = useState(0);

  const [branding, setBranding] = useState<TenantBranding | null>(null);
  const [brandingBusy, setBrandingBusy] = useState(false);
  const [brandingError, setBrandingError] = useState<FriendlyError | null>(null);
  const [brandingInfo, setBrandingInfo] = useState<string | null>(null);
  const [primaryColor, setPrimaryColor] = useState(DEFAULT_BRANDING.primary);
  const [accentColor, setAccentColor] = useState(DEFAULT_BRANDING.accent);

  const [privacyBusy, setPrivacyBusy] = useState(false);
  const [privacyError, setPrivacyError] = useState<FriendlyError | null>(null);
  const [privacyInfo, setPrivacyInfo] = useState<string | null>(null);

  const isPatient = session?.role === "PATIENT";
  const isPracticeAdmin = session?.role === "PRACTICE_ADMIN";
  const canManagePracticeBranding = isPracticeAdmin || session?.role === "PRACTITIONER";
  const canViewPracticeBranding = session?.role === "PRACTITIONER" || isPracticeAdmin;

  const roleLabel = session ? (ROLE_LABELS[session.role] ?? session.role) : "";
  const purposeLabel = session ? (PURPOSE_LABELS[session.purpose] ?? session.purpose) : "";
  const isLocalAuth = (profile?.authMethod ?? session?.authMethod ?? "local") === "local";

  const patientFixedName = [profile?.firstName, profile?.lastName].filter(Boolean).join(" ").trim();
  const resolvedDisplayName = isPatient
    ? patientFixedName || profile?.displayName || session?.displayName || "Patient"
    : profile?.displayName || session?.displayName || roleLabel;
  const avatarImageUrl = useProtectedObjectUrl(profile?.avatarUrl ?? null, sessionToken);
  const brandingLogoImageUrl = useProtectedObjectUrl(branding?.logoUrl ?? null, sessionToken);

  const primaryHex = parseHexFromToken(primaryColor, "#0f766e");
  const accentHex = parseHexFromToken(accentColor, "#3b82f6");
  const avatarMetrics = useMemo(() => {
    if (!avatarImageSize) {
      return null;
    }
    const baseScale = Math.max(
      AVATAR_CROP_SIZE / avatarImageSize.width,
      AVATAR_CROP_SIZE / avatarImageSize.height
    );
    const scaledWidth = avatarImageSize.width * baseScale * avatarZoom;
    const scaledHeight = avatarImageSize.height * baseScale * avatarZoom;
    const maxOffsetX = Math.max(0, (scaledWidth - AVATAR_CROP_SIZE) / 2);
    const maxOffsetY = Math.max(0, (scaledHeight - AVATAR_CROP_SIZE) / 2);
    return {
      baseScale,
      scaledWidth,
      scaledHeight,
      maxOffsetX,
      maxOffsetY,
    };
  }, [avatarImageSize, avatarZoom]);

  const tabs = useMemo(() => {
    if (isPatient) {
      return [
        { key: "profile", label: "Profil" },
        { key: "appearance", label: "Darstellung" },
        { key: "privacy", label: "Datenschutz" },
      ];
    }
    return [
      { key: "profile", label: "Profil" },
      { key: "appearance", label: "Darstellung" },
      { key: "practice", label: "Praxis" },
    ];
  }, [isPatient]);

  useEffect(() => {
    if (!sessionToken) {
      return;
    }
    void (async () => {
      try {
        const me = await apiClient.getMe(sessionToken);
        setProfile(me);
        setDisplayName(me.displayName ?? "");
        setFirstName(me.firstName ?? "");
        setLastName(me.lastName ?? "");
        setProfileError(null);
      } catch (exc) {
        setProfileError(
          toFriendlyError(exc, {
            fallback: "Profil konnte nicht geladen werden.",
            requestFailedMessage: "Profilservice derzeit nicht erreichbar.",
          })
        );
      }
    })();
  }, [sessionToken]);


  useEffect(() => {
    if (!canViewPracticeBranding || !sessionToken) {
      return;
    }
    void (async () => {
      try {
        const next = await apiClient.getTenantBranding(sessionToken);
        setBranding(next);
        setPrimaryColor(next.primaryColor);
        setAccentColor(next.accentColor);
        applyBranding({
          primary: next.primaryColor,
          accent: next.accentColor,
          logo: next.logoUrl ?? "none",
        });
      } catch {
        // Keep current branding fallback.
      }
    })();
  }, [canViewPracticeBranding, sessionToken]);

  useEffect(() => {
    if (!avatarCropSource) {
      setAvatarImageSize(null);
      return;
    }
    const img = new Image();
    img.onload = () => {
      setAvatarImageSize({
        width: img.naturalWidth || img.width,
        height: img.naturalHeight || img.height,
      });
    };
    img.onerror = () => {
      setProfileError({
        message: "Bild konnte nicht geladen werden. Bitte PNG, JPG oder WebP verwenden.",
        code: "avatar_image_load_failed",
        status: 400,
      });
      resetAvatarCrop();
    };
    img.src = avatarCropSource;
  }, [avatarCropSource]);

  useEffect(() => {
    if (!avatarMetrics) {
      return;
    }
    setAvatarOffsetX((current) =>
      Math.max(-avatarMetrics.maxOffsetX, Math.min(avatarMetrics.maxOffsetX, current))
    );
    setAvatarOffsetY((current) =>
      Math.max(-avatarMetrics.maxOffsetY, Math.min(avatarMetrics.maxOffsetY, current))
    );
  }, [avatarMetrics?.maxOffsetX, avatarMetrics?.maxOffsetY]);

  useEffect(
    () => () => {
      if (avatarCropSource && avatarCropSource.startsWith("blob:")) {
        URL.revokeObjectURL(avatarCropSource);
      }
    },
    [avatarCropSource]
  );

  const resetAvatarCrop = () => {
    setAvatarCropOpen(false);
    setAvatarCropFile(null);
    setAvatarImageSize(null);
    setAvatarZoom(1);
    setAvatarOffsetX(0);
    setAvatarOffsetY(0);
    setAvatarCropSource((current) => {
      if (current && current.startsWith("blob:")) {
        URL.revokeObjectURL(current);
      }
      return null;
    });
  };

  const cropAvatarFile = async (): Promise<File> => {
    if (!avatarCropSource || !avatarCropFile || !avatarMetrics || !avatarImageSize) {
      throw new Error("avatar_crop_missing_source");
    }
    const image = new Image();
    image.src = avatarCropSource;
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve();
      image.onerror = () => reject(new Error("avatar_crop_image_load_failed"));
    });

    const x0 = AVATAR_CROP_SIZE / 2 - avatarMetrics.scaledWidth / 2 + avatarOffsetX;
    const y0 = AVATAR_CROP_SIZE / 2 - avatarMetrics.scaledHeight / 2 + avatarOffsetY;
    const sx = ((0 - x0) / avatarMetrics.scaledWidth) * avatarImageSize.width;
    const sy = ((0 - y0) / avatarMetrics.scaledHeight) * avatarImageSize.height;
    const sWidth = (AVATAR_CROP_SIZE / avatarMetrics.scaledWidth) * avatarImageSize.width;
    const sHeight = (AVATAR_CROP_SIZE / avatarMetrics.scaledHeight) * avatarImageSize.height;

    const canvas = document.createElement("canvas");
    canvas.width = AVATAR_CROP_SIZE;
    canvas.height = AVATAR_CROP_SIZE;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      throw new Error("avatar_crop_context_missing");
    }

    ctx.drawImage(
      image,
      Math.max(0, sx),
      Math.max(0, sy),
      Math.min(avatarImageSize.width, sWidth),
      Math.min(avatarImageSize.height, sHeight),
      0,
      0,
      AVATAR_CROP_SIZE,
      AVATAR_CROP_SIZE
    );

    const blob = await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob((next) => {
        if (next) {
          resolve(next);
          return;
        }
        reject(new Error("avatar_crop_blob_failed"));
      }, "image/png");
    });

    return new File([blob], "avatar-cropped.png", { type: "image/png" });
  };

  const onSaveProfile = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isPatient || !sessionToken) {
      setProfileError({
        message: "Patientenprofile können nicht über die App geändert werden.",
        code: "forbidden_role",
        status: 403,
      });
      return;
    }
    setProfileBusy(true);
    setProfileError(null);
    setProfileInfo(null);
    try {
      const payload = await apiClient.patchMe(sessionToken, {
        displayName,
        firstName,
        lastName,
      });
      updateSessionProfile({ displayName: payload.displayName });
      setProfile((current) =>
        current
          ? {
              ...current,
              displayName: payload.displayName,
              firstName: payload.firstName ?? null,
              lastName: payload.lastName ?? null,
              updatedAt: payload.updatedAt,
            }
          : current
      );
      setProfileInfo("Profil gespeichert.");
      setShowProfileEditForm(false);
    } catch (exc) {
      setProfileError(
        toFriendlyError(exc, {
          fallback: "Profil konnte nicht gespeichert werden.",
        })
      );
    } finally {
      setProfileBusy(false);
    }
  };

  const resetProfileDraft = () => {
    setDisplayName(profile?.displayName ?? "");
    setFirstName(profile?.firstName ?? "");
    setLastName(profile?.lastName ?? "");
    setProfileError(null);
  };

  const onChangePassword = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!sessionToken) {
      return;
    }
    setPasswordInfo(null);
    setPasswordError(null);

    if (newPassword !== newPasswordRepeat) {
      setPasswordError({ message: "Die Passwörter stimmen nicht überein.", code: "password_mismatch", status: 400 });
      return;
    }
    const weak = validatePassword(newPassword);
    if (weak) {
      setPasswordError({ message: weak, code: "password_too_weak", status: 400 });
      return;
    }

    setPasswordBusy(true);
    try {
      await apiClient.changePassword(sessionToken, {
        currentPassword,
        newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setNewPasswordRepeat("");
      setShowPasswordChangeForm(false);
      setPasswordInfo("Passwort geändert. Andere Sitzungen wurden abgemeldet.");
    } catch (exc) {
      setPasswordError(
        toFriendlyError(exc, {
          fallback: "Passwort konnte nicht geändert werden.",
          forbiddenMessage: "Passwortwechsel ist für diese Anmeldung nicht verfügbar.",
        })
      );
    } finally {
      setPasswordBusy(false);
    }
  };

  const onAvatarChange = (event: ChangeEvent<HTMLInputElement>) => {
    if (isPatient) {
      event.target.value = "";
      return;
    }
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      setProfileError({
        message: "Bitte ein PNG, JPG oder WebP verwenden.",
        code: "invalid_avatar_file_type",
        status: 400,
      });
      event.target.value = "";
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setProfileError({
        message: "Bild ist zu groß. Maximal 2 MB.",
        code: "avatar_file_too_large",
        status: 400,
      });
      event.target.value = "";
      return;
    }
    setProfileError(null);
    setProfileInfo(null);
    setPasswordInfo(null);
    setPasswordError(null);
    setAvatarCropFile(file);
    const objectUrl = URL.createObjectURL(file);
    setAvatarCropSource(objectUrl);
    setAvatarZoom(1);
    setAvatarOffsetX(0);
    setAvatarOffsetY(0);
    setAvatarCropOpen(true);
    event.target.value = "";
  };

  const onConfirmAvatarCrop = async () => {
    if (isPatient || !sessionToken) {
      return;
    }
    if (!avatarCropSource || !avatarCropFile || !avatarMetrics || !avatarImageSize) {
      setProfileError({
        message: "Bild wird noch geladen. Bitte kurz warten und erneut versuchen.",
        code: "avatar_crop_missing_source",
        status: 400,
      });
      return;
    }
    setAvatarBusy(true);
    setProfileError(null);
    try {
      const cropped = await cropAvatarFile();
      const result = await apiClient.uploadMeAvatar(sessionToken, cropped);
      const nextAvatarUrl = `${result.avatarUrl}&ts=${Date.now()}`;
      setProfile((current) =>
        current
          ? {
              ...current,
              avatarUrl: nextAvatarUrl,
            }
          : current
      );
      updateSessionProfile({ avatarUrl: nextAvatarUrl });
      setProfileInfo("Profilbild aktualisiert.");
      resetAvatarCrop();
    } catch (exc) {
      setProfileError(
        toFriendlyError(exc, {
          fallback: "Profilbild konnte nicht hochgeladen werden.",
        })
      );
    } finally {
      setAvatarBusy(false);
    }
  };

  const onDeleteAvatar = async () => {
    if (isPatient || !sessionToken) {
      return;
    }
    setAvatarBusy(true);
    setProfileError(null);
    try {
      await apiClient.deleteMeAvatar(sessionToken);
      setProfile((current) => (current ? { ...current, avatarUrl: null } : current));
      updateSessionProfile({ avatarUrl: null });
      setProfileInfo("Profilbild entfernt.");
    } catch (exc) {
      setProfileError(
        toFriendlyError(exc, {
          fallback: "Profilbild konnte nicht entfernt werden.",
        })
      );
    } finally {
      setAvatarBusy(false);
    }
  };

  const onSaveBranding = async () => {
    if (!canManagePracticeBranding) {
      return;
    }
    setBrandingBusy(true);
    setBrandingError(null);
    setBrandingInfo(null);
    try {
      const result = await apiClient.patchTenantBranding(session.token, {
        primaryColor,
        accentColor,
      });
      setBranding(result);
      applyBranding({ primary: result.primaryColor, accent: result.accentColor, logo: result.logoUrl ?? "none" });
      setBrandingInfo("Branding gespeichert.");
    } catch (exc) {
      setBrandingError(toFriendlyError(exc, { fallback: "Branding konnte nicht gespeichert werden." }));
    } finally {
      setBrandingBusy(false);
    }
  };

  const onUploadLogo = async (event: ChangeEvent<HTMLInputElement>) => {
    if (!canManagePracticeBranding) {
      return;
    }
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      setBrandingError({
        message: "Bitte ein PNG, JPG oder WebP verwenden.",
        code: "invalid_logo_file_type",
        status: 400,
      });
      event.target.value = "";
      return;
    }
    if (file.size > 500 * 1024) {
      setBrandingError({
        message: "Logo ist zu groß. Maximal 500 KB.",
        code: "logo_file_too_large",
        status: 400,
      });
      event.target.value = "";
      return;
    }
    setBrandingBusy(true);
    setBrandingError(null);
    try {
      const result = await apiClient.uploadTenantLogo(session.token, file);
      setBranding((current) =>
        current
          ? { ...current, logoUrl: `${result.logoUrl}&ts=${Date.now()}` }
          : {
              tenantId: session.tenantId,
              primaryColor,
              accentColor,
              logoUrl: `${result.logoUrl}&ts=${Date.now()}`,
            }
      );
      applyBranding({ primary: primaryColor, accent: accentColor, logo: `${result.logoUrl}&ts=${Date.now()}` });
      setBrandingInfo("Logo aktualisiert.");
    } catch (exc) {
      setBrandingError(toFriendlyError(exc, { fallback: "Logo konnte nicht hochgeladen werden." }));
    } finally {
      setBrandingBusy(false);
      event.target.value = "";
    }
  };

  const onDeleteLogo = async () => {
    if (!canManagePracticeBranding) {
      return;
    }
    setBrandingBusy(true);
    setBrandingError(null);
    try {
      await apiClient.deleteTenantLogo(session.token);
      setBranding((current) => (current ? { ...current, logoUrl: null } : current));
      applyBranding({ primary: primaryColor, accent: accentColor, logo: "none" });
      setBrandingInfo("Logo entfernt.");
    } catch (exc) {
      setBrandingError(toFriendlyError(exc, { fallback: "Logo konnte nicht entfernt werden." }));
    } finally {
      setBrandingBusy(false);
    }
  };

  const onResetBranding = async () => {
    if (!canManagePracticeBranding) {
      return;
    }
    setBrandingBusy(true);
    setBrandingError(null);
    try {
      const result = await apiClient.resetTenantBranding(session.token);
      setBranding(result);
      setPrimaryColor(result.primaryColor);
      setAccentColor(result.accentColor);
      applyBranding({ primary: result.primaryColor, accent: result.accentColor, logo: "none" });
      setBrandingInfo("Branding auf Standardwerte zurückgesetzt.");
    } catch (exc) {
      setBrandingError(toFriendlyError(exc, { fallback: "Zurücksetzen fehlgeschlagen." }));
    } finally {
      setBrandingBusy(false);
    }
  };

  const onExportMyData = async () => {
    if (!sessionToken) {
      return;
    }
    setPrivacyBusy(true);
    setPrivacyError(null);
    setPrivacyInfo(null);
    try {
      const data = await apiClient.exportMyData(sessionToken);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `heilkom-datenexport-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setPrivacyInfo("Export bereitgestellt.");
    } catch (exc) {
      setPrivacyError(toFriendlyError(exc, { fallback: "Export konnte nicht erstellt werden." }));
    } finally {
      setPrivacyBusy(false);
    }
  };

  const onRequestDeletion = async () => {
    if (!sessionToken) {
      return;
    }
    if (!window.confirm("Möchten Sie den Löschantrag wirklich starten?")) {
      return;
    }
    setPrivacyBusy(true);
    setPrivacyError(null);
    setPrivacyInfo(null);
    try {
      const result = await apiClient.requestMyDeletion(sessionToken);
      setProfile((current) =>
        current
          ? {
              ...current,
              deletionStatus: "PENDING_DELETION",
              deletionRequestedAt: result.deletionRequestedAt,
              deletionScheduledAt: result.deletionScheduledAt,
            }
          : current
      );
      setPrivacyInfo("Löschantrag wurde erfasst.");
    } catch (exc) {
      setPrivacyError(toFriendlyError(exc, { fallback: "Löschantrag konnte nicht gestartet werden." }));
    } finally {
      setPrivacyBusy(false);
    }
  };

  const onCancelDeletion = async () => {
    if (!sessionToken) {
      return;
    }
    setPrivacyBusy(true);
    setPrivacyError(null);
    setPrivacyInfo(null);
    try {
      await apiClient.cancelMyDeletion(sessionToken);
      setProfile((current) =>
        current
          ? {
              ...current,
              deletionStatus: null,
              deletionRequestedAt: null,
              deletionScheduledAt: null,
            }
          : current
      );
      setPrivacyInfo("Löschantrag wurde widerrufen.");
    } catch (exc) {
      setPrivacyError(toFriendlyError(exc, { fallback: "Widerruf konnte nicht durchgeführt werden." }));
    } finally {
      setPrivacyBusy(false);
    }
  };

  if (!session) {
    return null;
  }

  return (
    <section className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Einstellungen</CardTitle>
          <CardDescription>Profil, Darstellung und Sicherheit für diese Anmeldung.</CardDescription>
        </CardHeader>
        <CardContent>
          <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-4">
            <TabsList className="flex w-full flex-wrap justify-start gap-1">
              {tabs.map((tab) => (
                <TabsTrigger key={tab.key} value={tab.key}>
                  {tab.label}
                </TabsTrigger>
              ))}
            </TabsList>

            <TabsContent value="profile" className="space-y-4">
              <div className="flex flex-wrap items-center gap-4 rounded-xl border border-border/70 bg-muted/20 p-4">
                {avatarImageUrl ? (
                  <img src={avatarImageUrl} alt="Profilbild" className="h-14 w-14 rounded-full object-cover" />
                ) : (
                  <div className="flex h-14 w-14 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500 to-emerald-500 text-base font-bold text-white">
                    {initialsFromLabel(resolvedDisplayName)}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <p className="truncate text-base font-semibold text-foreground">{resolvedDisplayName}</p>
                  <p className="text-sm text-muted-foreground">{roleLabel}</p>
                </div>
                <Badge variant="outline" className="rounded-full text-xs">
                  {purposeLabel}
                </Badge>
              </div>

              <div className="grid gap-2 md:grid-cols-3">
                {!isPatient && (
                  <Button
                    type="button"
                    variant={showProfileActions ? "default" : "outline"}
                    onClick={() => {
                      setShowProfileActions((current) => {
                        const next = !current;
                        if (!next) {
                          setShowProfileEditForm(false);
                          setShowAvatarActions(false);
                          resetProfileDraft();
                        }
                        return next;
                      });
                      setProfileInfo(null);
                      setPasswordInfo(null);
                    }}
                  >
                    {showProfileActions ? "Bearbeitung ausblenden" : "Profil bearbeiten"}
                  </Button>
                )}
                <Button type="button" variant="outline" onClick={() => navigate("/app/chat")}>
                  Zurück zum Chat
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                  onClick={signOut}
                >
                  Abmelden
                </Button>
              </div>

              {isPatient && (
                <div className="rounded-lg border border-border/70 bg-muted/20 px-3 py-2 text-sm text-muted-foreground">
                  Vor- und Nachname sowie Profilbild werden für Patienten von der Praxis verwaltet.
                </div>
              )}

              {!isPatient && showProfileActions && (
                <div className="grid gap-2 md:grid-cols-3">
                  <Button
                    type="button"
                    variant={showProfileEditForm ? "default" : "outline"}
                    onClick={() => {
                      setShowProfileEditForm((current) => !current);
                      setProfileInfo(null);
                      setPasswordInfo(null);
                    }}
                  >
                    Name ändern
                  </Button>
                  <Button
                    type="button"
                    variant={showAvatarActions ? "default" : "outline"}
                    onClick={() => {
                      setShowAvatarActions((current) => !current);
                      setProfileInfo(null);
                      setPasswordInfo(null);
                    }}
                  >
                    Profilbild ändern
                  </Button>
                </div>
              )}

              {!isPatient && showProfileActions && showProfileEditForm && (
                <form className="grid gap-3 rounded-lg border p-3 md:grid-cols-2" onSubmit={onSaveProfile}>
                  <Input
                    value={displayName}
                    onChange={(event) => setDisplayName(event.target.value)}
                    placeholder="Anzeigename"
                    aria-label="Anzeigename"
                    minLength={2}
                    maxLength={80}
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        setShowProfileEditForm(false);
                        resetProfileDraft();
                      }}
                    >
                      Abbrechen
                    </Button>
                    <Button type="submit" disabled={profileBusy}>
                      Speichern
                    </Button>
                  </div>
                  <Input
                    value={firstName}
                    onChange={(event) => setFirstName(event.target.value)}
                    placeholder="Vorname"
                    aria-label="Vorname"
                    maxLength={50}
                  />
                  <Input
                    value={lastName}
                    onChange={(event) => setLastName(event.target.value)}
                    placeholder="Nachname"
                    aria-label="Nachname"
                    maxLength={50}
                  />
                </form>
              )}

              {!isPatient && showProfileActions && showAvatarActions && (
                <div className="flex flex-wrap items-center gap-2 rounded-lg border p-3">
                  <label className="inline-flex">
                    <Input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      className="hidden"
                      onChange={onAvatarChange}
                      disabled={avatarBusy}
                    />
                    <span className="inline-flex cursor-pointer items-center rounded-md border px-3 py-2 text-sm hover:bg-muted">
                      Profilbild hochladen
                    </span>
                  </label>
                  <Button variant="outline" type="button" onClick={onDeleteAvatar} disabled={avatarBusy}>
                    Profilbild entfernen
                  </Button>
                </div>
              )}

              {isLocalAuth && (
                <div className="space-y-3 rounded-lg border p-3">
                  {!showPasswordChangeForm ? (
                    <Button type="button" variant="outline" onClick={() => setShowPasswordChangeForm(true)}>
                      Passwort ändern
                    </Button>
                  ) : (
                    <form className="grid gap-3 md:grid-cols-3" onSubmit={onChangePassword}>
                      <Input
                        type="password"
                        value={currentPassword}
                        onChange={(event) => setCurrentPassword(event.target.value)}
                        placeholder="Aktuelles Passwort"
                        required
                      />
                      <Input
                        type="password"
                        value={newPassword}
                        onChange={(event) => setNewPassword(event.target.value)}
                        placeholder="Neues Passwort"
                        required
                      />
                      <Input
                        type="password"
                        value={newPasswordRepeat}
                        onChange={(event) => setNewPasswordRepeat(event.target.value)}
                        placeholder="Passwort wiederholen"
                        required
                      />
                      <div className="flex flex-wrap gap-2 md:col-span-3">
                        <Button type="submit" disabled={passwordBusy}>
                          Passwort speichern
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          disabled={passwordBusy}
                          onClick={() => {
                            setShowPasswordChangeForm(false);
                            setCurrentPassword("");
                            setNewPassword("");
                            setNewPasswordRepeat("");
                            setPasswordError(null);
                            setPasswordInfo(null);
                          }}
                        >
                          Abbrechen
                        </Button>
                      </div>
                    </form>
                  )}
                </div>
              )}

              {profileInfo && <p className="text-xs text-muted-foreground">{profileInfo}</p>}
              {passwordInfo && <p className="text-xs text-muted-foreground">{passwordInfo}</p>}
              <InlineError error={profileError} />
              <InlineError error={passwordError} />
            </TabsContent>

            <TabsContent value="appearance" className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Darstellung</CardTitle>
                  <CardDescription>Theme und Sitzungs-Timeout für dieses Gerät.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <p className="text-sm font-semibold">Theme</p>
                    <div className="flex flex-wrap gap-2">
                      {([
                        ["light", "Hell"],
                        ["dark", "Dunkel"],
                        ["system", "System"],
                      ] as Array<[ThemeMode, string]>).map(([value, label]) => (
                        <Button
                          key={value}
                          type="button"
                          variant={mode === value ? "default" : "outline"}
                          onClick={() => setMode(value)}
                        >
                          {label}
                        </Button>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="text-sm font-semibold">Automatischer Logout</p>
                    <select
                      value={String(timeoutMinutes)}
                      onChange={(event) => setTimeoutMinutes(Number(event.target.value))}
                      className="h-10 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      {SESSION_TIMEOUT_OPTIONS.map((option) => (
                        <option key={option} value={option}>
                          {option === 0 ? "Aus" : `${option} Minuten`}
                        </option>
                      ))}
                    </select>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="practice" className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Praxis-Branding</CardTitle>
                  <CardDescription>
                    {canManagePracticeBranding
                      ? "Farben und Logo für Ihre Praxis anpassen."
                      : "Aktive Praxisdarstellung (Read-only)."}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="space-y-2">
                      <p className="text-sm font-semibold">Primärfarbe</p>
                      <div className="flex items-center gap-2">
                        <Input
                          type="color"
                          value={primaryHex}
                          onChange={(event) => {
                            const next = colorHexToToken(event.target.value, primaryColor);
                            setPrimaryColor(next);
                            applyBranding({ primary: next, accent: accentColor, logo: branding?.logoUrl ?? "none" });
                          }}
                          className="h-10 w-14 p-1"
                          disabled={!canManagePracticeBranding}
                        />
                        <code className="rounded bg-muted px-2 py-1 text-xs">{toHslDisplay(primaryColor)}</code>
                      </div>
                    </div>
                    <div className="space-y-2">
                      <p className="text-sm font-semibold">Akzentfarbe</p>
                      <div className="flex items-center gap-2">
                        <Input
                          type="color"
                          value={accentHex}
                          onChange={(event) => {
                            const next = colorHexToToken(event.target.value, accentColor);
                            setAccentColor(next);
                            applyBranding({ primary: primaryColor, accent: next, logo: branding?.logoUrl ?? "none" });
                          }}
                          className="h-10 w-14 p-1"
                          disabled={!canManagePracticeBranding}
                        />
                        <code className="rounded bg-muted px-2 py-1 text-xs">{toHslDisplay(accentColor)}</code>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {canManagePracticeBranding && (
                      <>
                        <Button type="button" onClick={onSaveBranding} disabled={brandingBusy}>
                          Branding speichern
                        </Button>
                        <Button type="button" variant="outline" onClick={onResetBranding} disabled={brandingBusy}>
                          Standardwerte laden
                        </Button>
                        <label className="inline-flex">
                          <Input
                            type="file"
                            accept="image/png,image/jpeg,image/webp"
                            className="hidden"
                            onChange={onUploadLogo}
                            disabled={brandingBusy}
                          />
                          <span className="inline-flex cursor-pointer items-center rounded-md border px-3 py-2 text-sm hover:bg-muted">
                            Logo hochladen
                          </span>
                        </label>
                        <Button type="button" variant="outline" onClick={onDeleteLogo} disabled={brandingBusy}>
                          Logo entfernen
                        </Button>
                      </>
                    )}
                  </div>

                  {branding?.logoUrl && (
                    <div className="rounded-md border p-3">
                      <p className="text-xs text-muted-foreground">Aktuelles Logo</p>
                      <BrandLogo
                        logoUrl={brandingLogoImageUrl}
                        loading={Boolean(branding?.logoUrl && !brandingLogoImageUrl)}
                        size="preview"
                        showWordmark={false}
                        className="mt-2"
                      />
                    </div>
                  )}

                  {brandingInfo && <p className="text-xs text-muted-foreground">{brandingInfo}</p>}
                  <InlineError error={brandingError} />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="privacy" className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Datenschutz</CardTitle>
                  <CardDescription>Datenexport und Löschantrag.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex flex-wrap gap-2">
                    <Button type="button" variant="outline" onClick={onExportMyData} disabled={privacyBusy}>
                      Meine Daten exportieren
                    </Button>
                    {profile?.deletionStatus === "PENDING_DELETION" ? (
                      <Button type="button" variant="outline" onClick={onCancelDeletion} disabled={privacyBusy}>
                        Löschantrag widerrufen
                      </Button>
                    ) : (
                      <Button type="button" variant="secondary" className="bg-destructive text-destructive-foreground hover:bg-destructive/90" onClick={onRequestDeletion} disabled={privacyBusy}>
                        Account löschen
                      </Button>
                    )}
                  </div>
                  {profile?.deletionStatus === "PENDING_DELETION" && (
                    <div className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-800">
                      Löschantrag aktiv. Geplant für: {formatDateTime(profile.deletionScheduledAt)}
                    </div>
                  )}
                  {privacyInfo && <p className="text-xs text-muted-foreground">{privacyInfo}</p>}
                  <InlineError error={privacyError} />
                </CardContent>
              </Card>
            </TabsContent>

          </Tabs>
        </CardContent>
      </Card>
      <Dialog open={avatarCropOpen} onOpenChange={(open) => (!open ? resetAvatarCrop() : setAvatarCropOpen(open))}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>Profilbild zuschneiden</DialogTitle>
            <DialogDescription>
              Wählen Sie den gewünschten Ausschnitt. Das Bild wird quadratisch als Avatar gespeichert.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="relative mx-auto h-64 w-64 overflow-hidden rounded-xl border border-border/70 bg-muted/30">
              {avatarCropSource && avatarMetrics ? (
                <img
                  src={avatarCropSource}
                  alt="Avatar-Vorschau"
                  className="absolute left-1/2 top-1/2 select-none object-contain"
                  draggable={false}
                  style={{
                    transform: `translate(-50%, -50%) translate(${avatarOffsetX}px, ${avatarOffsetY}px) scale(${avatarZoom})`,
                    transformOrigin: "center",
                    width: avatarMetrics.scaledWidth,
                    height: avatarMetrics.scaledHeight,
                    maxWidth: "none",
                    maxHeight: "none",
                  }}
                />
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-muted-foreground">Bild wird geladen…</div>
              )}
            </div>
            <div className="grid gap-3">
              <label className="grid gap-1 text-sm">
                Zoom
                <input
                  type="range"
                  min={1}
                  max={3}
                  step={0.01}
                  value={avatarZoom}
                  onChange={(event) => setAvatarZoom(Number(event.target.value))}
                />
              </label>
              <label className="grid gap-1 text-sm">
                Horizontal
                <input
                  type="range"
                  min={avatarMetrics ? -avatarMetrics.maxOffsetX : -100}
                  max={avatarMetrics ? avatarMetrics.maxOffsetX : 100}
                  step={1}
                  value={avatarOffsetX}
                  onChange={(event) => setAvatarOffsetX(Number(event.target.value))}
                  disabled={!avatarMetrics || avatarMetrics.maxOffsetX < 1}
                />
              </label>
              <label className="grid gap-1 text-sm">
                Vertikal
                <input
                  type="range"
                  min={avatarMetrics ? -avatarMetrics.maxOffsetY : -100}
                  max={avatarMetrics ? avatarMetrics.maxOffsetY : 100}
                  step={1}
                  value={avatarOffsetY}
                  onChange={(event) => setAvatarOffsetY(Number(event.target.value))}
                  disabled={!avatarMetrics || avatarMetrics.maxOffsetY < 1}
                />
              </label>
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={resetAvatarCrop} disabled={avatarBusy}>
              Abbrechen
            </Button>
            <Button
              type="button"
              onClick={onConfirmAvatarCrop}
              disabled={avatarBusy || !avatarCropFile || !avatarCropSource || !avatarMetrics || !avatarImageSize}
            >
              {avatarBusy ? "Speichere…" : "Ausschnitt speichern"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
};
