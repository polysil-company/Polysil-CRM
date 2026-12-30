import { Cancel01Icon } from "@hugeicons/core-free-icons";
import type * as React from "react";

import { Button } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { formatFileSize } from "@/lib/format";
import { cn } from "@/lib/utils";

/** A file picked to be attached, with why it can't be or wasn't. */
export interface ChosenFile {
  readonly id: string;
  readonly file: File;
  readonly problem: string | null;
  /** Sending this file again never helps: it goes once others are picked. */
  readonly badFile: boolean;
}

/** DOC-002 · The files about to be attached, each removable, with its own problem under it. */
export function ChosenFiles({
  files,
  disabled = false,
  onRemove,
}: {
  files: readonly ChosenFile[];
  /** While they are being sent. */
  disabled?: boolean;
  onRemove: (id: string) => void;
}): React.JSX.Element | null {
  if (files.length === 0) return null;
  return (
    <ul
      aria-label="Files to attach"
      className="flex flex-col divide-y divide-border rounded-md border border-border"
    >
      {files.map(({ id, file, problem }) => (
        <li key={id} className="flex items-start gap-2 py-1.5 pr-1.5 pl-3">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5 py-1">
            <span
              className={cn(
                "text-sm wrap-anywhere",
                problem === null ? "text-foreground" : "text-danger",
              )}
            >
              {file.name} · {formatFileSize(file.size)}
            </span>
            {problem === null ? null : <span className="text-xs text-danger">{problem}</span>}
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label={`Leave out ${file.name}`}
            disabled={disabled}
            onClick={() => {
              onRemove(id);
            }}
          >
            <Icon icon={Cancel01Icon} />
          </Button>
        </li>
      ))}
    </ul>
  );
}
