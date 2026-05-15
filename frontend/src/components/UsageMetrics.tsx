import { useEffect, useState } from "react";
import { fetchUsage, type UsageSummary } from "../services/api";

function formatNumber(n: number): string {
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
    if (n >= 1_000) return (n / 1_000).toFixed(1) + "K";
    return n.toLocaleString();
}

function formatBytes(bytes: number): string {
    if (bytes >= 1_073_741_824) return (bytes / 1_073_741_824).toFixed(1) + " GB";
    if (bytes >= 1_048_576) return (bytes / 1_048_576).toFixed(1) + " MB";
    if (bytes >= 1_024) return (bytes / 1_024).toFixed(1) + " KB";
    return bytes + " B";
}

interface MetricCardProps {
    label: string;
    value: string;
    sub?: string;
    color: string;
    icon: string;
}

function MetricCard({ label, value, sub, color, icon }: MetricCardProps) {
    return (
        <div className="relative overflow-hidden rounded-2xl border border-surface-800 bg-surface-900/60 backdrop-blur-sm p-5 group hover:border-surface-700 transition-all duration-300">
            {/* Glow */}
            <div className={`absolute -top-12 -right-12 h-28 w-28 rounded-full ${color} opacity-10 blur-2xl group-hover:opacity-20 transition-opacity`} />
            <div className="flex items-start justify-between">
                <div>
                    <p className="text-xs font-medium uppercase tracking-wider text-surface-700">{label}</p>
                    <p className="mt-2 text-3xl font-bold text-white">{value}</p>
                    {sub && <p className="mt-1 text-xs text-surface-700">{sub}</p>}
                </div>
                <span className="text-2xl">{icon}</span>
            </div>
        </div>
    );
}

export default function UsageMetrics() {
    const [data, setData] = useState<UsageSummary | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        let cancelled = false;
        setLoading(true);

        fetchUsage()
            .then((res) => {
                if (!cancelled) setData(res);
            })
            .catch((err) => {
                if (!cancelled) setError(err.message || "Failed to fetch usage");
            })
            .finally(() => {
                if (!cancelled) setLoading(false);
            });

        return () => {
            cancelled = true;
        };
    }, []);

    if (loading) {
        return (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {[...Array(4)].map((_, i) => (
                    <div key={i} className="rounded-2xl border border-surface-800 bg-surface-900/60 p-5 animate-pulse">
                        <div className="h-3 w-20 bg-surface-800 rounded mb-4" />
                        <div className="h-8 w-24 bg-surface-800 rounded" />
                    </div>
                ))}
            </div>
        );
    }

    if (error) {
        return (
            <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-5 text-sm text-rose-400">
                ⚠ {error}
            </div>
        );
    }

    if (!data) return null;

    const currentMonth = data.records[0];

    return (
        <div className="space-y-6">
            {/* Summary cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <MetricCard
                    label="Total API Calls"
                    value={formatNumber(data.total_api_calls)}
                    sub={currentMonth ? `${formatNumber(currentMonth.api_calls)} this month` : undefined}
                    color="bg-neon-500"
                    icon="📡"
                />
                <MetricCard
                    label="Data Processed"
                    value={formatBytes(data.total_bytes_processed)}
                    sub={currentMonth ? `${formatBytes(currentMonth.bytes_processed)} this month` : undefined}
                    color="bg-emerald-500"
                    icon="💾"
                />
                <MetricCard
                    label="Total Tokens"
                    value={formatNumber(data.total_tokens)}
                    sub={currentMonth ? `${formatNumber(currentMonth.total_tokens)} this month` : undefined}
                    color="bg-amber-500"
                    icon="🔤"
                />
                <MetricCard
                    label="PII Entities Masked"
                    value={formatNumber(
                        data.records.reduce((s, r) => s + r.pii_entities_masked, 0)
                    )}
                    sub={currentMonth ? `${formatNumber(currentMonth.pii_entities_masked)} this month` : undefined}
                    color="bg-rose-500"
                    icon="🛡️"
                />
            </div>

            {/* Monthly breakdown */}
            {data.records.length > 1 && (
                <div className="rounded-2xl border border-surface-800 bg-surface-900/60 backdrop-blur-sm overflow-hidden">
                    <div className="px-6 py-4 border-b border-surface-800">
                        <h2 className="text-lg font-semibold text-white">Monthly Breakdown</h2>
                    </div>
                    <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                            <thead>
                                <tr className="text-left text-xs uppercase tracking-wider text-surface-700 border-b border-surface-800">
                                    <th className="px-6 py-3 font-medium">Month</th>
                                    <th className="px-6 py-3 font-medium text-right">API Calls</th>
                                    <th className="px-6 py-3 font-medium text-right">Data</th>
                                    <th className="px-6 py-3 font-medium text-right">Prompt Tokens</th>
                                    <th className="px-6 py-3 font-medium text-right">Completion Tokens</th>
                                    <th className="px-6 py-3 font-medium text-right">PII Masked</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-surface-800/60">
                                {data.records.map((rec) => (
                                    <tr key={rec.billing_month} className="hover:bg-surface-800/40 transition-colors">
                                        <td className="px-6 py-3 font-medium text-surface-200">{rec.billing_month}</td>
                                        <td className="px-6 py-3 text-right font-mono text-xs text-surface-200">
                                            {formatNumber(rec.api_calls)}
                                        </td>
                                        <td className="px-6 py-3 text-right font-mono text-xs text-surface-200">
                                            {formatBytes(rec.bytes_processed)}
                                        </td>
                                        <td className="px-6 py-3 text-right font-mono text-xs text-surface-200">
                                            {formatNumber(rec.prompt_tokens)}
                                        </td>
                                        <td className="px-6 py-3 text-right font-mono text-xs text-surface-200">
                                            {formatNumber(rec.completion_tokens)}
                                        </td>
                                        <td className="px-6 py-3 text-right">
                                            <span className="inline-flex items-center justify-center h-6 min-w-[1.5rem] rounded-full bg-neon-500/20 text-neon-400 text-xs font-semibold px-2">
                                                {formatNumber(rec.pii_entities_masked)}
                                            </span>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}
        </div>
    );
}
