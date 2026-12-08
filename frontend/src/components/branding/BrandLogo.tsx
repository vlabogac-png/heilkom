import { cn } from "../../lib/utils";

type BrandLogoSize = "sm" | "md" | "lg" | "preview";

type BrandLogoProps = {
  logoUrl?: string | null;
  loading?: boolean;
  showWordmark?: boolean;
  size?: BrandLogoSize;
  className?: string;
};

const SIZE_STYLES: Record<BrandLogoSize, {
  logo: string;
  skeleton: string;
  fallbackBox: string;
  icon: number;
  wordmark: string;
}> = {
  sm: {
    logo: "h-9 w-auto max-w-[220px] object-contain",
    skeleton: "h-9 w-28 rounded-md",
    fallbackBox: "h-8 w-8 rounded-lg",
    icon: 14,
    wordmark: "text-base font-heading font-bold",
  },
  md: {
    logo: "h-10 w-auto max-w-[220px] object-contain",
    skeleton: "h-10 w-32 rounded-md",
    fallbackBox: "h-10 w-10 rounded-xl shadow-sm",
    icon: 16,
    wordmark: "text-[2.1rem] leading-none font-heading font-bold tracking-tight",
  },
  lg: {
    logo: "h-14 w-auto max-w-[260px] object-contain",
    skeleton: "h-14 w-40 rounded-lg",
    fallbackBox: "h-14 w-14 rounded-2xl shadow-sm",
    icon: 24,
    wordmark: "text-2xl font-heading font-bold tracking-tight",
  },
  preview: {
    logo: "h-12 w-auto max-w-[220px] object-contain",
    skeleton: "h-12 w-36 rounded-md",
    fallbackBox: "h-12 w-12 rounded-xl shadow-sm",
    icon: 18,
    wordmark: "text-lg font-heading font-bold",
  },
};

export function BrandLogo({
  logoUrl = null,
  loading = false,
  showWordmark = true,
  size = "sm",
  className,
}: BrandLogoProps) {
  const styles = SIZE_STYLES[size];

  if (loading) {
    return <div className={cn("animate-pulse bg-muted", styles.skeleton, className)} aria-hidden="true" />;
  }

  if (logoUrl) {
    return <img src={logoUrl} alt="Praxislogo" className={cn(styles.logo, className)} />;
  }

  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <div
        className={cn(
          "flex items-center justify-center overflow-hidden bg-gradient-to-br from-primary to-primary/80 text-primary-foreground",
          styles.fallbackBox
        )}
        aria-hidden="true"
      >
        <svg
          width={styles.icon}
          height={styles.icon}
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
        </svg>
      </div>
      {showWordmark ? <span className={cn("text-foreground", styles.wordmark)}>HeilKom</span> : null}
    </div>
  );
}
