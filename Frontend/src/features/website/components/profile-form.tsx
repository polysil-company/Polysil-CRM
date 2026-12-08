"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type * as React from "react";
import { Controller, useForm, useFormState, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { ErrorState } from "@/components/patterns/error-state";
import { Notice } from "@/components/patterns/notice";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import {
  publicLeadFormQueryOptions,
  publicTerritoriesQueryOptions,
} from "@/features/lead-capture/api/lead-capture.queries";
import type { PortalMe } from "@/features/portal/api/portal.schemas";
import { useCreatePortalProfile } from "@/features/website/api/website.mutations";
import type { PortalProfileRequest } from "@/features/website/api/website.schemas";
import { useAsyncAction } from "@/hooks/use-async-action";
import { useIdempotencyKey } from "@/hooks/use-idempotency-key";
import { toUserFacingError } from "@/lib/api/error-messages";
import { isApiError, readFieldErrors } from "@/lib/api/errors";
import { formatIndianPhone } from "@/lib/format";
import { createLogger } from "@/lib/logger";

const log = createLogger({
  file: "features/website/components/profile-form.tsx",
  dataId: "SITE-003",
});

const profileSchema = z.object({
  name: z.string().trim().min(1, "Enter your name.").max(200, "Keep it under 200 letters."),
  stateId: z.string(),
  districtId: z.string().min(1, "Choose your district."),
  talukaId: z.string(),
  village: z.string().trim().max(120, "Keep it under 120 letters."),
  crops: z.string().trim().max(200, "Keep it under 200 letters."),
  note: z.string().trim().max(1000, "Keep it under 1,000 letters."),
});

type ProfileValues = z.infer<typeof profileSchema>;

/** The form's fields by the names the backend's 422 uses. */
const WIRE_FIELDS: Readonly<Record<string, keyof ProfileValues>> = {
  name: "name",
  territory_id: "districtId",
  village: "village",
  crops: "crops",
  note: "note",
};

function requestOf(values: ProfileValues): PortalProfileRequest {
  const village = values.village.trim();
  const note = values.note.trim();
  return {
    name: values.name.trim(),
    // The most precise place the farmer chose: the taluka when picked, else the district.
    territory_id: values.talukaId === "" ? values.districtId : values.talukaId,
    village: village === "" ? null : village,
    crops: values.crops
      .split(",")
      .map((crop) => crop.trim())
      .filter((crop) => crop !== ""),
    note: note === "" ? null : note,
  };
}

function options(
  rows: readonly { id: string; name: string }[],
): { value: string; label: string }[] {
  return rows.map((row) => ({ value: row.id, label: row.name }));
}

/**
 * SITE-003 · A visitor whose number was new to Polysil tells us who and where they are, once,
 * right after signing in. That makes them a lead for the officer of their area (BE-050); then
 * the website opens.
 */
export function ProfileForm({ me }: { me: PortalMe }): React.JSX.Element {
  const setup = useQuery(publicLeadFormQueryOptions(null));
  if (setup.status === "pending") {
    return (
      <div role="status" aria-label="Loading the form" className="flex flex-col gap-4">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    );
  }
  if (setup.status === "error") {
    return (
      <ErrorState
        error={setup.error}
        onRetry={() => {
          void setup.refetch();
        }}
      />
    );
  }
  return <ProfileFields me={me} states={setup.data.states} />;
}

function ProfileFields({
  me,
  states,
}: {
  me: PortalMe;
  states: readonly { id: string; name: string }[];
}): React.JSX.Element {
  const onlyState = states.length === 1 ? (states[0]?.id ?? "") : "";
  const form = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      name: "",
      stateId: onlyState,
      districtId: "",
      talukaId: "",
      village: "",
      crops: "",
      note: "",
    },
    mode: "onTouched",
  });
  const { errors } = useFormState({ control: form.control });
  const [stateId, districtId] = useWatch({
    control: form.control,
    name: ["stateId", "districtId"],
  });
  const districts = useQuery(publicTerritoriesQueryOptions(stateId));
  const talukas = useQuery(publicTerritoriesQueryOptions(districtId));
  const [refusal, setRefusal] = useState<string | null>(null);
  const mutation = useCreatePortalProfile();
  const idempotency = useIdempotencyKey();

  const save = useAsyncAction({
    action: () => {
      const body = requestOf(form.getValues());
      return mutation.mutateAsync({ body, idempotencyKey: idempotency.keyFor(body) });
    },
    logger: log,
    fn: "handleSaveProfile",
    dataId: "SITE-003",
    onSuccess: () => {
      idempotency.reset();
      toast.success("Thank you. Welcome to Polysil");
    },
    onError: (error) => {
      const fields = readFieldErrors(error);
      if (fields !== null) {
        for (const [wire, message] of Object.entries(fields)) {
          const name = WIRE_FIELDS[wire];
          if (name !== undefined) form.setError(name, { message });
        }
        return;
      }
      if (isApiError(error) && error.status === 409) {
        // `profile_complete`: the details are already with us; the page refreshes itself.
        setRefusal("Your details are already with us.");
        return;
      }
      toast.error("Your details weren't saved", {
        description: toUserFacingError(error).description,
      });
    },
  });

  return (
    <form
      noValidate
      aria-labelledby="profile-title"
      className="flex flex-col gap-6"
      onSubmit={(event) => {
        void form.handleSubmit(() => save.run())(event);
      }}
    >
      <div className="flex flex-col gap-1.5">
        <h2
          id="profile-title"
          className="font-display text-xl font-semibold text-foreground font-stretch-semi-expanded"
        >
          Tell us about you
        </h2>
        <p className="text-sm text-muted-foreground">
          You&apos;re signed in as{" "}
          <span className="font-medium text-foreground tabular-nums">
            {formatIndianPhone(me.mobile)}
          </span>
          . Your name and place let the Polysil officer for your area help you. You do this once.
        </p>
      </div>
      {refusal === null ? null : (
        <Notice tone="info">
          <span role="status">{refusal}</span>
        </Notice>
      )}
      <FieldGroup>
        <Field data-invalid={errors.name ? true : undefined}>
          <FieldLabel htmlFor="profile-name">Your name</FieldLabel>
          <Input
            id="profile-name"
            autoComplete="name"
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={errors.name ? "profile-name-error" : undefined}
            {...form.register("name")}
          />
          <FieldError id="profile-name-error">{errors.name?.message}</FieldError>
        </Field>

        {states.length > 1 ? (
          <Controller
            control={form.control}
            name="stateId"
            render={({ field }) => (
              <Field>
                <FieldLabel htmlFor="profile-state">State</FieldLabel>
                <Select
                  items={options(states)}
                  value={field.value === "" ? null : field.value}
                  onValueChange={(next) => {
                    if (typeof next === "string") {
                      field.onChange(next);
                      form.setValue("districtId", "");
                      form.setValue("talukaId", "");
                    }
                  }}
                >
                  <SelectTrigger id="profile-state">
                    <SelectValue placeholder="Choose your state" />
                  </SelectTrigger>
                  <SelectContent>
                    {states.map((row) => (
                      <SelectItem key={row.id} value={row.id}>
                        {row.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            )}
          />
        ) : null}

        <div className="grid gap-4 sm:grid-cols-2">
          <Controller
            control={form.control}
            name="districtId"
            render={({ field, fieldState }) => (
              <Field data-invalid={fieldState.error ? true : undefined}>
                <FieldLabel htmlFor="profile-district">District</FieldLabel>
                <Select
                  items={options(districts.data ?? [])}
                  value={field.value === "" ? null : field.value}
                  disabled={stateId === "" || districts.isPending}
                  onValueChange={(next) => {
                    if (typeof next === "string") {
                      field.onChange(next);
                      form.setValue("talukaId", "");
                    }
                  }}
                >
                  <SelectTrigger
                    id="profile-district"
                    aria-invalid={fieldState.error ? true : undefined}
                    aria-describedby={fieldState.error ? "profile-district-error" : undefined}
                  >
                    <SelectValue
                      placeholder={
                        stateId !== "" && districts.isPending ? "Loading…" : "Choose your district"
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {(districts.data ?? []).map((row) => (
                      <SelectItem key={row.id} value={row.id}>
                        {row.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FieldError id="profile-district-error">{fieldState.error?.message}</FieldError>
              </Field>
            )}
          />
          <Controller
            control={form.control}
            name="talukaId"
            render={({ field }) => (
              <Field>
                <FieldLabel htmlFor="profile-taluka">
                  Taluka <span className="font-normal text-subtle-foreground">(optional)</span>
                </FieldLabel>
                <Select
                  items={options(talukas.data ?? [])}
                  value={field.value === "" ? null : field.value}
                  disabled={districtId === "" || talukas.isPending}
                  onValueChange={(next) => {
                    if (typeof next === "string") field.onChange(next);
                  }}
                >
                  <SelectTrigger id="profile-taluka">
                    <SelectValue placeholder="Choose your taluka" />
                  </SelectTrigger>
                  <SelectContent>
                    {(talukas.data ?? []).map((row) => (
                      <SelectItem key={row.id} value={row.id}>
                        {row.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            )}
          />
        </div>

        <Field data-invalid={errors.village ? true : undefined}>
          <FieldLabel htmlFor="profile-village">
            Village <span className="font-normal text-subtle-foreground">(optional)</span>
          </FieldLabel>
          <Input
            id="profile-village"
            aria-invalid={errors.village ? true : undefined}
            aria-describedby={errors.village ? "profile-village-error" : undefined}
            {...form.register("village")}
          />
          <FieldError id="profile-village-error">{errors.village?.message}</FieldError>
        </Field>

        <Field data-invalid={errors.crops ? true : undefined}>
          <FieldLabel htmlFor="profile-crops">
            Your crops <span className="font-normal text-subtle-foreground">(optional)</span>
          </FieldLabel>
          <Input
            id="profile-crops"
            placeholder="Cotton, groundnut"
            aria-invalid={errors.crops ? true : undefined}
            aria-describedby="profile-crops-help"
            {...form.register("crops")}
          />
          <FieldDescription id="profile-crops-help">Separate crops with commas.</FieldDescription>
          <FieldError>{errors.crops?.message}</FieldError>
        </Field>

        <Field data-invalid={errors.note ? true : undefined}>
          <FieldLabel htmlFor="profile-note">
            What do you need? <span className="font-normal text-subtle-foreground">(optional)</span>
          </FieldLabel>
          <Textarea
            id="profile-note"
            rows={3}
            placeholder="Drip for 2 hectares of cotton"
            aria-invalid={errors.note ? true : undefined}
            {...form.register("note")}
          />
          <FieldError>{errors.note?.message}</FieldError>
        </Field>
      </FieldGroup>
      <Button
        type="submit"
        size="lg"
        state={save.state}
        loadingLabel="Saving…"
        successLabel="Saved"
        errorLabel="Not saved"
        className="sm:self-start"
      >
        Save and continue
      </Button>
    </form>
  );
}
