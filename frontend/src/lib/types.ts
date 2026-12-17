// Types mirroring the FastAPI responses (see backend/app/api/routes/*). Keep in sync with the backend.

export type Role = "individual" | "employee" | "company_admin" | "admin" | "operator";
export type ReviewStatus =
  | "draft"
  | "submitted"
  | "in_review"
  | "approved"
  | "changes_requested"
  | "rejected"
  | "suspended"
  | "archived";
export type Visibility = "public" | "unlisted" | "private" | "disabled";
export type FieldRule = "public" | "private" | "hidden";
export type ProfileType = "visiting" | "resume";
export type OrderStatus =
  | "created"
  | "payment_pending"
  | "payment_failed"
  | "paid"
  | "design_approved"
  | "queued"
  | "printing"
  | "qc"
  | "reprint"
  | "packed"
  | "dispatched"
  | "delivered"
  | "cancelled"
  | "refund_pending"
  | "refunded";

export interface Membership {
  company: { id: string; name: string; slug: string; status: string };
  role: "admin" | "member";
  designation: string | null;
  department: string | null;
  employee_code: string | null;
}

export interface Me {
  id: string;
  name: string;
  email: string;
  phone: string | null;
  status: string;
  email_verified: boolean;
  roles: Role[];
  mfa_enabled: boolean;
  must_change_password: boolean;
  created_at: string;
  membership: Membership | null;
  mfa_required: boolean;
  mfa_verified: boolean;
}

export interface MfaChallenge {
  mfa_required: true;
  mfa_token: string;
}

export interface QRCodeInfo {
  id: string;
  token: string;
  url: string;
  label: string;
  status: "active" | "disabled" | "revoked";
  created_at: string;
  replaced_by_id?: string | null;
  revoked_at?: string | null;
}

export interface ProfileSummary {
  id: string;
  type: ProfileType;
  slug: string;
  display_name: string;
  title: string | null;
  status: ReviewStatus;
  visibility: Visibility;
  company_issued: boolean;
  company_id: string | null;
  user_id: string;
  published: boolean;
  published_at: string | null;
  updated_at: string;
  public_url: string;
}

export interface SectionRow {
  id: string;
  display_order?: number;
  [key: string]: unknown;
}

export interface ProfileContent {
  display_name: string;
  title: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  about: string | null;
  additional_info?: string | null;
  type: ProfileType;
  slug: string;
  photo_asset_id: string | null;
  cover_asset_id?: string | null;
  theme?: ProfileTheme;
  company_id: string | null;
  visiting: {
    business_name: string | null;
    business_logo_asset_id: string | null;
    business_description: string | null;
    industry: string | null;
    whatsapp: string | null;
    website: string | null;
    address: string | null;
    maps_url: string | null;
    hours: { day: string; time: string }[] | null;
  } | null;
  resume: {
    objective: string | null;
    summary: string | null;
    experience_years: number | null;
    current_company: string | null;
    resume_asset_id: string | null;
    availability: string | null;
    portfolio_url: string | null;
    whatsapp: string | null;
  } | null;
  sections: Record<string, SectionRow[]>;
  company: { name: string; logo_asset_id: string | null; website: string | null; brand_primary: string; brand_accent: string } | null;
}

export interface ProfileDetail extends ProfileSummary {
  content: ProfileContent;
  privacy: Record<string, FieldRule>;
  my_role: "admin" | "owner" | "company";
  editable_fields: string[] | null;
  qr_codes: QRCodeInfo[];
  reviews: { decision: string; remarks: string | null; created_at: string }[];
  photo_url: string | null;
  cover_url?: string | null;
  has_unpublished_changes: boolean;
}

export type ProfileTheme = "classic" | "signature";

/** Optional company brochure (PDF, PNG or JPEG, served byte-for-byte through short-lived signed links). */
export interface Brochure {
  asset_id: string;
  name: string;
  mime: string;
  bytes: number;
  view_url: string;
  download_url: string;
}

export interface PublicProfile {
  result: "ok" | "restricted";
  slug: string;
  type: ProfileType;
  display_name?: string;
  can_request_access?: boolean;
  visibility?: Visibility;
  noindex?: boolean;
  content?: ProfileContent;
  photo_url?: string | null;
  cover_url?: string | null;
  logo_url?: string | null;
  gallery?: { url: string | null; caption: string | null }[];
  brochure?: Brochure | null;
  has_resume_file?: boolean;
  page_url?: string;
  published_at?: string;
}

// ----- card layout (mirrors services/templates.py build_layout) -----
export type LayoutElement =
  | { type: "rect"; x: number; y: number; w: number; h: number; fill: string; r?: number }
  | { type: "poly"; points: [number, number][]; fill: string }
  | { type: "text"; x: number; y: number; text: string; font: string; size: number; color: string; align: "left" | "center" | "right" }
  | { type: "image"; x: number; y: number; w: number; h: number; asset_id: string; fit: "cover" | "contain"; shape: "rect" | "circle" | "rounded"; src_w: number; src_h: number }
  | { type: "qr"; x: number; y: number; size: number; rows: string[]; dark: string; light?: string; quiet: number };

export interface CardSide {
  background: string;
  elements: LayoutElement[];
}

export interface CardLayout {
  version: number;
  orientation: "landscape" | "portrait";
  width_mm: number;
  height_mm: number;
  bleed_mm: number;
  safe_mm: number;
  corner_radius_mm: number;
  thickness_mm: number;
  qr_url: string;
  settings: CardSettings;
  front: CardSide;
  back: CardSide;
  warnings: string[];
  notices?: string[];
  asset_urls?: Record<string, string>;
  color_mode?: string;
  template?: string;
}

export type CardFont = "vera" | "poppins" | "crimson" | "inter" | "fjalla";

export interface CardSettings {
  background_color: string;
  primary_color: string;
  accent_color: string;
  text_color: string;
  font_family: CardFont;
  name_font?: CardFont | "";
  show_photo: boolean;
  show_logo: boolean;
  show_email: boolean;
  show_phone: boolean;
  show_whatsapp: boolean;
  show_website: boolean;
  show_location: boolean;
  tagline: string;
  show_brand: boolean;
  qr_style: "standard" | "gold_panel" | "gold_on_black";
  text_scale: number;
  text_align: "" | "left" | "center" | "right";
}

export interface Template {
  id: string;
  code: string;
  name: string;
  description: string | null;
  type: ProfileType;
  orientation: "landscape" | "portrait";
  premium: boolean;
  active: boolean;
  sort_order: number;
  version_id: string | null;
  version: number | null;
  defaults: CardSettings;
  use_company_brand: boolean;
  supports_align?: boolean;
  locked?: boolean;
  default?: boolean;
}

export interface QrCheck {
  status: "pass" | "fail" | "unavailable";
  expected: string;
  decoded?: Record<string, string[]>;
  detail: string;
}

export interface Design {
  id: string;
  profile_id: string;
  profile_name?: string | null;
  company_issued?: boolean;
  name: string;
  status: ReviewStatus;
  version: number;
  settings: Partial<CardSettings>;
  qr_code_id: string | null;
  template: { id: string; code: string; name: string; orientation: string; version: number };
  review_remarks: string | null;
  submitted_at: string | null;
  approved_at: string | null;
  orderable: boolean;
  brand_optional?: boolean;
  created_at: string;
  updated_at: string;
  layout?: CardLayout;
  profile?: { display_name: string; type: ProfileType };
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  material: string;
  finish: "matte" | "glossy";
  price_paise: number;
  tiers: { min_qty: number; unit_price_paise: number }[];
  active?: boolean;
}

export interface Quote {
  lines: { product_id: string; product: string; finish: string; quantity: number; list_price_paise: number; unit_price_paise: number; total_paise: number }[];
  subtotal_paise: number;
  discount_paise: number;
  shipping_paise: number;
  tax_paise: number;
  gst_percent: number;
  total_paise: number;
  currency: string;
}

export interface Address {
  id?: string;
  recipient: string;
  phone: string;
  line1: string;
  line2?: string | null;
  city: string;
  state: string;
  postal_code: string;
  country?: string;
  is_default?: boolean;
}

export interface OrderSummary {
  id: string;
  order_number: string;
  status: OrderStatus;
  payment_status: string;
  subtotal_paise: number;
  discount_paise: number;
  tax_paise: number;
  shipping_paise: number;
  total_paise: number;
  currency: string;
  company_id: string | null;
  created_at: string;
  paid_at: string | null;
  item_count: number;
  simulated_payment: boolean;
}

export interface OrderAction {
  action: "pay" | "cancel" | "confirm_delivery" | "request_reprint" | "invoice" | "queue" | "ship" | "deliver" | "reprint" | "refund" | "authorize_credit";
  label: string;
  destructive?: boolean;
  max_paise?: number;
}

export interface OrderDetail extends OrderSummary {
  shipping: Address;
  customer_notes: string | null;
  cancel_reason: string | null;
  customer: { id: string; name: string; email: string };
  items: { id: string; design_id: string; profile_id: string; design_version: number; template: string | null; orientation: string | null; finish: string; quantity: number; unit_price_paise: number; list_price_paise: number; total_paise: number; status: string }[];
  payments: { id: string; gateway: string; is_simulated: boolean; gateway_order_id: string; gateway_payment_id: string | null; amount_paise: number; refunded_paise: number; status: string; method: string | null; paid_at: string | null }[];
  history: { old_status: string | null; new_status: string; remarks: string | null; created_at: string }[];
  shipments: { courier: string; tracking_number: string; tracking_url: string | null; status: string; dispatched_at: string | null; delivered_at: string | null; estimated_delivery: string | null }[];
  invoice: { number: string; issued_at: string } | null;
  /** Actions permitted right now, computed by the backend state machine (customer view or admin view). */
  actions: OrderAction[];
  admin_notes?: string | null;
  print_jobs?: { id: string; order_item_id: string; status: string; qc_status: string | null; operator_id: string | null; quantity: number; rejected_quantity: number; notes: string | null; reprint_of_id: string | null }[];
}

export interface CheckoutParams {
  gateway: "mock" | "razorpay";
  simulated: boolean;
  key_id: string;
  gateway_order_id: string;
  amount_paise: number;
  currency: string;
  order_number: string;
  prefill: { name: string; email: string; contact: string | null };
}

export interface Analytics {
  days: number;
  views: number;
  unique_visitors: number;
  qr_scans: number;
  contact_clicks: number;
  vcard_downloads: number;
  resume_downloads: number;
  by_source: Record<string, number>;
  daily: { date: string; views: number; scans: number }[];
}

export interface Notification {
  id: string;
  title: string;
  message: string;
  type: string;
  link: string | null;
  read: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Company {
  id: string;
  name: string;
  slug: string;
  industry: string | null;
  website: string | null;
  email: string;
  phone: string | null;
  address: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  gstin: string | null;
  employee_count: string | null;
  brand_primary: string;
  brand_accent: string;
  status: "pending" | "approved" | "rejected" | "suspended";
  employee_editable_fields: string[];
  verification_notes: string | null;
  verified_at: string | null;
  logo_asset_id: string | null;
  logo_url: string | null;
  created_at: string;
  my_role?: "admin" | "member";
}

export interface Member {
  id: string;
  user_id: string;
  name: string;
  email: string;
  phone: string | null;
  employee_code: string | null;
  designation: string | null;
  department: { id: string; name: string } | null;
  role: "admin" | "member";
  status: "active" | "departed";
  joined_at: string | null;
  departed_at: string | null;
  company_profiles: { id: string; type: ProfileType; status: ReviewStatus; visibility: Visibility; slug: string }[];
}

export interface PrintJob {
  id: string;
  order_id: string;
  order_number: string;
  order_status: OrderStatus;
  order_item_id: string;
  status: "queued" | "printing" | "qc" | "passed" | "failed";
  qc_status: string | null;
  quantity: number;
  rejected_quantity: number;
  finish: string;
  template: string | null;
  orientation: string | null;
  notes: string | null;
  reprint_of_id: string | null;
  operator_id: string | null;
  created_at: string;
  completed_at: string | null;
  files?: Record<string, string>;
  spec?: { width_mm: number; height_mm: number; bleed_mm: number; thickness_mm: number; corner_radius_mm: number; color_mode: string; min_dpi: number };
  shipping?: Address;
}

export const PRIVACY_FIELDS = [
  "email", "phone", "whatsapp", "location", "photo", "social_links", "attachments", "about", "education",
  "experience", "skills", "projects", "certifications", "achievements", "languages", "services", "hours", "gallery",
] as const;
