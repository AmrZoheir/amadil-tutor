"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";

import { api, diagramUrl, ensureDemoAccount, figureUrl, SafeItem, Turn } from "@/lib/api";

type Msg = { role: "tutor" | "student"; text: string; figures?: Turn["figures"] };

export default function StudentPortal() {
  const [studentId, setStudentId] = useState<string>();
  const [items, setItems] = useState<SafeItem[]>([]);
  const [sessionId, setSessionId] = useState<string>();
  const [item, setItem] = useState<SafeItem>();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [last, setLast] = useState<Turn>();
  const [input, setInput] = useState("");
  const [homework, setHomework] = useState("");
  const [error, setError] = useState<string>();
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    ensureDemoAccount().then((a) => setStudentId(a.studentId)).catch((e) => setError(String(e)));
    api.items().then(setItems).catch((e) => setError(String(e)));
  }, []);
  useEffect(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), [msgs]);

  function begin(s: { session_id: string; item: SafeItem; turn: Turn }) {
    setSessionId(s.session_id);
    setItem(s.item);
    setLast(s.turn);
    setMsgs([{ role: "tutor", text: s.turn.reply, figures: s.turn.figures }]);
  }

  async function start(itemId?: string) {
    if (!studentId) return;
    setError(undefined);
    try {
      begin(await api.startSession(studentId, itemId));
    } catch (e) {
      setError(String(e));
    }
  }

  async function startHomework(e: FormEvent) {
    e.preventDefault();
    if (!studentId || !homework.trim()) return;
    const r = await api.homework(studentId, homework).catch((err) => {
      setError(String(err));
      return null;
    });
    if (!r) return;
    if (r.session) begin(r.session);
    else setError(r.message);
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!sessionId || !input.trim()) return;
    const text = input;
    setInput("");
    setMsgs((m) => [...m, { role: "student", text }]);
    try {
      const t = await api.nextStep(sessionId, text);
      setLast(t);
      setMsgs((m) => [...m, { role: "tutor", text: t.reply, figures: t.figures }]);
    } catch (err) {
      setError(String(err));
    }
  }

  return (
    <main>
      <div className="nav">
        <Link href="/">Home</Link>
        <Link href="/parent">Parent view</Link>
      </div>
      <h1>Your missions</h1>
      <p className="muted">I&apos;ll help you think it through — I won&apos;t just tell you the answer.</p>
      {error && <p className="card" style={{ color: "#b91c1c" }}>{error}</p>}

      {!sessionId && (
        <>
          <h2>Pick a problem</h2>
          {items
            .filter((i) => !i.id.startsWith("err-"))
            .map((i) => (
              <div key={i.id} className="card">
                <span className="tag">{i.unit}</span>
                <span className="tag">level {i.difficulty}</span>
                <p className="problem">{i.problem}</p>
                {i.has_diagram && <img className="diagram" src={diagramUrl(i.id)} alt={`Figure for ${i.problem}`} />}
                <button onClick={() => start(i.id)}>Start</button>
              </div>
            ))}
          <h2>Homework help</h2>
          <form className="card" onSubmit={startHomework} style={{ display: "flex", gap: 8 }}>
            <input value={homework} onChange={(e) => setHomework(e.target.value)} placeholder="Type tonight's problem, e.g. 5x - 3 = 22" />
            <button type="submit">Help me</button>
          </form>
        </>
      )}

      {sessionId && item && (
        <>
          <div className="card">
            <p className="problem">{item.problem}</p>
            {item.has_diagram && <img className="diagram" src={diagramUrl(item.id)} alt={`Figure for ${item.problem}`} />}
            {last && (
              <span className="tag">
                {last.move}
                {last.hint_level ? ` · hint ${last.hint_level}/4` : ""}
              </span>
            )}
            {last?.solved && <span className="tag">solved ✓</span>}
          </div>
          <div className="chat">
            {msgs.map((m, i) => (
              <div key={i} className={`bubble ${m.role}`}>
                {m.text}
                {m.figures?.map((f) => (
                  <figure key={f.id} className="turn-figure">
                    <img src={figureUrl(f.url)} alt={f.caption} />
                    <figcaption>{f.caption}</figcaption>
                  </figure>
                ))}
              </div>
            ))}
            <div ref={endRef} />
          </div>
          <div style={{ marginTop: 16 }}>
            <button className="secondary" onClick={() => { setSessionId(undefined); setMsgs([]); }}>
              Choose another problem
            </button>
          </div>
          <div className="composer">
            <form onSubmit={send}>
              <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Your thinking or your answer…" autoFocus />
              <button type="submit">Send</button>
            </form>
          </div>
        </>
      )}
    </main>
  );
}
