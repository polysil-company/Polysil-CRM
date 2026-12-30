"use client";

import { Add01Icon, Delete02Icon, Settings02Icon } from "@hugeicons/core-free-icons";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/patterns/empty-state";
import { QueryView } from "@/components/patterns/query-view";
import { RelativeDate } from "@/components/patterns/relative-date";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { territoryListQueryOptions } from "@/features/masters/api/masters.queries";
import { GST_SLABS } from "@/features/products/api/products.schemas";
import { formatRate } from "@/features/quotations/lib/quotation-labels";
import { useCan } from "@/features/session/hooks/use-session";
import { usePatchSettings } from "@/features/settings/api/settings.mutations";
import { settingsQueryOptions } from "@/features/settings/api/settings.queries";
import type {
  Setting,
  SettingsPatchRequest,
  StateAmount,
} from "@/features/settings/api/settings.schemas";
import { roleListQueryOptions } from "@/features/users/api/users.queries";
import { useAsyncAction } from "@/hooks/use-async-action";
import { toUserFacingError } from "@/lib/api/error-messages";
import { readFieldErrors } from "@/lib/api/errors";
import { formatInr, formatNumber } from "@/lib/format";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/settings/components/company-settings.tsx",
  dataId: "ADMN-007",
});

/**
 * Each setting the backend seeds today (`app_setting`, migrations 041 to 078): its title, the
 * section it sits in, its choices in words, and a note where the handover asks for one. A key
 * not listed here still renders from its kind, titled from its own name, under "Other".
 */
interface SettingCopy {
  title: string;
  section: SectionId;
  choices?: Readonly<Record<string, string>>;
  note?: string;
  /** Role codes kept in the order they were picked: an approval chain. */
  ordered?: boolean;
}

const SECTIONS = [
  { id: "orders", title: "Orders" },
  { id: "complaints", title: "Complaints" },
  { id: "dealers", title: "Dealers" },
  { id: "applications", title: "Dealer and distributor applications" },
  { id: "customers", title: "Customers" },
  { id: "other", title: "Other" },
] as const;

type SectionId = (typeof SECTIONS)[number]["id"];

const OFF_ON: Readonly<Record<string, string>> = { off: "Off", on: "On" };

/** FS-071 · The extra fields an application can be made to need before it is submitted. */
const APPLICATION_FIELDS: Readonly<Record<string, string>> = {
  email: "Email",
  godown_address: "Godown address",
  telephone: "Telephone",
  established_on: "Established on",
  bank_name: "Bank name",
  bank_branch: "Bank branch",
  bank_address: "Bank address",
  working_capital: "Working capital",
  vehicles: "Vehicles",
  office_area: "Office area",
  godown_area: "Godown area",
  manpower: "Manpower",
  previous_installations: "Previous installations",
  staff_counts: "Sales executives and technicians",
  appointment_place: "Place of appointment",
  shop_photo: "Shop photo",
  shop_licence: "Shop licence",
};

const COPY: Readonly<Record<string, SettingCopy>> = {
  order_amend_reapproval: {
    title: "Re-approving an amended order",
    section: "orders",
    choices: { always: "Always", value_rises: "Only when its value rises" },
  },
  sale_counted_at: {
    title: "When an order counts as a sale",
    section: "orders",
    choices: {
      submission: "When it's submitted",
      approval: "When it's approved",
      dispatch: "When its last line ships",
      payment: "When it's paid in full",
    },
    note: "Changing this recalculates reports and targets for every month.",
  },
  dealer_credit_check: {
    title: "A dealer's credit limit",
    section: "orders",
    choices: { off: "Ignore it", warn: "Warn the approvers", block: "Refuse the order" },
  },
  replacement_approval_roles: {
    title: "Who approves a replacement order",
    section: "orders",
    ordered: true,
  },
  export_tax_treatment: {
    title: "Tax on an export",
    section: "orders",
    choices: { lut: "Zero-rated under a LUT", igst: "IGST at each line's rate" },
  },
  sample_pricing: {
    title: "Pricing a sample order",
    section: "orders",
    choices: { free: "Free", charged: "Priced like a commercial order" },
  },
  sample_max_value: { title: "The largest sample order, in rupees", section: "orders" },
  gst_slab_choices: {
    title: "GST slabs an item or a charge can be set to",
    section: "orders",
    note: "Commercial and industrial quotations and orders. Each item still offers its own HSN slab.",
  },
  complaint_reopen_days: { title: "Days to reopen a complaint", section: "complaints" },
  complaint_reopen_roles: { title: "Who may reopen a complaint", section: "complaints" },
  complaint_reopen_clock: {
    title: "A reopened complaint's clock",
    section: "complaints",
    choices: { restart: "Starts again", continue: "Carries on" },
  },
  complaint_reopen_max: { title: "Times a complaint can be reopened", section: "complaints" },
  complaint_escalation: {
    title: "A complaint that misses its target",
    section: "complaints",
    choices: { off: "Do nothing", bell: "Ring the bell" },
  },
  tasks_for_dealers: { title: "Tasks for dealers", section: "dealers", choices: OFF_ON },
  dealer_rating_window_days: { title: "Days a dealer's rating counts", section: "dealers" },
  dealer_rating_payment_days: {
    title: "Dealer rating: days to full payment",
    section: "dealers",
  },
  dealer_rating_order_value: {
    title: "Dealer rating: rupees ordered",
    section: "dealers",
  },
  consumer_portal: {
    title: "The farmers' portal",
    section: "customers",
    choices: OFF_ON,
    note: "On, every customer's number can be sent a WhatsApp sign-in code, and each code is paid for. Off signs every farmer out.",
  },
  portal_otp_hourly_cap: {
    title: "Sign-in codes to customers in an hour",
    section: "customers",
  },
  // ADMN-011 · FS-102: a deposit per state, and the amount for any state not listed.
  dealer_deposit_amount: {
    title: "A new dealer's deposit, any other state, in rupees",
    section: "applications",
  },
  dealer_deposit_by_state: { title: "A new dealer's deposit, by state", section: "applications" },
  distributor_deposit_amount: {
    title: "A new distributor's deposit, any other state, in rupees",
    section: "applications",
  },
  distributor_deposit_by_state: {
    title: "A new distributor's deposit, by state",
    section: "applications",
  },
  deposit_relaxation_roles: { title: "Who may lower or waive a deposit", section: "applications" },
  dealer_application_deciders: {
    title: "Who decides a dealer application",
    section: "applications",
  },
  distributor_application_deciders: {
    title: "Who decides a distributor application",
    section: "applications",
  },
  dealer_application_required: {
    title: "What a dealer application must have",
    section: "applications",
    choices: APPLICATION_FIELDS,
  },
  distributor_application_required: {
    title: "What a distributor application must have",
    section: "applications",
    choices: APPLICATION_FIELDS,
  },
};

function humanize(code: string): string {
  const text = code.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function settingTitle(key: string): string {
  return COPY[key]?.title ?? humanize(key);
}

function choiceLabel(key: string, value: string): string {
  return COPY[key]?.choices?.[value] ?? humanize(value);
}

function sectionOf(key: string): SectionId {
  return COPY[key]?.section ?? "other";
}

/** What a setting's editor holds: text for numbers, so a half-typed one isn't lost. */
type Draft = Readonly<Record<string, string | readonly string[]>>;

function draftOf(setting: Setting): string | readonly string[] {
  switch (setting.kind) {
    case "choice":
      return setting.value;
    case "int":
      return String(setting.value);
    case "roles":
      return setting.value;
    case "bands":
      return setting.value.map(String);
    case "slabs":
      return setting.value;
    case "set":
      return setting.value;
    case "staff_roles":
      return setting.value;
    case "state_amounts":
      return setting.value.map((row) => rowText(row.code, String(row.amount)));
    case "unknown":
      return setting.value;
  }
}

/**
 * ADMN-011 · A `state_amounts` row in the draft: "GJ:50000". The draft keeps strings, so a
 * half-typed amount isn't lost; a code never holds a colon.
 */
function rowText(code: string, amount: string): string {
  return `${code}:${amount}`;
}

function rowOf(text: string): { code: string; amount: string } {
  const at = text.indexOf(":");
  return at < 0
    ? { code: text, amount: "" }
    : { code: text.slice(0, at), amount: text.slice(at + 1) };
}

function same(left: string | readonly string[], right: string | readonly string[]): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

/** Why a drafted value won't do, before the backend checks it again; null when it reads right. */
function problemOf(setting: Setting, draft: string | readonly string[]): string | null {
  if (setting.kind === "int") {
    const text = typeof draft === "string" ? draft.trim() : "";
    if (!/^\d+$/.test(text)) return "Enter a whole number.";
    const value = Number(text);
    if (setting.min !== null && value < setting.min) {
      return `At least ${formatNumber(setting.min)}.`;
    }
    if (setting.max !== null && value > setting.max) {
      return `At most ${formatNumber(setting.max)}.`;
    }
    return null;
  }
  if (setting.kind === "bands") {
    const values = Array.isArray(draft) ? draft.map((item) => item.trim()) : [];
    if (values.length !== 4 || values.some((item) => !/^\d+$/.test(item))) {
      return "Four whole numbers.";
    }
    const numbers = values.map(Number);
    if (numbers.some((value, index) => index > 0 && value <= (numbers[index - 1] ?? -1))) {
      return "Each one more than the one before.";
    }
  }
  if (setting.kind === "slabs" && (!Array.isArray(draft) || draft.length === 0)) {
    return "Choose at least one slab.";
  }
  if (setting.kind === "staff_roles" && (!Array.isArray(draft) || draft.length === 0)) {
    return "Choose at least one role.";
  }
  if (setting.kind === "state_amounts") {
    const rows = (Array.isArray(draft) ? draft : []).map(rowOf);
    if (rows.some((row) => row.code === "")) return "Choose a state on each row, or remove it.";
    const codes = rows.map((row) => row.code.toUpperCase());
    if (new Set(codes).size !== codes.length) return "A state is listed twice.";
    for (const row of rows) {
      const text = row.amount.trim();
      const value = Number(text);
      if (
        !/^\d+$/.test(text) ||
        (setting.min !== null && value < setting.min) ||
        (setting.max !== null && value > setting.max)
      ) {
        return `${row.code}: whole rupees, ${formatNumber(setting.min ?? 0)} to ${formatNumber(setting.max ?? 10_000_000)}.`;
      }
    }
  }
  return null;
}

/** The request value for a drafted one, typed for its kind. */
function requestValueOf(
  setting: Setting,
  draft: string | readonly string[],
): SettingsPatchRequest["values"][string] {
  switch (setting.kind) {
    case "int":
      return Number(typeof draft === "string" ? draft.trim() : "0");
    case "bands":
      return (Array.isArray(draft) ? draft : []).map((item) => Number(String(item).trim()));
    case "roles":
      return Array.isArray(draft) ? draft : [];
    case "slabs":
      return [...(Array.isArray(draft) ? draft : [])].sort((a, b) => Number(a) - Number(b));
    case "set": {
      const picked = Array.isArray(draft) ? draft : [];
      // In the backend's own order, so the same choice always reads the same.
      return setting.allowed.filter((option) => picked.includes(option));
    }
    case "staff_roles":
      return Array.isArray(draft) ? draft : [];
    case "state_amounts":
      // The whole map: it replaces the stored one, and `{}` clears it.
      return Object.fromEntries(
        (Array.isArray(draft) ? draft : [])
          .map(rowOf)
          .map((row) => [row.code.toUpperCase(), Number(row.amount.trim())]),
      );
    case "choice":
    case "unknown":
      return typeof draft === "string" ? draft : "";
  }
}

/**
 * ADMN-007 · Admin → Company settings (FS-036): rules for orders, complaints, dealers and the
 * farmers' portal, in sections; more arrive with other features. Each setting is drawn from its
 * kind (a choice, a number in a range, roles, four rising bands, GST slabs, some of a list, or
 * staff roles). A kind the screen doesn't know yet is shown as text, never edited. Staff read
 * them; those who may edit masters change them and save them together.
 */
export function CompanySettings(): React.JSX.Element {
  const query = useQuery(settingsQueryOptions());
  return (
    <QueryView
      query={query}
      pending={<SettingsSkeleton />}
      isEmpty={(settings) => settings.length === 0}
      empty={
        <EmptyState
          icon={Settings02Icon}
          title="No settings yet"
          description="They arrive with the features that need them."
          className="rounded-xl border border-dashed border-border"
        />
      }
    >
      {(settings) => <SettingsForm key={settingsVersion(settings)} settings={settings} />}
    </QueryView>
  );
}

/** A new answer from the backend starts the form again from it. */
function settingsVersion(settings: readonly Setting[]): string {
  return settings.map((setting) => `${setting.key}@${setting.updatedAt}`).join("|");
}

function SettingsForm({ settings }: { settings: readonly Setting[] }): React.JSX.Element {
  const canEdit = useCan("masters", "edit");
  const patch = usePatchSettings();
  const initial: Draft = Object.fromEntries(settings.map((item) => [item.key, draftOf(item)]));
  const [draft, setDraft] = useState<Draft>(initial);
  const [shown, setShown] = useState(false);
  const [server, setServer] = useState<Readonly<Record<string, string>>>({});

  const changed = settings.filter((item) => !same(draft[item.key] ?? "", initial[item.key] ?? ""));
  const local: Record<string, string> = {};
  for (const item of changed) {
    const problem = problemOf(item, draft[item.key] ?? "");
    if (problem !== null) local[item.key] = problem;
  }
  const problems: Readonly<Record<string, string>> = { ...(shown ? local : {}), ...server };

  const save = useAsyncAction({
    action: () => {
      const body: SettingsPatchRequest = {
        values: Object.fromEntries(
          changed.map((item) => [item.key, requestValueOf(item, draft[item.key] ?? "")]),
        ),
      };
      return patch.mutateAsync(body);
    },
    logger: log,
    fn: "handleSaveSettings",
    dataId: "ADMN-007",
    onSuccess: () => {
      toast.success(changed.length === 1 ? "Setting saved" : "Settings saved");
    },
    onError: (error) => {
      const fields = readFieldErrors(error);
      if (fields !== null) {
        const mapped: Record<string, string> = {};
        for (const [path, message] of Object.entries(fields)) {
          const bare = path.replace(/^values\./, "");
          // ADMN-011 · `values.dealer_deposit_by_state.GJ` goes under its table.
          const key =
            settings.find((item) => bare === item.key || bare.startsWith(`${item.key}.`))?.key ??
            bare;
          const text = `The backend refused it: ${message}.`;
          mapped[key] = mapped[key] === undefined ? text : `${mapped[key]} ${text}`;
        }
        setServer(mapped);
        return;
      }
      toast.error("Settings not saved", { description: toUserFacingError(error).description });
    },
  });

  return (
    <form
      noValidate
      aria-label="Company settings"
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        setShown(true);
        setServer({});
        if (Object.keys(local).length > 0 || changed.length === 0) return;
        void save.run();
      }}
    >
      <p className="max-w-prose text-sm text-muted-foreground">
        Rules the whole company works by. Each says what it changes.
        {canEdit ? "" : " Only administrators of masters change them."}
      </p>
      {SECTIONS.map((section) => {
        const inSection = settings.filter((setting) => sectionOf(setting.key) === section.id);
        if (inSection.length === 0) return null;
        return (
          <section
            key={section.id}
            aria-labelledby={`settings-${section.id}`}
            className="flex flex-col gap-3"
          >
            <h2 id={`settings-${section.id}`} className="text-base font-semibold text-foreground">
              {section.title}
            </h2>
            {inSection.map((setting) => (
              <SettingCard
                key={setting.key}
                setting={setting}
                canEdit={canEdit}
                value={draft[setting.key] ?? draftOf(setting)}
                error={problems[setting.key]}
                onChange={(next) => {
                  setDraft((current) => ({ ...current, [setting.key]: next }));
                  setServer({});
                }}
              />
            ))}
          </section>
        );
      })}
      {canEdit ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="submit"
            disabled={changed.length === 0 && save.state === "idle"}
            state={save.state}
            loadingLabel="Saving…"
            successLabel="Saved"
            errorLabel="Not saved"
          >
            Save changes
          </Button>
          {changed.length === 0 ? null : (
            <>
              <span className="text-xs text-muted-foreground">
                {changed.length === 1 ? "1 change" : `${String(changed.length)} changes`}
              </span>
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setDraft(initial);
                  setShown(false);
                  setServer({});
                }}
              >
                Undo changes
              </Button>
            </>
          )}
        </div>
      ) : null}
    </form>
  );
}

function SettingCard({
  setting,
  canEdit,
  value,
  error,
  onChange,
}: {
  setting: Setting;
  canEdit: boolean;
  value: string | readonly string[];
  error: string | undefined;
  onChange: (next: string | readonly string[]) => void;
}): React.JSX.Element {
  const id = `setting-${setting.key}`;
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col gap-0.5">
          <CardTitle level={3}>{settingTitle(setting.key)}</CardTitle>
          <CardDescription>{setting.description}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        <Field data-invalid={error === undefined ? undefined : true}>
          {canEdit && setting.kind !== "unknown" ? (
            <SettingEditor
              id={id}
              setting={setting}
              value={value}
              error={error}
              onChange={onChange}
            />
          ) : (
            <p className="text-sm font-medium text-foreground">
              <ReadOnlyValue setting={setting} />
            </p>
          )}
          <FieldError id={`${id}-error`}>{error}</FieldError>
        </Field>
        {COPY[setting.key]?.note === undefined ? null : (
          <p className="text-xs text-muted-foreground">{COPY[setting.key]?.note}</p>
        )}
        <p className="text-xs text-muted-foreground">
          Changed <RelativeDate value={setting.updatedAt} />
        </p>
      </CardContent>
    </Card>
  );
}

function ReadOnlyValue({ setting }: { setting: Setting }): React.JSX.Element {
  const roles = useQuery({
    ...roleListQueryOptions(),
    enabled: setting.kind === "roles" || setting.kind === "staff_roles",
  });
  const roleName = (code: string): string =>
    roles.data?.find((role) => role.code === code)?.name ?? humanize(code);
  switch (setting.kind) {
    case "choice":
      return <>{choiceLabel(setting.key, setting.value)}</>;
    case "int":
      return <>{formatNumber(setting.value)}</>;
    case "bands":
      return <>{setting.value.map((value) => formatNumber(value)).join(", ")}</>;
    case "slabs":
      return <>{slabsInOrder(setting.value).map(formatRate).join(", ")}</>;
    case "roles":
    case "staff_roles":
      return (
        <>
          {setting.value.length === 0
            ? "No one"
            : setting.value
                .map(roleName)
                .join(COPY[setting.key]?.ordered === true ? ", then " : ", ")}
        </>
      );
    case "set":
      return (
        <>
          {setting.value.length === 0
            ? "None"
            : setting.value.map((option) => choiceLabel(setting.key, option)).join(", ")}
        </>
      );
    case "state_amounts":
      return <StateAmountsText value={setting.value} />;
    case "unknown":
      return <>{setting.value === "" ? "Not set" : setting.value}</>;
  }
}

function SettingEditor({
  id,
  setting,
  value,
  error,
  onChange,
}: {
  id: string;
  setting: Setting;
  value: string | readonly string[];
  error: string | undefined;
  onChange: (next: string | readonly string[]) => void;
}): React.JSX.Element {
  const describedBy = error === undefined ? `${id}-hint` : `${id}-error`;
  const invalid = error === undefined ? undefined : true;
  const title = settingTitle(setting.key);

  if (setting.kind === "choice") {
    return (
      <RadioGroup<string>
        aria-label={title}
        value={typeof value === "string" ? value : setting.value}
        onValueChange={onChange}
        className="gap-2"
      >
        {setting.allowed.map((option) => (
          <label key={option} className="flex items-center gap-2 text-sm text-foreground">
            <RadioGroupItem value={option} />
            {choiceLabel(setting.key, option)}
          </label>
        ))}
      </RadioGroup>
    );
  }
  if (setting.kind === "int") {
    return (
      <>
        <FieldLabel htmlFor={id} className="sr-only">
          {title}
        </FieldLabel>
        <Input
          id={id}
          inputMode="numeric"
          className="w-32 tabular-nums"
          value={typeof value === "string" ? value : ""}
          aria-invalid={invalid}
          aria-describedby={describedBy}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
        {error === undefined && (setting.min !== null || setting.max !== null) ? (
          <FieldDescription id={`${id}-hint`}>
            {setting.min !== null && setting.max !== null
              ? `${formatNumber(setting.min)} to ${formatNumber(setting.max)}.`
              : setting.min !== null
                ? `At least ${formatNumber(setting.min)}.`
                : `At most ${formatNumber(setting.max)}.`}
          </FieldDescription>
        ) : null}
      </>
    );
  }
  if (setting.kind === "set") {
    const picked = Array.isArray(value) ? value : [];
    return (
      <div
        role="group"
        aria-label={title}
        aria-describedby={error === undefined ? undefined : describedBy}
        className="grid gap-2 sm:grid-cols-2"
      >
        {setting.allowed.map((option) => (
          <label key={option} className="flex min-h-9 items-center gap-2 text-sm text-foreground">
            <Checkbox
              checked={picked.includes(option)}
              onCheckedChange={(checked) => {
                onChange(checked ? [...picked, option] : picked.filter((item) => item !== option));
              }}
            />
            {choiceLabel(setting.key, option)}
          </label>
        ))}
      </div>
    );
  }
  if (setting.kind === "roles" || setting.kind === "staff_roles") {
    return (
      <RolesEditor
        id={id}
        title={title}
        ordered={COPY[setting.key]?.ordered === true}
        value={Array.isArray(value) ? value : []}
        onChange={onChange}
      />
    );
  }
  if (setting.kind === "state_amounts") {
    return (
      <StateAmountsEditor
        id={id}
        title={title}
        max={setting.max}
        rows={Array.isArray(value) ? value : []}
        describedBy={error === undefined ? undefined : describedBy}
        onChange={onChange}
      />
    );
  }
  if (setting.kind === "slabs") {
    const picked = Array.isArray(value) ? value : [];
    return (
      <div
        role="group"
        aria-label={title}
        aria-describedby={error === undefined ? undefined : describedBy}
        className="flex flex-wrap gap-x-5 gap-y-2"
      >
        {slabsInOrder([...GST_SLABS, ...setting.value]).map((slab) => (
          <label key={slab} className="flex min-h-9 items-center gap-2 text-sm text-foreground">
            <Checkbox
              checked={picked.includes(slab)}
              onCheckedChange={(checked) => {
                onChange(checked ? [...picked, slab] : picked.filter((item) => item !== slab));
              }}
            />
            {formatRate(slab)}
          </label>
        ))}
      </div>
    );
  }
  const bands = Array.isArray(value) ? value : [];
  return (
    <div role="group" aria-label={title} className="flex flex-wrap gap-2">
      {[0, 1, 2, 3].map((index) => (
        <Input
          key={index}
          aria-label={`${title}, band ${String(index + 1)}`}
          inputMode="numeric"
          className="w-24 tabular-nums"
          value={bands[index] ?? ""}
          aria-invalid={invalid}
          onChange={(event) => {
            const next = [0, 1, 2, 3].map((slot) =>
              slot === index ? event.target.value : (bands[slot] ?? ""),
            );
            onChange(next);
          }}
        />
      ))}
    </div>
  );
}

/**
 * Staff roles, by name: the codes saved are the backend's. An ordered one (an approval chain)
 * keeps the order they were ticked in, and says it.
 */
function RolesEditor({
  id,
  title,
  ordered,
  value,
  onChange,
}: {
  id: string;
  title: string;
  ordered: boolean;
  value: readonly string[];
  onChange: (next: readonly string[]) => void;
}): React.JSX.Element {
  const roles = useQuery(roleListQueryOptions());
  if (roles.isPending) {
    return <Skeleton className="h-16 w-full" />;
  }
  if (roles.isError) {
    return (
      <p className="text-sm text-muted-foreground">
        The roles couldn&apos;t be loaded: {value.join(", ") || "none chosen"}.
      </p>
    );
  }
  const staff = roles.data.filter((role) => !role.portal);
  const nameOf = (code: string): string =>
    staff.find((role) => role.code === code)?.name ?? humanize(code);
  return (
    <>
      <div
        role="group"
        aria-label={title}
        aria-describedby={ordered ? `${id}-order` : undefined}
        className="grid gap-2 sm:grid-cols-2"
      >
        {staff.map((role) => (
          <label
            key={role.code}
            className="flex min-h-9 items-center gap-2 text-sm text-foreground"
          >
            <Checkbox
              checked={value.includes(role.code)}
              onCheckedChange={(checked) => {
                onChange(
                  checked ? [...value, role.code] : value.filter((code) => code !== role.code),
                );
              }}
            />
            {role.name}
          </label>
        ))}
      </div>
      {ordered ? (
        <FieldDescription id={`${id}-order`}>
          {value.length === 0
            ? "No one yet. They approve in the order they're ticked."
            : `In this order: ${value.map(nameOf).join(", then ")}. To move one to the end, untick it and tick it again.`}
        </FieldDescription>
      ) : null}
    </>
  );
}

/** ADMN-011 · The states that have a code: a deposit map is keyed by it (FS-102). */
function useStatesWithCodes(): {
  readonly states: readonly { readonly code: string; readonly name: string }[];
  readonly pending: boolean;
  readonly failed: boolean;
} {
  const query = useInfiniteQuery(
    territoryListQueryOptions({ level: "state", parentId: null, q: "" }),
  );
  const states = (query.data?.pages ?? [])
    .flatMap((page) => page.items)
    .flatMap((territory) =>
      territory.code === null ? [] : [{ code: territory.code.toUpperCase(), name: territory.name }],
    )
    .sort((left, right) => left.name.localeCompare(right.name));
  return { states, pending: query.isPending, failed: query.isError };
}

/** ADMN-011 · "Gujarat ₹50,000 · Maharashtra ₹25,000", or what applies when none is listed. */
function StateAmountsText({ value }: { value: readonly StateAmount[] }): React.JSX.Element {
  const { states } = useStatesWithCodes();
  if (value.length === 0) return <>No state listed: every state takes the amount for any other.</>;
  const nameOf = (code: string): string =>
    states.find((state) => state.code === code.toUpperCase())?.name ?? code;
  return (
    <>{value.map((row) => `${nameOf(row.code)} ${formatInr(String(row.amount))}`).join(" · ")}</>
  );
}

/**
 * ADMN-011 · A table of states and their amounts (FS-102): a state from those with a code, whole
 * rupees, Remove, and Add state. The whole map is saved; an empty one clears it.
 */
function StateAmountsEditor({
  id,
  title,
  max,
  rows,
  describedBy,
  onChange,
}: {
  id: string;
  title: string;
  max: number | null;
  rows: readonly string[];
  describedBy: string | undefined;
  onChange: (next: readonly string[]) => void;
}): React.JSX.Element {
  const { states, pending, failed } = useStatesWithCodes();
  const parsed = rows.map(rowOf);
  const taken = new Set(parsed.map((row) => row.code.toUpperCase()));
  const setRow = (index: number, next: { code: string; amount: string }): void => {
    onChange(rows.map((row, at) => (at === index ? rowText(next.code, next.amount) : row)));
  };
  if (pending) return <Skeleton className="h-16 w-full" />;
  return (
    <div className="flex flex-col gap-2">
      {failed ? (
        <p className="text-sm text-muted-foreground">
          The states couldn&apos;t be loaded, so only the codes show.
        </p>
      ) : null}
      {parsed.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No state listed: every state takes the amount for any other.
        </p>
      ) : (
        <ul
          aria-label={`${title}: by state`}
          aria-describedby={describedBy}
          className="flex flex-col gap-2"
        >
          {parsed.map((row, index) => {
            const stateItems = states
              .filter((state) => state.code === row.code.toUpperCase() || !taken.has(state.code))
              .map((state) => ({ value: state.code, label: state.name }));
            const known = stateItems.some((item) => item.value === row.code.toUpperCase());
            const items =
              row.code === "" || known
                ? stateItems
                : [{ value: row.code, label: row.code }, ...stateItems];
            const rowName = items.find((item) => item.value === row.code.toUpperCase())?.label;
            return (
              <li
                key={`${String(index)}-${row.code}`}
                className="flex flex-wrap items-center gap-2"
              >
                <Select
                  items={items}
                  value={row.code === "" ? null : row.code.toUpperCase()}
                  onValueChange={(next) => {
                    if (typeof next === "string") setRow(index, { ...row, code: next });
                  }}
                >
                  <SelectTrigger
                    id={`${id}-state-${String(index)}`}
                    aria-label={`State, row ${String(index + 1)}`}
                    className="w-48"
                  >
                    <SelectValue placeholder="Choose a state" />
                  </SelectTrigger>
                  <SelectContent>
                    {items.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <InputGroup className="w-40">
                  <InputGroupAddon>₹</InputGroupAddon>
                  <InputGroupInput
                    aria-label={`Amount for ${rowName ?? `row ${String(index + 1)}`}`}
                    inputMode="numeric"
                    className="tabular-nums"
                    value={row.amount}
                    onChange={(event) => {
                      setRow(index, { ...row, amount: event.target.value });
                    }}
                  />
                </InputGroup>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove ${rowName ?? `row ${String(index + 1)}`}`}
                  onClick={() => {
                    onChange(rows.filter((_, at) => at !== index));
                  }}
                >
                  <Icon icon={Delete02Icon} />
                  Remove
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!failed && states.every((state) => taken.has(state.code))}
          onClick={() => {
            onChange([...rows, rowText("", "")]);
          }}
        >
          <Icon icon={Add01Icon} />
          Add state
        </Button>
        <span className="text-xs text-muted-foreground">
          Whole rupees{max === null ? "" : `, up to ${formatInr(String(max))}`}. A state with no
          code can&apos;t be listed: give it one in Masters → Territories.
        </span>
      </div>
    </div>
  );
}

/** QUOT-015 · Slabs once each, lowest first: "0.25" and "0.250" are one slab. */
function slabsInOrder(slabs: readonly string[]): string[] {
  return [...new Set(slabs.map((slab) => String(Number(slab))))].sort(
    (a, b) => Number(a) - Number(b),
  );
}

function SettingsSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-label="Loading settings" className="flex flex-col gap-4">
      {[0, 1, 2].map((row) => (
        <Skeleton key={row} className="h-28 w-full" />
      ))}
    </div>
  );
}
