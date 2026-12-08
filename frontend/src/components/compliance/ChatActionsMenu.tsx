import { MoreVertical, ShieldAlert } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "../ui/dropdown-menu";
import { Button } from "../ui/button";

interface ChatActionsMenuProps {
  legalHoldActive: boolean;
  onLegalHold: (active: boolean) => void;
  canManageLegalHold: boolean;
}

export function ChatActionsMenu({
  legalHoldActive,
  onLegalHold,
  canManageLegalHold,
}: ChatActionsMenuProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-9 w-9 rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          aria-label="Chat-Aktionen"
        >
          <MoreVertical size={18} />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        {canManageLegalHold && (
          <DropdownMenuItem onClick={() => onLegalHold(!legalHoldActive)} className="gap-2.5">
            <ShieldAlert size={16} className="text-muted-foreground" />
            <span>{legalHoldActive ? "Legal Hold aufheben" : "Legal Hold setzen"}</span>
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
