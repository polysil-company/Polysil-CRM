import type { HttpHandler } from "msw";

import { appUpdateHandlers } from "./app-update";
import { approvalHandlers } from "./approvals";
import { assistantHandlers } from "./assistant";
import { authHandlers } from "./auth";
import { campaignHandlers } from "./campaigns";
import { commissionHandlers } from "./commission";
import { complaintHandlers } from "./complaints";
import { customerHandlers } from "./customers";
import { dashboardHandlers } from "./dashboard";
import { dealerApplicationHandlers } from "./dealer-applications";
import { documentHandlers } from "./documents";
import { holidayHandlers } from "./holidays";
import { importHandlers } from "./imports";
import { leadCaptureHandlers } from "./lead-capture";
import { leadHandlers } from "./leads";
import { listExportHandlers } from "./list-exports";
import { lookupHandlers } from "./lookups";
import { marketingHandlers } from "./marketing";
import { messageHandlers } from "./messages";
import { notificationHandlers } from "./notifications";
import { orderHandlers } from "./orders";
import { orgChartHandlers } from "./org-chart";
import { partnerStockHandlers } from "./partner-stock";
import { partnerHandlers } from "./partners";
import { paymentHandlers } from "./payments";
import { policyHandlers } from "./policy";
import { consumerFenceHandlers, portalHandlers } from "./portal";
import { productHandlers } from "./products";
import { quotationHandlers } from "./quotations";
import { ratingHandlers } from "./ratings";
import { reportHandlers } from "./reports";
import { orderPointsHandlers, rewardHandlers } from "./rewards";
import { schemeHandlers } from "./schemes";
import { sellerGstinHandlers } from "./seller-gstins";
import { settingsHandlers } from "./settings";
import { stockHandlers } from "./stock";
import { subsidyHandlers } from "./subsidy";
import { subsidyApplicationHandlers } from "./subsidy-applications";
import { subsidyMasterHandlers } from "./subsidy-masters";
import { subsidyReportHandlers } from "./subsidy-reports";
import { subsidySchemeHandlers } from "./subsidy-schemes";
import { targetHandlers } from "./targets";
import { taskHandlers } from "./tasks";
import { territoryHandlers } from "./territories";
import { trackingHandlers } from "./tracking";
import { userHandlers } from "./users";
import { visitHandlers } from "./visits";
import { warrantyHandlers } from "./warranty";
import { websiteHandlers } from "./website";

/**
 * What the backend does not serve yet, so it stays mocked even against a real API
 * (NEXT_PUBLIC_API_MOCKING=partial). A module built before its endpoints exist goes here;
 * remove it the moment its screens are connected. CHNL-009 … CHNL-011, a partner's own stock and
 * invoices, wait on BE-046 (their invoice files go to the real documents API, which takes them
 * once BE-046 adds the `partner_invoice` record type). The Android app's update check (APP-017)
 * waits on BE-048. The website (SITE-001 … SITE-012) waits on BE-049 … BE-051.
 */
export const unbuiltHandlers: readonly HttpHandler[] = [
  ...partnerStockHandlers,
  ...appUpdateHandlers,
  ...websiteHandlers,
];

/**
 * Every mock endpoint: the full mock backend (NEXT_PUBLIC_API_MOCKING=enabled) and the
 * unit tests. A new API integration adds its handlers here first. Everything here is served
 * by the backend, so in partial mode it goes to the real API.
 */
export const handlers: readonly HttpHandler[] = [
  ...consumerFenceHandlers,
  ...listExportHandlers,
  ...authHandlers,
  ...portalHandlers,
  ...approvalHandlers,
  ...leadHandlers,
  ...leadCaptureHandlers,
  ...lookupHandlers,
  ...quotationHandlers,
  ...productHandlers,
  ...importHandlers,
  ...documentHandlers,
  ...orderHandlers,
  ...dashboardHandlers,
  ...reportHandlers,
  ...notificationHandlers,
  ...messageHandlers,
  ...taskHandlers,
  ...targetHandlers,
  ...complaintHandlers,
  ...orgChartHandlers,
  ...userHandlers,
  ...partnerHandlers,
  ...dealerApplicationHandlers,
  ...territoryHandlers,
  ...settingsHandlers,
  ...paymentHandlers,
  ...commissionHandlers,
  ...rewardHandlers,
  ...orderPointsHandlers,
  ...marketingHandlers,
  ...campaignHandlers,
  ...stockHandlers,
  ...customerHandlers,
  ...ratingHandlers,
  ...trackingHandlers,
  ...visitHandlers,
  ...policyHandlers,
  ...warrantyHandlers,
  ...holidayHandlers,
  ...assistantHandlers,
  ...sellerGstinHandlers,
  ...schemeHandlers,
  ...subsidyHandlers,
  ...subsidyApplicationHandlers,
  ...subsidyReportHandlers,
  ...subsidyMasterHandlers,
  ...subsidySchemeHandlers,
  ...unbuiltHandlers,
];
