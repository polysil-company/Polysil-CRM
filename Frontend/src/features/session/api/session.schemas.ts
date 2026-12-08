import { z } from "zod";

/**
 * AUTH-002 · GET /auth/me — who the signed-in user is and what to render for them.
 * Contract: backend/api/schemas/auth.py (MeResponse), backend/docs/api/auth.md.
 *
 * Optional fields are read leniently (missing or null) and normalised to null, so
 * an additive backend change never breaks the shell. Unknown modules and actions
 * are kept: the UI simply has no screen for them yet.
 */

const refSchema = z.object({ id: z.string().min(1), name: z.string().min(1) });

const modulePermissionSchema = z.object({
  module: z.string().min(1),
  actions: z.array(z.string()),
  scope: z.string().nullish(),
});

export const meResponseSchema = z
  .object({
    data: z.object({
      id: z.string().min(1),
      /**
       * SITE-003 · Empty for a farmer who signed in on the website and hasn't given a name yet
       * (BE-050): the gate still opens, and the website asks for it.
       */
      full_name: z.string(),
      user_type: z.enum(["staff", "partner_user", "consumer"]),
      role: z.object({ code: z.string().min(1), name: z.string().min(1) }).nullish(),
      /** Staff only. Never set together with `partner`. */
      org_unit: refSchema.nullish(),
      /** Portal users only. The name stays null until the channel module lands. */
      partner: z.object({ id: z.string().min(1), name: z.string().nullish() }).nullish(),
      permissions: z.array(modulePermissionSchema).optional(),
      /**
       * AUTH-007 · A temporary password set by an administrator is in force: until it is
       * changed, every call but this one and `POST /auth/password` answers 403
       * `password_change_required`.
       */
      must_change_password: z.boolean().nullish(),
      /** AUTH-002 · Admin switches that change the screens (FS-070, BE-030). */
      features: z.object({ tasks_for_dealers: z.boolean().nullish() }).nullish(),
      /** AUTH-008 · Your two email switches (FS-078); a backend before 082 sends neither. */
      email_preferences: z.object({ notices: z.boolean(), morning_summary: z.boolean() }).nullish(),
      /** False while the CRM sends no email, or you have no usable address: hide the switches. */
      email_available: z.boolean().nullish(),
    }),
  })
  .transform(({ data }) => ({
    user: { id: data.id, name: data.full_name.trim() },
    userType: data.user_type,
    role: data.role ?? null,
    orgUnit: data.org_unit ?? null,
    partner: data.partner ? { id: data.partner.id, name: data.partner.name ?? null } : null,
    permissions: (data.permissions ?? []).map((permission) => ({
      module: permission.module,
      actions: permission.actions,
      scope: permission.scope ?? null,
    })),
    mustChangePassword: data.must_change_password === true,
    features: {
      /** TASK-009 · Partner users get the Tasks screens only while this is on. */
      tasksForDealers: data.features?.tasks_for_dealers === true,
    },
    email: {
      available: data.email_available === true,
      notices: data.email_preferences?.notices ?? true,
      morningSummary: data.email_preferences?.morning_summary ?? true,
    },
  }));

/** The backend's JSON, as the mock backend must produce it. */
export type MeResponse = z.input<typeof meResponseSchema>;

/** The signed-in user, as screens read it. */
export type Session = z.output<typeof meResponseSchema>;
