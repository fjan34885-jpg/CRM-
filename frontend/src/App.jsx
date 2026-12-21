import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity, ArrowRight, ArrowUpRight, Bell, BriefcaseBusiness,
  CalendarDays, Check, CheckCheck, ChevronDown, ChevronLeft, ChevronRight, ChevronsUpDown,
  CircleHelp, Download, Eye, FileBarChart, Filter, LayoutDashboard, ListTodo,
  LogOut, Menu, Plus, Search, Settings, ShieldCheck, SlidersHorizontal,
  Users, X, Building2, UserRound, Target, TrendingUp, AlertCircle, RefreshCw, Pencil,
  Trash2, UserPlus, KeyRound, QrCode, CalendarClock,
} from 'lucide-react'
import { api, API_BASE, clearSession } from './api'
import './App.css'

const LOGO = '/deepvision-logo.png'
const STORAGE_KEY = 'deepvision.access'
const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'customers', label: 'Customers', icon: Building2 },
  { id: 'leads', label: 'Leads', icon: Target },
  { id: 'deals', label: 'Deals', icon: BriefcaseBusiness },
  { id: 'tasks', label: 'Tasks', icon: ListTodo },
  { id: 'meetings', label: 'Meetings', icon: CalendarDays },
  { id: 'reports', label: 'Reports', icon: FileBarChart },
]
const FORM_FIELDS = {
  customers: [
    { key: 'name', label: 'Contact name', required: true },
    { key: 'company', label: 'Company', required: true },
    { key: 'email', label: 'Email address', type: 'email', required: true },
    { key: 'phone', label: 'Phone number' },
    { key: 'status', label: 'Status', type: 'select', options: ['Active', 'Prospect', 'At risk', 'Inactive'] },
    { key: 'assigned_to', label: 'Assigned employee', type: 'assigned' },
    { key: 'notes', label: 'Notes', type: 'textarea', wide: true },
  ],
  leads: [
    { key: 'name', label: 'Contact name', required: true },
    { key: 'company', label: 'Company', required: true },
    { key: 'email', label: 'Email address', type: 'email', required: true },
    { key: 'phone', label: 'Phone number' },
    { key: 'source', label: 'Lead source', type: 'select', options: ['Referral', 'Website', 'Conference', 'Outbound', 'Other'] },
    { key: 'status', label: 'Pipeline stage', type: 'select', options: ['New', 'Qualified', 'Proposal', 'Negotiation', 'Won', 'Lost'] },
    { key: 'priority', label: 'Priority', type: 'select', options: ['Low', 'Normal', 'High'] },
    { key: 'assigned_to', label: 'Assigned employee', type: 'assigned' },
    { key: 'notes', label: 'Notes', type: 'textarea', wide: true },
  ],
  deals: [
    { key: 'title', label: 'Deal name', required: true },
    { key: 'company', label: 'Company', required: true },
    { key: 'value', label: 'Deal value (USD)', type: 'number', required: true },
    { key: 'stage', label: 'Pipeline stage', type: 'select', options: ['New', 'Qualified', 'Proposal', 'Negotiation', 'Won', 'Lost'] },
    { key: 'expected_close', label: 'Expected close', type: 'date', required: true },
    { key: 'assigned_to', label: 'Assigned employee', type: 'assigned' },
  ],
  tasks: [
    { key: 'title', label: 'Task title', required: true },
    { key: 'description', label: 'Description', type: 'textarea', wide: true },
    { key: 'priority', label: 'Priority', type: 'select', options: ['Low', 'Normal', 'High'] },
    { key: 'deadline', label: 'Deadline', type: 'date', required: true },
    { key: 'status', label: 'Status', type: 'select', options: ['Pending', 'In progress', 'Completed'] },
    { key: 'assigned_to', label: 'Assigned employee', type: 'assigned' },
  ],
  meetings: [
    { key: 'title', label: 'Meeting title', required: true },
    { key: 'agenda', label: 'Agenda', type: 'textarea', wide: true },
    { key: 'starts_at', label: 'Starts', type: 'date', required: true },
    { key: 'ends_at', label: 'Ends', type: 'date', required: true },
    { key: 'status', label: 'Status', type: 'select', options: ['Scheduled', 'Completed', 'Cancelled'] },
    { key: 'participants', label: 'Participants', type: 'participants', wide: true },
    { key: 'link', label: 'Meeting link (optional)', type: 'url', wide: true },
  ],
}
const COLUMNS = {
  customers: [
    ['name', 'Contact'], ['company', 'Company'], ['email', 'Email'], ['status', 'Status'],
    ['assigned_to', 'Owner'],
  ],
  leads: [
    ['name', 'Contact'], ['company', 'Company'], ['source', 'Source'], ['status', 'Stage'],
    ['priority', 'Priority'], ['assigned_to', 'Owner'],
  ],
  deals: [
    ['title', 'Opportunity'], ['company', 'Company'], ['value', 'Value'], ['stage', 'Stage'],
    ['expected_close', 'Expected close'], ['assigned_to', 'Owner'],
  ],
  tasks: [
    ['title', 'Task'], ['priority', 'Priority'], ['deadline', 'Due date'], ['status', 'Status'],
    ['assigned_to', 'Assigned to'],
  ],
  meetings: [
    ['title', 'Meeting'], ['starts_at', 'Date & time'], ['status', 'Status'],
    ['organizer_id', 'Organizer'],
  ],
}
const SORT_FIELDS = {
  customers: 'name', leads: 'name', deals: 'title', tasks: 'deadline', meetings: 'starts_at',
}
const EMPTY_REPORT = {
  customers: 0, leads: 0, deals: 0, tasks: 0, meetings: 0, deal_value: 0,
  won_value: 0, lead_statuses: {}, deal_stages: {}, employee_activity: [],
}

function Logo({ compact = false }) {
  return (
    <div className={`brand-mark${compact ? ' brand-mark-compact' : ''}`} aria-label="DeepVision">
      <img src={LOGO} alt="DeepVision.ai logo" />
    </div>
  )
}

function Spinner({ label = 'Loading your workspace' }) {
  return <div className="loading-state"><span className="spinner" />{label}</div>
}

function StatusBadge({ value }) {
  const kind = String(value || '').toLowerCase().replaceAll(' ', '-')
  return <span className={`status-badge status-${kind}`}>{value || '—'}</span>
}

function Avatar({ name, small = false }) {
  const initials = (name || 'DV').split(' ').map((part) => part[0]).slice(0, 2).join('').toUpperCase()
  return <span className={`avatar${small ? ' avatar-small' : ''}`}>{initials}</span>
}

function PageTitle({ eyebrow, title, description, action }) {
  return (
    <div className="page-title-row">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p className="page-description">{description}</p>}
      </div>
      {action}
    </div>
  )
}

function Toast({ toast, dismiss }) {
  if (!toast) return null
  return (
    <div className={`toast toast-${toast.kind}`} role="status">
      {toast.kind === 'error' ? <AlertCircle size={18} /> : <Check size={18} />}
      <span>{toast.message}</span>
      <button aria-label="Dismiss notification" onClick={dismiss}><X size={16} /></button>
    </div>
  )
}

function LoginScreen({ onAuthenticated }) {
  const [role, setRole] = useState('')
  const [credentials, setCredentials] = useState({ email: '', password: '' })
  const [challenge, setChallenge] = useState(null)
  const [qr, setQr] = useState('')
  const [manualKey, setManualKey] = useState('')
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const chooseRole = (nextRole) => {
    setRole(nextRole)
    setCredentials({
      email: nextRole === 'Administrator' ? 'admin@deepvision.demo' : 'employee@deepvision.demo',
      password: '',
    })
    setChallenge(null)
    setQr('')
    setManualKey('')
    setCode('')
    setError('')
  }

  const submitCredentials = async (event) => {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const result = await api('/api/auth/login', {
        method: 'POST',
        body: { ...credentials, role },
      })
      const token = result.enrollment_token || result.verification_token
      setChallenge({ ...result, token })
      if (result.enrollment_required) {
        const image = await api('/api/auth/enroll/qr', { token })
        setQr(URL.createObjectURL(image))
        const key = await api('/api/auth/enroll/manual-key', { token })
        setManualKey(await key.text())
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => () => {
    if (qr) URL.revokeObjectURL(qr)
  }, [qr])

  const submitCode = async (event) => {
    event.preventDefault()
    if (!/^\d{6}$/.test(code)) {
      setError('Enter the six-digit code from your authenticator app.')
      return
    }
    setError('')
    setBusy(true)
    try {
      const result = await api(
        challenge.enrollment_required ? '/api/auth/enroll/verify' : '/api/auth/verify',
        { method: 'POST', token: challenge.token, body: { code } },
      )
      localStorage.setItem(STORAGE_KEY, result.access_token)
      onAuthenticated(result.user, result.access_token)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="login-layout">
      <section className="login-brand-side">
        <div className="login-brand-top"><Logo /><span className="brand-caption">CUSTOMER RELATIONSHIP MANAGEMENT</span></div>
        <div className="login-brand-copy">
          <div className="brand-kicker"><span /> BUSINESS, IN CLEAR VIEW</div>
          <h1>Build stronger<br />customer relationships.</h1>
          <p>A focused workspace to bring every conversation, opportunity, and next step together.</p>
        </div>
        <div className="login-brand-footer"><ShieldCheck size={16} /> Secure access with authenticator verification</div>
      </section>

      <section className="login-form-side">
        <div className="login-card">
          <div className="login-mobile-logo"><Logo /></div>
          {!role ? (
            <>
              <div className="eyebrow">WELCOME TO DEEPVISION</div>
              <h2>How would you like to sign in?</h2>
              <p className="login-subtitle">Choose your account type to continue to your workspace.</p>
              <div className="role-options">
                {['Administrator', 'Employee'].map((item) => (
                  <button key={item} className="role-option" onClick={() => chooseRole(item)}>
                    <span className="role-icon">{item === 'Administrator' ? <ShieldCheck /> : <UserRound />}</span>
                    <span><strong>Continue as {item}</strong><small>{item === 'Administrator' ? 'Manage your organization' : 'Access your assigned work'}</small></span>
                    <ArrowRight size={17} />
                  </button>
                ))}
              </div>
              <div className="login-note"><ShieldCheck size={16} /><span>Your account role is verified securely at sign in.</span></div>
            </>
          ) : !challenge ? (
            <>
              <button className="text-back" onClick={() => setRole('')}><ChevronLeft size={16} /> Back to role selection</button>
              <div className="eyebrow">SECURE SIGN IN</div>
              <h2>{role} access</h2>
              <p className="login-subtitle">Enter your account details to continue.</p>
              <form onSubmit={submitCredentials} className="form-stack login-fields">
                <label>Email address<input type="email" required autoComplete="username" value={credentials.email} onChange={(event) => setCredentials({ ...credentials, email: event.target.value })} /></label>
                <label>Password<input type="password" required autoComplete="current-password" value={credentials.password} onChange={(event) => setCredentials({ ...credentials, password: event.target.value })} /></label>
                {error && <div className="inline-error"><AlertCircle size={16} />{error}</div>}
                <button className="button button-primary button-wide" disabled={busy}>{busy ? 'Checking…' : 'Continue securely'}<ArrowRight size={17} /></button>
              </form>
              <div className="demo-credentials">
                <div className="demo-title"><CircleHelp size={15} /> Demo account</div>
                <div><span>{role} email</span><code>{role === 'Administrator' ? 'admin@deepvision.demo' : 'employee@deepvision.demo'}</code></div>
                <div><span>Password</span><code>{role === 'Administrator' ? 'AdminDemo!2026' : 'EmployeeDemo!2026'}</code></div>
              </div>
            </>
          ) : (
            <>
              <button className="text-back" onClick={() => { setChallenge(null); setQr(''); setManualKey(''); setCode(''); setError('') }}><ChevronLeft size={16} /> Back to sign in</button>
              <div className="eyebrow">{challenge.enrollment_required ? 'AUTHENTICATOR SETUP' : 'TWO-STEP VERIFICATION'}</div>
              <h2>{challenge.enrollment_required ? 'Secure your account' : 'Verify it’s you'}</h2>
              <p className="login-subtitle">
                {challenge.enrollment_required
                  ? 'Scan this QR code using Google Authenticator or another compatible app.'
                  : 'Enter the current six-digit code from your authenticator app.'}
              </p>
              {challenge.enrollment_required && (
                <>
                  <div className="qr-card">
                    {qr ? <img src={qr} alt="Authenticator enrollment QR code" /> : <span className="spinner" />}
                    <div><strong>DeepVision CRM</strong><small>One-time setup · codes refresh every 30 seconds</small></div>
                  </div>
                  <div className="manual-key">
                    <span>Can't scan the QR code? Enter this setup key in your authenticator app:</span>
                    <code>{manualKey || 'Loading setup key…'}</code>
                  </div>
                </>
              )}
              <form onSubmit={submitCode} className="form-stack login-fields">
                <label>Authenticator code
                  <input className="totp-input" inputMode="numeric" autoComplete="one-time-code" maxLength={6} pattern="[0-9]{6}" placeholder="000000" value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))} required />
                </label>
                {error && <div className="inline-error"><AlertCircle size={16} />{error}</div>}
                <button className="button button-primary button-wide" disabled={busy}>{busy ? 'Verifying…' : challenge.enrollment_required ? 'Verify and finish setup' : 'Verify and sign in'}<ArrowRight size={17} /></button>
              </form>
              <div className="login-note"><ShieldCheck size={16} /><span>Authenticator setup is required before CRM data is available.</span></div>
            </>
          )}
          <div className="login-legal">DeepVision CRM <span>·</span> Secure workspace</div>
        </div>
      </section>
    </main>
  )
}

function LoginGate({ onAuthenticated }) {
  return <LoginScreen onAuthenticated={onAuthenticated} />
}

function recordName(user, field) {
  return user?.[field] || '—'
}

function formatValue(key, value, employees = []) {
  if (key === 'value' && Number.isFinite(Number(value))) {
    return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(Number(value))
  }
  if (['assigned_to', 'organizer_id'].includes(key)) {
    return employees.find((employee) => employee.id === value)?.name || (value ? 'Unassigned' : '—')
  }
  if (['expected_close', 'deadline', 'starts_at'].includes(key) && value) {
    const date = new Date(value)
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString([], { month: 'short', day: 'numeric', ...(key === 'starts_at' ? { hour: 'numeric', minute: '2-digit' } : { year: 'numeric' }) })
  }
  return value || '—'
}

function editablePayload(resource, record, overrides = {}) {
  const payload = Object.fromEntries(
    FORM_FIELDS[resource].map((field) => [field.key, record[field.key]]),
  )
  if (resource === 'meetings' && record.organizer_id) {
    payload.organizer_id = record.organizer_id
  }
  return { ...payload, ...overrides }
}

function MetricCard({ label, value, change, icon: Icon, note }) {
  return (
    <article className="metric-card">
      <div className="metric-top"><span>{label}</span><span className="metric-icon"><Icon size={18} /></span></div>
      <div className="metric-value">{value}</div>
      <div className="metric-foot"><span className="metric-change"><ArrowUpRight size={14} />{change}</span><span>{note}</span></div>
    </article>
  )
}

function Dashboard({ summary, tasks, meetings, deals, currentUser, onNavigate, onEditTask, busy }) {
  const chartData = [
    { month: 'May', revenue: 32 }, { month: 'Jun', revenue: 38 }, { month: 'Jul', revenue: 35 },
    { month: 'Aug', revenue: 48 }, { month: 'Sep', revenue: 45 }, { month: 'Oct', revenue: 61 },
  ]
  const visibleTasks = tasks.slice(0, 4)
  const visibleMeetings = meetings.filter((meeting) => meeting.status === 'Scheduled').slice(0, 3)
  const winRate = summary.leads ? Math.round(((summary.lead_statuses?.Won || 0) / summary.leads) * 100) : 0
  const personal = currentUser.role !== 'Administrator'

  if (busy) return <Spinner />

  return (
    <div className="page-content">
      <PageTitle
        eyebrow="OVERVIEW"
        title={`Good ${new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 18 ? 'afternoon' : 'evening'}, ${currentUser.name.split(' ')[0]}`}
        description={personal ? 'Here’s what needs your attention today.' : 'A clear view of your customer relationships and sales activity.'}
        action={<button className="button button-primary" onClick={() => onNavigate('customers')}><Plus size={17} /> New customer</button>}
      />
      <div className="metric-grid">
        <MetricCard label="Total customers" value={summary.customers} change="+8.2%" note="vs last month" icon={Users} />
        <MetricCard label="Open leads" value={summary.leads} change="+4.6%" note="active opportunities" icon={Target} />
        <MetricCard label="Active deals" value={summary.deals} change="+12.4%" note="in your pipeline" icon={BriefcaseBusiness} />
        <MetricCard label="Pending tasks" value={tasks.filter((task) => task.status !== 'Completed').length} change="On track" note="next 7 days" icon={ListTodo} />
      </div>
      <div className="dashboard-grid">
        <section className="panel sales-panel">
          <div className="panel-heading">
            <div><h3>Sales performance</h3><p>Closed revenue · last 6 months</p></div>
            <button className="small-select" onClick={() => onNavigate('reports')}>View report <ArrowRight size={14} /></button>
          </div>
          <div className="sales-summary"><strong>${(summary.won_value / 1000).toFixed(1)}k</strong><span className="trend-label"><ArrowUpRight size={15} /> 14.8%</span><small>closed revenue</small></div>
          <div className="chart-wrap">
            <svg className="sales-chart" viewBox="0 0 600 190" role="img" aria-label="Illustrative monthly sales performance chart">
              <defs><linearGradient id="salesGradient" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#171717" stopOpacity=".12" /><stop offset="90%" stopColor="#171717" stopOpacity="0" /></linearGradient></defs>
              {[30, 70, 110, 150].map((y) => <line key={y} x1="48" x2="590" y1={y} y2={y} stroke="#eee" />)}
              {[0, 1, 2, 3, 4, 5].map((index) => {
                const x = 70 + index * 99
                const y = 155 - chartData[index].revenue * 1.8
                return <g key={chartData[index].month}><text x={x} y="180" textAnchor="middle" fill="#929292" fontSize="11">{chartData[index].month}</text><circle cx={x} cy={y} r="3.5" fill="#171717" /></g>
              })}
              <text x="4" y="34" fill="#929292" fontSize="10">$60k</text><text x="4" y="74" fill="#929292" fontSize="10">$40k</text><text x="4" y="114" fill="#929292" fontSize="10">$20k</text><text x="4" y="154" fill="#929292" fontSize="10">$0</text>
              <path d={`M ${chartData.map((item, index) => `${70 + index * 99} ${155 - item.revenue * 1.8}`).join(' L ')}`} fill="none" stroke="#171717" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
              <path d={`M 70 155 L ${chartData.map((item, index) => `${70 + index * 99} ${155 - item.revenue * 1.8}`).join(' L ')} L 565 155 Z`} fill="url(#salesGradient)" />
            </svg>
          </div>
        </section>
        <section className="panel pipeline-panel">
          <div className="panel-heading"><div><h3>Lead conversion</h3><p>Progress through the pipeline</p></div><div className="panel-icon"><TrendingUp size={17} /></div></div>
          <div className="conversion-number">{winRate}<span>%</span></div>
          <div className="conversion-copy">lead-to-customer conversion rate</div>
          <div className="conversion-track"><span style={{ width: `${Math.max(4, Math.min(winRate, 100))}%` }} /></div>
          <div className="pipeline-breakdown">
            {['New', 'Qualified', 'Proposal', 'Won'].map((stage) => (
              <div key={stage}><span><i />{stage}</span><strong>{summary.lead_statuses?.[stage] || 0}</strong></div>
            ))}
          </div>
        </section>
      </div>
      <div className="dashboard-grid lower-grid">
        <section className="panel">
          <div className="panel-heading"><div><h3>My tasks</h3><p>Your upcoming priorities</p></div><button className="text-action" onClick={() => onNavigate('tasks')}>View all <ArrowRight size={14} /></button></div>
          <div className="compact-list">
            {visibleTasks.length === 0 ? <div className="empty-inline">No tasks to show.</div> : visibleTasks.map((task) => (
              <div className="compact-row" key={task.id}>
                <button className={`task-check${task.status === 'Completed' ? ' is-complete' : ''}`} onClick={() => onEditTask(task)} aria-label={`Edit task ${task.title}`}>{task.status === 'Completed' && <Check size={13} />}</button>
                <div className="compact-main"><strong>{task.title}</strong><small>{formatValue('deadline', task.deadline)} <span>·</span> {task.status}</small></div>
                <StatusBadge value={task.priority} />
              </div>
            ))}
          </div>
        </section>
        <section className="panel">
          <div className="panel-heading"><div><h3>Upcoming meetings</h3><p>Stay ready for the next conversation</p></div><button className="text-action" onClick={() => onNavigate('meetings')}>Calendar <ArrowRight size={14} /></button></div>
          <div className="compact-list">
            {visibleMeetings.length === 0 ? <div className="empty-inline">No upcoming meetings.</div> : visibleMeetings.map((meeting) => (
              <div className="meeting-row" key={meeting.id}>
                <div className="meeting-date"><strong>{new Date(meeting.starts_at).toLocaleDateString([], { day: '2-digit' })}</strong><small>{new Date(meeting.starts_at).toLocaleDateString([], { month: 'short' }).toUpperCase()}</small></div>
                <div className="compact-main"><strong>{meeting.title}</strong><small>{formatValue('starts_at', meeting.starts_at)} <span>·</span> {recordName(meeting, 'status')}</small></div>
                <CalendarClock size={17} className="muted-icon" />
              </div>
            ))}
          </div>
        </section>
      </div>
      <section className="panel recent-deals">
        <div className="panel-heading"><div><h3>Pipeline snapshot</h3><p>Latest opportunities in progress</p></div><button className="text-action" onClick={() => onNavigate('deals')}>Open pipeline <ArrowRight size={14} /></button></div>
        {deals.length === 0 ? <div className="empty-inline">No opportunities yet.</div> : (
          <div className="deal-snapshot-list">{deals.slice(0, 4).map((deal) => (
            <div className="deal-snapshot" key={deal.id}><div className="deal-dot" /><div className="deal-snapshot-title"><strong>{deal.title}</strong><small>{deal.company}</small></div><StatusBadge value={deal.stage} /><strong className="deal-value">{formatValue('value', deal.value)}</strong></div>
          ))}</div>
        )}
      </section>
    </div>
  )
}

function RecordTable({ page, items, employees, onEdit, onDelete, onTaskComplete, onSort, sortBy, currentUser, onStageChange, onView }) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead><tr>
          {COLUMNS[page].map(([key, label]) => (
            <th key={key}><button className="sort-button" onClick={() => onSort(key)}>{label}<ChevronsUpDown size={13} className={sortBy === key ? 'sort-active' : ''} /></button></th>
          ))}
          <th className="action-column"><span>Actions</span></th>
        </tr></thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              {COLUMNS[page].map(([key]) => (
                <td key={key}>
                  {page === 'deals' && key === 'stage' ? (
                    <select className="inline-stage" value={item.stage} aria-label={`Stage of ${item.title}`} onChange={(event) => onStageChange({ ...item, stage: event.target.value })}>
                      {FORM_FIELDS.deals.find((field) => field.key === 'stage').options.map((stage) => <option key={stage}>{stage}</option>)}
                    </select>
                  ) : ['status', 'priority', 'stage'].includes(key) ? (
                    <StatusBadge value={item[key]} />
                  ) : (
                    <span className={key === 'title' || key === 'name' ? 'cell-primary' : ''}>{formatValue(key, item[key], employees)}</span>
                  )}
                </td>
              ))}
              <td>
                <div className="row-actions">
                  {page === 'customers' && <button className="icon-button" title="View customer details and history" onClick={() => onView(item)}><Eye size={15} /></button>}
                  {page === 'tasks' && item.status !== 'Completed' && <button className="icon-button" title="Mark task complete" onClick={() => onTaskComplete(item)}><CheckCheck size={16} /></button>}
                  <button className="icon-button" title="Edit record" onClick={() => onEdit(item)}><Pencil size={15} /></button>
                  {(currentUser.role === 'Administrator' || !['customers', 'meetings'].includes(page)) && <button className="icon-button danger-icon" title="Delete record" onClick={() => onDelete(item)}><Trash2 size={15} /></button>}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {items.length === 0 && <div className="empty-state"><div className="empty-icon"><Search size={21} /></div><strong>No records found</strong><p>Try another search, or create a new record.</p></div>}
    </div>
  )
}

function MeetingCalendar({ meetings, month, setMonth, onEdit }) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1)
  const startOffset = (first.getDay() + 6) % 7
  const dayCount = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  const cells = Array.from({ length: Math.ceil((startOffset + dayCount) / 7) * 7 }, (_, index) => {
    const date = new Date(month.getFullYear(), month.getMonth(), index - startOffset + 1)
    const sameMonth = date.getMonth() === month.getMonth()
    const dateKey = date.toLocaleDateString('en-CA')
    return {
      date,
      sameMonth,
      meetings: sameMonth
        ? meetings.filter((meeting) => new Date(meeting.starts_at).toLocaleDateString('en-CA') === dateKey)
        : [],
    }
  })

  return (
    <div className="calendar-view">
      <div className="calendar-heading"><div><strong>{month.toLocaleDateString([], { month: 'long', year: 'numeric' })}</strong><small>{meetings.length} visible meetings</small></div><div><button className="icon-button" aria-label="Previous month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft size={17} /></button><button className="icon-button" aria-label="Next month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight size={17} /></button></div></div>
      <div className="calendar-grid">
        {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((day) => <div key={day} className="calendar-weekday">{day}</div>)}
        {cells.map((cell) => (
          <div className={`calendar-day${cell.sameMonth ? '' : ' calendar-day-muted'}`} key={cell.date.toISOString()}>
            <span>{cell.date.getDate()}</span>
            {cell.meetings.map((meeting) => <button key={meeting.id} className={`calendar-event${meeting.status === 'Cancelled' ? ' calendar-event-cancelled' : ''}`} onClick={() => onEdit(meeting)} title={`${meeting.title} · ${new Date(meeting.starts_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`}><strong>{new Date(meeting.starts_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</strong> {meeting.title}</button>)}
          </div>
        ))}
      </div>
    </div>
  )
}

function RecordEditor({ page, record, employees, currentUser, onClose, onSave, busy }) {
  const fields = FORM_FIELDS[page] || []
  const [values, setValues] = useState(() => {
    const next = { ...(record || {}) }
    fields.forEach((field) => {
      if (next[field.key] === undefined) {
        if (field.key === 'assigned_to') next[field.key] = currentUser.role === 'Employee' ? currentUser.id : ''
        else if (field.key === 'organizer_id') next[field.key] = currentUser.id
        else if (field.key === 'participants') next[field.key] = [currentUser.id]
        else if (field.type === 'select') next[field.key] = field.options[0]
        else if (field.type === 'date') next[field.key] = new Date(Date.now() + 3600_000).toISOString().slice(0, 16)
        else if (field.type === 'number') next[field.key] = 0
        else next[field.key] = ''
      }
    })
    if (next.participants && !Array.isArray(next.participants)) next.participants = []
    return next
  })

  const submit = (event) => {
    event.preventDefault()
    const clean = {}
    fields.forEach((field) => {
      clean[field.key] = values[field.key]
      if (field.type === 'number') clean[field.key] = Number(clean[field.key])
      if (field.key === 'assigned_to' && !clean[field.key]) clean[field.key] = null
      if (field.type === 'date' && clean[field.key]) clean[field.key] = new Date(clean[field.key]).toISOString()
    })
    if (page === 'meetings') clean.organizer_id = record?.organizer_id || currentUser.id
    onSave(clean)
  }

  const toggleParticipant = (id) => {
    setValues((state) => ({
      ...state,
      participants: state.participants.includes(id)
        ? state.participants.filter((participant) => participant !== id)
        : [...state.participants, id],
    }))
  }

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="record-modal-title">
        <div className="modal-heading"><div><div className="eyebrow">{record ? 'UPDATE RECORD' : 'NEW RECORD'}</div><h2 id="record-modal-title">{record ? 'Edit' : 'Create'} {page.slice(0, -1)}</h2></div><button className="icon-button" aria-label="Close" onClick={onClose}><X size={19} /></button></div>
        <form onSubmit={submit}>
          <div className="modal-fields">
            {fields.map((field) => (
              <label key={field.key} className={field.wide ? 'field-wide' : ''}>{field.label}
                {field.type === 'textarea' ? (
                  <textarea rows={3} maxLength={4000} value={values[field.key]} onChange={(event) => setValues({ ...values, [field.key]: event.target.value })} />
                ) : field.type === 'select' ? (
                  <select value={values[field.key]} onChange={(event) => setValues({ ...values, [field.key]: event.target.value })}>{field.options.map((option) => <option key={option}>{option}</option>)}</select>
                ) : field.type === 'assigned' ? (
                  currentUser.role === 'Administrator' ? <select value={values.assigned_to || ''} onChange={(event) => setValues({ ...values, assigned_to: event.target.value || null })}><option value="">Unassigned</option>{employees.filter((employee) => employee.active && employee.role === 'Employee').map((employee) => <option key={employee.id} value={employee.id}>{employee.name}</option>)}</select> : <input value={currentUser.name} disabled />
                ) : field.type === 'participants' ? (
                  <div className="participant-choices">{employees.filter((employee) => employee.active).map((employee) => <label key={employee.id}><input type="checkbox" checked={values.participants.includes(employee.id)} onChange={() => toggleParticipant(employee.id)} />{employee.name}</label>)}</div>
                ) : (
                  <input type={field.type === 'date' ? 'datetime-local' : field.type || 'text'} min={field.type === 'number' ? '0' : undefined} required={field.required} value={field.type === 'date' && values[field.key] ? String(values[field.key]).slice(0, 16) : values[field.key]} onChange={(event) => setValues({ ...values, [field.key]: event.target.value })} />
                )}
              </label>
            ))}
          </div>
          <div className="modal-footer"><button type="button" className="button button-secondary" onClick={onClose}>Cancel</button><button className="button button-primary" disabled={busy}>{busy ? 'Saving…' : record ? 'Save changes' : 'Create record'}</button></div>
        </form>
      </section>
    </div>
  )
}

function CustomerDetail({ record, history, employees, onClose, onEdit }) {
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="modal-card customer-detail-card" role="dialog" aria-modal="true" aria-labelledby="customer-detail-title">
        <div className="modal-heading"><div className="customer-detail-heading"><Avatar name={record.name} /><div><div className="eyebrow">CUSTOMER RECORD</div><h2 id="customer-detail-title">{record.company}</h2><p>{record.name} · {record.email}</p></div></div><button className="icon-button" aria-label="Close" onClick={onClose}><X size={19} /></button></div>
        <div className="customer-detail-body">
          <div className="customer-detail-grid"><div><small>Status</small><StatusBadge value={record.status} /></div><div><small>Phone</small><strong>{record.phone || '—'}</strong></div><div><small>Account owner</small><strong>{employees.find((employee) => employee.id === record.assigned_to)?.name || 'Unassigned'}</strong></div><div><small>Added</small><strong>{formatValue('starts_at', record.created_at)}</strong></div></div>
          <div className="customer-notes"><h3>Account notes</h3><p>{record.notes || 'No notes have been added.'}</p></div>
          <div className="customer-history"><h3>Interaction history</h3>{history.loading ? <Spinner label="Loading history…" /> : history.error ? <div className="empty-inline">{history.error}</div> : history.items.length === 0 ? <div className="empty-inline">No recorded interactions yet.</div> : history.items.map((event) => <div className="customer-history-row" key={event.id}><span><Activity size={14} /></span><div><strong>{event.summary}</strong><small>{event.actor} · {formatValue('starts_at', event.timestamp)}</small></div></div>)}</div>
        </div>
        <div className="modal-footer customer-detail-footer"><button className="button button-secondary" onClick={onClose}>Close</button><button className="button button-primary" onClick={onEdit}><Pencil size={15} />Edit customer</button></div>
      </section>
    </div>
  )
}

function EmployeeEditor({ onClose, onSave, busy }) {
  const [values, setValues] = useState({ name: '', email: '', password: '' })
  return (
    <div className="modal-backdrop">
      <section className="modal-card" role="dialog" aria-modal="true">
        <div className="modal-heading"><div><div className="eyebrow">TEAM ACCESS</div><h2>Invite an employee</h2></div><button className="icon-button" aria-label="Close" onClick={onClose}><X size={19} /></button></div>
        <form onSubmit={(event) => { event.preventDefault(); onSave(values) }}>
          <div className="modal-fields single-column">
            <label>Full name<input required minLength={2} value={values.name} onChange={(event) => setValues({ ...values, name: event.target.value })} /></label>
            <label>Work email<input required type="email" value={values.email} onChange={(event) => setValues({ ...values, email: event.target.value })} /></label>
            <label>Temporary password<input required type="password" minLength={12} value={values.password} onChange={(event) => setValues({ ...values, password: event.target.value })} /><small>At least 12 characters including a number. Ask the employee to change this after signing in.</small></label>
          </div>
          <div className="modal-footer"><button type="button" className="button button-secondary" onClick={onClose}>Cancel</button><button className="button button-primary" disabled={busy}>{busy ? 'Creating…' : 'Create employee'}</button></div>
        </form>
      </section>
    </div>
  )
}

function App() {
  const [user, setUser] = useState(null)
  const [token, setToken] = useState(localStorage.getItem(STORAGE_KEY))
  const [sessionLoading, setSessionLoading] = useState(Boolean(localStorage.getItem(STORAGE_KEY)))
  const [page, setPage] = useState('dashboard')
  const [collapsed, setCollapsed] = useState(false)
  const [mobileNav, setMobileNav] = useState(false)
  const [notificationOpen, setNotificationOpen] = useState(false)
  const [notifications, setNotifications] = useState([])
  const [items, setItems] = useState([])
  const [summary, setSummary] = useState(EMPTY_REPORT)
  const [tasks, setTasks] = useState([])
  const [meetings, setMeetings] = useState([])
  const [deals, setDeals] = useState([])
  const [employees, setEmployees] = useState([])
  const [activity, setActivity] = useState([])
  const [settings, setSettings] = useState({ organization_name: 'DeepVision', default_currency: 'USD', reminders_enabled: true })
  const [busy, setBusy] = useState(false)
  const [loadingData, setLoadingData] = useState(false)
  const [error, setError] = useState('')
  const [toast, setToast] = useState(null)
  const [refresh, setRefresh] = useState(0)
  const [modal, setModal] = useState(null)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sortBy, setSortBy] = useState('created_at')
  const [sortDir, setSortDir] = useState('desc')
  const [pageNum, setPageNum] = useState(1)
  const [pageTotal, setPageTotal] = useState(0)
  const [reportRange, setReportRange] = useState('30')
  const [meetingView, setMeetingView] = useState('list')
  const [calendarMonth, setCalendarMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1))
  const [profileName, setProfileName] = useState('')
  const [passwordForm, setPasswordForm] = useState({ current_password: '', new_password: '', code: '' })
  const [reEnroll, setReEnroll] = useState(null)
  const [reEnrollQr, setReEnrollQr] = useState('')

  const isAdmin = user?.role === 'Administrator'
  const availableNav = useMemo(
    () => [...NAV_ITEMS, ...(isAdmin ? [{ id: 'employees', label: 'Employees', icon: Users }, { id: 'activity', label: 'Activity log', icon: Activity }, { id: 'settings', label: 'Settings', icon: Settings }] : []), { id: 'profile', label: 'My profile', icon: UserRound }],
    [isAdmin],
  )
  const isRecordPage = Boolean(FORM_FIELDS[page])
  const plural = page

  const notify = useCallback((message, kind = 'success') => {
    setToast({ message, kind })
    window.setTimeout(() => setToast(null), 4200)
  }, [])

  const handleAuthenticated = (authenticatedUser, accessToken) => {
    setUser(authenticatedUser)
    setToken(accessToken)
    setPage('dashboard')
    setSessionLoading(false)
    setProfileName(authenticatedUser.name)
  }

  const logout = () => {
    clearSession()
    setToken(null)
    setUser(null)
    setItems([])
    setPage('dashboard')
    setNotificationOpen(false)
    setReEnroll(null)
    setReEnrollQr('')
  }

  useEffect(() => {
    if (!token) {
      setSessionLoading(false)
      return
    }
    let alive = true
    api('/api/auth/me', { token })
      .then((sessionUser) => {
        if (!alive) return
        setUser(sessionUser)
        setProfileName(sessionUser.name)
        setSessionLoading(false)
      })
      .catch(() => {
        if (!alive) return
        clearSession()
        setToken(null)
        setSessionLoading(false)
      })
    return () => { alive = false }
  }, [token])

  useEffect(() => {
    if (!user || !token) return
    let alive = true
    setLoadingData(true)
    setError('')
    const load = async () => {
      try {
        if (isRecordPage) {
          const query = new URLSearchParams({
            page: String(pageNum), page_size: page === 'meetings' && meetingView === 'calendar' ? '100' : '8', sort_by: sortBy, sort_dir: sortDir, search,
          })
          if (statusFilter) query.set('status', statusFilter)
          const result = await api(`/api/${plural}?${query}`, { token })
          if (alive) {
            setItems(result.items)
            setPageTotal(result.total)
          }
        } else if (page === 'dashboard') {
          const [totals, taskData, meetingData, dealData, noticeData] = await Promise.all([
            api('/api/reports/summary', { token }),
            api('/api/tasks?page_size=100', { token }),
            api('/api/meetings?page_size=100&sort_by=starts_at&sort_dir=asc', { token }),
            api('/api/deals?page_size=5&sort_by=created_at&sort_dir=desc', { token }),
            api('/api/notifications', { token }),
          ])
          if (alive) {
            setSummary(totals); setTasks(taskData.items); setMeetings(meetingData.items); setDeals(dealData.items); setNotifications(noticeData)
          }
        } else if (page === 'reports') {
          const query = new URLSearchParams()
          if (reportRange !== 'all') {
            const end = new Date()
            const start = new Date()
            start.setDate(start.getDate() - Number(reportRange))
            query.set('start_date', start.toISOString().slice(0, 10))
            query.set('end_date', end.toISOString().slice(0, 10))
          }
          const totals = await api(`/api/reports/summary?${query}`, { token })
          if (alive) setSummary(totals)
        } else if (page === 'employees') {
          const users = await api('/api/users', { token })
          if (alive) { setEmployees(users); setPageTotal(users.length) }
        } else if (page === 'activity') {
          const events = await api('/api/activity', { token })
          if (alive) setActivity(events)
        } else if (page === 'settings') {
          const configuration = await api('/api/settings', { token })
          if (alive) setSettings(configuration)
        }
        if (alive && !['employees'].includes(page)) {
          const people = user.role === 'Administrator' ? await api('/api/users', { token }) : []
          if (alive) setEmployees(people)
        }
      } catch (requestError) {
        if (requestError.status === 401) {
          logout()
          return
        }
        if (alive) setError(requestError.message)
      } finally {
        if (alive) setLoadingData(false)
      }
    }
    load()
    return () => { alive = false }
  }, [user, token, page, refresh, isRecordPage, plural, pageNum, search, sortBy, sortDir, statusFilter, reportRange, meetingView])

  const navigate = (nextPage) => {
    setPage(nextPage)
    setMobileNav(false)
    setNotificationOpen(false)
    setSearch('')
    setStatusFilter('')
    setPageNum(1)
    setSortBy(SORT_FIELDS[nextPage] || 'created_at')
    setSortDir('desc')
  }

  const refreshData = () => setRefresh((value) => value + 1)

  const showRecordModal = (record = null) => setModal({ kind: 'record', record })

  const saveRecord = async (values) => {
    setBusy(true)
    try {
      const endpoint = `/api/${page}${modal.record ? `/${modal.record.id}` : ''}`
      await api(endpoint, { method: modal.record ? 'PUT' : 'POST', body: values, token })
      setModal(null)
      notify(`${page.slice(0, -1)} ${modal.record ? 'updated' : 'created'} successfully.`)
      refreshData()
    } catch (requestError) {
      notify(requestError.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const showCustomerDetails = async (record) => {
    setModal({ kind: 'customer-detail', record, history: { loading: true, items: [] } })
    try {
      const events = await api(`/api/customers/${record.id}/activity`, { token })
      setModal((current) => current?.record.id === record.id
        ? { ...current, history: { loading: false, items: events } }
        : current)
    } catch (requestError) {
      setModal((current) => current?.record.id === record.id
        ? { ...current, history: { loading: false, items: [], error: requestError.message } }
        : current)
    }
  }

  const deleteRecord = async (record) => {
    if (!window.confirm(`Delete “${record.title || record.name}”? This action cannot be undone.`)) return
    try {
      await api(`/api/${page}/${record.id}`, { method: 'DELETE', token })
      notify('Record deleted.')
      refreshData()
    } catch (requestError) {
      notify(requestError.message, 'error')
    }
  }

  const completeTask = async (task) => {
    try {
      await api(`/api/tasks/${task.id}`, { method: 'PUT', body: editablePayload('tasks', task, { status: 'Completed' }), token })
      notify('Task marked as complete.')
      refreshData()
    } catch (requestError) {
      notify(requestError.message, 'error')
    }
  }

  const stageChange = async (deal) => {
    try {
      await api(`/api/deals/${deal.id}`, { method: 'PUT', body: editablePayload('deals', deal), token })
      notify('Deal stage updated.')
      refreshData()
    } catch (requestError) {
      notify(requestError.message, 'error')
      refreshData()
    }
  }

  const toggleEmployee = async (employee) => {
    try {
      await api(`/api/users/${employee.id}`, { method: 'PATCH', body: { active: !employee.active }, token })
      notify(`${employee.name} ${employee.active ? 'deactivated' : 'activated'}.`)
      refreshData()
    } catch (requestError) {
      notify(requestError.message, 'error')
    }
  }

  const createEmployee = async (values) => {
    setBusy(true)
    try {
      await api('/api/users', { method: 'POST', body: values, token })
      setModal(null)
      notify('Employee account created. They will enroll an authenticator at first sign in.')
      refreshData()
    } catch (requestError) {
      notify(requestError.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const updateProfile = async (event) => {
    event.preventDefault()
    try {
      const updated = await api('/api/auth/profile', { method: 'PATCH', body: { name: profileName }, token })
      setUser(updated)
      notify('Profile updated.')
    } catch (requestError) { notify(requestError.message, 'error') }
  }

  const updatePassword = async (event) => {
    event.preventDefault()
    setBusy(true)
    try {
      const result = await api('/api/auth/password', { method: 'POST', body: passwordForm, token })
      localStorage.setItem(STORAGE_KEY, result.access_token)
      setToken(result.access_token)
      setPasswordForm({ current_password: '', new_password: '', code: '' })
      notify('Password changed successfully.')
    } catch (requestError) { notify(requestError.message, 'error') }
    finally { setBusy(false) }
  }

  const beginReenrollment = async (event) => {
    event.preventDefault()
    setBusy(true)
    try {
      const result = await api('/api/auth/totp/re-enroll', { method: 'POST', body: { code: passwordForm.code }, token })
      const image = await api('/api/auth/enroll/qr', { token: result.enrollment_token })
      const imageUrl = URL.createObjectURL(image)
      setReEnroll({ token: result.enrollment_token })
      setReEnrollQr(imageUrl)
      notify('Scan the new QR code, then enter a fresh verification code.')
    } catch (requestError) { notify(requestError.message, 'error') }
    finally { setBusy(false) }
  }

  const finishReenrollment = async (event) => {
    event.preventDefault()
    const code = event.currentTarget.elements.enrollmentCode.value
    setBusy(true)
    try {
      await api('/api/auth/enroll/verify', { method: 'POST', token: reEnroll.token, body: { code } })
      URL.revokeObjectURL(reEnrollQr)
      setReEnroll(null)
      setReEnrollQr('')
      setPasswordForm((form) => ({ ...form, code: '' }))
      notify('Authenticator re-enrolled successfully.')
    } catch (requestError) { notify(requestError.message, 'error') }
    finally { setBusy(false) }
  }

  const updateSettings = async (event) => {
    event.preventDefault()
    try {
      const updated = await api('/api/settings', { method: 'PUT', body: settings, token })
      setSettings(updated)
      notify('Organization settings saved.')
    } catch (requestError) { notify(requestError.message, 'error') }
  }

  const exportCsv = async (resource) => {
    try {
      const blob = await api(`/api/reports/export/${resource}`, { token })
      const href = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = href
      link.download = `deepvision-${resource}.csv`
      link.click()
      URL.revokeObjectURL(href)
      notify(`${resource[0].toUpperCase()}${resource.slice(1)} export downloaded.`)
    } catch (requestError) { notify(requestError.message, 'error') }
  }

  const updateSort = (key) => {
    if (sortBy === key) setSortDir((direction) => direction === 'asc' ? 'desc' : 'asc')
    else { setSortBy(key); setSortDir('asc') }
    setPageNum(1)
  }

  const saveNotificationView = async () => {
    setNotificationOpen((opened) => !opened)
    if (!notificationOpen) {
      try { setNotifications(await api('/api/notifications', { token })) } catch { setNotifications([]) }
    }
  }

  if (sessionLoading) return <Spinner />
  if (!user) return <LoginGate onAuthenticated={handleAuthenticated} />

  const titleMap = {
    customers: ['CUSTOMER RELATIONSHIPS', 'Customers', 'Manage your customer directory and account details.'],
    leads: ['GROWTH', 'Leads', 'Qualify interest and keep each opportunity moving.'],
    deals: ['SALES PIPELINE', 'Deals', 'Track opportunity value, ownership, and close dates.'],
    tasks: ['WORK MANAGEMENT', 'Tasks', 'Prioritize work and keep the team on track.'],
    meetings: ['SCHEDULE', 'Meetings', 'Plan conversations and see what is coming up.'],
  }
  const pagesWithExport = ['customers', 'leads', 'deals', 'tasks', 'meetings']

  return (
    <div className={`app-shell min-h-screen${collapsed ? ' sidebar-collapsed' : ''}${mobileNav ? ' mobile-nav-open' : ''}`}>
      <aside className="sidebar">
        <div className="sidebar-brand"><Logo compact={!collapsed} />{!collapsed && <div className="sidebar-brand-text"><strong>DeepVision</strong><small>CRM workspace</small></div>}<button className="sidebar-toggle" aria-label="Collapse sidebar" onClick={() => setCollapsed(!collapsed)}><ChevronLeft size={17} /></button></div>
        <div className="workspace-switch"><span className="workspace-monogram">D</span>{!collapsed && <><span><strong>DeepVision Inc.</strong><small>Enterprise workspace</small></span><ChevronDown size={15} /></>}</div>
        <nav className="side-nav" aria-label="Main navigation">
          <div className="nav-caption">{!collapsed && 'WORKSPACE'}</div>
          {availableNav.map(({ id, label, icon: Icon }) => (
            <button key={id} className={`nav-item${page === id ? ' nav-active' : ''}`} title={collapsed ? label : undefined} onClick={() => navigate(id)}><Icon size={18} strokeWidth={1.8} /><span>{label}</span>{id === 'tasks' && tasks.filter((task) => task.status !== 'Completed').length > 0 && <em>{tasks.filter((task) => task.status !== 'Completed').length}</em>}</button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button className="nav-item help-item" onClick={() => window.open(`${API_BASE}/docs`, '_blank', 'noopener,noreferrer')}><CircleHelp size={18} /><span>API documentation</span></button>
          <div className="sidebar-user"><Avatar name={user.name} /><div className="sidebar-user-copy"><strong>{user.name}</strong><small>{user.role}</small></div><button className="icon-button sidebar-logout" title="Sign out" onClick={logout}><LogOut size={16} /></button></div>
        </div>
      </aside>

      <div className="main-shell">
        <header className="topbar">
          <div className="topbar-left"><button className="mobile-menu-button icon-button" aria-label="Open navigation" onClick={() => setMobileNav(!mobileNav)}><Menu size={20} /></button><div className="breadcrumb"><span>Workspace</span><ChevronRight size={14} /><strong>{availableNav.find((item) => item.id === page)?.label || 'Workspace'}</strong></div></div>
          <div className="topbar-actions">
            <div className="topbar-date"><CalendarDays size={15} />{new Date().toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' })}</div>
            <button className={`icon-button notification-button${notificationOpen ? ' active' : ''}`} onClick={saveNotificationView} aria-label="View notifications"><Bell size={18} />{notifications.length > 0 && <i />}</button>
            <button className="profile-button" onClick={() => navigate('profile')}><Avatar name={user.name} small /><span>{user.name.split(' ')[0]}</span><ChevronDown size={14} /></button>
          </div>
          {notificationOpen && <div className="notification-popover"><div className="notification-head"><strong>Notifications</strong><span>{notifications.length} reminders</span></div>{notifications.length === 0 ? <div className="empty-notifications">You’re all caught up.</div> : notifications.slice(0, 6).map((notification) => <div className="notification-row" key={notification.id}><span className="notification-icon">{notification.kind === 'task' ? <ListTodo size={15} /> : <CalendarDays size={15} />}</span><div><strong>{notification.title}</strong><p>{notification.message}</p><small>{formatValue('starts_at', notification.date)}</small></div></div>)}<button className="notification-footer" onClick={() => navigate('tasks')}>View assigned work <ArrowRight size={14} /></button></div>}
        </header>
        <main className="main-content" onClick={() => notificationOpen && setNotificationOpen(false)}>
          {error && <div className="page-error"><AlertCircle size={16} />{error}<button className="text-action" onClick={refreshData}><RefreshCw size={14} /> Retry</button></div>}

          {page === 'dashboard' && <Dashboard summary={summary} tasks={tasks} meetings={meetings} deals={deals} currentUser={user} onNavigate={navigate} onEditTask={(task) => { navigate('tasks'); setTimeout(() => setModal({ kind: 'record', record: task }), 0) }} busy={loadingData} />}

          {isRecordPage && (
            <div className="page-content">
              <PageTitle eyebrow={titleMap[page][0]} title={titleMap[page][1]} description={titleMap[page][2]} action={<div className="title-actions">{page === 'meetings' && <div className="view-switch"><button className={meetingView === 'list' ? 'selected' : ''} onClick={() => setMeetingView('list')}>List</button><button className={meetingView === 'calendar' ? 'selected' : ''} onClick={() => setMeetingView('calendar')}>Calendar</button></div>}{pagesWithExport.includes(page) && <button className="button button-secondary" onClick={() => exportCsv(page)}><Download size={16} />Export CSV</button>}<button className="button button-primary" onClick={() => showRecordModal()}><Plus size={17} />New {page.slice(0, -1)}</button></div>} />
              <section className="panel record-panel">
                <div className="table-toolbar">
                  <div className="search-wrap"><Search size={17} /><input placeholder={`Search ${page}…`} value={search} onChange={(event) => { setSearch(event.target.value); setPageNum(1) }} /><kbd>/</kbd></div>
                  <div className="toolbar-controls">
                    {['customers', 'leads', 'deals', 'tasks', 'meetings'].includes(page) && <div className="filter-select"><Filter size={15} /><select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPageNum(1) }}><option value="">All statuses</option>{(page === 'deals' || page === 'leads' ? ['New', 'Qualified', 'Proposal', 'Negotiation', 'Won', 'Lost'] : page === 'tasks' ? ['Pending', 'In progress', 'Completed'] : page === 'meetings' ? ['Scheduled', 'Completed', 'Cancelled'] : ['Active', 'Prospect', 'At risk', 'Inactive']).map((status) => <option key={status}>{status}</option>)}</select></div>}
                    <button className="icon-button" title="Refresh records" onClick={refreshData}><RefreshCw size={16} /></button>
                  </div>
                </div>
                {loadingData ? <Spinner label={`Loading ${page}…`} /> : page === 'meetings' && meetingView === 'calendar' ? (
                  <MeetingCalendar meetings={items} month={calendarMonth} setMonth={setCalendarMonth} onEdit={showRecordModal} />
                ) : (
                  <>
                    <RecordTable page={page} items={items} employees={employees} currentUser={user} onEdit={showRecordModal} onDelete={deleteRecord} onTaskComplete={completeTask} onStageChange={stageChange} onSort={updateSort} sortBy={sortBy} onView={showCustomerDetails} />
                    <div className="pagination"><span>Showing <strong>{pageTotal === 0 ? 0 : (pageNum - 1) * 8 + 1}–{Math.min(pageNum * 8, pageTotal)}</strong> of <strong>{pageTotal}</strong> records</span><div><button aria-label="Previous page" className="icon-button" disabled={pageNum <= 1} onClick={() => setPageNum((number) => number - 1)}><ChevronLeft size={17} /></button><span className="page-number">{pageNum}</span><button aria-label="Next page" className="icon-button" disabled={pageNum * 8 >= pageTotal} onClick={() => setPageNum((number) => number + 1)}><ChevronRight size={17} /></button></div></div>
                  </>
                )}
              </section>
              {page === 'deals' && <section className="pipeline-board"><div className="pipeline-board-title"><h3>Pipeline stages</h3><span>Move a deal by changing its stage above</span></div><div className="pipeline-columns">{['New', 'Qualified', 'Proposal', 'Negotiation', 'Won', 'Lost'].map((stage) => <div className="pipeline-column" key={stage}><span>{stage}</span><strong>{items.filter((deal) => deal.stage === stage).length}</strong></div>)}</div></section>}
            </div>
          )}

          {page === 'reports' && (
            <ReportsPage summary={summary} onExport={exportCsv} busy={loadingData} dateRange={reportRange} setDateRange={setReportRange} />
          )}

          {page === 'employees' && isAdmin && (
            <div className="page-content">
              <PageTitle eyebrow="ORGANIZATION" title="Employees" description="Manage employee access and authenticator enrollment." action={<button className="button button-primary" onClick={() => setModal({ kind: 'employee' })}><UserPlus size={17} />Add employee</button>} />
              <section className="panel record-panel">
                {loadingData ? <Spinner label="Loading employees…" /> : <div className="table-scroll"><table className="data-table employee-table"><thead><tr><th>Employee</th><th>Email</th><th>Access</th><th>Added</th><th>Actions</th></tr></thead><tbody>{employees.filter((employee) => employee.role === 'Employee').map((employee) => <tr key={employee.id}><td><div className="person-cell"><Avatar name={employee.name} small /><span className="cell-primary">{employee.name}</span></div></td><td>{employee.email}</td><td><StatusBadge value={employee.active ? 'Active' : 'Inactive'} /></td><td>{formatValue('starts_at', employee.created_at)}</td><td><button className="button button-small button-secondary" onClick={() => toggleEmployee(employee)}>{employee.active ? 'Deactivate' : 'Activate'}</button><button className="button button-small button-secondary reset-auth-button" onClick={async () => { if (!window.confirm(`Reset authenticator for ${employee.name}? They must enroll again at next sign in.`)) return; try { const result = await api(`/api/users/${employee.id}/reset-authenticator`, { method: 'POST', token }); notify(result.message); refreshData() } catch (requestError) { notify(requestError.message, 'error') } }}>Reset MFA</button></td></tr>)}</tbody></table>{employees.filter((employee) => employee.role === 'Employee').length === 0 && <div className="empty-state"><Users size={22} /><strong>No employees yet</strong><p>Add your first teammate to begin assigning work.</p></div>}</div>}
              </section>
              <div className="security-note"><ShieldCheck size={17} /><div><strong>Administrator-controlled access</strong><p>Employee accounts cannot change their role or access organization-wide audit data.</p></div></div>
            </div>
          )}

          {page === 'activity' && isAdmin && (
            <div className="page-content">
              <PageTitle eyebrow="GOVERNANCE" title="Activity log" description="A secure history of important changes made in this workspace." />
              <section className="panel activity-panel">{loadingData ? <Spinner /> : activity.length === 0 ? <div className="empty-state"><Activity size={22} /><strong>No activity recorded</strong></div> : activity.map((event) => <div className="activity-row" key={event.id}><span className="activity-dot"><Activity size={15} /></span><div><strong>{event.summary}</strong><p>{event.actor} · {event.action} {event.resource}</p></div><time>{formatValue('starts_at', event.timestamp)}</time></div>)}</section>
            </div>
          )}

          {page === 'settings' && isAdmin && (
            <div className="page-content">
              <PageTitle eyebrow="WORKSPACE" title="Settings" description="Configure your organization and workspace defaults." />
              <div className="settings-grid">
                <section className="panel settings-panel"><div className="panel-heading"><div><h3>Organization preferences</h3><p>Applied across the CRM workspace.</p></div><SlidersHorizontal size={18} className="muted-icon" /></div><form className="form-stack" onSubmit={updateSettings}><label>Organization name<input required minLength={2} value={settings.organization_name} onChange={(event) => setSettings({ ...settings, organization_name: event.target.value })} /></label><label>Default currency<select value={settings.default_currency} onChange={(event) => setSettings({ ...settings, default_currency: event.target.value })}>{['USD', 'EUR', 'GBP', 'CAD', 'AUD'].map((currency) => <option key={currency}>{currency}</option>)}</select></label><label className="switch-label"><span><strong>In-app reminders</strong><small>Show assigned task and meeting reminders.</small></span><input type="checkbox" checked={settings.reminders_enabled} onChange={(event) => setSettings({ ...settings, reminders_enabled: event.target.checked })} /></label><button className="button button-primary">Save preferences</button></form></section>
                <section className="panel settings-panel security-panel"><div className="panel-heading"><div><h3>Security & access</h3><p>Account protection for your team.</p></div><ShieldCheck size={18} className="muted-icon" /></div><div className="security-feature"><span><KeyRound size={17} /></span><div><strong>Authenticator verification</strong><p>Time-based one-time password (TOTP) is required for all accounts.</p></div><StatusBadge value="Enabled" /></div><div className="security-feature"><span><Users size={17} /></span><div><strong>Role-based permissions</strong><p>Employee access is limited to assigned CRM records.</p></div><StatusBadge value="Active" /></div><button className="button button-secondary" onClick={() => window.open(`${API_BASE}/docs`, '_blank', 'noopener,noreferrer')}><CircleHelp size={16} />Open API documentation</button></section>
              </div>
            </div>
          )}

          {page === 'profile' && (
            <div className="page-content">
              <PageTitle eyebrow="ACCOUNT" title="My profile" description="Manage your personal details and account security." />
              <div className="settings-grid">
                <section className="panel settings-panel"><div className="panel-heading"><div><h3>Personal details</h3><p>Your profile is visible to your team.</p></div><Avatar name={user.name} /></div><form className="form-stack" onSubmit={updateProfile}><label>Full name<input required minLength={2} value={profileName} onChange={(event) => setProfileName(event.target.value)} /></label><label>Work email<input value={user.email} disabled /></label><label>Account role<input value={user.role} disabled /></label><button className="button button-primary">Save profile</button></form></section>
                <section className="panel settings-panel"><div className="panel-heading"><div><h3>Change password</h3><p>Confirm using your authenticator app.</p></div><KeyRound size={18} className="muted-icon" /></div><form className="form-stack" onSubmit={updatePassword}><label>Current password<input type="password" autoComplete="current-password" required value={passwordForm.current_password} onChange={(event) => setPasswordForm({ ...passwordForm, current_password: event.target.value })} /></label><label>New password<input type="password" autoComplete="new-password" minLength={12} required value={passwordForm.new_password} onChange={(event) => setPasswordForm({ ...passwordForm, new_password: event.target.value })} /><small>Use at least 12 characters and include one number.</small></label><label>Current authenticator code<input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={passwordForm.code} onChange={(event) => setPasswordForm({ ...passwordForm, code: event.target.value.replace(/\D/g, '').slice(0, 6) })} /></label><button className="button button-secondary" disabled={busy}>{busy ? 'Updating…' : 'Update password'}</button></form></section>
                <section className="panel settings-panel"><div className="panel-heading"><div><h3>Authenticator app</h3><p>Re-enroll if you are replacing your device.</p></div><QrCode size={18} className="muted-icon" /></div>{!reEnroll ? <form className="form-stack" onSubmit={beginReenrollment}><label>Verify current authenticator code<input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={passwordForm.code} onChange={(event) => setPasswordForm({ ...passwordForm, code: event.target.value.replace(/\D/g, '').slice(0, 6) })} /></label><button className="button button-secondary" disabled={busy}>{busy ? 'Preparing…' : 'Re-enroll authenticator'}</button></form> : <form className="form-stack reenroll-box" onSubmit={finishReenrollment}><p>Scan with your authenticator app and verify the new code to finish re-enrollment.</p><img src={reEnrollQr} alt="New authenticator enrollment QR code" /><label>New authenticator code<input name="enrollmentCode" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required /></label><button className="button button-primary" disabled={busy}>Confirm new authenticator</button><button type="button" className="text-action" onClick={() => { URL.revokeObjectURL(reEnrollQr); setReEnroll(null); setReEnrollQr('') }}>Cancel enrollment</button></form>}</section>
              </div>
            </div>
          )}
        </main>
        <footer className="app-footer"><span>© {new Date().getFullYear()} DeepVision CRM</span><span><span className="status-light" />All systems operational</span></footer>
      </div>
      {mobileNav && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileNav(false)} />}
      {modal?.kind === 'record' && <RecordEditor key={`${page}-${modal.record?.id || 'new'}`} page={page} record={modal.record} employees={employees} currentUser={user} onClose={() => setModal(null)} onSave={saveRecord} busy={busy} />}
      {modal?.kind === 'customer-detail' && <CustomerDetail record={modal.record} history={modal.history} employees={employees} onClose={() => setModal(null)} onEdit={() => setModal({ kind: 'record', record: modal.record })} />}
      {modal?.kind === 'employee' && <EmployeeEditor onClose={() => setModal(null)} onSave={createEmployee} busy={busy} />}
      <Toast toast={toast} dismiss={() => setToast(null)} />
    </div>
  )
}

function ReportsPage({ summary, onExport, busy, dateRange, setDateRange }) {
  return (
    <div className="page-content">
      <PageTitle eyebrow="INSIGHTS" title="Reports & analytics" description="Understand pipeline health, team activity, and sales performance." action={<label className="report-period"><CalendarDays size={15} /><select value={dateRange} onChange={(event) => setDateRange(event.target.value)}><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last 12 months</option><option value="all">All time</option></select></label>} />
      {busy ? <Spinner label="Loading analytics…" /> : <>
        <div className="metric-grid report-metrics">
          <MetricCard label="Customers" value={summary.customers} change="Directory" note="accessible records" icon={Users} />
          <MetricCard label="Active leads" value={summary.leads} change="Pipeline" note="assigned opportunities" icon={Target} />
          <MetricCard label="Pipeline value" value={formatValue('value', summary.deal_value)} change="Weighted" note="across all stages" icon={BriefcaseBusiness} />
          <MetricCard label="Won revenue" value={formatValue('value', summary.won_value)} change="Closed" note="won deal value" icon={TrendingUp} />
        </div>
        <div className="dashboard-grid">
          <section className="panel report-panel"><div className="panel-heading"><div><h3>Deals by stage</h3><p>Opportunity distribution by pipeline stage</p></div></div><div className="stage-bars">{['New', 'Qualified', 'Proposal', 'Negotiation', 'Won', 'Lost'].map((stage) => { const count = summary.deal_stages?.[stage] || 0; return <div className="stage-bar-row" key={stage}><span>{stage}</span><div><i style={{ width: `${Math.min(count * 24, 100)}%` }} /></div><strong>{count}</strong></div> })}</div></section>
          <section className="panel report-panel"><div className="panel-heading"><div><h3>Team activity</h3><p>Assigned work by employee</p></div></div>{summary.employee_activity?.length ? <div className="team-activity">{summary.employee_activity.map((employee) => <div key={employee.name}><Avatar name={employee.name} small /><span>{employee.name}</span><strong>{employee.tasks} tasks</strong><strong>{employee.deals} deals</strong></div>)}</div> : <div className="empty-inline">No employee activity in this view.</div>}</section>
        </div>
        <section className="panel export-panel"><div><div className="panel-icon"><Download size={17} /></div><h3>Export data</h3><p>Download the records you are permitted to access as CSV files.</p></div><div className="export-actions">{['customers', 'leads', 'deals', 'tasks', 'meetings'].map((resource) => <button key={resource} className="button button-secondary" onClick={() => onExport(resource)}><Download size={15} />{resource[0].toUpperCase() + resource.slice(1)}</button>)}</div></section>
        <div className="report-footnote"><ShieldCheck size={15} /> Employee report totals include only records assigned to your account. Date range selector is a report view preference.</div>
      </>}
    </div>
  )
}

export default App
