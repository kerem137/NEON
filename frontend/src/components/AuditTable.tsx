import { useEffect, useState } from "react";
import { fetchAuditLogs, type AuditLogItem, type AuditLogPage } from "../services/api";

const STATUS_COLORS: Record<string, string> = {
    success: "bg-emerald-500/20 text-emerald-400",
    error: "bg-rose-500/20 text-rose-400",
    rate_limited: "bg-amber-500/20 text-amber-400",
};

export default function AuditTable() {
    const [data, setData] = useState<AuditLogPage | null>(null);
    const [page, setPage] = useState(1);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [statusFilter, setStatusFilter] = useState<string>("");

    useEffect(() => {
        let cancelled = false;
        setLoading(true);
        setError(null);

        fetchAuditLogs(page, 15, statusFilter || undefined)
            .then((res) => {
                if (!cancelled) setData(res);
            })
            .catch((err) => {
                if (!cancelled) setError(err.message || "Failed to fetch audit logs");
            })
            .finally(() => {
                if (!cancelled) setLoading(false);
            });

        return () => {
            cancelled = true;
        };
    }, [page, statusFilter]);

    return (
        <div className="rounded-2xl border border-surface-800 bg-surface-900/60 backdrop-blur-sm overflow-hidden">
            {/* Header */}
            <div className="flex items-center justify-between px-6 py-4 border-b border-surface-800">
                <div>
                    <h2 className="text-lg font-semibold text-white">Audit Trail</h2>
                    <p className="text-sm text-surface-700 mt-0.5">
                        {data ? `${data.total} total records` : "Loading…"}
                    </p>
                </div>
                <select
                    value={statusFilter}
                    onChange={(e) => {
                        setStatusFilter(e.target.value);
                        setPage(1);
                    }}
                    className="rounded-lg border border-surface-700 bg-surface-800 px-3 py-1.5 text-sm text-surface-200 outline-none focus:border-neon-500 transition-colors"
                >
                    <option value="">All Statuses</option>
                    <option value="success">Success</option>
                    <option value="error">Error</option>
                    <option value="rate_limited">Rate Limited</option>
                </select>
            </div>

            {/* Error */}
            {error && (
                <div className="px-6 py-4 text-rose-400 text-sm bg-rose-500/10">
                    ⚠ {error}
                </div>
            )}

            {/* Table */}
            <div className="overflow-x-auto">
                <table className="w-full text-sm">
                    <thead>
                        <tr className="text-left text-xs uppercase tracking-wider text-surface-700 border-b border-surface-800">
                            <th className="px-6 py-3 font-medium">Timestamp</th>
                            <th className="px-6 py-3 font-medium">User</th>
                            <th className="px-6 py-3 font-medium">Status</th>
                            <th className="px-6 py-3 font-medium text-center">PII Entities</th>
                            <th className="px-6 py-3 font-medium">Model</th>
                            <th className="px-6 py-3 font-medium text-right">Latency</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-surface-800/60">
                        {loading ? (
                            <tr>
                                <td colSpan={6} className="px-6 py-12 text-center text-surface-700">
                                    <div className="inline-block h-5 w-5 animate-spin rounded-full border-2 border-neon-500 border-t-transparent" />
                                    <span className="ml-3">Loading…</span>
                                </td>
                            </tr>
                        ) : data && data.items.length > 0 ? (
                            data.items.map((row) => (
                                <AuditRow key={row.id} row={row} />
                            ))
                        ) : (
                            <tr>
                                <td colSpan={6} className="px-6 py-12 text-center text-surface-700">
                                    No audit logs found.
                                </td>
                            </tr>
                        )}
                    </tbody>
                </table>
            </div>

            {/* Pagination */}
            {data && data.total_pages > 1 && (
                <div className="flex items-center justify-between px-6 py-3 border-t border-surface-800">
                    <span className="text-xs text-surface-700">
                        Page {data.page} of {data.total_pages}
                    </span>
                    <div className="flex gap-2">
                        <button
                            disabled={page <= 1}
                            onClick={() => setPage((p) => p - 1)}
                            className="rounded-lg border border-surface-700 bg-surface-800 px-3 py-1 text-xs text-surface-200 disabled:opacity-30 hover:border-neon-500 transition-colors"
                        >
                            ← Prev
                        </button>
                        <button
                            disabled={page >= (data?.total_pages ?? 1)}
                            onClick={() => setPage((p) => p + 1)}
                            className="rounded-lg border border-surface-700 bg-surface-800 px-3 py-1 text-xs text-surface-200 disabled:opacity-30 hover:border-neon-500 transition-colors"
                        >
                            Next →
                        </button>
                    </div>
                </div>
            )}
        </div>
    );
}

function AuditRow({ row }: { row: AuditLogItem }) {
    const ts = new Date(row.timestamp);
    const timeStr = ts.toLocaleString("en-GB", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    });
    const badge = STATUS_COLORS[row.status] ?? "bg-surface-700/30 text-surface-200";

    return (
        <tr className="hover:bg-surface-800/40 transition-colors">
            <td className="px-6 py-3 whitespace-nowrap font-mono text-xs text-surface-200">
                {timeStr}
            </td>
            <td className="px-6 py-3 whitespace-nowrap text-surface-200">
                {row.user_id}
            </td>
            <td className="px-6 py-3 whitespace-nowrap">
                <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${badge}`}>
                    {row.status}
                </span>
            </td>
            <td className="px-6 py-3 text-center">
                {row.entity_count > 0 ? (
                    <span className="inline-flex items-center justify-center h-6 min-w-[1.5rem] rounded-full bg-neon-500/20 text-neon-400 text-xs font-semibold px-2">
                        {row.entity_count}
                    </span>
                ) : (
                    <span className="text-surface-700">—</span>
                )}
            </td>
            <td className="px-6 py-3 whitespace-nowrap text-xs text-surface-700">
                {row.llm_model ?? "—"}
            </td>
            <td className="px-6 py-3 whitespace-nowrap text-right font-mono text-xs">
                {row.latency_ms != null ? (
                    <span className={row.latency_ms > 2000 ? "text-amber-400" : "text-emerald-400"}>
                        {row.latency_ms.toFixed(0)}ms
                    </span>
                ) : (
                    <span className="text-surface-700">—</span>
                )}
            </td>
        </tr>
    );
}
