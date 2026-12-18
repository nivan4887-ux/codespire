export interface ApiEnvelope<T> {
  success: boolean;
  message: string;
  data: T;
}

export interface ApiErrorEnvelope {
  success: false;
  message: string;
  detail: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
  created_at: string;
}

export interface AuthTokenData {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface Profile {
  user_id: string;
  full_name: string;
  education: string;
  degree: string;
  university: string;
  graduation_year: number | null;
  skills: string[];
  experience_years: number;
  experience_description: string;
  preferred_roles: string[];
  preferred_locations: string[];
  preferred_salary: string;
  employment_type: string;
  contact_details?: Record<string, string>;
  eligibility_answers?: Record<string, unknown>;
  automation_preferences?: {
    auto_prepare_on_approve?: boolean;
    auto_execute_on_approve?: boolean;
    min_match_score_to_notify?: number;
  };
  profile_warnings?: string[];
  onboarding_completed?: boolean;
  updated_at: string;
}

export interface ProfilePayload {
  full_name: string;
  education: string;
  degree: string;
  university: string;
  graduation_year: number | null;
  skills: string[];
  experience_years: number;
  experience_description: string;
  preferred_roles: string[];
  preferred_locations: string[];
  preferred_salary: string;
  employment_type: string;
  contact_details?: Record<string, string>;
  eligibility_answers?: Record<string, unknown>;
  automation_preferences?: Record<string, unknown>;
  onboarding_completed?: boolean;
}

export interface ExtractedProfilePreview {
  extracted: {
    full_name: string | null;
    phone: string | null;
    email: string | null;
    account_email: string;
    email_mismatch: boolean;
    location: string | null;
    education: string | null;
    degree: string | null;
    university: string | null;
    graduation_year: number | null;
    technical_skills: string[];
    soft_skills: string[];
    work_experience: string[];
    internships: string[];
    projects: string[];
    certifications: string[];
    experience_years: number | null;
    experience_description: string;
  };
  suggestions: {
    preferred_roles: string[];
    job_categories: string[];
    role_types: string[];
  };
  field_confidence: Record<string, string>;
  needs_review: string[];
}

export interface Resume {
  id: string;
  user_id: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  extracted_text: string;
  extracted_text_preview: string;
  skills_extracted: string[];
  skill_extraction_mode: string;
  extraction_warnings?: string[];
  extracted_profile?: ExtractedProfilePreview;
  uploaded_at: string;
}

export type ApplicationMethod =
  | 'DIRECT_FORM'
  | 'GOOGLE_FORM'
  | 'EMAIL'
  | 'FORM_THEN_EMAIL'
  | 'MANUAL'
  | 'UNKNOWN';

export interface Job {
  id: string;
  external_job_id: string;
  title: string;
  company: string;
  location: string;
  description: string;
  requirements: string[];
  employment_type: string;
  source: string;
  ats_type?: string;
  application_method?: ApplicationMethod;
  application_instructions?: string;
  verified_recipient_email?: string | null;
  form_url?: string | null;
  requires_form?: boolean;
  requires_email?: boolean;
  application_channel?: string;
  application_email?: string | null;
  job_url: string;
  is_demo: boolean;
  is_active?: boolean;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
  posted_at: string | null;
}

export interface JobListData {
  items: Job[];
  total: number;
  limit: number;
  skip: number;
}

export interface JobSyncResult {
  boards_requested: string[];
  greenhouse_boards?: string[];
  lever_boards?: string[];
  boards_succeeded: string[];
  board_errors: string[];
  used_demo_fallback: boolean;
  fetched_count: number;
  inserted_count: number;
  updated_count: number;
  unchanged_count?: number;
  notifications_created?: number;
  total_jobs: number;
  last_synced_at?: string;
}

export interface LastSyncInfo {
  id: string;
  trigger: string;
  started_at: string;
  finished_at: string;
  sources_checked: string[];
  boards_succeeded: string[];
  board_errors: string[];
  used_demo_fallback: boolean;
  new_jobs_count: number;
  updated_jobs_count: number;
}

export type PriorityTier = 'High Priority' | 'Good Match' | 'Low Match';

export interface JobMatch {
  id: string;
  user_id: string;
  job_id: string;
  job: Job;
  match_score: number;
  matched_skills: string[];
  missing_skills: string[];
  experience_compatibility: string;
  explanation: string;
  eligibility_warnings: string[];
  hard_eligibility_passed?: boolean;
  disqualifiers?: string[];
  priority_score?: number;
  priority_tier?: PriorityTier;
  score_breakdown: Record<string, number>;
  matching_mode: string;
  created_at: string;
}

export interface JobMatchListData {
  items: JobMatch[];
  total: number;
}

export type ApprovalStatus = 'approved' | 'rejected';

export interface JobSummary {
  id: string;
  title: string;
  company: string;
  location: string;
  employment_type: string;
  source: string;
  is_demo: boolean;
  job_url: string;
}

export interface ApprovalWorkflow {
  stage: string;
  queued: boolean;
  task_id: string | null;
  reason: string;
}

export interface Approval {
  id: string;
  user_id: string;
  job_id: string;
  status: ApprovalStatus;
  job: JobSummary | null;
  application?: ApplicationRecord | null;
  workflow?: ApprovalWorkflow | null;
  created_at: string;
  updated_at: string;
}

export interface ApprovalListData {
  items: Approval[];
  total: number;
}

export type ApplicationStatus =
  | 'Discovered'
  | 'Recommended'
  | 'Approved'
  | 'Preparing'
  | 'Prepared'
  | 'Ready for Automation'
  | 'Ready for Review'
  | 'Running'
  | 'Needs User Action'
  | 'Submitted'
  | 'Interview'
  | 'Rejected'
  | 'Withdrawn'
  | 'Failed';

export const APPLICATION_STATUSES: ApplicationStatus[] = [
  'Discovered',
  'Recommended',
  'Approved',
  'Preparing',
  'Prepared',
  'Ready for Automation',
  'Ready for Review',
  'Running',
  'Needs User Action',
  'Submitted',
  'Interview',
  'Rejected',
  'Withdrawn',
  'Failed',
];

export interface PendingQuestion {
  key: string;
  label: string;
  reason: string;
}

export interface ApplicationRecord {
  id: string;
  user_id: string;
  job_id: string;
  status: ApplicationStatus;
  tailored_resume: string;
  cover_letter: string;
  generation_mode: string;
  application_method?: ApplicationMethod;
  application_instructions?: string;
  verified_recipient_email?: string | null;
  form_url?: string | null;
  form_status?: string;
  form_submission_evidence?: Record<string, unknown> | null;
  email_status?: string;
  email_subject?: string | null;
  email_body?: string | null;
  email_sent_at?: string | null;
  resume_attachment_id?: string | null;
  resume_attachment_filename?: string | null;
  submission_channel?: string;
  submission_verified?: boolean;
  confirmation_reference?: string | null;
  confirmation_url?: string | null;
  confirmation_message_id?: string | null;
  submitted_at?: string | null;
  pending_questions?: PendingQuestion[];
  last_error?: string | null;
  job: JobSummary | null;
  created_at: string;
  updated_at: string;
}

export interface ApplicationListData {
  items: ApplicationRecord[];
  total: number;
}

export interface ExecutionEvent {
  id: string;
  application_id: string;
  user_id: string;
  event_type: string;
  message: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface EmailDraft {
  required?: boolean;
  application_method?: ApplicationMethod;
  to: string;
  subject: string;
  body: string;
  attachment_filename: string | null;
  attachment_available: boolean;
  is_demo_job: boolean;
  sent: boolean;
  message_id?: string | null;
  form_completed?: boolean;
}

export interface JobSource {
  id: string;
  source_type: 'greenhouse' | 'lever';
  identifier: string;
  company_name: string;
  enabled: boolean;
  poll_interval_minutes: number;
  last_polled_at: string | null;
  last_status: string;
  consecutive_failures: number;
  created_at: string | null;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  type: string;
  title: string;
  message: string;
  job_id: string | null;
  application_id: string | null;
  match_score: number | null;
  company: string | null;
  role_title: string | null;
  read: boolean;
  created_at: string;
}

export interface NotificationListData {
  items: NotificationItem[];
  total: number;
  unread_count: number;
}

export interface GmailStatus {
  oauth_configured: boolean;
  connected: boolean;
  email_address: string | null;
  scopes: string[];
  connected_at?: string | null;
}

export interface HealthData {
  status: string;
  version: string;
  database: {
    connected: boolean;
    status: string;
    database_name: string;
  };
  ai_matching: {
    gemini_configured: boolean;
    mode: string;
  };
  job_discovery: {
    greenhouse_boards_configured: number;
    demo_fallback_enabled: boolean;
  };
}
