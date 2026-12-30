"use client";

import { ArrowDown01Icon, PrinterIcon } from "@hugeicons/core-free-icons";
import type * as React from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Icon } from "@/components/ui/icon";
import type { SubsidyPrintPart } from "@/features/subsidy/api/subsidy-print.api";
import { useAsyncAction } from "@/hooks/use-async-action";
import type { DownloadedFile } from "@/lib/api/client";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError } from "@/lib/api/errors";
import { saveFile } from "@/lib/api/save-file";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/subsidy/components/subsidy-print-menu.tsx",
  dataId: "SUBS-024",
});

const PARTS: readonly {
  readonly part: SubsidyPrintPart;
  readonly label: string;
  readonly holds: string;
  readonly fallbackName: string;
}[] = [
  {
    part: "all",
    label: "Everything",
    holds: "Both sheets in one PDF",
    fallbackName: "Subsidy-Quotation.pdf",
  },
  {
    part: "summary",
    label: "Quotation Summary",
    holds: "With the subsidy and the farmer's share",
    fallbackName: "Quotation-Summary.pdf",
  },
  {
    part: "quotation-a",
    label: "Quotation A",
    holds: "The head and field items",
    fallbackName: "Quotation-A.pdf",
  },
];

/** The backend's own words when it says why (422) or to wait (503); ours otherwise. */
function reasonOf(error: unknown): string {
  if (isApiError(error) && error.code !== undefined) {
    if (error.status === 422 || error.status === 503) return error.message;
  }
  return toUserFacingError(error).description;
}

export interface SubsidyPrintMenuProps {
  /** Fetches the PDF for the sheets chosen; the backend names it. */
  download: (part: SubsidyPrintPart) => Promise<DownloadedFile>;
}

/**
 * SUBS-024 · Print the state's sheets as the office's Excel does: the Quotation Summary,
 * Quotation A, or both, saved as a PDF. The page shows it for a scheme that has them
 * (`PRINTED_SCHEMES`), and to staff only. Making the PDF takes a few seconds; the button waits
 * meanwhile.
 */
export function SubsidyPrintMenu({ download }: SubsidyPrintMenuProps): React.JSX.Element {
  const run = useAsyncAction({
    action: async (choice: (typeof PARTS)[number]) => ({
      file: await download(choice.part),
      fallbackName: choice.fallbackName,
    }),
    logger: log,
    fn: "handlePrint",
    dataId: "SUBS-024",
    onSuccess: ({ file, fallbackName }) => {
      saveFile(file, fallbackName);
    },
    onError: (error) => {
      toast.error("The PDF couldn't be made", { description: reasonOf(error) });
    },
  });

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        disabled={run.isBusy}
        render={
          <Button
            variant="outline"
            state={run.state}
            loadingLabel="Preparing…"
            successLabel="Downloaded"
            errorLabel="Not downloaded"
          />
        }
      >
        <Icon icon={PrinterIcon} />
        Print
        <Icon icon={ArrowDown01Icon} />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        {PARTS.map((choice) => (
          <DropdownMenuItem
            key={choice.part}
            onClick={() => {
              void run.run(choice);
            }}
          >
            <span className="flex flex-col">
              <span>{choice.label}</span>
              <span className="text-xs text-muted-foreground">{choice.holds}</span>
            </span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
