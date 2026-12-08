"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CheckmarkCircle02Icon } from "@hugeicons/core-free-icons";
import { useQuery } from "@tanstack/react-query";
import { parseAsString, parseAsStringLiteral, useQueryStates } from "nuqs";
import { useState } from "react";
import type * as React from "react";
import { Controller, useForm, useFormState } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Notice } from "@/components/patterns/notice";
import { StarRatingInput } from "@/components/patterns/star-rating";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field";
import { Icon } from "@/components/ui/icon";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { portalOrdersQueryOptions } from "@/features/portal/api/portal.queries";
import { SCORE_LABELS } from "@/features/ratings/lib/rating-labels";
import {
  useCreatePortalComplaint,
  useCreatePortalEnquiry,
  useCreatePortalFeedback,
} from "@/features/website/api/website.mutations";
import type { SiteItem } from "@/features/website/api/website.schemas";
import { useAsyncAction, type AsyncActionState } from "@/hooks/use-async-action";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/website/components/farmer-actions.tsx",
  dataId: "SITE-005",
});

export const FARMER_ACTIONS = ["complaint", "request", "feedback"] as const;
export type FarmerAction = (typeof FARMER_ACTIONS)[number];

const actionParams = {
  action: parseAsStringLiteral(FARMER_ACTIONS),
  /** A product to tick in a new request: "Ask for a quote" on a product. */
  product: parseAsString,
};

/**
 * SITE-005 … SITE-007 · Which of the farmer's forms is open. In the URL (`?action=complaint`),
 * so the phone's back button closes it and a link can open it.
 */
export function useFarmerAction(): {
  readonly action: FarmerAction | null;
  readonly productId: string | null;
  readonly open: (action: FarmerAction, productId?: string) => void;
  readonly close: () => void;
} {
  const [params, setParams] = useQueryStates(actionParams);
  return {
    action: params.action,
    productId: params.product,
    open: (action, productId) => {
      void setParams({ action, product: productId ?? null });
    },
    close: () => {
      void setParams({ action: null, product: null });
    },
  };
}

/** What the backend said was made, shown in the dialog before it closes. */
interface Done {
  readonly title: string;
  readonly body: string;
}

/**
 * SITE-005 … SITE-007 · The farmer's three forms, in one dialog: raise a complaint, ask for a
 * quote or anything else (a new request), and tell Polysil how it's doing. Each ends on a short
 * confirmation with the number to quote when they call.
 */
export function FarmerActionDialogs({
  products,
}: {
  /** The website's products, for a new request. */
  products: readonly SiteItem[];
}): React.JSX.Element {
  const { action, productId, close } = useFarmerAction();
  const [done, setDone] = useState<Done | null>(null);

  return (
    <Dialog
      open={action !== null}
      onOpenChange={(open) => {
        if (!open) {
          close();
          setDone(null);
        }
      }}
    >
      <DialogContent size="md">
        {done !== null ? (
          <DoneView done={done} />
        ) : action === "complaint" ? (
          <ComplaintForm onDone={setDone} />
        ) : action === "request" ? (
          <RequestForm products={products} productId={productId} onDone={setDone} />
        ) : action === "feedback" ? (
          <FeedbackForm onDone={setDone} />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

function DoneView({ done }: { done: Done }): React.JSX.Element {
  return (
    <>
      <DialogHeader>
        <span className="mb-2 flex size-control-lg items-center justify-center rounded-full bg-success-soft text-success">
          <Icon icon={CheckmarkCircle02Icon} size="lg" />
        </span>
        <DialogTitle>{done.title}</DialogTitle>
        <DialogDescription>{done.body}</DialogDescription>
      </DialogHeader>
      <DialogFooter>
        <DialogClose render={<Button />}>Done</DialogClose>
      </DialogFooter>
    </>
  );
}

/** Puts a 422's messages on the fields they belong to; true when it did. */
function showFieldErrors<TName extends string>(
  error: unknown,
  wireToField: Readonly<Record<string, TName>>,
  setError: (name: TName, error: { message: string }) => void,
): boolean {
  const fields = readFieldErrors(error);
  if (fields === null) return false;
  for (const [wire, message] of Object.entries(fields)) {
    const name = wireToField[wire];
    if (name !== undefined) setError(name, { message });
  }
  return true;
}

/**
 * FS-096 · The backend's refusals of a farmer's form, in words they can act on. Anything else
 * falls back to the usual wording.
 */
export function farmerRefusal(error: unknown): string {
  if (isApiError(error)) {
    switch (error.code) {
      case "profile_required":
        return "Tell us your name and place first, on your page.";
      case "no_territory":
        return "We don't know your district yet, so we can't send this to a team. Please call us.";
      case "no_checker":
        return "No one is taking complaints for your area just now. Please call us.";
      case "too_many":
        return "You've sent three today. Please try again tomorrow, or call us.";
      case "order_not_yours":
        return "That order isn't on your record. Pick another, or Not about one order.";
      default:
        break;
    }
  }
  return toUserFacingError(error).description;
}

function failed(title: string, error: unknown): void {
  toast.error(title, { description: farmerRefusal(error) });
}

/* ── SITE-005 · A complaint ─────────────────────────────────────────────────── */

const NO_ORDER = "none";

const complaintSchema = z.object({
  orderNo: z.string(),
  description: z
    .string()
    .trim()
    .min(1, "Tell us what went wrong.")
    .max(2000, "Keep it under 2,000 letters."),
});
type ComplaintValues = z.infer<typeof complaintSchema>;

function ComplaintForm({ onDone }: { onDone: (done: Done) => void }): React.JSX.Element {
  const orders = useQuery(portalOrdersQueryOptions());
  const form = useForm<ComplaintValues>({
    resolver: zodResolver(complaintSchema),
    defaultValues: { orderNo: NO_ORDER, description: "" },
    mode: "onTouched",
  });
  const { errors } = useFormState({ control: form.control });
  const mutation = useCreatePortalComplaint();
  const idempotency = useIdempotencyKey();
  const orderItems = [
    { value: NO_ORDER, label: "Not about one order" },
    ...(orders.data ?? []).map((order) => ({ value: order.number, label: order.number })),
  ];

  const save = useAsyncAction({
    action: () => {
      const values = form.getValues();
      const body = {
        order_no: values.orderNo === NO_ORDER ? null : values.orderNo,
        description: values.description.trim(),
      };
      return mutation.mutateAsync({ body, idempotencyKey: idempotency.keyFor(body) });
    },
    logger: log,
    dataId: "SITE-005",
    fn: "handleRaiseComplaint",
    onSuccess: (created) => {
      idempotency.reset();
      onDone({
        title: "Complaint registered",
        body: `Your complaint number is ${created.number}. Our service team will call you. You can follow it on your page.`,
      });
    },
    onError: (error) => {
      if (isApiError(error) && error.code === "order_not_yours") {
        form.setError("orderNo", { message: farmerRefusal(error) });
        return;
      }
      if (
        showFieldErrors(error, { order_no: "orderNo", description: "description" }, form.setError)
      ) {
        return;
      }
      failed("Your complaint wasn't sent", error);
    },
  });

  return (
    <form
      noValidate
      aria-labelledby="complaint-title"
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        void form.handleSubmit(() => save.run())(event);
      }}
    >
      <DialogHeader>
        <DialogTitle id="complaint-title">Raise a complaint</DialogTitle>
        <DialogDescription>
          Tell us what went wrong. You get a complaint number at once, and our service team calls
          you.
        </DialogDescription>
      </DialogHeader>
      <DialogBody>
        <FieldGroup>
          <Controller
            control={form.control}
            name="orderNo"
            render={({ field, fieldState }) => (
              <Field data-invalid={fieldState.error ? true : undefined}>
                <FieldLabel htmlFor="complaint-order">Which order is it about?</FieldLabel>
                <Select
                  items={orderItems}
                  value={field.value}
                  disabled={orders.isPending}
                  onValueChange={(next) => {
                    if (typeof next === "string") field.onChange(next);
                  }}
                >
                  <SelectTrigger
                    id="complaint-order"
                    aria-invalid={fieldState.error ? true : undefined}
                    aria-describedby={fieldState.error ? "complaint-order-error" : undefined}
                  >
                    <SelectValue placeholder={orders.isPending ? "Loading…" : "Choose an order"} />
                  </SelectTrigger>
                  <SelectContent>
                    {orderItems.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FieldError id="complaint-order-error">{fieldState.error?.message}</FieldError>
              </Field>
            )}
          />
          <Field data-invalid={errors.description ? true : undefined}>
            <FieldLabel htmlFor="complaint-description">What went wrong?</FieldLabel>
            <Textarea
              id="complaint-description"
              rows={4}
              placeholder="Water isn't reaching the last rows of the field."
              aria-invalid={errors.description ? true : undefined}
              aria-describedby={errors.description ? "complaint-description-error" : undefined}
              {...form.register("description")}
            />
            <FieldError id="complaint-description-error">{errors.description?.message}</FieldError>
          </Field>
        </FieldGroup>
      </DialogBody>
      <FormFooter label="Send complaint" state={save.state} busy={save.isBusy} />
    </form>
  );
}

/* ── SITE-006 · A new request ───────────────────────────────────────────────── */

const requestSchema = z
  .object({
    productIds: z.array(z.string()),
    landHectares: z
      .string()
      .trim()
      .regex(/^(\d{1,5}(\.\d{1,2})?)?$/, "Hectares as a number, like 1.5"),
    note: z.string().trim().max(1000, "Keep it under 1,000 letters."),
  })
  .refine((values) => values.productIds.length > 0 || values.note !== "", {
    path: ["note"],
    message: "Choose a product, or tell us what you need.",
  });
type RequestValues = z.infer<typeof requestSchema>;

function RequestForm({
  products,
  productId,
  onDone,
}: {
  products: readonly SiteItem[];
  productId: string | null;
  onDone: (done: Done) => void;
}): React.JSX.Element {
  const preselected = products.some((product) => product.id === productId) ? productId : null;
  const form = useForm<RequestValues>({
    resolver: zodResolver(requestSchema),
    defaultValues: {
      productIds: preselected === null ? [] : [preselected],
      landHectares: "",
      note: "",
    },
    mode: "onTouched",
  });
  const { errors } = useFormState({ control: form.control });
  const [needsProfile, setNeedsProfile] = useState(false);
  const mutation = useCreatePortalEnquiry();
  const idempotency = useIdempotencyKey();

  const save = useAsyncAction({
    action: () => {
      const values = form.getValues();
      const body = {
        product_ids: values.productIds,
        land_hectares: values.landHectares.trim() === "" ? null : values.landHectares.trim(),
        note: values.note.trim() === "" ? null : values.note.trim(),
      };
      return mutation.mutateAsync({ body, idempotencyKey: idempotency.keyFor(body) });
    },
    logger: log,
    dataId: "SITE-006",
    fn: "handleNewRequest",
    onSuccess: (created) => {
      idempotency.reset();
      // FS-096 · Past three a day the backend keeps the latest instead of making another.
      onDone(
        created.created
          ? {
              title: "Request sent",
              body: `Your inquiry number is ${created.code}. The Polysil officer for your area will call you.`,
            }
          : {
              title: "We have your request",
              body: `You've already sent us requests today; the latest is ${created.code}. The Polysil officer for your area will call you.`,
            },
      );
    },
    onError: (error) => {
      if (isApiError(error) && error.status === 409 && error.code === "profile_required") {
        setNeedsProfile(true);
        return;
      }
      if (
        showFieldErrors(
          error,
          { product_ids: "productIds", land_hectares: "landHectares", note: "note" },
          form.setError,
        )
      ) {
        return;
      }
      failed("Your request wasn't sent", error);
    },
  });

  return (
    <form
      noValidate
      aria-labelledby="request-title"
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        void form.handleSubmit(() => save.run())(event);
      }}
    >
      <DialogHeader>
        <DialogTitle id="request-title">Ask for a quote</DialogTitle>
        <DialogDescription>
          Tell us what you need. The Polysil officer for your area calls you with a quote.
        </DialogDescription>
      </DialogHeader>
      <DialogBody>
        <FieldGroup>
          {needsProfile ? (
            <Notice tone="warning">
              <span role="alert">
                Tell us your name and place first, on your page, then send your request.
              </span>
            </Notice>
          ) : null}
          {products.length === 0 ? null : (
            <Controller
              control={form.control}
              name="productIds"
              render={({ field }) => (
                <FieldSet>
                  <FieldLegend>
                    Products <span className="font-normal text-subtle-foreground">(optional)</span>
                  </FieldLegend>
                  <ul className="grid gap-2 sm:grid-cols-2">
                    {products.map((product) => {
                      const id = `request-product-${product.id}`;
                      const checked = field.value.includes(product.id);
                      return (
                        <li key={product.id}>
                          <label
                            htmlFor={id}
                            className="flex min-h-control-lg cursor-pointer items-center gap-3 rounded-md border border-border px-3 py-2 text-sm has-data-checked:border-primary has-data-checked:bg-primary-soft"
                          >
                            <Checkbox
                              id={id}
                              checked={checked}
                              onCheckedChange={(next) => {
                                field.onChange(
                                  next === true
                                    ? [...field.value, product.id]
                                    : field.value.filter((value) => value !== product.id),
                                );
                              }}
                            />
                            <span className="flex min-w-0 flex-col">
                              <span className="font-medium text-foreground">{product.title}</span>
                              {product.subtitle === null ? null : (
                                <span className="text-xs text-muted-foreground">
                                  {product.subtitle}
                                </span>
                              )}
                            </span>
                          </label>
                        </li>
                      );
                    })}
                  </ul>
                </FieldSet>
              )}
            />
          )}
          <Field data-invalid={errors.landHectares ? true : undefined}>
            <FieldLabel htmlFor="request-land">
              Land, in hectares{" "}
              <span className="font-normal text-subtle-foreground">(optional)</span>
            </FieldLabel>
            <Input
              id="request-land"
              inputMode="decimal"
              placeholder="1.5"
              className="max-w-40"
              aria-invalid={errors.landHectares ? true : undefined}
              aria-describedby="request-land-help"
              {...form.register("landHectares")}
            />
            <FieldDescription id="request-land-help">
              1 hectare is about 2.5 acres.
            </FieldDescription>
            <FieldError>{errors.landHectares?.message}</FieldError>
          </Field>
          <Field data-invalid={errors.note ? true : undefined}>
            <FieldLabel htmlFor="request-note">Anything else?</FieldLabel>
            <Textarea
              id="request-note"
              rows={3}
              placeholder="Drip for cotton, water from a borewell."
              aria-invalid={errors.note ? true : undefined}
              aria-describedby={errors.note ? "request-note-error" : undefined}
              {...form.register("note")}
            />
            <FieldError id="request-note-error">{errors.note?.message}</FieldError>
          </Field>
        </FieldGroup>
      </DialogBody>
      <FormFooter label="Send request" state={save.state} busy={save.isBusy} />
    </form>
  );
}

/* ── SITE-007 · Feedback ────────────────────────────────────────────────────── */

const feedbackSchema = z.object({
  score: z.number().int().min(1, "Choose how many stars.").max(5),
  message: z.string().trim().min(3, "Write a few words.").max(1000, "Keep it under 1,000 letters."),
});
type FeedbackValues = z.infer<typeof feedbackSchema>;

function FeedbackForm({ onDone }: { onDone: (done: Done) => void }): React.JSX.Element {
  const form = useForm<FeedbackValues>({
    resolver: zodResolver(feedbackSchema),
    defaultValues: { score: 0, message: "" },
    mode: "onTouched",
  });
  const { errors } = useFormState({ control: form.control });
  const mutation = useCreatePortalFeedback();
  const idempotency = useIdempotencyKey();

  const save = useAsyncAction({
    action: () => {
      const values = form.getValues();
      const body = { score: values.score, message: values.message.trim() };
      return mutation.mutateAsync({ body, idempotencyKey: idempotency.keyFor(body) });
    },
    logger: log,
    dataId: "SITE-007",
    fn: "handleSendFeedback",
    onSuccess: () => {
      idempotency.reset();
      onDone({
        title: "Thank you",
        body: "Your feedback reaches Polysil's management. It helps us serve you better.",
      });
    },
    onError: (error) => {
      if (showFieldErrors(error, { score: "score", message: "message" }, form.setError)) return;
      failed("Your feedback wasn't sent", error);
    },
  });

  return (
    <form
      noValidate
      aria-labelledby="feedback-title"
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        void form.handleSubmit(() => save.run())(event);
      }}
    >
      <DialogHeader>
        <DialogTitle id="feedback-title">Give feedback</DialogTitle>
        <DialogDescription>
          How is Polysil doing? To rate one order or complaint, use the Rate button beside it on
          your page.
        </DialogDescription>
      </DialogHeader>
      <DialogBody>
        <FieldGroup>
          <Controller
            control={form.control}
            name="score"
            render={({ field, fieldState }) => (
              <div>
                <StarRatingInput
                  legend="Your stars"
                  value={field.value === 0 ? null : field.value}
                  onValueChange={field.onChange}
                  describe={(value) => SCORE_LABELS[value] ?? ""}
                  invalid={fieldState.error !== undefined}
                  disabled={save.isBusy}
                />
                <FieldError>{fieldState.error?.message}</FieldError>
              </div>
            )}
          />
          <Field data-invalid={errors.message ? true : undefined}>
            <FieldLabel htmlFor="feedback-message">Your words</FieldLabel>
            <Textarea
              id="feedback-message"
              rows={4}
              aria-invalid={errors.message ? true : undefined}
              aria-describedby={errors.message ? "feedback-message-error" : undefined}
              {...form.register("message")}
            />
            <FieldError id="feedback-message-error">{errors.message?.message}</FieldError>
          </Field>
        </FieldGroup>
      </DialogBody>
      <FormFooter label="Send feedback" state={save.state} busy={save.isBusy} />
    </form>
  );
}

function FormFooter({
  label,
  state,
  busy,
}: {
  label: string;
  state: AsyncActionState;
  busy: boolean;
}): React.JSX.Element {
  return (
    <DialogFooter>
      <DialogClose render={<Button type="button" variant="outline" disabled={busy} />}>
        Cancel
      </DialogClose>
      <Button
        type="submit"
        state={state}
        loadingLabel="Sending…"
        successLabel="Sent"
        errorLabel="Not sent"
      >
        {label}
      </Button>
    </DialogFooter>
  );
}
