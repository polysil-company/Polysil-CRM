import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type * as React from "react";

import type { Material } from "@/features/marketing/api/marketing.schemas";

import { MaterialPicture } from "./material-picture";

/**
 * MKT-007 · A marketing item's picture (FS-100): the thumbnail opens the full picture, and an
 * item with none, or whose link failed twice, shows a placeholder.
 */
const meta = {
  title: "Marketing/MaterialPicture",
  component: MaterialPicture,
  decorators: [
    (Story): React.JSX.Element => (
      <QueryClientProvider client={new QueryClient()}>
        <Story />
      </QueryClientProvider>
    ),
  ],
} satisfies Meta<typeof MaterialPicture>;

export default meta;

type Story = StoryObj<typeof meta>;

const WITH_PICTURE: Pick<Material, "id" | "name" | "picture"> = {
  id: "material-1",
  name: "Polysil cap",
  picture: {
    thumbUrl: "/website-samples/field-sunrise.svg",
    url: "/website-samples/field-sunrise.svg",
    expiresAt: null,
    updatedAt: null,
  },
};

/** The list's thumbnail. */
export const Medium: Story = { args: { material: WITH_PICTURE } };

/** The order dialog's smaller thumbnail. */
export const Small: Story = { args: { material: WITH_PICTURE, size: "sm" } };

/** No picture yet: a placeholder, named for screen readers. */
export const NoPicture: Story = {
  args: { material: { ...WITH_PICTURE, picture: null } },
};
