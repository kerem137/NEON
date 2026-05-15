import axios from "axios";

const api = axios.create({
    baseURL: "http://localhost:8000/v1",
    headers: {
        "Content-Type": "application/json",
        "X-API-Key": import.meta.env.VITE_NEON_API_KEY || "neon-dev-key-001",
    },
    timeout: 15_000,
});

// ─── Types ──────────────────────────────────────────────────────────────────

export interface AuditLogItem {
    id: string;
    user_id: string;
    session_id: string;
    timestamp: string;
    endpoint: string;
    method: string;
    status_code: number;
    status: string;
    entity_count: number;
    llm_model: string | null;
    latency_ms: number | null;
    error_detail: string | null;
}

export interface AuditLogPage {
    items: AuditLogItem[];
    total: number;
    page: number;
    page_size: number;
    total_pages: number;
}

export interface UsageItem {
    tenant_id: string;
    billing_month: string;
    api_calls: number;
    bytes_processed: number;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    pii_entities_masked: number;
    created_at: string;
    updated_at: string;
}

export interface UsageSummary {
    tenant_id: string;
    records: UsageItem[];
    total_api_calls: number;
    total_bytes_processed: number;
    total_tokens: number;
}

// ─── API Calls ──────────────────────────────────────────────────────────────

export async function fetchAuditLogs(
    page = 1,
    pageSize = 20,
    status?: string
): Promise<AuditLogPage> {
    const params: Record<string, string | number> = { page, page_size: pageSize };
    if (status) params.status = status;
    const { data } = await api.get<AuditLogPage>("/audit", { params });
    return data;
}

export async function fetchUsage(billingMonth?: string): Promise<UsageSummary> {
    const params: Record<string, string> = {};
    if (billingMonth) params.billing_month = billingMonth;
    const { data } = await api.get<UsageSummary>("/usage", { params });
    return data;
}

export default api;
