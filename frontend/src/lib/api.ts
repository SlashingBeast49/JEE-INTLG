export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

function getCsrfTokenFromCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("jee_intel_csrf="));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  const method = (options.method || "GET").toUpperCase();

  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCsrfTokenFromCookie();
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  let data: unknown = null;
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await res.json();
  } else {
    data = await res.text();
  }

  if (!res.ok) {
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed with status ${res.status}`;
    throw new ApiError(detail, res.status);
  }

  return data as T;
}

export function evaluatePasswordStrength(password: string): {
  score: number;
  label: string;
  color: string;
  checks: { label: string; ok: boolean }[];
} {
  const checks = [
    { label: "10+ characters", ok: password.length >= 10 },
    { label: "Uppercase letter", ok: /[A-Z]/.test(password) },
    { label: "Lowercase letter", ok: /[a-z]/.test(password) },
    { label: "Number", ok: /\d/.test(password) },
    { label: "Special character", ok: /[^A-Za-z0-9\s]/.test(password) },
  ];
  const passed = checks.filter((c) => c.ok).length;
  const score = Math.min(4, Math.max(0, passed - 1));
  if (!password) return { score: 0, label: "Enter password", color: "bg-slate-700", checks };
  if (passed <= 2) return { score: 1, label: "Weak", color: "bg-rose-500", checks };
  if (passed === 3) return { score: 2, label: "Fair", color: "bg-amber-500", checks };
  if (passed === 4) return { score: 3, label: "Strong", color: "bg-cyan-500", checks };
  return { score: 4, label: "Very strong", color: "bg-emerald-500", checks };
}
