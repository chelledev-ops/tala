import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Lock, Plus, Save, Search } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const PROJECT_STATUSES = ["Not Started", "Ongoing", "Delayed", "Review Required", "Completed"];
const MILESTONE_STATUSES = ["Pending", "In Progress", "Completed"];
const VERIFICATION_STATUSES = ["Not Submitted", "Pending Review", "Approved", "Rejected"];

const EMPTY_PROJECT = { project_code: "", name: "", lgu_id: "", value: "", funding_source: "", contractor: "", location: "",
  start_date: "", target_completion: "", status: "Not Started", progress: 0, description: "" };
const EMPTY_MILESTONE = { event: "", title: "", category: "", date: "", responsible_office: "", amount: "",
  status: "Pending", verification_status: "Not Submitted" };

const NUMBER_FIELDS = new Set(["value", "progress", "amount", "order"]);
const OPTIONAL_TEXT = new Set(["funding_source", "contractor", "location", "description", "category", "start_date", "target_completion"]);

/** Form values → API fields: numbers as numbers, empty optional text as null. */
function toPayload(values, fields) {
  const out = {};
  for (const f of fields) {
    let v = values[f];
    if (NUMBER_FIELDS.has(f)) v = v === "" || v == null ? null : Number(v);
    else if (OPTIONAL_TEXT.has(f) && v === "") v = null;
    out[f] = v;
  }
  return out;
}

function errorOf(e) {
  const d = e.response?.data?.detail;
  if (d && typeof d === "object") return d;
  return { field: null, message: typeof d === "string" ? d : e.message };
}

function Field({ label, name, values, setValues, locks, error, type = "text", options, wide, hint }) {
  const locked = locks?.[name];
  const common = {
    id: name, name, disabled: Boolean(locked), "data-testid": `field-${name}`,
    value: values[name] ?? "", onChange: (e) => setValues((v) => ({ ...v, [name]: e.target.value })),
  };
  return (
    <div className={wide ? "sm:col-span-2" : ""}>
      <label htmlFor={name} className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 mb-1">
        {label} {locked && <Lock className="h-3 w-3 text-amber-600" />}
      </label>
      {options ? (
        <select {...common} className="flex h-9 w-full rounded-md border border-input bg-white px-3 text-sm disabled:opacity-60">
          {options.map((o) => (typeof o === "string" ? <option key={o} value={o}>{o}</option> : <option key={o.value} value={o.value}>{o.label}</option>))}
        </select>
      ) : type === "textarea" ? (
        <textarea {...common} rows={3} className="w-full rounded-md border border-input px-3 py-2 text-sm disabled:opacity-60" />
      ) : (
        <Input {...common} type={type} className="bg-white disabled:opacity-60" />
      )}
      {locked && <div className="text-[11px] text-amber-700 mt-1">Locked: committed in attested {locked.join(", ")}.</div>}
      {!locked && hint && <div className="text-[11px] text-slate-400 mt-1">{hint}</div>}
      {error?.field === name && <div className="text-[11px] text-red-600 mt-1" data-testid={`error-${name}`}>{error.message}</div>}
    </div>
  );
}

function ProjectForm({ initial, lgus, locks, onSaved, isNew }) {
  const [values, setValues] = useState(initial);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setValues(initial); setError(null); }, [initial]);

  const fields = Object.keys(EMPTY_PROJECT);
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      let payload = toPayload(values, fields);
      if (!isNew) {
        // Send only what changed, so untouched locked fields are never part of the request.
        const before = toPayload(initial, fields);
        payload = Object.fromEntries(Object.entries(payload).filter(([k, v]) => v !== before[k]));
        if (!Object.keys(payload).length) {
          toast.info("Nothing changed.");
          return;
        }
      }
      const { data } = isNew ? await api.post("/projects", payload) : await api.patch(`/projects/${initial.id}`, payload);
      toast.success(isNew ? `Project ${data.project_code} created.` : `Project ${data.project_code} saved.`);
      onSaved(data);
    } catch (e) {
      const err = errorOf(e);
      setError(err);
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  const p = { values, setValues, locks, error };
  return (
    <div className="grid gap-4 sm:grid-cols-2" data-testid="project-form">
      <Field label="Project code" name="project_code" hint="Capital letters, digits and hyphens" {...p} />
      <Field label="LGU" name="lgu_id" options={[{ value: "", label: "Choose an LGU" }, ...lgus.map((l) => ({ value: l.id, label: l.name }))]} {...p} />
      <Field label="Project name" name="name" wide {...p} />
      <Field label="Contract value (₱, whole pesos)" name="value" type="number" {...p} />
      <Field label="Funding source" name="funding_source" {...p} />
      <Field label="Contractor" name="contractor" {...p} />
      <Field label="Location" name="location" {...p} />
      <Field label="Start date" name="start_date" type="date" {...p} />
      <Field label="Target completion" name="target_completion" type="date" {...p} />
      <Field label="Status" name="status" options={PROJECT_STATUSES} {...p} />
      <Field label="Progress (%)" name="progress" type="number" {...p} />
      <Field label="Description" name="description" type="textarea" wide {...p} />
      {error && !error.field && <div className="sm:col-span-2 text-sm text-red-600">{error.message}</div>}
      <div className="sm:col-span-2 flex justify-end">
        <Button onClick={save} disabled={busy} data-testid="save-project" className="bg-[#0B192C] hover:bg-[#13294a]">
          <Save className="h-4 w-4" /> {isNew ? "Create project" : "Save project"}
        </Button>
      </div>
    </div>
  );
}

function MilestoneForm({ initial, locks, projectId, onSaved, onCancel, isNew }) {
  const [values, setValues] = useState(initial);
  const [error, setError] = useState(null);
  const fields = Object.keys(EMPTY_MILESTONE);
  const save = async () => {
    setError(null);
    try {
      let payload = toPayload(values, fields);
      if (!payload.title) payload.title = payload.event;
      if (!isNew) {
        const before = toPayload(initial, fields);
        payload = Object.fromEntries(Object.entries(payload).filter(([k, v]) => v !== before[k]));
        if (!Object.keys(payload).length) return onCancel();
      }
      const { data } = isNew ? await api.post(`/projects/${projectId}/milestones`, payload) : await api.patch(`/milestones/${initial.id}`, payload);
      toast.success(isNew ? `Milestone "${data.title}" added.` : `Milestone "${data.title}" saved.`);
      onSaved(data);
    } catch (e) {
      const err = errorOf(e);
      setError(err);
      toast.error(err.message);
    }
  };
  const p = { values, setValues, locks, error };
  return (
    <div className="grid gap-3 sm:grid-cols-2 rounded-lg bg-slate-50 p-4" data-testid={isNew ? "milestone-new" : `milestone-form-${initial.id}`}>
      <Field label="Event" name="event" {...p} />
      <Field label="Title" name="title" hint="Defaults to the event" {...p} />
      <Field label="Date" name="date" type="date" {...p} />
      <Field label="Responsible office" name="responsible_office" {...p} />
      <Field label="Amount (₱, whole pesos, optional)" name="amount" type="number" {...p} />
      <Field label="Category" name="category" {...p} />
      <Field label="Status" name="status" options={MILESTONE_STATUSES} {...p} />
      <Field label="Verification status" name="verification_status" options={VERIFICATION_STATUSES} {...p} />
      {error && !error.field && <div className="sm:col-span-2 text-sm text-red-600">{error.message}</div>}
      <div className="sm:col-span-2 flex justify-end gap-2">
        <Button variant="outline" size="sm" onClick={onCancel}>Cancel</Button>
        <Button size="sm" onClick={save} data-testid="save-milestone" className="bg-[#0B192C] hover:bg-[#13294a]"><Save className="h-4 w-4" /> {isNew ? "Add milestone" : "Save milestone"}</Button>
      </div>
    </div>
  );
}

const asForm = (record, empty) => Object.fromEntries(Object.entries({ ...empty, ...record }).map(([k, v]) => [k, v ?? ""]));

export default function RecordsEditor() {
  const [projects, setProjects] = useState([]);
  const [lgus, setLgus] = useState([]);
  const [selected, setSelected] = useState(null); // project id, or "new"
  const [detail, setDetail] = useState(null);
  const [locks, setLocks] = useState({ project: {}, milestones: {} });
  const [editing, setEditing] = useState(null); // milestone id, or "new"
  const [q, setQ] = useState("");

  const loadProjects = useCallback(() => api.get("/projects").then((r) => setProjects(r.data)), []);
  useEffect(() => {
    loadProjects();
    api.get("/lgus").then((r) => setLgus(r.data));
  }, [loadProjects]);

  const loadDetail = useCallback((id) => {
    setEditing(null);
    if (!id || id === "new") {
      setDetail(null);
      setLocks({ project: {}, milestones: {} });
      return;
    }
    api.get(`/projects/${id}`).then((r) => setDetail(r.data));
    api.get(`/projects/${id}/locks`).then((r) => setLocks(r.data));
  }, []);
  useEffect(() => { loadDetail(selected); }, [selected, loadDetail]);

  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return projects.filter((p) => !t || `${p.project_code} ${p.name} ${p.lgu_name}`.toLowerCase().includes(t));
  }, [projects, q]);
  const projectForm = useMemo(() => (detail ? asForm(detail.project, EMPTY_PROJECT) : EMPTY_PROJECT), [detail]);
  const lockedCount = Object.keys(locks.project || {}).length + Object.values(locks.milestones || {}).filter((m) => Object.keys(m).length).length;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8">
      <h1 className="text-3xl font-extrabold tracking-tight text-[#0B192C] mb-1">Projects and milestones</h1>
      <p className="text-slate-500 mb-6 max-w-3xl">
        Create and edit project and milestone records. Fields that an attested evidence package commits to are locked:
        changing them would make that package fail verification. Record a correction as a new package instead.
        Every change is written to the audit trail.
      </p>
      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <aside className="rounded-xl border border-slate-200 bg-white p-3 h-fit">
          <Button className="w-full mb-3 bg-emerald-600 hover:bg-emerald-500" onClick={() => setSelected("new")} data-testid="new-project"><Plus className="h-4 w-4" /> New project</Button>
          <div className="relative mb-2">
            <Search className="h-4 w-4 absolute left-2.5 top-2.5 text-slate-400" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search projects" className="pl-8 bg-white" />
          </div>
          <ul className="max-h-[560px] overflow-y-auto divide-y divide-slate-100">
            {shown.map((p) => (
              <li key={p.id}>
                <button onClick={() => setSelected(p.id)} data-testid={`pick-${p.project_code}`}
                  className={`w-full text-left px-2 py-2 rounded-md ${selected === p.id ? "bg-slate-100" : "hover:bg-slate-50"}`}>
                  <div className="font-mono text-xs text-slate-500">{p.project_code}</div>
                  <div className="text-sm font-semibold text-[#0B192C] leading-snug">{p.name}</div>
                  <div className="text-xs text-slate-400">{p.lgu_name}</div>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <section className="space-y-6">
          {!selected && <div className="rounded-xl border border-dashed border-slate-300 p-12 text-center text-slate-500">Choose a project, or create a new one.</div>}

          {selected === "new" && (
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-lg font-bold text-[#0B192C] mb-4">New project</h2>
              <ProjectForm initial={EMPTY_PROJECT} lgus={lgus} locks={{}} isNew
                onSaved={(p) => { loadProjects(); setSelected(p.id); }} />
            </div>
          )}

          {detail && (
            <>
              <div className="rounded-xl border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                  <h2 className="text-lg font-bold text-[#0B192C]">{detail.project.name}</h2>
                  <Link to={`/project/${detail.project.id}`} className="text-sm text-emerald-700 hover:underline">Open public page</Link>
                </div>
                {lockedCount > 0 && (
                  <div className="mb-4 flex gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900" data-testid="locks-note">
                    <Lock className="h-4 w-4 mt-0.5 shrink-0" /> Some fields are locked because attested packages commit to them.
                  </div>
                )}
                <ProjectForm initial={projectForm} lgus={lgus} locks={locks.project}
                  onSaved={() => { loadProjects(); loadDetail(detail.project.id); }} />
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between mb-3">
                  <h2 className="text-lg font-bold text-[#0B192C]">Milestones</h2>
                  <Button size="sm" variant="outline" onClick={() => setEditing("new")} data-testid="add-milestone"><Plus className="h-4 w-4" /> Add milestone</Button>
                </div>
                {editing === "new" && (
                  <div className="mb-3">
                    <MilestoneForm initial={EMPTY_MILESTONE} locks={{}} projectId={detail.project.id} isNew
                      onSaved={() => loadDetail(detail.project.id)} onCancel={() => setEditing(null)} />
                  </div>
                )}
                <ul className="divide-y divide-slate-100">
                  {detail.milestones.map((m) => {
                    const mLocks = locks.milestones?.[m.id] || {};
                    return (
                      <li key={m.id} className="py-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <div className="text-sm font-semibold text-[#0B192C] flex items-center gap-1.5">
                              {m.order}. {m.title} {Object.keys(mLocks).length > 0 && <Lock className="h-3.5 w-3.5 text-amber-600" />}
                            </div>
                            <div className="text-xs text-slate-500">{m.date} · {m.responsible_office} · {m.status} · {m.verification_status}
                              {m.amount != null && ` · ₱${Number(m.amount).toLocaleString()}`}</div>
                          </div>
                          {editing !== m.id && <Button size="sm" variant="outline" onClick={() => setEditing(m.id)} data-testid={`edit-milestone-${m.order}`}>Edit</Button>}
                        </div>
                        {editing === m.id && (
                          <div className="mt-3">
                            <MilestoneForm initial={asForm(m, EMPTY_MILESTONE)} locks={mLocks} projectId={detail.project.id}
                              onSaved={() => loadDetail(detail.project.id)} onCancel={() => setEditing(null)} />
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
