import type { Meta, StoryObj } from "@storybook/nextjs-vite";

import type { DownloadedFile } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";

import { SubsidyPrintMenu } from "./subsidy-print-menu";

function saved(): Promise<DownloadedFile> {
  return Promise.resolve({
    blob: new Blob(["%PDF-1.4"], { type: "application/pdf" }),
    filename: "GGRC-Quotation-SA-GJ-2026-27-00004.pdf",
  });
}

function busy(): Promise<DownloadedFile> {
  return Promise.reject(
    new ApiError({
      kind: "http",
      message: "Busy making other PDFs. Try again in a moment.",
      dataId: "SUBS-024",
      requestId: "3f1c2a90-0000-4000-8000-000000000503",
      method: "GET",
      path: "/quotations/1/subsidy-quotation.pdf",
      status: 503,
      code: "busy",
    }),
  );
}

const meta = {
  title: "Features/Subsidy/SubsidyPrintMenu",
  component: SubsidyPrintMenu,
  args: { download: saved },
} satisfies Meta<typeof SubsidyPrintMenu>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Press it and choose a sheet: "Preparing…", then the PDF is saved under the backend's name. */
export const Default: Story = {};

/** While the PDF is being made: the button waits. */
export const Preparing: Story = {
  args: { download: () => new Promise<DownloadedFile>(() => undefined) },
};

/** Two PDFs are being made already: a toast gives the backend's reason. */
export const Busy: Story = { args: { download: busy } };
