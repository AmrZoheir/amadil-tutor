export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export type Turn = {
  session_id: string;
  reply: string;
  move: string;
  hint_level: number;
  reasoning_move: string | null;
  awaiting: string;
  solved: boolean;
  used_fallback: boolean;
  figures: { id: string; kind: string; caption: string; url: string }[];
};

export type SafeItem = {
  id: string;
  objective_id: string;
  unit: string;
  problem: string;
  difficulty: number;
  lesson_ref: string | null;
  has_diagram: boolean;
};

export const diagramUrl = (itemId: string) => `${API_BASE}/v1/items/${itemId}/diagram.svg`;
export const figureUrl = (path: string) => `${API_BASE}${path}`;

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) throw new Error(`${res.status}: ${(await res.json().catch(() => ({}))).detail ?? res.statusText}`);
  return res.json() as Promise<T>;
}

export const api = {
  createFamily: (parent_name: string) =>
    call<{ id: string }>("/v1/families", { method: "POST", body: JSON.stringify({ parent_name }) }),
  consent: (familyId: string) =>
    call(`/v1/families/${familyId}/consent`, { method: "POST", body: JSON.stringify({ granted: true }) }),
  createStudent: (family_id: string, display_name: string) =>
    call<{ id: string }>("/v1/students", { method: "POST", body: JSON.stringify({ family_id, display_name }) }),
  startSession: (student_id: string, item_id?: string) =>
    call<{ session_id: string; item: SafeItem; turn: Turn }>("/v1/sessions", {
      method: "POST",
      body: JSON.stringify({ student_id, item_id, mode: "mission", origin: "voluntary" }),
    }),
  nextStep: (session_id: string, message: string) =>
    call<Turn>("/v1/tutor/next-step", { method: "POST", body: JSON.stringify({ session_id, message }) }),
  homework: (student_id: string, text: string) =>
    call<{ verified: boolean; message: string; session: { session_id: string; item: SafeItem; turn: Turn } | null }>(
      "/v1/homework",
      { method: "POST", body: JSON.stringify({ student_id, text }) },
    ),
  items: () => call<SafeItem[]>("/v1/content/items"),
  masteryMap: (student_id: string) =>
    call<{ objectives: { objective_id: string; p_mastery: number | null; evidence_count: number }[] }>(
      `/v1/students/${student_id}/map`,
    ),
  report: (family_id: string) => call<WeeklyReport>(`/v1/families/${family_id}/report`),
};

export type WeeklyReport = {
  family_id: string;
  children: {
    student_id: string;
    display_name: string;
    sessions: Record<string, number>;
    mastery: {
      objective_id: string;
      p_mastery: number | null;
      evidence_count: number;
      independent_correct: number;
      assisted_correct: number;
      statement: string;
    }[];
    reasoning_habits: Record<string, { prompted: number; unprompted: number; clear: number }>;
    tonight_suggestion: string;
  }[];
};

/** DEV ONLY: creates a consented demo family + student and remembers the ids in localStorage. */
export async function ensureDemoAccount(): Promise<{ familyId: string; studentId: string }> {
  try {
    const saved = localStorage.getItem("amadil-demo");
    if (saved) return JSON.parse(saved);
  } catch {}
  const fam = await api.createFamily("Demo Parent");
  await api.consent(fam.id);
  const st = await api.createStudent(fam.id, "Demo Student");
  const ids = { familyId: fam.id, studentId: st.id };
  try {
    localStorage.setItem("amadil-demo", JSON.stringify(ids));
  } catch {}
  return ids;
}
