const TOKEN_KEY = "crowdrescue_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export async function apiFetch<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(path, { ...options, headers });
  if (res.status === 401) {
    setStoredToken(null);
    window.dispatchEvent(new Event("crowdrescue-unauthorized"));
    throw new Error("Session expired. Please sign in again.");
  }
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || JSON.stringify(err);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return res.json() as Promise<T>;
  }
  return res as unknown as T;
}

export function getCameraStreamUrl(cameraId: number, heatmap = false): string {
  const token = getStoredToken() || "";
  return `/api/cameras/${cameraId}/stream?heatmap=${heatmap}&token=${encodeURIComponent(token)}`;
}

export function getCameraFrameUrl(cameraId: number, heatmap = false, cacheBust = 0): string {
  const token = getStoredToken() || "";
  return `/api/cameras/${cameraId}/frame?heatmap=${heatmap}&token=${encodeURIComponent(token)}&t=${cacheBust}`;
}

export function getWebSocketUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const token = getStoredToken() || "";
  return `${proto}//${window.location.host}/ws/live?token=${encodeURIComponent(token)}`;
}

export async function downloadWithAuth(url: string, filename: string): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new Error(`Export failed (${res.status})`);
  const blob = await res.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(link.href);
}
