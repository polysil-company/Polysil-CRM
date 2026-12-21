"""Request and response shapes for /leads (FS-003 4).

The frontend builds against these. Field descriptions become the field notes in the
generated API doc (CLAUDE.md 2.3), so they say what a field is for. Money and scores
are decimal strings, never floats (rule 4).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

InquiryType = Literal["commercial", "subsidised", "industrial", "dealership"]
Stage = Literal["new", "contacted", "qualified", "quoted", "negotiation",
                "won", "lost", "merged", "dormant"]
Priority = Literal["hot", "warm", "cold"]

MAX_CROPS = 10   # GAP-157: ours, not the client's


def _crop_codes(v: list[str]) -> list[str]:
    """Lower case and trimmed; the same crop twice or an empty code is refused
    here, the unknown ones by the service (FS-016 EC-8)."""
    codes = [c.strip().lower() for c in v]
    if any(not c for c in codes):
        raise ValueError("a crop code cannot be empty")
    if len(set(codes)) != len(codes):
        raise ValueError("each crop once")
    return codes


CropCodes = Annotated[list[str], Field(max_length=MAX_CROPS,
    description="Crop codes from GET /lookups/crops, at most 10. [] for none."),
    AfterValidator(_crop_codes)]
Acres = Annotated[Decimal, Field(gt=0, le=Decimal("99999.99"), decimal_places=2,
    description="Land in acres, a decimal string with at most two decimals. Converted to "
                "hectares; send land_hectares instead where you can.",
    examples=["4.50"])]
# FS-052: the client works in hectares; acres stay accepted and returned
Hectares = Annotated[Decimal, Field(gt=0, le=Decimal("40468.56"), decimal_places=2,
    description="Land in hectares, a decimal string with at most two decimals.",
    examples=["1.82"])]

# Every id the client sends is validated to this shape, so a malformed id is a
# 422 with the envelope rather than a driver error and a 500 (cross-vendor P2).
UUID_RE = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


class LeadCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    farmer_name: Annotated[str, Field(min_length=1, max_length=200,
        description="The enquirer's name. Shown on the lead and on generated documents.")]
    mobile: Annotated[str, Field(
        description="Any Indian form: 10 digits, or with 0, 91 or +91. Spaces, "
        "dashes and brackets are fine. Stored as +91XXXXXXXXXX.",
        examples=["9876543210"])]
    email: Annotated[str | None, Field(default=None, max_length=254,
        description="Optional. Used for duplicate matching.")]
    territory_id: Annotated[str, Field(pattern=UUID_RE,
        description="The district, taluka or village the farmer is in, from "
        "GET /lookups/territories?levels=district,taluka,village. A state is refused.")]
    village: Annotated[str | None, Field(default=None, max_length=200,
        description="Optional. Used for duplicate matching.")]
    inquiry_type: Annotated[InquiryType, Field(
        description="commercial, subsidised or industrial.")]
    mis_system: Annotated[str, Field(
        description="The micro-irrigation system, a code from GET /lookups/mis-systems.",
        examples=["drip"])]
    source: Annotated[str | None, Field(default=None,
        description="A code from GET /lookups/lead-sources. Defaults by who you are: "
        "employee for staff, dealer for a partner user.")]
    estimated_value: Annotated[Decimal | None, Field(default=None, ge=0,
        description="Optional rupee value, a decimal string. Feeds the priority score.",
        examples=["125000.00"])]
    note: Annotated[str | None, Field(default=None, max_length=2000,
        description="Optional. Becomes the first entry on the lead's timeline.")]
    crops: CropCodes = Field(default_factory=list)
    land_hectares: Hectares | None = None
    land_acres: Acres | None = Field(default=None,
                                     description="Instead of land_hectares, not with it.")
    campaign_id: Annotated[str | None, Field(default=None, pattern=UUID_RE,
        description="Optional. An active campaign from GET /campaigns?active=true. "
        "Staff only. A lead from a QR code with a campaign gets it on its own.")]


class UserRef(BaseModel):
    id: str
    full_name: str


class OwnerRef(UserRef):
    is_active: bool | None = Field(
        default=None,
        description="False when the owner has left (switched off or deleted): offer Assign. "
        "Set by GET /leads/{id} and the restore, for staff; null on the list and for a "
        "dealer (BE-042).")


class TerritoryRef(BaseModel):
    id: str
    name: str
    level: str = Field(description="state, district, taluka or village.")


class OrgUnitRef(BaseModel):
    id: str
    name: str


class PartnerRef(BaseModel):
    id: str
    name: str
    partner_type: str = Field(description="distributor, dealer or sub_dealer.")


class ReasonRef(BaseModel):
    id: str
    code: str
    name: str


class CropRef(BaseModel):
    code: str
    name: str
    is_active: bool = Field(description="False once the crop is switched off. It stays on "
                            "the leads that have it; show it greyed.")


class MergedRef(BaseModel):
    id: str
    inquiry_no: str


class DuplicateRef(BaseModel):
    link_id: str
    lead_id: str
    inquiry_no: str
    signal: Literal["mobile", "email", "name_geo"]
    score: str | None = Field(default=None, description="Match strength, a decimal string.")
    state: Literal["pending", "merged", "dismissed"]


class DealerApplicationStarted(BaseModel):
    id: str | None = Field(description="Null when none was started; see `not_started`.")
    apply_url: str | None = Field(description="The link to send the applicant. Shown only here.")
    not_started: str | None = Field(
        description="mobile_in_use, application_open, mobile_invalid or staff_only "
                    "(a partner won it; staff start the application): why winning started "
                    "no application.")


class WinRequest(BaseModel):
    """FS-105: a staff win on a partner's lead, waiting for the partner."""
    requested_at: str = Field(description="Send it back exactly as received, as a string, "
                                          "in the confirmation. Do not parse and re-format it.")
    requested_by: UserRef | None = Field(description="Who asked. Null for a partner reader.")
    via: Literal["stage_change", "quotation", "subsidy_application"] = Field(
        description="stage_change: the Won button; quotation: an accepted quotation; "
                    "subsidy_application: a subsidy file was started.")


class WinConfirmation(BaseModel):
    """The partner's answer to a win request (FS-105)."""
    decision: Literal["confirm", "decline"] = Field(
        description="confirm: the lead is won. decline: not won; the request is cleared.")
    requested_at: str = Field(description="The request's `requested_at`, exactly as read. "
                                          "409 win_request_changed when it no longer matches.")
    remark: str | None = Field(default=None, max_length=500,
                               description="Why it is not won. Required on decline.")


class Lead(BaseModel):
    """Every key is always present; null means 'not set', never 'hidden'."""

    id: str
    inquiry_no: str = Field(examples=["POL/GJ/2026-27/00123"])
    stage: Stage
    inquiry_type: InquiryType
    mis_system: str = Field(description="The code.")
    source: str = Field(description="The code.")
    farmer_name: str
    mobile: str = Field(description="E.164, e.g. +919876543210.")
    email: str | None
    territory: TerritoryRef
    village: str | None
    owner: OwnerRef | None = Field(description="The staff owner, or null if unassigned.")
    owner_org_unit: OrgUnitRef
    assigned_partner: PartnerRef | None
    score: str | None = Field(description="Decimal string, or null before scoring.")
    priority: Priority | None
    estimated_value: str | None
    crops: list[CropRef] = Field(description="In the order they were sent. [] for none.")
    land_hectares: str | None = Field(default=None,
                                      description="Land in hectares, a decimal string.")
    land_acres: str | None = Field(description="The same land in acres, from the hectares.")
    commission_pct: str | None = Field(
        default=None, description="FS-110 (60.12): the dealer's commission on this subsidy "
        "lead, a percentage set by whoever handles the lead. Null until set.")
    state_name: str | None = Field(default=None,
                                   description="The state above the lead's territory.")
    lost_reason: ReasonRef | None
    lost_note: str | None
    reopen_count: int
    dormant_from_stage: str | None = Field(
        description="Set while the lead is dormant: the stage Reopen returns it to (FS-035).")
    merged_into: MergedRef | None = Field(
        description="Set on a merged lead; links to the survivor.")
    campaign_id: str | None = Field(default=None,
                                    description="The campaign that brought it (FS-040).")
    campaign_name: str | None = Field(
        default=None, description="Its name. Null for a dealer, who does not read campaigns.")
    customer_id: str | None = Field(
        default=None, description="The customer (FS-041), set when the lead reached qualified.")
    win_request: WinRequest | None = Field(
        default=None, description="FS-105: set while a staff win waits for the partner to "
                                  "confirm. The stage has not changed. Null otherwise.")
    win_pending: bool = Field(default=False,
                              description="True while `win_request` is set: for the list's "
                                          "\"Awaiting the partner\" marker.")
    dealer_application: DealerApplicationStarted | None = Field(
        default=None, description="Only on the response that wins a dealership lead (FS-053): "
                                  "the dealer application it started and its link, shown once, "
                                  "or why none was started.")
    first_contacted_at: str | None
    last_activity_at: str
    created_at: str
    created_by: UserRef | None
    duplicates: list[DuplicateRef] = Field(
        default_factory=list,
        description="Pending duplicate links whose other lead you can also see.")
    deleted_at: str | None = Field(
        default=None, description="Set on a deleted lead (FS-073). Only leads.delete holders "
                                  "see one. While set, every change answers 409 lead_deleted; "
                                  "POST /leads/{id}/restore brings it back.")
    deleted_by: UserRef | None = Field(
        default=None, description="Who deleted it, from the timeline. Null on a live lead.")


class LookupItem(BaseModel):
    """A row of an editable list. Sources also carry a quality factor; reasons a kind."""

    id: str
    code: str
    name: str
    is_active: bool = True
    sort_order: int | None = Field(
        default=None, description="Lower sorts first. Null for a list without one (MIS "
        "systems). FS-070.")
    quality: Decimal | None = Field(
        default=None, description="Lead sources only: the source-quality factor in the "
        "score, 0 to 1. Shown only to a caller with `masters.edit`; null otherwise. FS-070.")
    kind: Literal["won", "lost"] | None = Field(
        default=None, description="Reasons only. The lost-reasons list holds lost reasons "
        "only. FS-070.")


class PageMeta(BaseModel):
    limit: int = Field(description="The page size that was applied.")
    next_cursor: str | None = Field(
        default=None,
        description="Pass this back as ?cursor= for the next page. Absent on the last page.")
    total: int | None = Field(
        default=None,
        description="How many rows match, across all pages. **Only present when you ask for "
                    "it with `?include_total=true`**, because counting a scoped table costs a "
                    "scan and most screens do not need it. Null otherwise.")
    total_capped: bool = Field(
        default=False,
        description="True when there are more rows than `total` says. The count stops at a "
                    "ceiling so one query can never run away on a large account, so render "
                    "`total` as \"1000+\" rather than an exact figure when this is set.")


class LeadStats(BaseModel):
    """Counts over the same scope and filters as the list, for the pipeline board
    and the dashboard tiles. Every stage and priority is present, 0 when empty."""

    total: int = Field(description="Leads matching the filters.")
    by_stage: dict[str, int] = Field(
        description="Every stage. merged is 0 unless the stage filter asks for it, "
                    "as on the list.")
    by_priority: dict[str, int] = Field(description="hot, warm and cold.")
    unassigned: int = Field(description="Leads with no owner: the assignment queue.")
    by_source: dict[str, int] = Field(
        description="Lead source code (GET /lookups/lead-sources) to count; every source, "
                    "switched-off ones included, 0 when empty.")
    by_inquiry_type: dict[str, int] = Field(
        description="commercial, subsidised and industrial, 0 when empty.")
    follow_ups_due_today: int | None = Field(
        default=None,
        description="Open tasks (calls, visits, meetings, follow-ups) on these leads, due today "
                    "(IST), that you can see. Null when you hold no tasks permission (dealers).")
    follow_ups_overdue: int | None = Field(
        default=None,
        description="Open tasks on these leads due before today (IST), up to 90 days back, as the "
                    "planner counts them. Null when you hold no tasks permission.")


class LeadPage(BaseModel):
    """The lead list. Keyset paging by (created_at desc, id); there is no total,
    because counting a scoped table on every page is the cost this avoids."""

    data: list[Lead]
    meta: PageMeta


class TerritoryParent(BaseModel):
    id: str
    name: str
    level: str


class PartnerPick(BaseModel):
    """A row of GET /lookups/partners, for the partner picker on assign. Only the
    partners you can see: a dealer its own subtree, a district manager the
    partners in its territories, an admin all of them."""

    id: str
    code: str
    name: str
    partner_type: str = Field(description="distributor, dealer or sub_dealer.")
    territory: TerritoryParent | None = None
    supplies_your_area: bool = Field(
        default=False,
        description="With for=order: true on a distributor listed only because it "
        "supplies a partner in your area (FS-084). False otherwise.")


class LeadArea(BaseModel):
    """A row of GET /leads/areas: an area holding some of your leads, for the
    lead list's area filter (FS-020)."""

    id: str
    name: str
    level: str = Field(description="state, district or taluka: the level you asked for.")
    code: str | None = None
    parent: TerritoryParent | None = None
    lead_count: int = Field(description="Your leads in this area or under it, every stage "
                                        "but merged. The list's other filters do not "
                                        "change it.")


class TerritoryPick(BaseModel):
    """A row of GET /lookups/territories, for the territory picker on the new-lead form."""

    id: str
    name: str
    level: str = Field(description="state, district, taluka or village.")
    code: str | None = None
    parent: TerritoryParent | None = None


# ── lifecycle ────────────────────────────────────────────────────────────────

TransitionTarget = Literal["contacted", "qualified", "quoted", "negotiation", "won", "lost"]


class LeadTransition(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    to_stage: Annotated[TransitionTarget, Field(
        description="The stage to move to. Only the moves the lifecycle allows are "
        "accepted; anything else is 422 invalid_transition.")]
    lost_reason_id: Annotated[str | None, Field(default=None, pattern=UUID_RE,
        description="Required when to_stage is lost: an active reason from "
        "GET /lookups/lost-reasons.")]
    lost_note: Annotated[str | None, Field(default=None, max_length=2000,
        description="Optional free text kept with a lost lead and on its timeline.")]
    expected_stage: Annotated[str | None, Field(default=None,
        description="Optional. If given and the lead has already moved past it, the "
        "call is refused with 409 stage_changed rather than acting on a stale view.")]


class LeadReopen(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    note: Annotated[str | None, Field(default=None, max_length=2000,
        description="Optional. Why the lead is being reopened; kept on the timeline.")]


class LeadNote(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    note: Annotated[str, Field(min_length=1, max_length=2000,
        description="The note text. Becomes a timeline entry and bumps the lead's "
        "last-activity time.")]


class TimelineEvent(BaseModel):
    """One entry on a lead's timeline. `actor` is who did it; `payload` carries the
    event's own detail (the stage change, the note text, and so on)."""

    id: str
    kind: str = Field(description="e.g. lead.created, lead.stage_changed, lead.note_added, "
                                  "lead.deleted, lead.restored (payload duplicates_reopened).")
    occurred_at: str
    actor: UserRef | None = Field(default=None, description="Who caused the event, if known.")
    payload: dict[str, object] = Field(
        default_factory=dict,
        description="The event's own detail. Added at read time: `lead.merged` carries "
                    "`loser_inquiry_no` and `survivor_inquiry_no`; each of "
                    "`lead.duplicate_flagged`'s `matches` carries `inquiry_no`; "
                    "`lead.duplicate_dismissed` carries `other_lead_id` and `other_inquiry_no`. "
                    "A number is null when you cannot see that lead. For a channel partner, "
                    "staff notes, the lost reason and duplicate handling are left out.")


class TimelinePage(BaseModel):
    data: list[TimelineEvent]
    meta: PageMeta


# ── assignment ───────────────────────────────────────────────────────────────

class LeadAssign(BaseModel):
    """Give the lead an owner, a partner, or both. A field sent as null clears it;
    a field left out is unchanged. At least one must be sent."""

    owner_user_id: Annotated[str | None, Field(default=None, pattern=UUID_RE,
        description="A staff user from GET /leads/assignees, or null to unassign.")]
    assigned_partner_id: Annotated[str | None, Field(default=None, pattern=UUID_RE,
        description="A channel partner from GET /lookups/partners, or null to clear.")]


class Assignee(BaseModel):
    id: str
    full_name: str
    org_unit: OrgUnitRef | None = None


# ── edit ─────────────────────────────────────────────────────────────────────

class LeadPatch(BaseModel):
    """Correct the lead's own fields. Send only what changes: a field left out is
    unchanged. email, village, estimated_value and land_acres may be sent null to clear them;
    the others are required on a lead and cannot be cleared. The stage, owner and
    partner have their own endpoints."""

    model_config = ConfigDict(str_strip_whitespace=True)

    farmer_name: Annotated[str | None, Field(default=None, min_length=1, max_length=200)]
    mobile: Annotated[str | None, Field(default=None,
        description="Any Indian form; stored as +91XXXXXXXXXX.")]
    email: Annotated[str | None, Field(default=None, max_length=254)]
    territory_id: Annotated[str | None, Field(default=None, pattern=UUID_RE,
        description="Moving the lead re-routes its owning org unit; it must stay in your scope.")]
    village: Annotated[str | None, Field(default=None, max_length=200)]
    inquiry_type: InquiryType | None = None
    mis_system: Annotated[str | None, Field(default=None, description="A code from the lookup.")]
    source: Annotated[str | None, Field(default=None, description="A code from the lookup.")]
    estimated_value: Annotated[Decimal | None, Field(default=None, ge=0,
        description="Decimal string. Feeds the priority score.")]
    crops: Annotated[CropCodes | None, Field(default=None,
        description="Replaces the list. [] clears it; null is refused. A switched-off crop "
        "already on the lead may be sent again.")]
    land_hectares: Hectares | None = Field(default=None, description="null clears it.")
    land_acres: Acres | None = Field(default=None, description="Instead of land_hectares, not with "
                                                             "it; null clears it.")
    campaign_id: Annotated[str | None, Field(default=None, pattern=UUID_RE,
        description="An active campaign; null clears it. The campaign already on the lead "
        "may be re-sent even if it has been switched off.")]
    commission_pct: Annotated[Decimal | None, Field(
        default=None, ge=0, le=25, max_digits=5, decimal_places=2,
        description="FS-110: the dealer's commission percentage, 0 to 25; null clears it. "
        "Staff only (`403 commission_pct_staff_only`). Needs a dealer on the lead. A won lead "
        "takes this field alone; other edits stay refused. Refused "
        "once the commission is approved or paid (`409 commission_settled`), and when the "
        "lead's dealer is not its subsidy application's (`422 commission_dealer_mismatch`).")]


# ── duplicates ───────────────────────────────────────────────────────────────

class DuplicatePair(BaseModel):
    """A pending pair in the review queue. Both leads are in your scope; that is
    the link table's own rule, so a pair never names a lead you could not open."""

    link_id: str
    signal: Literal["mobile", "email", "name_geo"] = Field(
        description="What matched: the mobile, the email, or name plus village nearby.")
    score: str | None = Field(default=None, description="Match strength, a decimal string.")
    state: Literal["pending", "merged", "dismissed"]
    created_at: str
    lead_a: Lead
    lead_b: Lead


class DuplicatePage(BaseModel):
    data: list[DuplicatePair]
    meta: PageMeta


class DismissResult(BaseModel):
    link_id: str
    state: Literal["dismissed"] = "dismissed"


class LeadMerge(BaseModel):
    into_lead_id: Annotated[str, Field(pattern=UUID_RE,
        description="The survivor. This lead becomes its merged loser and keeps pointing at it.")]


# ── lookup admin (masters.edit) ──────────────────────────────────────────────

class LookupCreate(BaseModel):
    """Add a row to a lookup list. Rows are added and switched off, never renamed
    or deleted: a lead keeps the reason it was lost with (ADR-033)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    code: Annotated[str, Field(min_length=1, max_length=50, pattern=r"^[a-z0-9_]+$",
        description="Stable machine code, lowercase with underscores. Cannot change later.")]
    name: Annotated[str, Field(min_length=1, max_length=100, description="Display name.")]
    sort_order: Annotated[int | None, Field(default=None, ge=-1_000_000, le=1_000_000,
        description="Sources and reasons only. Lower sorts first.")]
    quality: Annotated[Decimal | None, Field(default=None, ge=0, le=1,
        description="Sources only. The source-quality factor in the score, 0 to 1.")]
    kind: Annotated[Literal["won", "lost"] | None, Field(default=None,
        description="Reasons only. Defaults to lost.")]


class LookupUpdate(BaseModel):
    """Switch a row on or off, or reorder it. Names are never edited in place."""

    is_active: bool | None = None
    sort_order: Annotated[int | None, Field(default=None, ge=-1_000_000, le=1_000_000)]
    quality: Annotated[Decimal | None, Field(default=None, ge=0, le=1,
        description="Sources only.")]


class ScoringItem(BaseModel):
    key: str = Field(description="w_source, w_value, w_speed, w_engagement, value_cap, "
                     "speed_fast_hours, speed_slow_hours, engagement_cap, threshold_hot, "
                     "threshold_warm.")
    value: str = Field(description="Decimal string.")


class ScoringPatch(BaseModel):
    values: dict[str, Decimal] = Field(
        description="Keys to change, each with its new value. Unknown keys are refused.")
