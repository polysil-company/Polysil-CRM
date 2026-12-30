import { describe, expect, it } from "vitest";

import { LEAD_STAGES } from "@/features/leads/api/leads.schemas";

import { STAGE_TONES, sourceTone, systemTone, targetStanding } from "./chart-tones";

describe("[RPT-001] dashboard colours by meaning", () => {
  it("says how a month stands against its target", () => {
    expect(targetStanding(120, 100, false)).toBe("met");
    expect(targetStanding(100, 100, true)).toBe("met");
    expect(targetStanding(80, 100, false)).toBe("close");
    expect(targetStanding(75, 100, false)).toBe("close");
    expect(targetStanding(74, 100, false)).toBe("behind");
    expect(targetStanding(0, 0, false)).toBe("no_target");
  });

  it("never calls the running month behind", () => {
    expect(targetStanding(10, 100, true)).toBe("in_progress");
  });

  it("keeps the known systems' colours and gives a new one a stable colour", () => {
    expect(systemTone("drip")).toBe("teal");
    expect(systemTone("sprinkler")).toBe("blue");
    expect(systemTone("rain_gun")).toBe(systemTone("rain_gun"));
  });

  it("gives neighbouring sources different colours", () => {
    expect(sourceTone(0)).not.toBe(sourceTone(1));
    expect(sourceTone(8)).toBe(sourceTone(0));
  });

  it("colours every pipeline stage, with won and lost in their status colours", () => {
    for (const stage of LEAD_STAGES) expect(STAGE_TONES[stage]).toBeDefined();
    expect(STAGE_TONES.won).toBe("success");
    expect(STAGE_TONES.lost).toBe("danger");
  });
});
