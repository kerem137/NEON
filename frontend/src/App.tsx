import { useEffect, useState } from "react";
import axios from "axios";

const API_BASE = "http://localhost:8000";
const PROVIDER_KEY = "neon.aiProvider";
const API_KEY_KEY = "neon.aiApiKey";
type AIProvider = "Gemini" | "OpenAI" | "Anthropic";

export default function App() {
  const [aiProvider, setAiProvider] = useState<AIProvider>(() => {
    const saved = localStorage.getItem(PROVIDER_KEY);
    if (saved === "Gemini" || saved === "OpenAI" || saved === "Anthropic") {
      return saved;
    }
    return "Gemini";
  });
  const [apiKey, setApiKey] = useState<string>(() => localStorage.getItem(API_KEY_KEY) || "");
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);
  const [downloadName, setDownloadName] = useState("sanitized.csv");

  useEffect(() => {
    localStorage.setItem(PROVIDER_KEY, aiProvider);
  }, [aiProvider]);

  useEffect(() => {
    localStorage.setItem(API_KEY_KEY, apiKey);
  }, [apiKey]);

  useEffect(() => {
    return () => {
      if (downloadUrl) URL.revokeObjectURL(downloadUrl);
    };
  }, [downloadUrl]);

  function onFileSelect(nextFile: File | null) {
    if (!nextFile) return;
    if (!nextFile.name.toLowerCase().endsWith(".csv")) {
      setError("Only .csv files are supported.");
      return;
    }
    setError(null);
    setFile(nextFile);
    setProgress(0);
    if (downloadUrl) {
      URL.revokeObjectURL(downloadUrl);
      setDownloadUrl(null);
    }
  }

  async function sanitizeCsv() {
    if (!file) return;
    setIsLoading(true);
    setError(null);
    setProgress(0);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await axios.post(`${API_BASE}/v1/sanitize/csv`, formData, {
        responseType: "blob",
        headers: {
          "X-AI-Provider": aiProvider,
          "X-API-Key": apiKey,
        },
        onUploadProgress: (evt) => {
          if (!evt.total) return;
          setProgress(Math.max(1, Math.round((evt.loaded / evt.total) * 90)));
        },
      });

      const blob = new Blob([response.data], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      if (downloadUrl) URL.revokeObjectURL(downloadUrl);
      setDownloadUrl(url);
      setDownloadName(`sanitized_${file.name}`);
      setProgress(100);
    } catch (err: unknown) {
      if (axios.isAxiosError(err)) {
        setError(
          typeof err.response?.data === "string"
            ? err.response.data
            : err.message || "Sanitization failed."
        );
      } else {
        setError("Sanitization failed.");
      }
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <main className="min-h-screen bg-surface-950 px-6 py-10">
      <div className="mx-auto max-w-3xl space-y-6">
        <header className="space-y-2 text-center">
          <h1 className="text-4xl font-bold tracking-tight text-white">NEON</h1>
          <p className="text-surface-700">Bulk CSV Data Masking</p>
        </header>

        <section className="rounded-2xl border border-surface-800 bg-surface-900/60 p-5">
          <h2 className="mb-4 text-base font-semibold text-white">Settings</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="text-sm text-surface-200">
              AI Provider
              <select
                value={aiProvider}
                onChange={(e) => setAiProvider(e.target.value as AIProvider)}
                className="mt-2 w-full rounded-lg border border-surface-700 bg-surface-800 px-3 py-2 text-surface-200"
              >
                <option value="Gemini">Gemini</option>
                <option value="OpenAI">OpenAI</option>
                <option value="Anthropic">Anthropic</option>
              </select>
            </label>

            <label className="text-sm text-surface-200">
              API Key
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Paste your API key"
                className="mt-2 w-full rounded-lg border border-surface-700 bg-surface-800 px-3 py-2 text-surface-200 placeholder:text-surface-700"
              />
            </label>
          </div>
        </section>

        <section
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={(e) => {
            e.preventDefault();
            setIsDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            const dropped = e.dataTransfer.files?.[0] ?? null;
            onFileSelect(dropped);
          }}
          className={`rounded-2xl border-2 border-dashed p-10 text-center transition-colors ${
            isDragging
              ? "border-neon-500 bg-neon-500/10"
              : "border-surface-800 bg-surface-900/60"
          }`}
        >
          <p className="text-lg text-white">Drag & drop your .csv file here</p>
          <p className="mt-2 text-sm text-surface-700">or select from disk</p>
          <label className="mt-5 inline-flex cursor-pointer rounded-xl border border-surface-700 bg-surface-800 px-4 py-2 text-sm text-surface-200 hover:border-neon-500">
            Choose CSV
            <input
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => onFileSelect(e.target.files?.[0] ?? null)}
            />
          </label>
          {file && <p className="mt-4 text-sm text-neon-400">{file.name}</p>}
        </section>

        {isLoading && (
          <section className="rounded-2xl border border-surface-800 bg-surface-900/60 p-5">
            <div className="mb-3 flex items-center gap-3 text-sm text-surface-200">
              <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-neon-500 border-t-transparent" />
              Sanitizing CSV...
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-surface-800">
              <div
                className="h-full bg-neon-500 transition-all duration-200"
                style={{ width: `${progress}%` }}
              />
            </div>
          </section>
        )}

        {error && (
          <section className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-400">
            {error}
          </section>
        )}

        <div className="flex flex-wrap items-center justify-center gap-3">
          <button
            onClick={sanitizeCsv}
            disabled={!file || isLoading || !apiKey.trim()}
            className="rounded-xl bg-neon-600 px-5 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-40"
          >
            {isLoading ? "Processing..." : "Sanitize CSV"}
          </button>

          <a
            href={downloadUrl ?? "#"}
            download={downloadName}
            className={`rounded-xl border px-5 py-2.5 text-sm font-semibold ${
              downloadUrl
                ? "border-emerald-500 bg-emerald-500/15 text-emerald-400"
                : "pointer-events-none border-surface-800 text-surface-700"
            }`}
          >
            Download Sanitized CSV
          </a>
        </div>
      </div>
    </main>
  );
}
