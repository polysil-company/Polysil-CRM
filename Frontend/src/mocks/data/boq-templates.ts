import type {
  QtyKind,
  TemplateBlock,
  TemplateSystem,
} from "@/features/subsidy/api/boq-templates.schemas";

import { MOCK_PRODUCTS } from "./quotations";
import { MOCK_ID_SPACE, mockUuid } from "./reference";
import { MOCK_TERRITORIES } from "./territories";

/** SUBS-020 · A BOQ template as the mock stores it (FS-108). */
export interface MockBoqTemplateRow {
  readonly id: string;
  readonly block: TemplateBlock;
  readonly product_id: string;
  readonly qty_kind: QtyKind;
  /** Null exactly when typed. */
  readonly qty: string | null;
}

export interface MockBoqTemplate {
  readonly id: string;
  name: string;
  readonly system_type: TemplateSystem;
  state_territory_id: string | null;
  notes: string;
  is_active: boolean;
  version: number;
  rows: MockBoqTemplateRow[];
  updated_at: string;
  updated_by: { readonly id: string; readonly full_name: string | null } | null;
}

/** Who last saved the seeded templates. */
export const MOCK_TEMPLATE_EDITOR = {
  id: mockUuid(MOCK_ID_SPACE.staff, 1),
  full_name: "Asha Mehta",
} as const;

let rowCount = 0;

/** A fresh row id, for seeds and for saves. */
export function nextTemplateRowId(): string {
  rowCount += 1;
  return mockUuid(MOCK_ID_SPACE.boqTemplateRow, rowCount);
}

function row(
  block: TemplateBlock,
  productId: string | undefined,
  qtyKind: QtyKind,
  qty: string | null,
): MockBoqTemplateRow {
  return { id: nextTemplateRowId(), block, product_id: productId ?? "", qty_kind: qtyKind, qty };
}

/**
 * Three templates: drip for every state (with one row whose product is no longer sold), mini
 * sprinkler for Gujarat, and a retired drip one that only head office sees.
 */
export function seedBoqTemplates(): MockBoqTemplate[] {
  rowCount = 0;
  const [upvc, lateral, dripper, filter, venturi] = MOCK_PRODUCTS.map((product) => product.id);
  const emittingPipe = mockUuid(MOCK_ID_SPACE.quotation, 200);
  const elbow = mockUuid(MOCK_ID_SPACE.quotation, 201);
  const oldValve = mockUuid(MOCK_ID_SPACE.quotation, 202);
  const gujarat = MOCK_TERRITORIES.find((territory) => territory.level === "state")?.id ?? null;
  return [
    {
      id: mockUuid(MOCK_ID_SPACE.boqTemplate, 1),
      name: "Drip 16 mm inline, 1.2 m lateral",
      system_type: "drip",
      state_territory_id: null,
      notes: "The client's standard drip BOQ for row crops.",
      is_active: true,
      version: 3,
      rows: [
        row("head", filter, "fixed", "1"),
        row("head", venturi, "fixed", "1"),
        row("head", elbow, "per_ha", "2"),
        row("head", oldValve, "fixed", "1"),
        row("field", upvc, "per_ha", "60"),
        row("field", emittingPipe, "per_ha", "8334"),
        row("field", elbow, "typed", null),
      ],
      updated_at: "2026-12-12T05:30:00Z",
      updated_by: MOCK_TEMPLATE_EDITOR,
    },
    {
      id: mockUuid(MOCK_ID_SPACE.boqTemplate, 2),
      name: "Mini sprinkler 6 × 6 m",
      system_type: "mini_sprinkler",
      state_territory_id: gujarat,
      notes: "",
      is_active: true,
      version: 1,
      rows: [
        row("head", filter, "fixed", "1"),
        row("field", upvc, "per_ha", "50"),
        row("field", lateral, "per_ha", "1700"),
        row("field", dripper, "fixed", "2"),
      ],
      updated_at: "2026-12-10T09:00:00Z",
      updated_by: MOCK_TEMPLATE_EDITOR,
    },
    {
      id: mockUuid(MOCK_ID_SPACE.boqTemplate, 3),
      name: "Drip 12 mm online (old)",
      system_type: "drip",
      state_territory_id: gujarat,
      notes: "Replaced by the 16 mm inline template.",
      is_active: false,
      version: 5,
      rows: [row("head", filter, "fixed", "1"), row("field", lateral, "per_ha", "8000")],
      updated_at: "2026-11-02T07:15:00Z",
      updated_by: null,
    },
  ];
}
