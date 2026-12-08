import { FileText, Image as ImageIcon, X } from "lucide-react";
import { Button } from "../ui/button";

interface FilePreviewProps {
  files: File[];
  onRemove: (index: number) => void;
}

export function FilePreview({ files, onRemove }: FilePreviewProps) {
  if (files.length === 0) {
    return null;
  }

  return (
    <div className="flex gap-2 overflow-x-auto border-t border-border/70 bg-card px-4 py-2">
      {files.map((file, index) => {
        const isImage = file.type.startsWith("image/");
        const objectUrl = isImage ? URL.createObjectURL(file) : "";
        return (
          <div key={`${file.name}-${index}`} className="relative shrink-0 rounded-xl border bg-muted/25 p-2">
            {isImage ? (
              <img
                src={objectUrl}
                alt={file.name}
                className="h-16 w-16 rounded-md object-cover"
                onLoad={() => URL.revokeObjectURL(objectUrl)}
              />
            ) : (
              <div className="flex h-16 w-16 flex-col items-center justify-center gap-1 rounded-md bg-muted/40">
                {file.type === "application/pdf" ? <FileText size={16} /> : <ImageIcon size={16} />}
                <span className="max-w-[58px] truncate text-[10px] text-muted-foreground">{file.name}</span>
              </div>
            )}
            <Button
              type="button"
              variant="default"
              size="icon"
              className="absolute -right-1 -top-1 h-5 w-5 rounded-full bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => onRemove(index)}
              aria-label={`Datei ${file.name} entfernen`}
            >
              <X size={12} />
            </Button>
          </div>
        );
      })}
    </div>
  );
}
