import { describe, expect, it } from "vitest";

import { meResponseSchema } from "./session.schemas";

describe("[AUTH-002] GET /auth/me contract", () => {
  it("turns the backend's response into the session screens read", () => {
    const session = meResponseSchema.parse({
      data: {
        id: "0b7c",
        full_name: "Asha Mehta",
        user_type: "staff",
        role: { code: "district_manager", name: "District Manager" },
        org_unit: { id: "ou-1", name: "Vadodara District" },
        partner: null,
        permissions: [{ module: "leads", actions: ["view", "create"], scope: "org_subtree" }],
      },
    });

    expect(session).toEqual({
      user: { id: "0b7c", name: "Asha Mehta" },
      userType: "staff",
      role: { code: "district_manager", name: "District Manager" },
      orgUnit: { id: "ou-1", name: "Vadodara District" },
      partner: null,
      permissions: [{ module: "leads", actions: ["view", "create"], scope: "org_subtree" }],
      mustChangePassword: false,
      features: { tasksForDealers: false },
      // AUTH-008 · a backend before 082 sends no email fields: unavailable, both switches on
      email: { available: false, notices: true, morningSummary: true },
    });
  });

  it("treats missing optional fields as empty", () => {
    const session = meResponseSchema.parse({
      data: {
        id: "c-9",
        full_name: "Kiran Patel",
        user_type: "consumer",
        partner: { id: "prt-1" },
        permissions: [{ module: "schemes", actions: ["view"] }],
      },
    });

    expect(session.role).toBeNull();
    expect(session.orgUnit).toBeNull();
    expect(session.partner).toEqual({ id: "prt-1", name: null });
    expect(session.permissions).toEqual([{ module: "schemes", actions: ["view"], scope: null }]);
    expect(session.mustChangePassword).toBe(false);
  });

  it("[AUTH-007] reads a temporary password in force", () => {
    const session = meResponseSchema.parse({
      data: {
        id: "u-1",
        full_name: "Asha Patel",
        user_type: "staff",
        must_change_password: true,
      },
    });
    expect(session.mustChangePassword).toBe(true);
  });

  it("rejects a response without the envelope or with an unknown user type", () => {
    expect(
      meResponseSchema.safeParse({ id: "1", full_name: "A", user_type: "staff" }).success,
    ).toBe(false);
    expect(
      meResponseSchema.safeParse({ data: { id: "1", full_name: "A", user_type: "guest" } }).success,
    ).toBe(false);
  });
});

describe("[AUTH-002] The admin's switches on /auth/me (BE-030)", () => {
  it("reads tasks for dealers, and takes a missing switch as off", () => {
    const base = {
      id: "usr-9",
      full_name: "Bhavesh Shah",
      user_type: "partner_user" as const,
    };
    expect(
      meResponseSchema.parse({ data: { ...base, features: { tasks_for_dealers: true } } }).features,
    ).toEqual({ tasksForDealers: true });
    expect(meResponseSchema.parse({ data: base }).features).toEqual({ tasksForDealers: false });
  });
});

describe("[SITE-003] A farmer new to the website, before they give a name (BE-050)", () => {
  it("reads an empty name, so the gate still opens", () => {
    const base = { id: "cus-1", user_type: "consumer" as const };
    expect(meResponseSchema.parse({ data: { ...base, full_name: "" } }).user.name).toBe("");
    expect(meResponseSchema.parse({ data: { ...base, full_name: "  Hitesh " } }).user.name).toBe(
      "Hitesh",
    );
  });
});
