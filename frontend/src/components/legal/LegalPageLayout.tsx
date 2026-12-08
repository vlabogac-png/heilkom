import { ReactNode } from "react";
import { Link } from "react-router-dom";
import { BrandLogo } from "../branding/BrandLogo";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../ui/card";

type LegalPageLayoutProps = {
  title: string;
  description?: string;
  lastUpdated?: string;
  children: ReactNode;
};

export function LegalPageLayout({ title, description, lastUpdated, children }: LegalPageLayoutProps) {
  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card/80 px-6 py-3">
        <div className="mx-auto flex max-w-4xl items-center justify-between">
          <Link
            to="/"
            className="flex items-center gap-2.5 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <BrandLogo size="sm" />
          </Link>
          <nav className="flex items-center gap-4 text-sm">
            <Link to="/privacy" className="text-muted-foreground hover:text-foreground transition-colors">Datenschutz</Link>
            <Link to="/data-rights" className="text-muted-foreground hover:text-foreground transition-colors">Rechte</Link>
            <Link to="/imprint" className="text-muted-foreground hover:text-foreground transition-colors">Impressum</Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-4xl p-6 pb-12">
        <Card>
          <CardHeader>
            <CardTitle className="text-2xl">{title}</CardTitle>
            {description && <CardDescription>{description}</CardDescription>}
            {lastUpdated && (
              <p className="text-xs text-muted-foreground mt-1">Stand: {lastUpdated}</p>
            )}
          </CardHeader>
          <CardContent className="prose prose-sm max-w-none dark:prose-invert">
            {children}
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
