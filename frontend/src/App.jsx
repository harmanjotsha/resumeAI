import { useCallback, useEffect, useMemo, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api";
const NAV_ITEMS = [
  { id: "dashboard", label: "Overview", icon: "⌂" },
  { id: "analyze", label: "New analysis", icon: "＋" },
  { id: "history", label: "History", icon: "◷" },
  { id: "evaluation", label: "Model evaluation", icon: "▥" },
];

async function request(path, { token, ...options } = {}) {
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  let payload;
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }
  if (!response.ok) {
    throw new Error(payload.detail || `Request failed (${response.status}).`);
  }
  return payload;
}

function Logo({ small = false }) {
  return (
    <div className={`brand ${small ? "brand-small" : ""}`}>
      <span className="brand-mark">R</span>
      <span>
        ResumeMatch<span className="brand-accent"> AI</span>
      </span>
    </div>
  );
}

function Login({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const result = await request("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      onLogin(result.access_token);
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-story">
        <div className="story-glow" />
        <Logo />
        <div className="story-copy">
          <span className="eyebrow light-eyebrow">INTELLIGENT TALENT MATCHING</span>
          <h1>Find the signal<br />in every resume.</h1>
          <p>Compare real skills and experience with the role. Clear evidence, thoughtful insights, better conversations.</p>
        </div>
        <div className="story-footer"><span className="status-dot" /> Private by default · Local analysis</div>
      </section>
      <section className="login-panel">
        <form className="login-card" onSubmit={submit}>
          <div className="mobile-brand"><Logo /></div>
          <div className="avatar-lock">✳</div>
          <span className="eyebrow">WELCOME BACK</span>
          <h2>Sign in to your workspace</h2>
          <p className="muted">Use the administrator credentials configured in your local environment.</p>
          {error && <div className="alert alert-error" role="alert">{error}</div>}
          <label className="field-label" htmlFor="username">Username</label>
          <input id="username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required placeholder="Your username" />
          <label className="field-label" htmlFor="password">Password</label>
          <input id="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required placeholder="Your password" />
          <button className="button button-primary button-wide" disabled={busy}>
            {busy ? <><span className="spinner" /> Signing in…</> : <>Continue <span>→</span></>}
          </button>
          <p className="login-note">Resume text stays local unless Groq is explicitly enabled in your backend environment.</p>
        </form>
      </section>
    </main>
  );
}

function Sidebar({ page, setPage, onLogout }) {
  return (
    <aside className="sidebar">
      <Logo />
      <div className="workspace-label">WORKSPACE</div>
      <nav aria-label="Main navigation">
        {NAV_ITEMS.map((item) => (
          <button key={item.id} className={`nav-link ${page === item.id ? "active" : ""}`} onClick={() => setPage(item.id)}>
            <span className="nav-icon">{item.icon}</span>{item.label}
            {page === item.id && <span className="nav-active-mark" />}
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="privacy-card"><span className="privacy-icon">◈</span><strong>Privacy first</strong><span>Resume content is not stored in history.</span></div>
        <button className="nav-link logout-link" onClick={onLogout}><span className="nav-icon">↪</span>Sign out</button>
        <div className="sidebar-version">BCA 301 · NLP MATCHING</div>
      </div>
    </aside>
  );
}

function PageHeader({ eyebrow, title, description, action }) {
  return (
    <div className="page-heading">
      <div><span className="eyebrow">{eyebrow}</span><h1>{title}</h1>{description && <p className="muted">{description}</p>}</div>
      {action}
    </div>
  );
}

function Dashboard({ token, onAnalyze, onView }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setBusy(true);
    try {
      setData(await request("/dashboard", { token }));
      setError("");
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
    }
  }, [token]);
  useEffect(() => { load(); }, [load]);

  const average = Math.round((data?.average_matching_score || 0) * 100);
  return (
    <div className="page-content">
      <PageHeader eyebrow="YOUR WORKSPACE" title="Good work starts with context." description="A clear view of your recent resume-to-role analysis." action={<button className="button button-primary" onClick={onAnalyze}><span>＋</span> New analysis</button>} />
      {error && <div className="alert alert-error" role="alert">{error}<button onClick={load}>Retry</button></div>}
      {busy && !data ? <Loading label="Loading your dashboard…" /> : <>
        <section className="stats-grid">
          <StatCard label="RESUMES ANALYZED" value={data?.total_resumes_analyzed ?? 0} icon="▤" tone="blue" foot="Saved matching results" />
          <StatCard label="JOB DESCRIPTIONS" value={data?.total_job_descriptions_processed ?? 0} icon="⌕" tone="violet" foot="Unique roles processed" />
          <StatCard label="AVERAGE MATCH" value={`${average}%`} icon="◉" tone="green" foot="Across saved results" progress={average} />
        </section>
        <section className="dashboard-grid">
          <div className="panel recent-panel">
            <div className="panel-heading"><div><span className="eyebrow">LATEST ACTIVITY</span><h2>Recent matches</h2></div><button className="text-button" onClick={() => onAnalyze("history")}>View history <span>→</span></button></div>
            {data?.recent_matches?.length ? <div className="match-list">
              {data.recent_matches.map((item) => <button className="match-row" key={item.id} onClick={() => onView(item)}>
                <span className="candidate-avatar">{(item.job_title || "R").slice(0, 1).toUpperCase()}</span>
                <span className="match-row-copy"><strong>{item.job_title}</strong><small>{new Date(item.created_at).toLocaleDateString()} · Resume analysis</small></span>
                <span className="small-score">{Math.round(item.similarity_score * 100)}%</span>
                <span className="row-chevron">›</span>
              </button>)}
            </div> : <EmptyState title="No matches yet" text="Upload a resume and add a job description to create your first analysis." action="Start an analysis" onClick={onAnalyze} />}
          </div>
          <div className="panel overview-panel">
            <div className="panel-heading"><div><span className="eyebrow">MATCH QUALITY</span><h2>Score overview</h2></div><span className="period-pill">RECENT</span></div>
            {data?.recent_matches?.length ? <div className="chart-area">
              <div className="chart-grid"><span>100</span><span>75</span><span>50</span><span>25</span></div>
              <div className="bar-chart">
                {data.recent_matches.slice(0, 5).reverse().map((item, index) => <div className="bar-column" key={item.id}>
                  <div className="bar-value">{Math.round(item.similarity_score * 100)}%</div>
                  <div className="bar-track"><div className="bar-fill" style={{ height: `${Math.max(4, item.similarity_score * 100)}%`, animationDelay: `${index * 80}ms` }} /></div>
                  <small>{new Date(item.created_at).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</small>
                </div>)}
              </div>
            </div> : <div className="chart-empty"><span className="chart-empty-icon">▥</span><p>Your score chart will appear after the first real analysis.</p></div>}
            <div className="chart-footnote"><span className="dot dot-blue" />V3 optimized similarity <span className="footnote-hint">A ranking signal, not accuracy</span></div>
          </div>
        </section>
        <section className="tip-banner"><span className="tip-icon">✦</span><div><strong>Use results as evidence, not a hiring decision.</strong><p>Similarity scores help organize review. Always evaluate candidates fairly and in context.</p></div><button className="text-button" onClick={() => onAnalyze("evaluation")}>Explore evaluation <span>→</span></button></section>
      </>}
    </div>
  );
}

function StatCard({ label, value, icon, tone, foot, progress }) {
  return <div className="stat-card"><div className="stat-top"><span className="stat-label">{label}</span><span className={`stat-icon ${tone}`}>{icon}</span></div><div className="stat-value">{value}</div><div className="stat-foot">{progress !== undefined ? <span className="mini-progress"><i style={{ width: `${progress}%` }} /></span> : <span className="stat-foot-dot" />}{foot}</div></div>;
}

function EmptyState({ title, text, action, onClick }) {
  return <div className="empty-state"><span className="empty-icon">✳</span><h3>{title}</h3><p>{text}</p>{action && <button className="button button-secondary" onClick={onClick}>{action}</button>}</div>;
}

function Analyze({ token, onResult }) {
  const [file, setFile] = useState(null);
  const [job, setJob] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  function chooseFile(event) {
    const selected = event.target.files?.[0];
    setError("");
    setSuccess("");
    if (!selected) {
      setFile(null);
      return;
    }
    const extension = selected.name.split(".").pop().toLowerCase();
    if (!["pdf", "docx"].includes(extension)) {
      setFile(null);
      event.target.value = "";
      setError("Choose a PDF or DOCX resume.");
      return;
    }
    if (selected.size > 8 * 1024 * 1024) {
      setFile(null);
      event.target.value = "";
      setError("The maximum resume size is 8 MB.");
      return;
    }
    setFile(selected);
    setSuccess(`${selected.name} is ready to analyze.`);
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    if (!file) return setError("Upload a PDF or DOCX resume.");
    if (job.trim().length < 30) return setError("Enter a job description with at least 30 characters.");
    if (job.trim().length > 12000) return setError("Job description must be no longer than 12,000 characters.");
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", file);
      body.append("job_description", job);
      const result = await request("/match", { method: "POST", body, token });
      setSuccess("Analysis complete. Your actual results are ready.");
      onResult(result);
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
    }
  }

  return <div className="page-content">
    <PageHeader eyebrow="NEW ANALYSIS" title="Match a resume to a role." description="Compare relevant experience with the job requirements using three transparent pipeline versions." />
    <form className="analyze-layout" onSubmit={submit}>
      <div className="panel analyze-form">
        <div className="form-section-title"><span className="step-badge">01</span><div><h2>Add a resume</h2><p>PDF or DOCX · Maximum 8 MB</p></div></div>
        <label className={`upload-zone ${file ? "file-selected" : ""}`} htmlFor="resume-file">
          <input id="resume-file" type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={chooseFile} />
          <span className="upload-icon">{file ? "✓" : "↑"}</span>
          <strong>{file ? file.name : "Drop a resume here or browse"}</strong>
          <span>{file ? `${(file.size / 1024).toFixed(0)} KB · Ready to analyze` : "Choose PDF or DOCX format"}</span>
          <span className="browse-link">Browse files</span>
        </label>
        <div className="privacy-inline"><span>◈</span> Resume text is processed for this analysis and excluded from saved history.</div>
        <div className="form-divider" />
        <div className="form-section-title"><span className="step-badge">02</span><div><h2>Paste the job description</h2><p>Include responsibilities and required skills for a useful match.</p></div></div>
        <label className="sr-only" htmlFor="job-description">Job description</label>
        <textarea id="job-description" value={job} onChange={(event) => setJob(event.target.value)} maxLength={12000} placeholder="Paste the role description here…" rows={9} />
        <div className="textarea-meta"><span>At least 30 characters</span><span>{job.length.toLocaleString()} / 12,000</span></div>
        {error && <div className="alert alert-error" role="alert">{error}</div>}
        {success && !error && <div className="alert alert-success" role="status">{success}</div>}
        <button className="button button-primary button-wide analyze-submit" disabled={busy}>
          {busy ? <><span className="spinner" /> Extracting and comparing…</> : <>Analyze resume <span>→</span></>}
        </button>
      </div>
      <aside className="analyze-aside">
        <div className="aside-card process-card"><span className="eyebrow">WHAT HAPPENS NEXT</span><h3>Three versions.<br />One honest comparison.</h3>
          <div className="process-step"><span className="process-icon">01</span><div><strong>V1 · Baseline</strong><small>TF-IDF keywords + cosine similarity</small></div></div>
          <div className="process-step"><span className="process-icon violet">02</span><div><strong>V2 · Semantic</strong><small>Pretrained MiniLM text embeddings</small></div></div>
          <div className="process-step"><span className="process-icon green">03</span><div><strong>V3 · Optimized</strong><small>Weights selected on validation labels</small></div></div>
        </div>
        <div className="aside-note"><span>✦</span><p>Matching scores indicate textual relevance, not a probability of job success or a hiring recommendation.</p></div>
      </aside>
    </form>
  </div>;
}

function ScoreRing({ value }) {
  const percent = Math.round((value || 0) * 100);
  return <div className="score-ring" style={{ "--score": `${percent}%` }}><div className="score-ring-inner"><strong>{percent}<small>%</small></strong><span>match signal</span></div></div>;
}

function Skills({ items, tone, emptyText }) {
  if (!items?.length) return <p className="empty-inline">{emptyText}</p>;
  return <div className="skill-list">{items.map((item) => <span key={item} className={`skill-chip ${tone}`}>{tone === "matched" ? "✓" : "＋"} {item}</span>)}</div>;
}

function Results({ result, onNew }) {
  const scores = result.scores || {};
  const insights = result.insights || {
    strengths: result.strengths || [],
    suggestions: result.suggestions || [],
    interview_questions: result.interview_questions || [],
  };
  const displayPercent = Math.round((result.similarity_score ?? scores.V3 ?? 0) * 100);
  const versions = [
    { key: "V1", label: "V1 · Baseline TF-IDF", color: "blue" },
    { key: "V2", label: "V2 · Semantic embeddings", color: "violet" },
    { key: "V3", label: "V3 · Optimized pipeline", color: "green" },
  ];
  return <div className="page-content">
    <PageHeader eyebrow="ANALYSIS RESULTS" title="The fit, with the evidence." description="Use this comparison to guide human review, not replace it." action={<button className="button button-secondary" onClick={onNew}>＋ New analysis</button>} />
    {result.llm_warning && <div className="alert alert-info" role="status"><span>ⓘ</span>{result.llm_warning}</div>}
    <section className="result-hero panel">
      <div className="result-score"><ScoreRing value={result.similarity_score ?? scores.V3} /><span className="score-caption">V3 MATCH SIGNAL</span></div>
      <div className="result-summary"><span className="eyebrow">ROLE COMPARISON</span><h2>{result.job_title || "Resume match"}</h2><p>Three independent scoring approaches were run on the same resume and job description. A higher similarity means more textual alignment, not verified qualifications.</p>
        <div className="result-meta"><span className="meta-pill"><span className="meta-dot" /> {result.resume_filename || result.resume_label || "Resume"}</span><span className="meta-pill">◷ {result.created_at ? new Date(result.created_at).toLocaleString() : "Just now"}</span></div>
      </div>
      <div className="result-models">{versions.map((version) => <div className="model-score" key={version.key}><span className={`model-dot ${version.color}`} /><div><strong>{Math.round((scores[version.key] || 0) * 100)}%</strong><span>{version.label}</span></div></div>)}</div>
    </section>
    <section className="insights-grid">
      <div className="panel insight-panel"><div className="panel-heading"><div><span className="eyebrow">ROLE ALIGNMENT</span><h2>Skills in common</h2></div><span className="count-pill matched-count">{result.matched_skills?.length || 0}</span></div><Skills items={result.matched_skills || result.matching_skills} tone="matched" emptyText="No exact skills in the shared skill vocabulary were identified." /></div>
      <div className="panel insight-panel"><div className="panel-heading"><div><span className="eyebrow">AREAS TO EXPLORE</span><h2>Skills to develop</h2></div><span className="count-pill missing-count">{result.missing_skills?.length || 0}</span></div><Skills items={result.missing_skills} tone="missing" emptyText="No listed skills are missing from the resume." /></div>
    </section>
    <section className="panel insight-detail">
      <div className="panel-heading"><div><span className="eyebrow">STRUCTURED AI INSIGHTS</span><h2>Strengths & recommendations</h2></div><span className={`provider-pill ${result.llm_status === "groq_validated" ? "provider-live" : ""}`}>{result.llm_status === "groq_validated" ? "GROQ · VALIDATED JSON" : "LOCAL STRUCTURED OUTPUT"}</span></div>
      <div className="recommendation-grid">
        <div><h3><span className="bullet-icon green-text">✦</span> Candidate strengths</h3><ul>{(insights.strengths || result.strengths || []).map((item, index) => <li key={index}>{item}</li>)}</ul></div>
        <div><h3><span className="bullet-icon blue-text">↗</span> Improve the resume</h3><ul>{(insights.suggestions || result.suggestions || []).map((item, index) => <li key={index}>{item}</li>)}</ul></div>
      </div>
      <div className="questions-box"><h3><span className="bullet-icon violet-text">?</span> Tailored interview questions</h3><ol>{(insights.interview_questions || result.interview_questions || []).map((item, index) => <li key={index}><span>{String(index + 1).padStart(2, "0")}</span>{item}</li>)}</ol></div>
      <p className="disclaimer">Recommendations are generated from resume text and extracted skills. Verify every claim with the candidate; do not infer protected characteristics.</p>
    </section>
    <section className="weight-note"><span>V3 WEIGHTS</span>{Object.entries(result.v3_weights || {}).map(([key, value]) => <span key={key}>{key}: {Math.round(value * 100)}%</span>)}<span className="weight-disclaimer">Tuned on validation data only</span></section>
    <div className="result-bottom"><span>Result saved to local history without storing resume text.</span><button className="text-button" onClick={onNew}>Analyze another resume →</button></div>
  </div>;
}

function History({ token, onView }) {
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setBusy(true);
    try {
      const data = await request("/history", { token });
      setItems(data.items || []);
      setError("");
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
    }
  }, [token]);
  useEffect(() => { load(); }, [load]);
  return <div className="page-content">
    <PageHeader eyebrow="SAVED ANALYSES" title="Matching history." description="Review previous results. Resume and job-description text are deliberately not retained." />
    {error && <div className="alert alert-error" role="alert">{error}<button onClick={load}>Retry</button></div>}
    <section className="panel history-panel">
      <div className="panel-heading"><div><span className="eyebrow">LOCAL HISTORY</span><h2>{items.length} {items.length === 1 ? "analysis" : "analyses"}</h2></div><span className="privacy-pill">◈ Metadata only</span></div>
      {busy ? <Loading label="Loading history…" /> : items.length ? <div className="history-table-wrap"><table className="history-table"><thead><tr><th>ROLE / JOB DESCRIPTION</th><th>VERSION SCORES</th><th>SKILLS FOUND</th><th>DATE</th><th /></tr></thead><tbody>
        {items.map((item) => <tr key={item.id} onClick={() => onView(item)} tabIndex={0} onKeyDown={(event) => event.key === "Enter" && onView(item)}>
          <td><strong>{item.job_title}</strong><small>{item.resume_label || "Resume analysis"}</small></td>
          <td><div className="history-scores"><b>{Math.round(item.similarity_score * 100)}%</b><span>V3</span><i>V1 {Math.round((item.scores?.V1 || 0) * 100)} · V2 {Math.round((item.scores?.V2 || 0) * 100)}</i></div></td>
          <td><span className="history-skill-count">{item.matched_skills?.length || 0} matched</span></td>
          <td>{new Date(item.created_at).toLocaleDateString()}</td>
          <td><button className="icon-button" aria-label="View result">→</button></td>
        </tr>)}
      </tbody></table></div> : <EmptyState title="Your history is clear" text="Completed analyses will be saved here with scores and insights, but without the resume text." />}
    </section>
  </div>;
}

function Evaluation({ token }) {
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setBusy(true);
    try { setReport(await request("/evaluation", { token })); setError(""); }
    catch (reason) { setError(reason.message); }
    finally { setBusy(false); }
  }, [token]);
  useEffect(() => { load(); }, [load]);
  const versions = useMemo(() => report ? Object.entries(report.ranking_at_3 || {}) : [], [report]);
  return <div className="page-content">
    <PageHeader eyebrow="MODEL EVALUATION" title="Measure relevance, not accuracy claims." description="All versions use the same held-out queries. V3 settings are tuned on validation queries only." />
    {error && <div className="alert alert-error" role="alert">{error}<button onClick={load}>Retry</button></div>}
    {busy && !report ? <Loading label="Loading evaluation report…" /> : report && <>
      <div className="alert alert-info"><span>ⓘ</span>Cosine similarity is a ranking signal, not a probability or prediction accuracy. Metrics below use manually assigned relevance labels from this project benchmark.</div>
      <section className="evaluation-dataset panel"><div className="dataset-icon">▤</div><div><span className="eyebrow">EVALUATION DATASET</span><h2>{report.dataset.resumes} resumes · {report.dataset.job_descriptions} job descriptions · {report.dataset.labelled_pairs} labelled pairs</h2><p>{report.dataset.source}</p><small>Split by job: {Object.entries(report.dataset.split_by_job || {}).map(([key, value]) => `${key}: ${value.join(", ")}`).join(" · ")}</small></div></section>
      <section className="panel comparison-panel"><div className="panel-heading"><div><span className="eyebrow">HELD-OUT TEST SET</span><h2>Pipeline comparison</h2></div><span className="period-pill">SAME TEST QUERIES</span></div>
        <div className="table-scroll"><table className="evaluation-table"><thead><tr><th>PIPELINE</th><th>PRECISION@3</th><th>RECALL@3</th><th>MRR</th><th>NDCG@3</th><th>CALIBRATED MAE ↓</th></tr></thead><tbody>{versions.map(([version, values]) => <tr key={version}><td><span className={`version-badge ${version.toLowerCase()}`}>{version}</span>{version === "V3" ? " Optimized" : version === "V2" ? " Semantic" : " Baseline"}</td><td>{values.ranking.test.precision_at_3.toFixed(3)}</td><td>{values.ranking.test.recall_at_3.toFixed(3)}</td><td>{values.ranking.test.mrr.toFixed(3)}</td><td>{values.ranking.test.ndcg_at_3.toFixed(3)}</td><td>{values.cosine_calibration.test_mae_after_validation_calibration.toFixed(3)}</td></tr>)}</tbody></table></div>
        <div className="metric-glossary"><span><b>Precision@3</b> Relevant results among top three</span><span><b>Recall@3</b> Relevant results retrieved</span><span><b>MRR</b> Rank of first relevant result</span><span><b>NDCG@3</b> Graded ranking quality</span><span><b>Calibrated MAE</b> Validation-fit score error</span></div>
      </section>
      <section className="panel calibration-panel"><div className="panel-heading"><div><span className="eyebrow">SCORE INTERPRETATION</span><h2>Cosine calibration</h2></div></div><div className="calibration-grid">{versions.map(([version, values]) => <div className="calibration-card" key={version}><span className={`version-badge ${version.toLowerCase()}`}>{version}</span><strong>{values.cosine_calibration.test_spearman_vs_relevance === null ? "N/A" : values.cosine_calibration.test_spearman_vs_relevance.toFixed(3)}</strong><small>test Spearman correlation</small><span className="calibration-mae">Calibrated MAE {values.cosine_calibration.test_mae_after_validation_calibration.toFixed(3)}</span></div>)}</div><p className="calibration-explain">{report.metrics_explanation.calibration_mae} Scores should not be read as probabilities.</p></section>
      <section className="panel structured-panel"><div className="panel-heading"><div><span className="eyebrow">JSON RELIABILITY</span><h2>Structured output checks</h2></div><span className={`provider-pill ${report.structured_output_reliability.provider_configured ? "provider-live" : ""}`}>{report.structured_output_reliability.provider_configured ? "GROQ CHECKED" : "LOCAL FALLBACK"}</span></div><div className="reliability-stats"><div><strong>{report.structured_output_reliability.local_fallback_required_field_validation_rate === null ? "N/A" : `${Math.round(report.structured_output_reliability.local_fallback_required_field_validation_rate * 100)}%`}</strong><span>local/fallback schema validation</span></div><div><strong>{report.structured_output_reliability.groq_successful_structured_response_rate === null ? "Not run" : `${Math.round(report.structured_output_reliability.groq_successful_structured_response_rate * 100)}%`}</strong><span>actual Groq structured response rate</span></div><div><strong>{report.structured_output_reliability.actual_groq_responses}</strong><span>valid Groq responses</span></div></div><p className="calibration-explain">JSON parse rate: {report.structured_output_reliability.groq_json_parsing_success_rate === null ? "not run (Groq disabled)" : `${Math.round(report.structured_output_reliability.groq_json_parsing_success_rate * 100)}%`} · Required-field rate: {report.structured_output_reliability.groq_required_field_validation_rate === null ? "not run (Groq disabled)" : `${Math.round(report.structured_output_reliability.groq_required_field_validation_rate * 100)}%`}</p><div className="table-scroll"><table className="evaluation-table"><thead><tr><th>PROMPT VERSION</th><th>LOCAL SCHEMA VALIDATION</th><th>GROQ JSON PARSE</th><th>GROQ REQUIRED FIELDS</th><th>GROQ SUCCESS</th></tr></thead><tbody>{Object.entries(report.structured_output_reliability.by_prompt_version || {}).map(([version, values]) => <tr key={version}><td><span className={`version-badge ${version.toLowerCase()}`}>{version}</span></td><td>{Math.round(values.local_fallback_required_field_validation_rate * 100)}%</td><td>{values.groq_json_parsing_success_rate === null ? "Not run" : `${Math.round(values.groq_json_parsing_success_rate * 100)}%`}</td><td>{values.groq_required_field_validation_rate === null ? "Not run" : `${Math.round(values.groq_required_field_validation_rate * 100)}%`}</td><td>{values.groq_successful_structured_response_rate === null ? "Not run" : `${Math.round(values.groq_successful_structured_response_rate * 100)}%`}</td></tr>)}</tbody></table></div></section>
      <section className="limitations-box"><strong>Dataset limitations</strong><ul>{report.dataset.limitations.map((item) => <li key={item}>{item}</li>)}</ul><p>V3 is not assumed to be better. Compare its held-out metrics with V1 and V2 before describing an improvement.</p></section>
    </>}
  </div>;
}

function Loading({ label }) {
  return <div className="loading-state"><span className="spinner spinner-dark" />{label}</div>;
}

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("resumematch-token") || "");
  const [page, setPage] = useState("dashboard");
  const [result, setResult] = useState(null);

  function login(accessToken) {
    localStorage.setItem("resumematch-token", accessToken);
    setToken(accessToken);
    setPage("dashboard");
  }
  function logout() {
    localStorage.removeItem("resumematch-token");
    setToken("");
    setResult(null);
  }
  function showResult(value) {
    setResult(value);
    setPage("results");
  }
  function quickNavigate(target) {
    setPage(target || "analyze");
  }

  if (!token) return <Login onLogin={login} />;
  return <div className="app-shell">
    <Sidebar page={page} setPage={setPage} onLogout={logout} />
    <main className="main-panel">
      <header className="topbar"><div className="breadcrumb"><span>Workspace</span><i>/</i><strong>{page === "results" ? "Analysis results" : NAV_ITEMS.find((item) => item.id === page)?.label || "Overview"}</strong></div><div className="topbar-right"><span className="secure-indicator"><i /> Local workspace</span><span className="user-avatar">A</span></div></header>
      {page === "dashboard" && <Dashboard token={token} onAnalyze={quickNavigate} onView={showResult} />}
      {page === "analyze" && <Analyze token={token} onResult={showResult} />}
      {page === "results" && result && <Results result={result} onNew={() => setPage("analyze")} />}
      {page === "results" && !result && <div className="page-content"><EmptyState title="No result selected" text="Start a new analysis to see matching insights." action="New analysis" onClick={() => setPage("analyze")} /></div>}
      {page === "history" && <History token={token} onView={showResult} />}
      {page === "evaluation" && <Evaluation token={token} />}
    </main>
  </div>;
}
