import type { Job, JobPage, JobStatus } from "../../domain/types";

export interface AdminTrend {
  date: string;
  label: string;
  succeeded: number;
  failed: number;
  images: number;
  submitted: number;
}
export interface AdminOverview {
  users: number;
  channels: number;
  models: number;
  queued: number;
  running: number;
  succeeded_today: number;
  failed_today: number;
  daily_site_used: number;
  daily_site_reserved: number;
  trend: AdminTrend[];
  statuses: { status: JobStatus; count: number }[];
  model_usage: { model: string; count: number }[];
  success_rate: number | null;
  average_duration_seconds: number | null;
  total_images: number;
}

export interface ChannelInput {
  name: string;
  protocol: string;
  base_url: string;
  reference_field: "image" | "image[]";
  priority: number;
  enabled: boolean;
  api_key: string;
}
export interface AdminChannel extends Omit<ChannelInput, "api_key"> {
  id: number;
  has_api_key: boolean;
  capabilities: ChannelPreset['capabilities'];
}
export interface ModelInput {
  name: string;
  channel_id: number;
  upstream_model: string;
  sizes: string[];
  max_images: number;
  enabled: boolean;
  is_default: boolean;
  supports_reference: boolean;
  quality_options: ("low" | "medium" | "high")[];
  background_options: ("opaque" | "transparent")[];
}
export interface AdminModel extends ModelInput {
  id: number;
}
export interface CatalogModel extends Omit<ModelInput, "channel_id"> {
  configured: boolean;
  image_candidate: boolean;
  missing: boolean;
}
export interface TemplateInput {
  name: string;
  category: string;
  prompt: string;
  requires_reference: boolean;
  enabled: boolean;
  order: number;
}
export interface AdminTemplate extends TemplateInput {
  id: number;
  example_image_url: string | null;
}
export interface AdminPolicy {
  daily_user_limit: number;
  daily_site_limit: number;
}
export interface AdminJob extends Job {
  username: string;
  channel_id: number | null;
  channel_name: string;
  upstream_model: string;
  started_at: string | null;
  finished_at: string | null;
  duration_seconds: number | null;
  has_reference: boolean;
  actual_count: number;
  quota_exempt: boolean;
  quality?: "auto" | "low" | "medium" | "high";
  background?: "auto" | "opaque" | "transparent";
}
export interface AdminJobPage extends Omit<JobPage, "items"> {
  items: AdminJob[];
  total: number;
  page: number;
  page_size: number;
}
export type AdminEditorSelection =
  | { section: "channels"; item: AdminChannel | null; removing?: boolean }
  | { section: "templates"; item: AdminTemplate | null; removing?: boolean };

export interface ChannelPreset {
  id: string;
  name: string;
  protocol: string;
  protocol_label: string;
  base_url: string;
  reference_field: "image" | "image[]";
  description: string;
  docs_url: string;
  discovery_mode: "remote" | "builtin";
  discovery_notice: string;
  capabilities: {
    max_images: number;
    reference: boolean;
    quality_options: ("low" | "medium" | "high")[];
    background_options: ("opaque" | "transparent")[];
  };
}
export interface CatalogResponse {
  models: CatalogModel[];
  source: "remote" | "builtin";
  notice: string;
}
