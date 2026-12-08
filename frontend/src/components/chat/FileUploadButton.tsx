import { useRef } from "react";
import { Paperclip } from "lucide-react";
import { Button } from "../ui/button";

interface FileUploadButtonProps {
  onFilesSelected: (files: File[]) => void;
  onError?: (message: string) => void;
  maxSizeMB?: number;
}

const ALLOWED_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/gif",
  "application/pdf",
]);

export function FileUploadButton({ onFilesSelected, onError, maxSizeMB = 25 }: FileUploadButtonProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  const handleChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    const maxSizeBytes = maxSizeMB * 1024 * 1024;
    const valid: File[] = [];

    for (const file of files) {
      if (!ALLOWED_TYPES.has(file.type)) {
        onError?.(`Dateityp nicht erlaubt (${file.type || "unbekannt"}).`);
        continue;
      }
      if (file.size > maxSizeBytes) {
        onError?.(`Datei zu groß: ${file.name} (max. ${maxSizeMB} MB).`);
        continue;
      }
      valid.push(file);
    }

    if (valid.length > 0) {
      onFilesSelected(valid);
    }
    event.target.value = "";
  };

  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/gif,application/pdf"
        multiple
        className="hidden"
        onChange={handleChange}
      />
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="h-10 w-10 rounded-lg text-muted-foreground"
        title="Datei anhängen"
        onClick={() => inputRef.current?.click()}
      >
        <Paperclip size={20} />
      </Button>
    </>
  );
}
