import { z } from "zod";

import { cursorPageSchema, type CursorPage, type PageMetaWire } from "@/lib/api/pagination";

/**
 * CHNL-001…004 · Channel partners: distributors, their dealers and the dealers' sub-dealers
 * (`backend/docs/api/partners.md`). Every key is always present; null means "not set".
 * `credit_limit` and `payment_terms_days` are null unless the reader may edit partners.
 */

const id = z.string().min(1);

/** The order a partner sits in: a dealer under a distributor, a sub-dealer under a dealer. */
export const PARTNER_TYPES = ["distributor", "dealer", "sub_dealer"] as const;
export type PartnerType = (typeof PARTNER_TYPES)[number];
const partnerTypeSchema = z.enum(PARTNER_TYPES);

/**
 * CHNL-012 · Someone on staff who looks after the partner (FS-109, BE-040). `is_active` is false
 * once they have left: the link stays until someone removes it, and the screen greys them.
 */
const partnerEmployeeWireSchema = z.object({
  id,
  full_name: z.string(),
  is_active: z.boolean(),
});

/** CHNL-012 · The backend takes at most this many on one partner. */
export const PARTNER_EMPLOYEES_MAX = 10;

const partnerWireSchema = z.object({
  id,
  code: z.string(),
  name: z.string(),
  partner_type: partnerTypeSchema,
  /** Always the partner type (ADR-030). */
  price_tier: z.string(),
  parent: z.object({ id, name: z.string(), partner_type: z.string() }).nullable(),
  territory: z.object({ id, name: z.string(), level: z.string() }).nullable(),
  contact_name: z.string().nullable(),
  /** 91XXXXXXXXXX, no plus. */
  mobile: z.string().nullable(),
  email: z.string().nullable(),
  address: z.string().nullable(),
  gstin: z.string().nullable(),
  pan: z.string().nullable(),
  is_gst_registered: z.boolean(),
  /** Rupees, a decimal string. Stored, not enforced (H12). */
  credit_limit: z.string().nullable(),
  payment_terms_days: z.number().int().nullable(),
  is_active: z.boolean(),
  /** Active partner users anchored here. */
  users: z.number().int().nonnegative(),
  /**
   * CHNL-012 · Who looks after the partner, by name; send it back whole as `employee_ids`.
   * Absent from a backend before #293, read as nobody.
   */
  employees: z.array(partnerEmployeeWireSchema).default([]),
  /** FS-110 · The caller is one of its active employees: they may edit its contact fields. */
  you_look_after: z.boolean().default(false),
  created_at: z.string().min(1),
});

export type PartnerWire = z.input<typeof partnerWireSchema>;

/** A partner, as screens read it. */
export interface Partner {
  readonly id: string;
  readonly code: string;
  readonly name: string;
  readonly type: PartnerType;
  readonly parent: { readonly id: string; readonly name: string; readonly type: string } | null;
  readonly territory: { readonly id: string; readonly name: string; readonly level: string } | null;
  readonly contactName: string | null;
  readonly mobile: string | null;
  readonly email: string | null;
  readonly address: string | null;
  readonly gstin: string | null;
  readonly pan: string | null;
  readonly gstRegistered: boolean;
  readonly creditLimit: string | null;
  readonly paymentTermsDays: number | null;
  readonly active: boolean;
  readonly users: number;
  readonly employees: readonly PartnerEmployee[];
  /**
   * FS-110 · The signed-in staff member is one of its active employees. They reach its leads,
   * quotations and orders from any area, and may edit its contact fields without partner edit.
   */
  readonly youLookAfter: boolean;
  readonly createdAt: string;
}

/** CHNL-012 · Someone who looks after a partner; `active` false once they have left. */
export interface PartnerEmployee {
  readonly id: string;
  readonly name: string;
  readonly active: boolean;
}

function toPartner(wire: z.output<typeof partnerWireSchema>): Partner {
  return {
    id: wire.id,
    code: wire.code,
    name: wire.name,
    type: wire.partner_type,
    parent:
      wire.parent === null
        ? null
        : { id: wire.parent.id, name: wire.parent.name, type: wire.parent.partner_type },
    territory: wire.territory,
    contactName: wire.contact_name,
    mobile: wire.mobile,
    email: wire.email,
    address: wire.address,
    gstin: wire.gstin,
    pan: wire.pan,
    gstRegistered: wire.is_gst_registered,
    creditLimit: wire.credit_limit,
    paymentTermsDays: wire.payment_terms_days,
    active: wire.is_active,
    users: wire.users,
    employees: wire.employees.map((employee) => ({
      id: employee.id,
      name: employee.full_name.trim() || "Unknown",
      active: employee.is_active,
    })),
    youLookAfter: wire.you_look_after,
    createdAt: wire.created_at,
  };
}

export const partnerPageSchema = cursorPageSchema(partnerWireSchema.transform(toPartner));
export type PartnerPage = CursorPage<Partner>;
export interface PartnerPageWire {
  readonly data: PartnerWire[];
  readonly meta: PageMetaWire;
}

export const partnerSchema = z
  .object({ data: partnerWireSchema })
  .transform(({ data }) => toPartner(data));

/** Close and reopen answer the partner and how many of its people are inactive. */
export const partnerStateSchema = z
  .object({
    data: partnerWireSchema.extend({
      /** Partner users anchored here who are inactive. Reopening restores none of them. */
      users_inactive: z.number().int().nonnegative(),
    }),
  })
  .transform(({ data }) => ({ partner: toPartner(data), usersInactive: data.users_inactive }));

export type PartnerStateChange = z.output<typeof partnerStateSchema>;

/** GET /partners and /partners/export filters, as the URL keeps them. */
export interface PartnerListParams {
  readonly q: string;
  readonly type: PartnerType | null;
  /** Children of this partner. */
  readonly parentId: string | null;
  /** null for every partner, open or closed. */
  readonly active: boolean | null;
  /** CHNL-012 · The partners this staff user looks after ("My dealers" with your own id). */
  readonly employeeId?: string | null;
  readonly cursor: string | null;
}

/** POST /partners */
export interface CreatePartnerRequest {
  /** The partner one type up; null for a distributor. */
  readonly parent_id: string | null;
  readonly partner_type: PartnerType;
  readonly code: string;
  readonly name: string;
  readonly territory_id: string;
  readonly contact_name: string | null;
  readonly mobile: string | null;
  readonly email: string | null;
  readonly address: string | null;
  readonly gstin: string | null;
  readonly pan: string | null;
  readonly is_gst_registered: boolean;
  /** Staff only. Rupees. */
  readonly credit_limit: string | null;
  /** Staff only. */
  readonly payment_terms_days: number | null;
  /** CHNL-012 · Staff only: who looks after it, the whole list. Left out by a partner's login. */
  readonly employee_ids?: readonly string[];
}

/** PATCH /partners/{id}: only what changes. The type and the parent never change. */
export interface PatchPartnerRequest {
  /** BE-064 · Staff only; unique. Every record of the partner shows the new code. */
  readonly code?: string;
  readonly name?: string;
  readonly contact_name?: string | null;
  readonly mobile?: string | null;
  readonly email?: string | null;
  readonly address?: string | null;
  readonly gstin?: string | null;
  readonly pan?: string | null;
  readonly is_gst_registered?: boolean;
  readonly territory_id?: string;
  readonly credit_limit?: string | null;
  readonly payment_terms_days?: number | null;
  /** CHNL-012 · The whole list; [] removes everyone, left out keeps it. Staff only. */
  readonly employee_ids?: readonly string[];
}

/**
 * CHNL-006 · GET /gstin/{gstin} (FS-053): what a GSTIN says about itself, and the names the GST
 * record gives once the backend has a data provider (`lookup: found`). Until then it answers
 * `unavailable` and the names are typed by hand (GAP-292).
 */
export const gstinLookupSchema = z
  .object({
    data: z.object({
      gstin: z.string().min(1),
      valid: z.boolean(),
      /** Why it is not valid. */
      reason: z.string().nullable(),
      state_code: z.string().nullable(),
      pan: z.string().nullable(),
      lookup: z.enum(["found", "not_found", "unavailable"]),
      legal_name: z.string().nullish(),
      trade_name: z.string().nullish(),
      address: z.string().nullish(),
      status: z.string().nullish(),
    }),
  })
  .transform(({ data }) => ({
    gstin: data.gstin,
    valid: data.valid,
    reason: data.reason,
    pan: data.pan,
    lookup: data.lookup,
    legalName: data.legal_name?.trim() || null,
    tradeName: data.trade_name?.trim() || null,
    address: data.address?.trim() || null,
    status: data.status?.trim() || null,
  }));

export type GstinLookupWire = z.input<typeof gstinLookupSchema>;
export type GstinLookup = z.output<typeof gstinLookupSchema>;
