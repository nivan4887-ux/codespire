import axios, { AxiosError } from 'axios';
import type {
  ApiEnvelope,
  ApiErrorEnvelope,
  ApplicationListData,
  ApplicationRecord,
  ApplicationStatus,
  Approval,
  ApprovalListData,
  ApprovalStatus,
  AuthTokenData,
  EmailDraft,
  ExecutionEvent,
  GmailStatus,
  HealthData,
  Job,
  JobListData,
  JobMatchListData,
  JobSource,
  JobSyncResult,
  LastSyncInfo,
  NotificationItem,
  NotificationListData,
  Profile,
  ProfilePayload,
  Resume,
  User,
} from '../types/api';

const TOKEN_STORAGE_KEY = 'applyflow_access_token';
export const API_BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, '') ||
  'http://localhost:8000';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 20000,
});

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage quota errors
  }
}

apiClient.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

type UnauthorizedListener = () => void;
let unauthorizedListener: UnauthorizedListener | null = null;

export function setUnauthorizedListener(listener: UnauthorizedListener | null): void {
  unauthorizedListener = listener;
}

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorEnvelope>) => {
    const status = error.response?.status;
    const url = error.config?.url || '';
    const isAuthAttempt = url.includes('/auth/login') || url.includes('/auth/register');
    if (status === 401 && !isAuthAttempt && getStoredToken()) {
      setStoredToken(null);
      unauthorizedListener?.();
    }
    return Promise.reject(error);
  },
);

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(message: string, status: number, detail?: string) {
    super(detail || message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail || message;
  }
}

function unwrapError(err: unknown): never {
  if (axios.isAxiosError(err)) {
    const axiosErr = err as AxiosError<ApiErrorEnvelope>;
    if (!axiosErr.response) {
      if (axiosErr.code === 'ECONNABORTED') {
        throw new ApiError(
          'Request timed out',
          0,
          'The backend took too long to respond on ' + API_BASE_URL + '. Please try again.',
        );
      }
      throw new ApiError(
        'Network or CORS error',
        0,
        'Unable to reach the ApplyFlow backend at ' +
          API_BASE_URL +
          '. Confirm the server is running and CORS allows ' +
          window.location.origin +
          '.',
      );
    }
    const payload = axiosErr.response.data;
    throw new ApiError(
      payload?.message || 'Request failed',
      axiosErr.response.status,
      payload?.detail || payload?.message || axiosErr.message,
    );
  }
  if (err instanceof ApiError) throw err;
  throw new ApiError('Unexpected error', 500, err instanceof Error ? err.message : 'Something went wrong');
}

// --- Health ---
export async function fetchHealth(): Promise<HealthData> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<HealthData>>('/health');
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Auth ---
export async function registerUser(payload: {
  name: string;
  email: string;
  password: string;
}): Promise<AuthTokenData> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<AuthTokenData>>('/auth/register', payload);
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function loginUser(payload: {
  email: string;
  password: string;
}): Promise<AuthTokenData> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<AuthTokenData>>('/auth/login', payload);
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchCurrentUser(): Promise<User> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<User>>('/auth/me');
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Profile ---
export async function fetchProfile(): Promise<Profile | null> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<Profile>>('/profile');
    return data.data;
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 404) {
      return null;
    }
    unwrapError(err);
  }
}

export async function createProfile(payload: ProfilePayload): Promise<Profile> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<Profile>>('/profile', payload);
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function updateProfile(payload: Partial<ProfilePayload>): Promise<Profile> {
  try {
    const { data } = await apiClient.put<ApiEnvelope<Profile>>('/profile', payload);
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Resume ---
export async function uploadResume(
  file: File,
  onProgress?: (percent: number) => void,
): Promise<Resume> {
  try {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post<ApiEnvelope<Resume>>('/resume/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (event) => {
        if (onProgress && event.total) {
          onProgress(Math.round((event.loaded * 100) / event.total));
        }
      },
    });
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchResumes(): Promise<Resume[]> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<Resume[]>>('/resume');
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function deleteResume(resumeId: string): Promise<{ deleted_id: string; filename: string }> {
  try {
    const { data } = await apiClient.delete<ApiEnvelope<{ deleted_id: string; filename: string }>>(
      `/resume/${resumeId}`,
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Jobs & Matching ---
export async function fetchJobs(params?: {
  role?: string;
  location?: string;
  employment_type?: string;
  source?: string;
  limit?: number;
  skip?: number;
}): Promise<JobListData> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<JobListData>>('/jobs', { params });
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchJobById(jobId: string): Promise<Job> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<Job>>(`/jobs/${jobId}`);
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchMatchedJobs(params?: {
  min_score?: number;
  limit?: number;
  use_ai?: boolean;
}): Promise<JobMatchListData> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<JobMatchListData>>('/jobs/matched', { params });
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function syncJobs(payload?: {
  boards?: string[];
  include_demo_fallback?: boolean;
}): Promise<JobSyncResult> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<JobSyncResult>>('/jobs/sync', payload || {});
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Approvals ---
export async function recordApproval(
  jobId: string,
  status: ApprovalStatus,
  options?: { auto_prepare?: boolean; authorize_auto_apply?: boolean },
): Promise<Approval> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<Approval>>(`/approvals/${jobId}`, {
      status,
      ...(options || {}),
    });
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchApprovals(status?: ApprovalStatus): Promise<ApprovalListData> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<ApprovalListData>>('/approvals', {
      params: status ? { status } : undefined,
    });
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Applications ---
export async function prepareApplication(jobId: string): Promise<ApplicationRecord> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<ApplicationRecord>>(
      `/applications/prepare/${jobId}`,
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchApplications(): Promise<ApplicationListData> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<ApplicationListData>>('/applications');
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchApplicationById(applicationId: string): Promise<ApplicationRecord> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<ApplicationRecord>>(
      `/applications/${applicationId}`,
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function updateApplicationStatus(
  applicationId: string,
  status: ApplicationStatus,
): Promise<ApplicationRecord> {
  try {
    const { data } = await apiClient.patch<ApiEnvelope<ApplicationRecord>>(
      `/applications/${applicationId}/status`,
      { status },
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Phase 3: Sync status & Job Sources ---
export async function fetchLastSyncStatus(): Promise<LastSyncInfo | null> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<{ last_sync: LastSyncInfo | null }>>(
      '/jobs/sync/status',
    );
    return data.data.last_sync;
  } catch {
    return null;
  }
}

export async function fetchJobSources(): Promise<JobSource[]> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<{ items: JobSource[]; total: number }>>(
      '/sources',
    );
    return data.data.items;
  } catch (err) {
    unwrapError(err);
  }
}

export async function addJobSource(payload: {
  source_type: 'greenhouse' | 'lever';
  identifier: string;
  company_name?: string;
}): Promise<JobSource> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<JobSource>>('/sources', payload);
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function toggleJobSource(sourceId: string, enabled: boolean): Promise<JobSource> {
  try {
    const { data } = await apiClient.patch<ApiEnvelope<JobSource>>(`/sources/${sourceId}`, {
      enabled,
    });
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Phase 3: Notifications ---
export async function fetchNotifications(unreadOnly = false): Promise<NotificationListData> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<NotificationListData>>('/notifications', {
      params: unreadOnly ? { unread_only: true } : undefined,
    });
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function markNotificationRead(id: string): Promise<NotificationItem> {
  try {
    const { data } = await apiClient.patch<ApiEnvelope<NotificationItem>>(
      `/notifications/${id}/read`,
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function markAllNotificationsRead(): Promise<void> {
  try {
    await apiClient.post('/notifications/read-all');
  } catch (err) {
    unwrapError(err);
  }
}

// --- Phase 3: Execution Queue, Audit Events & Email Draft/Send ---
export async function fetchApplicationEvents(applicationId: string): Promise<ExecutionEvent[]> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<{ items: ExecutionEvent[]; total: number }>>(
      `/applications/${applicationId}/events`,
    );
    return data.data.items;
  } catch (err) {
    unwrapError(err);
  }
}

export async function executeApplication(applicationId: string): Promise<{ task_id: string }> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<{ task_id: string }>>(
      `/applications/${applicationId}/execute`,
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function resumeApplication(
  applicationId: string,
  answers: Record<string, string>,
): Promise<{ task_id: string }> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<{ task_id: string }>>(
      `/applications/${applicationId}/resume`,
      { answers },
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function fetchEmailDraft(applicationId: string): Promise<EmailDraft> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<EmailDraft>>(
      `/applications/${applicationId}/email-draft`,
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function sendEmailApplication(
  applicationId: string,
  payload: { to?: string; subject?: string; body?: string; authorized: boolean },
): Promise<{ message_id: string; recipient: string }> {
  try {
    const { data } = await apiClient.post<ApiEnvelope<{ message_id: string; recipient: string }>>(
      `/applications/${applicationId}/email-send`,
      payload,
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

// --- Phase 3: Gmail OAuth ---
export async function fetchGmailStatus(): Promise<GmailStatus> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<GmailStatus>>('/integrations/gmail/status');
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function connectGmail(): Promise<{ auth_url: string }> {
  try {
    const { data } = await apiClient.get<ApiEnvelope<{ auth_url: string }>>(
      '/integrations/gmail/connect',
    );
    return data.data;
  } catch (err) {
    unwrapError(err);
  }
}

export async function disconnectGmail(): Promise<void> {
  try {
    await apiClient.post('/integrations/gmail/disconnect');
  } catch (err) {
    unwrapError(err);
  }
}
