import type * as React from "react";

import { Badge } from "@/components/ui/badge";
import type { ReportData } from "@/features/reports/api/reports.schemas";
import { formatNumber } from "@/lib/format";

/**
 * RPT-007 · Who a row of the visits and km report is (FS-106): name, role and office, whether
 * the account is still active, and the days the phone reported a fake location.
 */
export function VisitsKmPerson({
  row,
}: {
  row: Pick<ReportData<"visits-km">["rows"][number], "user" | "role" | "office" | "daysWithMock">;
}): React.JSX.Element {
  const detail = [row.role, row.office].filter((part) => part !== null).join(" · ");
  return (
    <span className="flex flex-col items-start gap-1">
      <span>{row.user.name}</span>
      {detail === "" ? null : (
        <span className="text-xs font-normal text-muted-foreground">{detail}</span>
      )}
      {row.user.active === false ? (
        <Badge variant="neutral" size="sm">
          Deactivated
        </Badge>
      ) : null}
      {row.daysWithMock > 0 ? (
        <Badge variant="danger" size="sm">
          Fake location on {formatNumber(row.daysWithMock)}{" "}
          {row.daysWithMock === 1 ? "day" : "days"}
        </Badge>
      ) : null}
    </span>
  );
}
