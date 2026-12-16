import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { z } from "zod";

import { isApiError } from "@/lib/api/errors";
import { writeMockRole } from "@/lib/dev/mock-settings";
import { mockStateTerritoryId } from "@/mocks/data/subsidy-schemes";
import { MOCK_TERRITORIES } from "@/mocks/data/territories";
import { mockDb, resetMockDb } from "@/mocks/db";

import {
  createBoqTemplate,
  fillBoqTemplate,
  getBoqTemplate,
  listBoqTemplates,
  replaceBoqTemplate,
  setBoqTemplateRetired,
} from "./boq-templates.api";
import type { BoqTemplate, BoqTemplateRequest } from "./boq-templates.schemas";

function reset(): void {
  resetMockDb();
  writeMockRole("admin");
}

function gujarat(): string {
  const id = mockStateTerritoryId("GJ");
  if (id === null) throw new Error("No Gujarat in the mock");
  return id;
}

function aDistrict(): string {
  const district = MOCK_TERRITORIES.find((territory) => territory.level === "district");
  if (district === undefined) throw new Error("No district in the mock");
  return district.id;
}

function seeded(index: number): string {
  const template = mockDb.boqTemplates[index];
  if (template === undefined) throw new Error("Missing seeded template");
  return template.id;
}

const detailsSchema = z.object({ fields: z.record(z.string(), z.string()).optional() });

interface Failure {
  readonly status: number | undefined;
  readonly code: string | undefined;
  readonly fields: Readonly<Record<string, string>>;
}

async function errorOf(promise: Promise<unknown>): Promise<Failure> {
  try {
    await promise;
  } catch (error) {
    if (!isApiError(error)) throw error;
    const details = detailsSchema.safeParse(error.details);
    return {
      status: error.status,
      code: error.code,
      fields: details.success ? (details.data.fields ?? {}) : {},
    };
  }
  throw new Error("Expected the request to fail");
}

function bodyOf(template: BoqTemplate): BoqTemplateRequest {
  return {
    name: template.name,
    system_type: template.systemType,
    state_territory_id: template.state?.id ?? null,
    notes: template.notes,
    rows: template.rows
      .filter((row) => row.problem === null)
      .map((row) => ({
        block: row.block,
        product_id: row.product.id,
        qty_kind: row.qtyKind,
        qty: row.qty,
      })),
  };
}

describe("[SUBS-020] BOQ templates", () => {
  beforeEach(reset);
  afterEach(reset);

  it("lists a state's templates with the all-states ones, and retired ones only on request", async () => {
    const forDistrict = await listBoqTemplates({ stateTerritoryId: aDistrict() });
    expect(forDistrict.map((row) => row.name)).toEqual([
      "Drip 16 mm inline, 1.2 m lateral",
      "Mini sprinkler 6 × 6 m",
    ]);
    const drip = await listBoqTemplates({ systemType: "drip" });
    expect(drip).toHaveLength(1);
    expect(drip[0]?.rowCounts).toEqual({ head: 4, field: 3 });
    const all = await listBoqTemplates({ includeRetired: true });
    expect(all.at(-1)).toMatchObject({ name: "Drip 12 mm online (old)", active: false });
  });

  it("shows why fill would leave a row out", async () => {
    const template = await getBoqTemplate(seeded(0));
    expect(template.rows.map((row) => row.problem)).toEqual([
      null,
      null,
      null,
      "inactive",
      null,
      null,
      null,
    ]);
  });

  it("refuses retired ones and writes to whoever may not edit masters", async () => {
    writeMockRole("employee");
    expect(await errorOf(listBoqTemplates({ includeRetired: true }))).toMatchObject({
      status: 403,
    });
    expect(await errorOf(getBoqTemplate(seeded(2)))).toMatchObject({ status: 404 });
    const template = mockDb.boqTemplates[0];
    if (template === undefined) throw new Error("No template");
    expect(
      await errorOf(setBoqTemplateRetired({ id: template.id, retired: true, idempotencyKey: "r" })),
    ).toMatchObject({ status: 403 });
  });

  it("creates, then refuses a taken name, a wrong-block product and a typed row with a quantity", async () => {
    const source = await getBoqTemplate(seeded(1));
    const created = await createBoqTemplate({
      body: { ...bodyOf(source), name: "Mini sprinkler 8 × 8 m", state_territory_id: null },
      idempotencyKey: "c-1",
    });
    expect(created).toMatchObject({ version: 1, active: true, state: null });

    const taken = await errorOf(
      createBoqTemplate({
        body: { ...bodyOf(source), name: "drip 12 mm online (OLD)" },
        idempotencyKey: "c-2",
      }),
    );
    expect(taken).toMatchObject({ status: 409, code: "name_taken" });
    expect(taken.fields.name).toMatch(/may be retired/);

    const [head] = source.rows;
    if (head === undefined) throw new Error("No head row");
    const wrong = await errorOf(
      createBoqTemplate({
        body: {
          ...bodyOf(source),
          name: "Wrong block",
          rows: [
            { block: "field", product_id: head.product.id, qty_kind: "fixed", qty: "1" },
            { block: "field", product_id: head.product.id, qty_kind: "typed", qty: "2" },
          ],
        },
        idempotencyKey: "c-3",
      }),
    );
    expect(wrong.status).toBe(422);
    expect(Object.keys(wrong.fields).sort()).toEqual([
      "rows[0].product_id",
      "rows[1].product_id",
      "rows[1].qty",
    ]);
  });

  it("replaces with the version read, and refuses a stale one or a retired template", async () => {
    const template = await getBoqTemplate(seeded(1));
    const saved = await replaceBoqTemplate({
      id: template.id,
      body: { ...bodyOf(template), notes: "Checked", version: template.version },
      idempotencyKey: "p-1",
    });
    expect(saved).toMatchObject({ notes: "Checked", version: template.version + 1 });
    const stale = await errorOf(
      replaceBoqTemplate({
        id: template.id,
        body: { ...bodyOf(template), version: template.version },
        idempotencyKey: "p-2",
      }),
    );
    expect(stale.code).toBe("stale_version");

    const retired = await setBoqTemplateRetired({
      id: template.id,
      retired: true,
      idempotencyKey: "r-1",
    });
    expect(retired.active).toBe(false);
    const locked = await errorOf(
      replaceBoqTemplate({
        id: template.id,
        body: { ...bodyOf(retired), version: retired.version },
        idempotencyKey: "p-3",
      }),
    );
    expect(locked.code).toBe("template_retired");
    const restored = await setBoqTemplateRetired({
      id: template.id,
      retired: false,
      idempotencyKey: "r-2",
    });
    expect(restored.active).toBe(true);
  });
});

describe("[SUBS-021] Fill a BOQ template", () => {
  beforeEach(reset);
  afterEach(reset);

  it("fills head lines once and field lines in every crop, per-Ha rounded up to the unit", async () => {
    const result = await fillBoqTemplate({
      id: seeded(0),
      body: {
        crops: [{ area: "1.610" }, { area: "1.220" }],
        group_total_area: "3.5",
        place_of_supply_territory_id: aDistrict(),
        scheme: "GGRC",
        as_of: null,
        chosen_price_list_id: null,
      },
    });
    // The retired ball valve is left out, with its reason.
    expect(result.headLines.map((line) => line.qty)).toEqual(["1", "1", "7"]);
    expect(result.crops).toHaveLength(2);
    expect(result.crops[0]?.lines.map((line) => line.qty)).toEqual(["96.60", "13417.74", null]);
    expect(result.crops[1]?.lines.map((line) => line.qty)).toEqual(["73.20", "10167.48", null]);
    expect(result.warnings.find((warning) => warning.code === "row_skipped")).toMatchObject({
      reason: "inactive",
    });
    // Rates come with four decimals; a product the list doesn't price stays null.
    expect(result.headLines[0]?.rate).toMatch(/^\d+\.\d{4}$/);
    expect(
      result.warnings
        .filter((warning) => warning.code === "no_rate")
        .map((warning) => warning.path),
    ).toContain("head_lines[2].rate");
  });

  it("refuses too many crops for a template, and a retired template", async () => {
    const tooMany = await errorOf(
      fillBoqTemplate({
        id: seeded(0),
        body: {
          crops: Array.from({ length: 11 }, () => ({ area: "1" })),
          group_total_area: null,
          place_of_supply_territory_id: gujarat(),
          scheme: null,
          as_of: null,
          chosen_price_list_id: null,
        },
      }),
    );
    expect(tooMany.fields.crops).toMatch(/at most 10/);
    const retired = await errorOf(
      fillBoqTemplate({
        id: seeded(2),
        body: {
          crops: [{ area: "1" }],
          group_total_area: null,
          place_of_supply_territory_id: gujarat(),
          scheme: null,
          as_of: null,
          chosen_price_list_id: null,
        },
      }),
    );
    expect(retired.code).toBe("template_retired");
  });

  it("warns on a template for another state, and a group area below the crops is refused", async () => {
    const other = mockStateTerritoryId("UP");
    if (other === null) throw new Error("No second state");
    const result = await fillBoqTemplate({
      id: seeded(1),
      body: {
        crops: [{ area: "1" }],
        group_total_area: null,
        place_of_supply_territory_id: other,
        scheme: null,
        as_of: null,
        chosen_price_list_id: null,
      },
    });
    expect(result.warnings.map((warning) => warning.code)).toEqual(
      expect.arrayContaining(["no_scheme", "template_other_state"]),
    );
    const low = await errorOf(
      fillBoqTemplate({
        id: seeded(1),
        body: {
          crops: [{ area: "2" }],
          group_total_area: "1",
          place_of_supply_territory_id: gujarat(),
          scheme: null,
          as_of: null,
          chosen_price_list_id: null,
        },
      }),
    );
    expect(Object.keys(low.fields)).toEqual(["group_total_area"]);
  });
});
