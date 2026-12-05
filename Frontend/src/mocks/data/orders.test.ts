import { describe, expect, it } from "vitest";

import { seedThresholds } from "./approvals";
import { chainFor } from "./orders";

const THRESHOLDS = seedThresholds(null);

describe("[SO-004] The mock's approval chain (FS-094)", () => {
  it("sends a sales order to Accounts first, then its managers by value, then Dispatch", () => {
    expect(chainFor("80000.00", THRESHOLDS, null)).toEqual([
      "account_manager",
      "district_manager",
      "dispatch_manager",
    ]);
    expect(chainFor("1000000.00", THRESHOLDS, null)).toEqual([
      "account_manager",
      "district_manager",
      "state_manager",
      "regional_manager",
      "dispatch_manager",
    ]);
  });

  it("adds the MD / CEO only above the Regional Manager's limit", () => {
    expect(chainFor("2500000.00", THRESHOLDS, null)).not.toContain("md_ceo");
    expect(chainFor("2500000.01", THRESHOLDS, null)).toEqual([
      "account_manager",
      "district_manager",
      "state_manager",
      "regional_manager",
      "md_ceo",
      "dispatch_manager",
    ]);
  });

  it("keeps an industrial order's own order: its managers, then Accounts, then Dispatch", () => {
    expect(chainFor("3000000.00", THRESHOLDS, null, "industrial")).toEqual([
      "state_manager",
      "regional_manager",
      "md_ceo",
      "account_manager",
      "dispatch_manager",
    ]);
  });
});
