import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity, ArrowLeft, ArrowRight, BadgeCheck, CalendarCheck, CalendarDays,
  Check, ChevronDown, Clock3, ClipboardList, Crown, Fingerprint, FolderKanban, Home, KeyRound,
  LogOut, Menu, Plus, ScrollText, Search, Settings, ShieldCheck, UserRound, Users, X,
  Megaphone, Presentation, GraduationCap, FileBarChart, Bell, LockKeyhole,
} from 'lucide-react'
import { motion, useReducedMotion } from 'framer-motion'
import { zodResolver } from '@hookform/resolvers/zod'
import { format, startOfMonth } from 'date-fns'
import { useForm } from 'react-hook-form'
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { Toaster, toast } from 'sonner'
import { z } from 'zod'
import { api } from './api'
import './WorkforceApp.css'

const AttendanceTrendChart = lazy(() => import('./AttendanceTrendChart'))

const ROLE_INFO = {
  ceo: {
    label: 'CEO',
    description: 'Executive insights and company-wide visibility.',
    icon: Crown,
  },
  team_lead: {
    label: 'Team Lead',
    description: 'Team delivery, attendance, and approvals.',
    icon: Users,
  },
  admin: {
    label: 'Admin',
    description: 'People operations, attendance, and workforce records.',
    icon: ShieldCheck,
  },
  employee: {
    label: 'Employee',
    description: 'Your attendance, profile, and colleague directory.',
    icon: UserRound,
  },
}

const ROLE_HOME = {
  ceo: '/ceo/dashboard',
  team_lead: '/team-lead/dashboard',
  admin: '/admin/dashboard',
  employee: '/employee/dashboard',
}

const NAV_ITEMS = {
  ceo: [
    { to: 'dashboard', label: 'Executive overview', icon: Home },
    { to: 'employees', label: 'Employees', icon: Users },
    { to: 'attendance', label: 'Attendance insights', icon: Activity },
    { to: 'leave', label: 'Leave insights', icon: CalendarCheck },
    { to: 'projects', label: 'Project portfolio', icon: FolderKanban },
    { to: 'interns', label: 'Intern progress', icon: GraduationCap },
    { to: 'meetings', label: 'Meetings', icon: Presentation },
    { to: 'announcements', label: 'Announcements', icon: Megaphone },
    { to: 'reports', label: 'Reports & exports', icon: FileBarChart },
    { to: 'notifications', label: 'Notifications', icon: Bell },
  ],
  admin: [
    { to: 'dashboard', label: 'Dashboard', icon: Home },
    { to: 'employees', label: 'Employees', icon: Users },
    { to: 'attendance', label: 'Attendance', icon: Clock3 },
    { to: 'leave', label: 'Leave management', icon: CalendarCheck },
    { to: 'projects', label: 'Projects', icon: FolderKanban },
    { to: 'tasks', label: 'Tasks', icon: ClipboardList },
    { to: 'interns', label: 'Interns', icon: GraduationCap },
    { to: 'meetings', label: 'Meetings', icon: Presentation },
    { to: 'announcements', label: 'Announcements', icon: Megaphone },
    { to: 'reports', label: 'Reports', icon: FileBarChart },
    { to: 'notifications', label: 'Notifications', icon: Bell },
    { to: 'roles', label: 'Role access review', icon: LockKeyhole },
    { to: 'audit-logs', label: 'Audit logs', icon: ScrollText },
    { to: 'settings', label: 'Settings', icon: Settings },
  ],
  team_lead: [
    { to: 'dashboard', label: 'Team dashboard', icon: Home },
    { to: 'employees', label: 'My team', icon: Users },
    { to: 'attendance', label: 'Team attendance', icon: Clock3 },
    { to: 'leave', label: 'Leave approvals', icon: CalendarCheck },
    { to: 'projects', label: 'Team projects', icon: FolderKanban },
    { to: 'tasks', label: 'Team tasks', icon: ClipboardList },
    { to: 'interns', label: 'Team interns', icon: GraduationCap },
    { to: 'meetings', label: 'Team meetings', icon: Presentation },
    { to: 'reports', label: 'Team reports', icon: FileBarChart },
    { to: 'notifications', label: 'Notifications', icon: Bell },
  ],
  employee: [
    { to: 'dashboard', label: 'My dashboard', icon: Home },
    { to: 'attendance', label: 'My attendance', icon: Clock3 },
    { to: 'leave', label: 'My leave', icon: CalendarCheck },
    { to: 'projects', label: 'My projects', icon: FolderKanban },
    { to: 'tasks', label: 'My tasks', icon: ClipboardList },
    { to: 'interns', label: 'Intern portal', icon: GraduationCap },
    { to: 'meetings', label: 'Meetings', icon: Presentation },
    { to: 'announcements', label: 'Announcements', icon: Megaphone },
    { to: 'notifications', label: 'Notifications', icon: Bell },
    { to: 'directory', label: 'Directory', icon: Users },
    { to: 'profile', label: 'My profile', icon: UserRound },
  ],
}

const EMPLOYEE_ROLE_SAFE_PERMISSIONS = [
  'auth:login', 'profile:view_own', 'profile:edit_own', 'employees:directory_basic',
  'documents:view_own', 'attendance:mark_own', 'leave:apply_own', 'attendance_leave:view_own',
  'projects:view_assigned', 'tasks:view_own', 'tasks:create_own', 'tasks:update_own_status', 'interns:view_own',
  'meetings:schedule', 'meetings:view_notes', 'announcements:view', 'reports:view',
]

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.'),
})

const employeeSchema = z.object({
  name: z.string().trim().min(2, 'Enter the employee name.').max(120),
  email: z.string().email('Enter a valid email address.'),
  password: z.string().min(12, 'Use at least 12 characters.'),
  role: z.enum(['employee', 'team_lead']),
  employee_code: z.string().trim().min(2, 'Enter an employee code.').max(40),
  joining_date: z.string().optional(),
})

const profileSchema = z.object({
  phone: z.string().max(40),
  address: z.string().max(500),
  emergency_contact_name: z.string().max(120),
  emergency_contact_phone: z.string().max(40),
})

function Logo({ small = false }) {
  return (
    <div className={`brand-lockup${small ? ' brand-lockup-small' : ''}`}>
      <img src={small ? '/deepvn-mark.svg' : '/deepvision-logo.png'} alt={small ? '' : 'DeepVision.ai'} />
      {small && <span><strong>DeepVision</strong><small>CRM</small></span>}
    </div>
  )
}

function LoadingView({ label = 'Loading your workspace' }) {
  return (
    <div className="loading-view" role="status">
      <span className="loading-mark"><img src="/deepvision-logo.png" alt="DeepVision" /></span>
      <span>{label}</span>
    </div>
  )
}

function AuthFrame({ children }) {
  const reduceMotion = useReducedMotion()
  return (
    <main className="auth-page">
      <div className="auth-glow auth-glow-one" />
      <div className="auth-glow auth-glow-two" />
      <header className="auth-brand"><Logo /></header>
      <motion.section
        className="auth-panel"
        initial={reduceMotion ? false : { opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: reduceMotion ? 0 : 0.24 }}
      >
        {children}
      </motion.section>
      <p className="auth-footnote">Secure workforce workspace · DeepVision CRM</p>
    </main>
  )
}

function AuthFlow({ onAuthenticated }) {
  const [stage, setStage] = useState('role')
  const [role, setRole] = useState('')
  const [challenge, setChallenge] = useState(null)
  const [qrUrl, setQrUrl] = useState('')
  const [manualKey, setManualKey] = useState('')
  const [qrLoading, setQrLoading] = useState(false)
  const [qrError, setQrError] = useState('')
  const [qrRetry, setQrRetry] = useState(0)
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (stage !== 'mfa' || !challenge?.enrollment_required) return undefined

    let active = true
    let imageUrl = ''
    setQrLoading(true)
    setQrError('')
    setQrUrl('')
    setManualKey('')
    Promise.allSettled([
      api('/api/workforce/auth/enroll/qr'),
      api('/api/workforce/auth/enroll/manual-key').then((response) => response.text()),
    ])
      .then(([qrResult, keyResult]) => {
        if (!active) return
        if (qrResult.status === 'fulfilled') {
          imageUrl = URL.createObjectURL(qrResult.value)
          setQrUrl(imageUrl)
        } else {
          setQrError(qrResult.reason.message)
        }
        if (keyResult.status === 'fulfilled') {
          setManualKey(keyResult.value)
        } else {
          setQrError((currentError) => currentError || keyResult.reason.message)
        }
      })
      .catch((requestError) => {
        if (active) setQrError(requestError.message)
      })
      .finally(() => {
        if (active) setQrLoading(false)
      })

    return () => {
      active = false
      if (imageUrl) URL.revokeObjectURL(imageUrl)
      setQrUrl('')
      setManualKey('')
    }
  }, [challenge, qrRetry, stage])

  const chooseRole = (selectedRole) => {
    setRole(selectedRole)
    setChallenge(null)
    setCode('')
    setError('')
    setStage('login')
  }

  const submitLogin = async (credentials) => {
    setBusy(true)
    setError('')
    try {
      const result = await api('/api/workforce/auth/login', {
        method: 'POST',
        body: { ...credentials, role },
      })
      setChallenge(result)
      setStage('mfa')
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  const submitCode = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await api('/api/workforce/auth/verify', {
        method: 'POST',
        body: { code: code.trim() },
      })
      onAuthenticated(result.user, result.recovery_codes || [])
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  if (stage === 'role') {
    return (
      <AuthFrame>
        <div className="auth-kicker">WELCOME TO DEEPVISION</div>
        <h1>Choose your workspace</h1>
        <p className="auth-description">Select your role to continue to secure sign-in.</p>
        <div className="role-cards">
          {Object.entries(ROLE_INFO).map(([key, item]) => {
            const Icon = item.icon
            return (
              <motion.button
                type="button"
                className="role-card"
                key={key}
                whileHover={{ y: -3 }}
                whileTap={{ scale: 0.99 }}
                onClick={() => chooseRole(key)}
              >
                <span className="role-icon"><Icon size={20} /></span>
                <span className="role-card-copy">
                  <strong>{item.label}</strong><small>{item.description}</small>
                </span>
                <ArrowRight size={17} className="role-arrow" />
              </motion.button>
            )
          })}
        </div>
        <div className="auth-security"><ShieldCheck size={15} /> Protected by session security and mandatory MFA</div>
      </AuthFrame>
    )
  }

  if (stage === 'login') {
    return (
      <AuthFrame>
        <button className="text-button back-link" type="button" onClick={() => setStage('role')}>
          <ArrowLeft size={15} /> All roles
        </button>
        <div className="auth-kicker">{ROLE_INFO[role]?.label.toUpperCase()} SIGN-IN</div>
        <h1>Welcome back</h1>
        <p className="auth-description">Sign in with the account assigned to your role.</p>
        <LoginForm
          busy={busy}
          error={error}
          onSubmit={submitLogin}
          onForgot={() => { setError(''); setStage('forgot') }}
        />
      </AuthFrame>
    )
  }

  if (stage === 'forgot') {
    return (
      <AuthFrame>
        <button className="text-button back-link" type="button" onClick={() => setStage('login')}>
          <ArrowLeft size={15} /> Back to sign-in
        </button>
        <div className="auth-kicker">ACCOUNT RECOVERY</div>
        <h1>Reset your password</h1>
        <ResetRequest onBack={() => setStage('login')} />
      </AuthFrame>
    )
  }

  return (
    <AuthFrame>
      <button className="text-button back-link" type="button" onClick={() => { setStage('login'); setError('') }}>
        <ArrowLeft size={15} /> Back to sign-in
      </button>
      <div className="auth-kicker">{challenge?.enrollment_required ? 'SECURE ENROLLMENT' : 'IDENTITY CHECK'}</div>
      <h1>{challenge?.enrollment_required ? 'Set up your authenticator' : 'Verify it’s you'}</h1>
      <p className="auth-description">
        {challenge?.enrollment_required
          ? 'Scan the QR code with an authenticator app, then enter its six-digit code.'
          : `Enter a current code for ${challenge?.user?.email || 'your account'}.`}
      </p>
      {challenge?.enrollment_required && (
        <div className="mfa-setup">
          {qrUrl
            ? <img className="mfa-qr" src={qrUrl} alt="Authenticator enrollment QR code" />
            : qrLoading
              ? <div className="qr-placeholder" role="status">Loading QR code…</div>
              : <div className="qr-placeholder">
                <span>{qrError || 'QR code is not available.'}</span>
                <button className="text-button" type="button" onClick={() => setQrRetry((retry) => retry + 1)}>Try again</button>
              </div>}
          <div className="manual-key">
            <span>Can’t scan? Enter this setup key</span>
            <code>{manualKey || (qrLoading ? 'Loading secure key…' : 'Setup key unavailable')}</code>
          </div>
        </div>
      )}
      <form className="auth-form" onSubmit={submitCode}>
        <label htmlFor="mfa-code">Authenticator or recovery code</label>
        <input
          id="mfa-code"
          autoComplete="one-time-code"
          inputMode="numeric"
          maxLength={64}
          value={code}
          onChange={(event) => setCode(event.target.value)}
          placeholder="6-digit code"
          required
        />
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="primary-button full-width" type="submit" disabled={busy || code.trim().length < 6}>
          {busy ? 'Verifying…' : challenge?.enrollment_required ? 'Verify and enable MFA' : 'Verify and continue'}
          {!busy && <ArrowRight size={16} />}
        </button>
      </form>
      <div className="auth-security"><KeyRound size={14} /> Your session is not active until MFA succeeds</div>
    </AuthFrame>
  )
}

function LoginForm({ busy, error, onSubmit, onForgot }) {
  const [visible, setVisible] = useState(false)
  const { register, handleSubmit, formState: { errors } } = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  return (
    <form className="auth-form" onSubmit={handleSubmit(onSubmit)} noValidate>
      <label htmlFor="email">Work email</label>
      <input id="email" type="email" autoComplete="username" placeholder="name@company.com" {...register('email')} />
      {errors.email && <p className="form-error">{errors.email.message}</p>}
      <div className="label-row"><label htmlFor="password">Password</label><button className="text-button" type="button" onClick={onForgot}>Forgot password?</button></div>
      <div className="password-field">
        <input id="password" type={visible ? 'text' : 'password'} autoComplete="current-password" placeholder="Enter your password" {...register('password')} />
        <button type="button" className="password-toggle" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible((value) => !value)}>
          {visible ? 'Hide' : 'Show'}
        </button>
      </div>
      {errors.password && <p className="form-error">{errors.password.message}</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="primary-button full-width" type="submit" disabled={busy}>
        {busy ? 'Signing in…' : 'Continue securely'} {!busy && <ArrowRight size={16} />}
      </button>
    </form>
  )
}

function ResetRequest() {
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setMessage('')
    setError('')
    try {
      const result = await api('/api/workforce/auth/password-reset/request', {
        method: 'POST',
        body: { email },
      })
      setMessage(result.message)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <p className="auth-description">We’ll send a time-limited reset link if the account is eligible.</p>
      <form className="auth-form" onSubmit={submit}>
        <label htmlFor="reset-email">Work email</label>
        <input id="reset-email" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
        {message && <p className="form-success" role="status">{message}</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="primary-button full-width" type="submit" disabled={busy}>
          {busy ? 'Sending…' : 'Send reset link'} {!busy && <ArrowRight size={16} />}
        </button>
      </form>
    </>
  )
}

function PasswordResetPage() {
  const [params] = useSearchParams()
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const result = await api('/api/workforce/auth/password-reset/complete', {
        method: 'POST',
        body: { token: params.get('token') || '', new_password: password },
      })
      setMessage(result.message)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthFrame>
      <div className="auth-kicker">ACCOUNT RECOVERY</div>
      <h1>Create a new password</h1>
      <p className="auth-description">Use at least 12 characters and include letters and a number.</p>
      <form className="auth-form" onSubmit={submit}>
        <label htmlFor="new-password">New password</label>
        <input id="new-password" type="password" minLength={12} autoComplete="new-password" required value={password} onChange={(event) => setPassword(event.target.value)} />
        {error && <p className="form-error" role="alert">{error}</p>}
        {message ? (
          <><p className="form-success" role="status">{message}</p><button className="primary-button full-width" type="button" onClick={() => navigate('/login')}>Return to sign-in</button></>
        ) : (
          <button className="primary-button full-width" type="submit" disabled={busy || !params.get('token')}>{busy ? 'Saving…' : 'Reset password'}</button>
        )}
      </form>
    </AuthFrame>
  )
}

function RecoveryCodesPage({ codes, onContinue }) {
  return (
    <AuthFrame>
      <div className="auth-kicker">SAVE THESE CODES</div>
      <h1>Recovery codes</h1>
      <p className="auth-description">Each code can be used once. Store them somewhere private; they will not be shown again.</p>
      <div className="recovery-code-list">{codes.map((code) => <code key={code}>{code}</code>)}</div>
      <button className="primary-button full-width" type="button" onClick={onContinue}>
        I’ve saved them <Check size={16} />
      </button>
    </AuthFrame>
  )
}

function AppShell({ user, onLogout }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [profileMenuOpen, setProfileMenuOpen] = useState(false)
  const [todayLabel] = useState(() => format(new Date(), 'EEE, MMM d'))
  const location = useLocation()
  const role = user.role
  const prefix = role === 'team_lead' ? '/team-lead' : `/${role}`
  const nav = NAV_ITEMS[role] || []
  const current = nav.find((item) => location.pathname.endsWith(`/${item.to}`))

  return (
    <div className={`app-shell role-${role}`}>
      <aside className={`sidebar${mobileOpen ? ' sidebar-open' : ''}`}>
        <div className="sidebar-header"><Logo small /><span className="workspace-pill">WORKSPACE</span></div>
        <div className="nav-section-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          {nav.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                end
                key={item.to}
                to={`${prefix}/${item.to}`}
                className={({ isActive }) => `nav-link${isActive ? ' nav-link-active' : ''}`}
                onClick={() => setMobileOpen(false)}
              >
                <Icon size={18} /><span>{item.label}</span>
              </NavLink>
            )
          })}
        </nav>
        <div className="sidebar-bottom">
          {profileMenuOpen && (
            <div className="profile-menu" role="menu" aria-label="Account options">
              <button
                className="logout-button"
                type="button"
                role="menuitem"
                onClick={onLogout}
              >
                <LogOut size={17} /> Sign out
              </button>
            </div>
          )}
          <button
            className={`user-card${profileMenuOpen ? ' user-card-open' : ''}`}
            type="button"
            aria-haspopup="menu"
            aria-expanded={profileMenuOpen}
            aria-label={`Account menu for ${user.name}`}
            onClick={() => setProfileMenuOpen((open) => !open)}
          >
            <span className="user-avatar">{user.name.split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase()}</span>
            <span className="user-copy"><strong>{user.name}</strong><small>{ROLE_INFO[role]?.label || role}</small></span>
            <ChevronDown size={15} aria-hidden="true" />
          </button>
        </div>
      </aside>
      {mobileOpen && <button className="mobile-backdrop" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
      <section className="main-shell">
        <header className="topbar">
          <div className="topbar-heading">
            <button className="mobile-menu" type="button" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Menu size={19} /></button>
            <span className="breadcrumb">DeepVision CRM <span>/</span> {current?.label || 'Workspace'}</span>
          </div>
          <div className="topbar-right">
            <span className="today-label"><CalendarDays size={15} /> {todayLabel}</span>
            <span className="topbar-avatar" title={user.name}>{user.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</span>
          </div>
        </header>
        <main className="main-content"><Outlet /></main>
      </section>
    </div>
  )
}

function PageHeader({ eyebrow, title, description, action }) {
  return (
    <div className="page-header">
      <div><span className="eyebrow">{eyebrow}</span><h1>{title}</h1><p>{description}</p></div>
      {action}
    </div>
  )
}

function StatCard({ icon: Icon, label, value, detail, accent = false }) {
  return (
    <motion.article className={`stat-card${accent ? ' stat-card-accent' : ''}`} whileHover={{ y: -2 }} transition={{ duration: 0.16 }}>
      <div className="stat-top"><span>{label}</span><span className="stat-icon"><Icon size={17} /></span></div>
      <strong className="stat-value">{value}</strong>
      <small>{detail}</small>
    </motion.article>
  )
}

function toTrendData(records) {
  const days = new Map()
  for (const record of records) {
    const item = days.get(record.date) || { date: record.date, present: 0, late: 0, absent: 0 }
    if (record.status in item) item[record.status] += Number(record.total ?? 1)
    days.set(record.date, item)
  }
  return [...days.values()].sort((left, right) => left.date.localeCompare(right.date))
}

function DashboardPage({ user }) {
  const [data, setData] = useState({ loading: true, employees: null, attendance: [], today: null })
  const [today] = useState(() => format(new Date(), 'yyyy-MM-dd'))
  const monthStart = format(startOfMonth(new Date(`${today}T00:00:00`)), 'yyyy-MM-dd')

  const load = useCallback(async () => {
    if (user.role === 'employee') {
      const profile = await api('/api/workforce/profile')
      if (!profile.employee) {
        const [interns, tasks, meetings] = await Promise.all([
          api('/api/workforce/interns'),
          api('/api/workforce/tasks'),
          api('/api/workforce/meetings'),
        ])
        setData({
          loading: false,
          profile,
          intern: interns[0] || null,
          tasks,
          meetings,
          employees: null,
          attendance: [],
          today: null,
        })
        return
      }
      const attendance = await api(`/api/workforce/attendance/me?start_date=${monthStart}&end_date=${today}&page_size=100`)
      const records = attendance.items || []
      setData({
        loading: false,
        profile,
        employees: null,
        attendance: records,
        today: records.find((record) => record.date === today) || null,
      })
      return
    }

    const [employees, attendance, teamReport] = await Promise.all([
      api('/api/workforce/employees?page_size=1'),
      user.role === 'admin'
        ? api(`/api/workforce/attendance?attendance_date=${today}&page_size=100`)
        : api(`/api/workforce/attendance/summary?start_date=${monthStart}&end_date=${today}`),
      user.role === 'team_lead' ? api('/api/workforce/reports/summary') : Promise.resolve(null),
    ])
    setData({
      loading: false,
      employees,
      attendance: user.role === 'admin' ? attendance.items || [] : attendance,
      teamReport,
      today: null,
    })
  }, [monthStart, today, user.role])

  useEffect(() => {
    load().catch((error) => {
      toast.error(error.message)
      setData((current) => ({ ...current, loading: false }))
    })
  }, [load])

  const markAttendance = async (action) => {
    try {
      setData((current) => ({ ...current, loading: true }))
      await api(`/api/workforce/attendance/${action}`, { method: 'POST' })
      toast.success(action === 'check-in' ? 'Check-in recorded.' : 'Check-out recorded.')
      await load()
    } catch (error) {
      setData((current) => ({ ...current, loading: false }))
      toast.error(error.message)
    }
  }

  const chartData = useMemo(() => toTrendData(data.attendance), [data.attendance])
  const totalAttendance = data.attendance.reduce((total, item) => total + Number(item.total ?? 1), 0)
  const presentAttendance = data.attendance.reduce(
    (total, item) => total + (item.status === 'present' || item.status === 'late' ? Number(item.total ?? 1) : 0),
    0,
  )
  const rate = totalAttendance ? `${Math.round((presentAttendance / totalAttendance) * 100)}%` : '—'
  const todayStatus = data.today?.status || 'Not checked in'
  const checkInDisabled = Boolean(data.today?.check_in)
  const checkOutDisabled = !data.today?.check_in || Boolean(data.today?.check_out)

  if (user.role === 'employee' && data.profile && !data.profile.employee) {
    return (
      <div className="page-view">
        <PageHeader eyebrow="INTERN WORKSPACE" title={`Welcome, ${user.name.split(' ')[0]}`} description="Your internship progress, assigned tasks, and upcoming meetings." />
        <section className="stats-grid">
          <StatCard icon={GraduationCap} label="Internship status" value={data.intern?.status || 'Not linked'} detail={data.intern ? `${data.intern.start_date} – ${data.intern.end_date}` : 'Contact an administrator to link your record'} accent />
          <StatCard icon={ClipboardList} label="Assigned tasks" value={data.tasks?.length ?? 0} detail="Tasks in your personal worklist" />
          <StatCard icon={Presentation} label="Upcoming meetings" value={data.meetings?.filter((meeting) => meeting.scheduled_at.slice(0, 10) >= today).length ?? 0} detail="Meetings you are invited to" />
        </section>
        <section className="dashboard-grid">
          <article className="panel"><div className="panel-heading"><div><h2>Internship record</h2><p>Mentor and certificate status</p></div></div><div className="focus-row"><span>Mentor</span><strong>{data.intern?.mentor || 'Not assigned'}</strong></div><div className="focus-row"><span>Certificate</span><strong>{data.intern?.certificate_status || 'Not linked'}</strong></div></article>
          <article className="panel"><div className="panel-heading"><div><h2>My tasks</h2><p>Work assigned to your account</p></div></div>{data.tasks?.length ? data.tasks.slice(0, 5).map((task) => <div className="focus-row" key={task.id}><span>{task.title}</span><strong>{task.status}</strong></div>) : <div className="empty-chart">No assigned tasks yet.</div>}</article>
        </section>
      </div>
    )
  }

  return (
    <motion.div className="page-view" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <PageHeader
        eyebrow={ROLE_INFO[user.role]?.label || 'WORKSPACE'}
        title={user.role === 'ceo' ? 'Company overview' : user.role === 'admin' ? 'Operations dashboard' : user.role === 'team_lead' ? 'Team overview' : `Good day, ${user.name.split(' ')[0]}`}
        description={user.role === 'employee' ? 'Your personal workforce workspace.' : user.role === 'team_lead' ? 'Delivery and workload for your assigned teams.' : 'Live figures from your workforce records.'}
        action={user.role === 'employee' ? (
          <div className="header-actions">
            <button className="secondary-button" type="button" disabled={checkInDisabled} onClick={() => markAttendance('check-in')}><Clock3 size={16} /> Check in</button>
            <button className="primary-button" type="button" disabled={checkOutDisabled} onClick={() => markAttendance('check-out')}>Check out <ArrowRight size={15} /></button>
          </div>
        ) : null}
      />

      <section className="stats-grid">
        {user.role === 'employee' ? (
          <>
            <StatCard icon={Clock3} label="Today’s attendance" value={data.loading ? '—' : todayStatus} detail={data.today?.check_in ? `In at ${format(new Date(data.today.check_in), 'p')}` : 'No check-in recorded yet'} accent />
            <StatCard icon={CalendarDays} label="Attendance this month" value={data.loading ? '—' : data.attendance.length} detail="Your recorded attendance days" />
            <StatCard icon={BadgeCheck} label="Role" value="Employee" detail="Personal access only" />
          </>
        ) : user.role === 'admin' ? (
          <>
            <StatCard icon={Users} label="Employees" value={data.loading ? '—' : data.employees?.total ?? 0} detail="Employee records" accent />
            <StatCard icon={Clock3} label="Today recorded" value={data.loading ? '—' : data.attendance.length} detail="Attendance entries for today" />
            <StatCard icon={Activity} label="Late today" value={data.loading ? '—' : data.attendance.filter((item) => item.status === 'late').length} detail="Requires operational follow-up" />
          </>
        ) : user.role === 'team_lead' ? (
          <>
            <StatCard icon={Users} label="Team members" value={data.loading ? '—' : data.teamReport?.employees ?? 0} detail="Active employees in your teams" accent />
            <StatCard icon={FolderKanban} label="Active projects" value={data.loading ? '—' : data.teamReport?.active_projects ?? 0} detail={`${data.teamReport?.overdue_projects ?? 0} overdue`} />
            <StatCard icon={CalendarCheck} label="Pending approvals" value={data.loading ? '—' : data.teamReport?.pending_approvals ?? 0} detail="Team leave requests" />
          </>
        ) : (
          <>
            <StatCard icon={Users} label="Employees" value={data.loading ? '—' : data.employees?.total ?? 0} detail="Authorized headcount view" accent />
            <StatCard icon={Activity} label="Attendance rate" value={data.loading ? '—' : rate} detail="Based on recorded monthly attendance" />
            <StatCard icon={CalendarDays} label="Attendance records" value={data.loading ? '—' : totalAttendance} detail="Current month" />
          </>
        )}
      </section>

      <section className="dashboard-grid">
        <article className="panel chart-panel">
          <div className="panel-heading"><div><h2>{user.role === 'employee' ? 'My attendance' : 'Attendance trend'}</h2><p>{user.role === 'employee' ? 'Your records this month' : 'Daily records by attendance status'}</p></div><span className="panel-period">THIS MONTH</span></div>
          {chartData.length ? (
            <Suspense fallback={<div className="chart-loading">Loading attendance trend…</div>}>
              <AttendanceTrendChart data={chartData} />
            </Suspense>
          ) : (
            <div className="empty-chart"><Activity size={21} /><strong>No attendance records yet</strong><span>Recorded activity will appear here.</span></div>
          )}
        </article>
        <article className="panel focus-panel">
          <div className="panel-heading"><div><h2>{user.role === 'employee' ? 'Your workspace' : 'Access scope'}</h2><p>Role-based visibility</p></div><ShieldCheck size={18} className="lime-icon" /></div>
          <div className="focus-highlight"><span className="focus-dot" /><span><strong>{ROLE_INFO[user.role]?.label}</strong><small>{user.role === 'ceo' ? 'Executive and strategic views' : user.role === 'admin' ? 'Operational management views' : 'Personal records and basic directory'}</small></span></div>
          <div className="focus-row"><span>Signed in as</span><strong>{user.email}</strong></div>
          <div className="focus-row"><span>Data source</span><strong>PostgreSQL records</strong></div>
          <div className="focus-note"><ShieldCheck size={15} /> Private records are filtered by backend permissions.</div>
        </article>
      </section>
    </motion.div>
  )
}

function AuditLogsPage() {
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [module, setModule] = useState('')
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    try {
      const result = await api(`/api/workforce/audit-logs?page=${page}&page_size=25${module ? `&module=${encodeURIComponent(module)}` : ''}`)
      setItems(result.items)
      setTotal(result.total)
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [module, page])

  useEffect(() => { load() }, [load])

  return (
    <div className="page-view">
      <PageHeader eyebrow="SECURITY OVERSIGHT" title="Audit logs" description="Review administrative changes and sensitive operations." />
      <section className="panel table-panel">
        <div className="table-toolbar">
          <div><strong>Recorded activity</strong><small>{total} events</small></div>
          <label className="date-filter">Module <select value={module} onChange={(event) => { setLoading(true); setPage(1); setModule(event.target.value) }}><option value="">All modules</option><option value="authentication">Authentication</option><option value="employees">Employees</option><option value="attendance">Attendance</option><option value="leave">Leave</option><option value="projects">Projects</option><option value="tasks">Tasks</option><option value="settings">Settings</option></select></label>
        </div>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Timestamp</th><th>Actor ID</th><th>Action</th><th>Module</th><th>Record ID</th><th>Result</th><th>Changes</th></tr></thead>
            <tbody>{loading ? <tr><td className="table-empty" colSpan={7}>Loading audit activity…</td></tr> : items.length ? items.map((item) => <tr key={item.id}>
              <td>{format(new Date(item.created_at), 'PP p')}</td><td>{item.actor_id || 'System'}</td><td>{item.action}</td><td>{item.module}</td><td>{item.record_id || '—'}</td><td><span className="status-pill">{item.result}</span></td><td className="audit-changes">{JSON.stringify({ old: item.old_value, new: item.new_value })}</td>
            </tr>) : <tr><td className="table-empty" colSpan={7}>No audit entries found.</td></tr>}</tbody>
          </table>
        </div>
        <div className="table-pagination"><span>{total ? `Page ${page} of ${Math.ceil(total / 25)}` : 'No results'}</span><div><button className="secondary-button" type="button" disabled={page === 1} onClick={() => { setLoading(true); setPage((value) => value - 1) }}>Previous</button><button className="secondary-button" type="button" disabled={page * 25 >= total} onClick={() => { setLoading(true); setPage((value) => value + 1) }}>Next</button></div></div>
      </section>
    </div>
  )
}

function SettingsPage() {
  const [settings, setSettings] = useState({ company_name: '', timezone: 'UTC', address: '' })
  const [departments, setDepartments] = useState([])
  const [designations, setDesignations] = useState([])
  const [schedules, setSchedules] = useState([])
  const [departmentName, setDepartmentName] = useState('')
  const [departmentDescription, setDepartmentDescription] = useState('')
  const [designationName, setDesignationName] = useState('')
  const [designationDepartment, setDesignationDepartment] = useState('')
  const [schedule, setSchedule] = useState({ weekday: '0', start_time: '09:00', end_time: '17:00', late_after_minutes: '10', department_id: '' })
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      const [company, organizationUnits, designationRows, scheduleRows] = await Promise.all([
        api('/api/workforce/settings/company'),
        api('/api/workforce/departments'),
        api('/api/workforce/designations'),
        api('/api/workforce/settings/work-schedules'),
      ])
      setSettings((current) => ({ ...current, ...company }))
      setDepartments(organizationUnits)
      setDesignations(designationRows)
      setSchedules(scheduleRows)
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const saveSettings = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api('/api/workforce/settings/company', { method: 'PUT', body: settings })
      toast.success('Company settings updated and audited.')
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSaving(false)
    }
  }

  const addDepartment = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api('/api/workforce/departments', {
        method: 'POST',
        body: { name: departmentName, description: departmentDescription },
      })
      setDepartmentName('')
      setDepartmentDescription('')
      toast.success('Department added.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSaving(false)
    }
  }

  const addDesignation = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api('/api/workforce/designations', {
        method: 'POST',
        body: { name: designationName, department_id: designationDepartment || null },
      })
      setDesignationName('')
      setDesignationDepartment('')
      toast.success('Designation added.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSaving(false)
    }
  }

  const saveSchedule = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api('/api/workforce/settings/work-schedules', {
        method: 'POST',
        body: {
          ...schedule,
          weekday: Number(schedule.weekday),
          late_after_minutes: Number(schedule.late_after_minutes),
          department_id: schedule.department_id || null,
        },
      })
      toast.success('Working hours saved and audited.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <LoadingView label="Loading company settings" />
  return (
    <div className="page-view">
      <PageHeader eyebrow="ADMINISTRATION" title="Settings" description="Maintain company information and organization units." />
      <section className="profile-layout settings-layout">
        <article className="panel profile-form-panel">
          <div className="panel-heading"><div><h2>Company information</h2><p>Changes are recorded in the audit history.</p></div><Settings className="lime-icon" size={18} /></div>
          <form className="dialog-form" onSubmit={saveSettings}>
            <FormField label="Company name"><input maxLength={180} value={settings.company_name || ''} onChange={(event) => setSettings({ ...settings, company_name: event.target.value })} /></FormField>
            <FormField label="Timezone (IANA)"><input maxLength={100} value={settings.timezone || ''} onChange={(event) => setSettings({ ...settings, timezone: event.target.value })} placeholder="Asia/Karachi" /></FormField>
            <FormField label="Address"><textarea maxLength={1000} value={settings.address || ''} onChange={(event) => setSettings({ ...settings, address: event.target.value })} /></FormField>
            <div className="dialog-actions"><button className="primary-button" type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save settings'}</button></div>
          </form>
        </article>
        <article className="panel profile-form-panel">
          <div className="panel-heading"><div><h2>Departments</h2><p>Existing departments remain linked to employee history.</p></div><Users className="lime-icon" size={18} /></div>
          <form className="dialog-form department-form" onSubmit={addDepartment}>
            <FormField label="Department name"><input required minLength={2} maxLength={100} value={departmentName} onChange={(event) => setDepartmentName(event.target.value)} /></FormField>
            <FormField label="Description"><textarea maxLength={4000} value={departmentDescription} onChange={(event) => setDepartmentDescription(event.target.value)} /></FormField>
            <button className="secondary-button" type="submit" disabled={saving}>Add department</button>
          </form>
          <div className="department-list">{departments.map((department) => <div key={department.id}><strong>{department.name}</strong><small>{department.description || 'No description'}</small></div>)}</div>
        </article>
        <TeamsSettingsPanel departments={departments} />
        <article className="panel profile-form-panel">
          <div className="panel-heading"><div><h2>Designations</h2><p>Job titles linked to departments.</p></div><Users className="lime-icon" size={18} /></div>
          <form className="dialog-form department-form" onSubmit={addDesignation}>
            <FormField label="Designation"><input required minLength={2} maxLength={100} value={designationName} onChange={(event) => setDesignationName(event.target.value)} /></FormField>
            <FormField label="Department"><select value={designationDepartment} onChange={(event) => setDesignationDepartment(event.target.value)}><option value="">Company-wide</option>{departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select></FormField>
            <button className="secondary-button" type="submit" disabled={saving}>Add designation</button>
          </form>
          <div className="department-list">{designations.map((item) => <div key={item.id}><strong>{item.name}</strong><small>{departments.find((department) => department.id === item.department_id)?.name || 'Company-wide'}</small></div>)}</div>
        </article>
        <article className="panel profile-form-panel">
          <div className="panel-heading"><div><h2>Working hours</h2><p>Late marking threshold applies after the scheduled start time.</p></div><Clock3 className="lime-icon" size={18} /></div>
          <form className="dialog-form department-form" onSubmit={saveSchedule}>
            <FormField label="Weekday"><select value={schedule.weekday} onChange={(event) => setSchedule({ ...schedule, weekday: event.target.value })}>{['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'].map((day, index) => <option key={day} value={index}>{day}</option>)}</select></FormField>
            <FormField label="Department"><select value={schedule.department_id} onChange={(event) => setSchedule({ ...schedule, department_id: event.target.value })}><option value="">All departments</option>{departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select></FormField>
            <FormField label="Start time"><input required type="time" value={schedule.start_time} onChange={(event) => setSchedule({ ...schedule, start_time: event.target.value })} /></FormField>
            <FormField label="End time"><input required type="time" value={schedule.end_time} onChange={(event) => setSchedule({ ...schedule, end_time: event.target.value })} /></FormField>
            <FormField label="Late grace (minutes)"><input required type="number" min="0" max="240" value={schedule.late_after_minutes} onChange={(event) => setSchedule({ ...schedule, late_after_minutes: event.target.value })} /></FormField>
            <button className="secondary-button" type="submit" disabled={saving}>Save hours</button>
          </form>
          <div className="department-list">{schedules.map((item) => <div key={item.id}><strong>{['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][item.weekday]} · {item.start_time}–{item.end_time}</strong><small>{departments.find((department) => department.id === item.department_id)?.name || 'All departments'} · {item.late_after_minutes} minute grace</small></div>)}</div>
        </article>
      </section>
    </div>
  )
}

function TeamsSettingsPanel({ departments }) {
  const [teams, setTeams] = useState([])
  const [candidates, setCandidates] = useState([])
  const [memberDrafts, setMemberDrafts] = useState({})
  const [form, setForm] = useState({ name: '', description: '', department_id: '', lead_user_id: '' })
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      const [teamRows, candidateRows] = await Promise.all([
        api('/api/workforce/teams'),
        api('/api/workforce/teams/candidates'),
      ])
      setTeams(teamRows)
      setCandidates(candidateRows)
      setMemberDrafts(Object.fromEntries(
        teamRows.map((team) => [team.id, team.members.map((member) => member.employee_id)]),
      ))
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const createTeam = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api('/api/workforce/teams', {
        method: 'POST',
        body: { ...form, department_id: form.department_id || null, lead_user_id: form.lead_user_id || null },
      })
      setForm({ name: '', description: '', department_id: '', lead_user_id: '' })
      toast.success('Team created.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSaving(false)
    }
  }

  const saveMembers = async (team) => {
    setSaving(true)
    try {
      await api(`/api/workforce/teams/${team.id}/members`, {
        method: 'PUT',
        body: { employee_ids: memberDrafts[team.id] || [] },
      })
      toast.success(`${team.name} membership updated.`)
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <article className="panel profile-form-panel">
      <div className="panel-heading"><div><h2>Teams</h2><p>Assign a Team Lead and employees. A team may be linked to a department.</p></div><Users className="lime-icon" size={18} /></div>
      <form className="dialog-form department-form" onSubmit={createTeam}>
        <FormField label="Team name"><input required minLength={2} maxLength={100} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></FormField>
        <FormField label="Department"><select value={form.department_id} onChange={(event) => setForm({ ...form, department_id: event.target.value })}><option value="">Company-wide</option>{departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select></FormField>
        <FormField label="Team Lead"><select value={form.lead_user_id} onChange={(event) => setForm({ ...form, lead_user_id: event.target.value })}><option value="">Unassigned</option>{candidates.filter((candidate) => candidate.role === 'team_lead').map((candidate) => <option key={candidate.user_id} value={candidate.user_id}>{candidate.name}</option>)}</select></FormField>
        <FormField label="Description"><textarea maxLength={4000} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></FormField>
        <button className="secondary-button" type="submit" disabled={saving}>{saving ? 'Saving…' : 'Create team'}</button>
      </form>
      {loading ? <LoadingView label="Loading teams" /> : (
        <div className="department-list">
          {teams.map((team) => (
            <div className="team-setting-row" key={team.id}>
              <strong>{team.name} · {team.lead_name || 'No lead assigned'}</strong>
              <small>{team.department || 'Company-wide'} · {team.members.length} members</small>
              <label className="team-member-select">Members
                <select multiple value={memberDrafts[team.id] || []} onChange={(event) => setMemberDrafts((current) => ({
                  ...current,
                  [team.id]: [...event.target.selectedOptions].map((option) => option.value),
                }))}>
                  {candidates.filter((candidate) => candidate.role !== 'team_lead' && (!team.department_id || candidate.department_id === team.department_id)).map((candidate) => (
                    <option key={candidate.employee_id} value={candidate.employee_id}>{candidate.name}</option>
                  ))}
                </select>
              </label>
              <button className="table-action" type="button" disabled={saving} onClick={() => saveMembers(team)}>Save members</button>
            </div>
          ))}
          {!teams.length && <span>No teams have been created.</span>}
        </div>
      )}
    </article>
  )
}

function RolesPage() {
  const [data, setData] = useState({ roles: [], permissions: [] })
  const [draft, setDraft] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      const result = await api('/api/workforce/roles')
      setData(result)
      setDraft(result.roles.find((role) => role.name === 'employee')?.permissions || [])
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const save = async () => {
    const employeeRole = data.roles.find((role) => role.name === 'employee')
    if (!employeeRole) return
    setSaving(true)
    try {
      await api(`/api/workforce/roles/${employeeRole.id}/permissions`, {
        method: 'PUT',
        body: { permissions: draft },
      })
      toast.success('Employee role permissions updated and audited.')
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSaving(false)
    }
  }

  const toggle = (permission) => {
    setDraft((current) => current.includes(permission)
      ? current.filter((value) => value !== permission)
      : [...current, permission])
  }

  if (loading) return <LoadingView label="Loading role access" />
  const employeeRole = data.roles.find((role) => role.name === 'employee')
  return (
    <div className="page-view">
      <PageHeader eyebrow="ACCESS CONTROL" title="Role access review" description="Review role grants. Built-in CEO and Admin powers are intentionally read-only here." />
      <section className="dashboard-grid">
        {data.roles.map((role) => <article className="panel role-review-card" key={role.id}><div className="panel-heading"><div><h2>{role.name}</h2><p>{role.is_system ? 'Built-in system role' : 'Custom role'}</p></div><ShieldCheck className="lime-icon" size={18} /></div><strong>{role.permissions.length} permissions</strong><div className="role-permission-preview">{role.permissions.map((permission) => <span key={permission}>{permission}</span>)}</div></article>)}
      </section>
      <section className="panel role-editor">
        <div className="panel-heading"><div><h2>Employee role permissions</h2><p>Only ordinary personal/workflow access can be granted here; administrative permissions are blocked by the API.</p></div><LockKeyhole className="lime-icon" size={18} /></div>
        <div className="permission-grid">{EMPLOYEE_ROLE_SAFE_PERMISSIONS.map((key) => {
          const permission = data.permissions.find((item) => item.key === key)
          return <label className="permission-option" key={key}><input type="checkbox" checked={draft.includes(key)} disabled={key === 'auth:login'} onChange={() => toggle(key)} /><span><strong>{key}</strong><small>{permission?.description || 'Personal workforce permission'}</small></span></label>
        })}</div>
        <div className="dialog-actions"><button className="primary-button" type="button" disabled={saving || !employeeRole} onClick={save}>{saving ? 'Saving…' : 'Save employee permissions'}</button></div>
      </section>
    </div>
  )
}

function EmployeesPage({ role }) {
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [createOpen, setCreateOpen] = useState(false)
  const [deactivating, setDeactivating] = useState(null)
  const [documentsFor, setDocumentsFor] = useState(null)

  const load = useCallback(async () => {
    try {
      const path = role === 'employee'
        ? `/api/workforce/directory?search=${encodeURIComponent(search)}`
        : `/api/workforce/employees?search=${encodeURIComponent(search)}`
      const result = await api(path)
      setItems(result.items)
      setTotal(result.total)
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [role, search])

  useEffect(() => { load() }, [load])

  const createEmployee = async (form) => {
    await api('/api/workforce/employees', {
      method: 'POST',
      body: {
        ...form,
        department_id: null,
        designation_id: null,
        joining_date: form.joining_date || null,
      },
    })
    toast.success(`${form.role === 'team_lead' ? 'Team Lead' : 'Employee'} account created. MFA enrollment is required at first sign-in.`)
    setCreateOpen(false)
    setLoading(true)
    await load()
  }

  const changeStatus = async (employee, active, reason = '') => {
    try {
      if (active) {
        await api(`/api/workforce/employees/${employee.id}/reactivate`, { method: 'POST' })
        toast.success('Employee account reactivated.')
      } else {
        await api(`/api/workforce/employees/${employee.id}/deactivate`, {
          method: 'POST',
          body: { confirm: true, reason },
        })
        toast.success('Employee account deactivated and sessions revoked.')
        setDeactivating(null)
      }
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader
        eyebrow={role === 'employee' ? 'COLLEAGUES' : 'PEOPLE OPERATIONS'}
        title={role === 'employee' ? 'Employee directory' : 'Employees'}
        description={role === 'employee' ? 'Basic information for active colleagues.' : 'View and manage employee records.'}
        action={role === 'admin' ? <button className="primary-button" type="button" onClick={() => setCreateOpen(true)}><Plus size={16} /> Add employee</button> : null}
      />
      <section className="panel table-panel">
        <div className="table-toolbar">
          <div className="search-field"><Search size={16} /><input value={search} onChange={(event) => { setLoading(true); setSearch(event.target.value) }} placeholder="Search employees" aria-label="Search employees" /></div>
          <span className="result-count">{total} {total === 1 ? 'record' : 'records'}</span>
        </div>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Employee</th><th>Department</th>{role !== 'employee' && <><th>Designation</th><th>Employee code</th><th>Status</th></>}{role === 'admin' && <th>Action</th>}</tr></thead>
            <tbody>
              {loading ? <tr><td className="table-empty" colSpan={role === 'admin' ? 6 : role === 'employee' ? 2 : 5}>Loading employees…</td></tr> :
                items.length ? items.map((employee) => (
                  <tr key={employee.id}>
                    <td><div className="person-cell"><span className="table-avatar">{employee.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</span><span><strong>{employee.name}</strong><small>{employee.email}</small></span></div></td>
                    <td>{employee.department || '—'}</td>
                    {role !== 'employee' && <><td>{employee.designation || '—'}</td><td>{employee.employee_code}</td><td><span className={`status-pill status-${employee.status}`}>{employee.status}</span></td></>}
                    {role === 'admin' && <td><div className="inline-actions"><button className="table-action" type="button" onClick={() => setDocumentsFor(employee)}>Documents</button>{employee.status === 'active' ? <button className="table-action danger-action" type="button" onClick={() => setDeactivating(employee)}>Deactivate</button> : <button className="table-action" type="button" onClick={() => changeStatus(employee, true)}>Reactivate</button>}</div></td>}
                  </tr>
                )) : <tr><td className="table-empty" colSpan={role === 'admin' ? 6 : role === 'employee' ? 2 : 5}>No employee records match this search.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      {createOpen && <EmployeeCreateDialog onClose={() => setCreateOpen(false)} onCreate={createEmployee} />}
      {documentsFor && <Modal title={`Documents · ${documentsFor.name}`} onClose={() => setDocumentsFor(null)}><EmployeeDocumentPanel employeeId={documentsFor.id} canUpload /></Modal>}
      {deactivating && <DeactivateDialog employee={deactivating} onClose={() => setDeactivating(null)} onConfirm={(reason) => changeStatus(deactivating, false, reason)} />}
    </div>
  )
}

function ProjectsPage({ role }) {
  const canManage = role === 'admin' || role === 'team_lead'
  const [projects, setProjects] = useState([])
  const [employees, setEmployees] = useState([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ name: '', client: '', description: '', start_date: '', deadline: '', status: 'planned', member_employee_ids: [] })

  const load = useCallback(async () => {
    try {
      const projectRows = await api('/api/workforce/projects')
      setProjects(projectRows)
      if (canManage) {
        const employeeRows = await api('/api/workforce/employees?page_size=100')
        setEmployees(employeeRows.items)
      }
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [role, canManage])

  useEffect(() => { load() }, [load])

  const createProject = async (event) => {
    event.preventDefault()
    setLoading(true)
    try {
      await api('/api/workforce/projects', {
        method: 'POST',
        body: {
          ...form,
          start_date: form.start_date || null,
          deadline: form.deadline || null,
        },
      })
      setOpen(false)
      setForm({ name: '', client: '', description: '', start_date: '', deadline: '', status: 'planned', member_employee_ids: [] })
      toast.success('Project created and team assigned.')
      await load()
    } catch (error) {
      setLoading(false)
      toast.error(error.message)
    }
  }

  const changeStatus = async (project, nextStatus) => {
    try {
      await api(`/api/workforce/projects/${project.id}`, { method: 'PATCH', body: { status: nextStatus } })
      toast.success('Project status updated.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader
        eyebrow={role === 'admin' ? 'PROJECT OPERATIONS' : role === 'team_lead' ? 'TEAM DELIVERY' : role === 'ceo' ? 'EXECUTIVE PORTFOLIO' : 'ASSIGNED WORK'}
        title={role === 'admin' ? 'Projects' : role === 'team_lead' ? 'Team projects' : role === 'ceo' ? 'Project portfolio' : 'My projects'}
        description={canManage ? 'Create projects, assign team members, and track delivery.' : 'Projects available to your account and their current delivery status.'}
        action={canManage ? <button className="primary-button" type="button" onClick={() => setOpen(true)}><Plus size={16} /> New project</button> : null}
      />
      {loading ? <LoadingView label="Loading projects" /> : projects.length ? (
        <section className="project-grid">
          {projects.map((project) => (
            <article className="panel project-card" key={project.id}>
              <div className="project-card-top"><span className="role-icon"><FolderKanban size={18} /></span><span className={`status-pill status-${project.status}`}>{project.status.replace('_', ' ')}</span></div>
              <h2>{project.name}</h2>
              <p>{project.description || 'No project description.'}</p>
              <div className="project-meta"><span>Client</span><strong>{project.client || '—'}</strong></div>
              <div className="project-meta"><span>Team members</span><strong>{project.member_count}</strong></div>
              <div className="project-meta"><span>Deadline</span><strong>{project.deadline || 'Not set'}</strong></div>
              {canManage && <FormField label="Project status"><select value={project.status} onChange={(event) => changeStatus(project, event.target.value)}><option value="planned">Planned</option><option value="active">Active</option><option value="on_hold">On hold</option><option value="completed">Completed</option></select></FormField>}
              <ProjectDocuments projectId={project.id} canUpload={role === 'admin'} />
            </article>
          ))}
        </section>
      ) : <div className="panel empty-projects">No projects are assigned or created yet.</div>}
      {open && (
        <Modal title="Create project" onClose={() => setOpen(false)}>
          <form className="dialog-form" onSubmit={createProject}>
            <div className="form-grid">
              <FormField label="Project name"><input required minLength={2} maxLength={180} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></FormField>
              <FormField label="Client"><input maxLength={180} value={form.client} onChange={(event) => setForm({ ...form, client: event.target.value })} /></FormField>
              <FormField label="Start date"><input type="date" value={form.start_date} onChange={(event) => setForm({ ...form, start_date: event.target.value })} /></FormField>
              <FormField label="Deadline"><input type="date" value={form.deadline} onChange={(event) => setForm({ ...form, deadline: event.target.value })} /></FormField>
              <FormField label="Description"><textarea maxLength={10000} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></FormField>
              <FormField label="Assign team members"><select multiple value={form.member_employee_ids} onChange={(event) => setForm({ ...form, member_employee_ids: [...event.target.selectedOptions].map((option) => option.value) })}>{employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.name} · {employee.employee_code}</option>)}</select></FormField>
            </div>
            <div className="dialog-actions"><button type="button" className="secondary-button" onClick={() => setOpen(false)}>Cancel</button><button className="primary-button" type="submit">Create project</button></div>
          </form>
        </Modal>
      )}
    </div>
  )
}

function TasksPage({ role }) {
  const canManage = role === 'admin' || role === 'team_lead'
  const canCreate = canManage || role === 'employee'
  const [tasks, setTasks] = useState([])
  const [employees, setEmployees] = useState([])
  const [projects, setProjects] = useState([])
  const [comments, setComments] = useState({})
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ project_id: '', assigned_to: '', title: '', description: '', priority: 'normal', due_date: '' })

  const load = useCallback(async () => {
    try {
      const taskRows = await api('/api/workforce/tasks')
      setTasks(taskRows)
      const projectRows = await api('/api/workforce/projects')
      setProjects(projectRows)
      setForm((current) => ({ ...current, project_id: current.project_id || projectRows[0]?.id || '' }))
      if (canManage) {
        const employeeRows = await api('/api/workforce/employees?page_size=100')
        setEmployees(employeeRows.items)
        setForm((current) => ({ ...current, assigned_to: current.assigned_to || employeeRows.items[0]?.user_id || '' }))
      }
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [role, canManage])

  useEffect(() => { load() }, [load])

  const createTask = async (event) => {
    event.preventDefault()
    setLoading(true)
    try {
      await api('/api/workforce/tasks', {
        method: 'POST',
        body: {
          ...form,
          assigned_to: canManage ? form.assigned_to : null,
          project_id: form.project_id || null,
          due_date: form.due_date || null,
        },
      })
      setOpen(false)
      toast.success(canManage ? 'Task assigned and notification created.' : 'Personal task created.')
      await load()
    } catch (error) {
      setLoading(false)
      toast.error(error.message)
    }
  }

  const logTime = async (task) => {
    const enteredMinutes = window.prompt('How many minutes did you work?')
    if (enteredMinutes === null) return
    const minutes = Number(enteredMinutes)
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 1440) {
      toast.error('Enter a whole number of minutes between 1 and 1440.')
      return
    }
    const description = window.prompt('What work did you complete?') || ''
    try {
      await api(`/api/workforce/tasks/${task.id}/time-logs`, {
        method: 'POST',
        body: { minutes, description },
      })
      setTasks((current) => current.map((item) => item.id === task.id
        ? { ...item, time_minutes: (item.time_minutes || 0) + minutes }
        : item))
      toast.success('Work time logged.')
    } catch (error) {
      toast.error(error.message)
    }
  }

  const updateStatus = async (task, value) => {
    try {
      const updated = await api(`/api/workforce/tasks/${task.id}/status`, {
        method: 'PATCH',
        body: { status: value, progress: value === 'completed' ? 100 : task.progress },
      })
      setTasks((current) => current.map((item) => item.id === task.id ? updated : item))
      toast.success('Task progress saved.')
    } catch (error) {
      toast.error(error.message)
    }
  }

  const toggleComments = async (task) => {
    if (comments[task.id]) {
      setComments((current) => ({ ...current, [task.id]: null }))
      return
    }
    try {
      const items = await api(`/api/workforce/tasks/${task.id}/comments`)
      setComments((current) => ({ ...current, [task.id]: items }))
    } catch (error) {
      toast.error(error.message)
    }
  }

  const addComment = async (task) => {
    const body = window.prompt('Add a comment to this task:')
    if (!body?.trim()) return
    try {
      await api(`/api/workforce/tasks/${task.id}/comments`, { method: 'POST', body: { body } })
      const items = await api(`/api/workforce/tasks/${task.id}/comments`)
      setComments((current) => ({ ...current, [task.id]: items }))
      toast.success('Comment added.')
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader
        eyebrow={role === 'admin' ? 'WORK MANAGEMENT' : 'PERSONAL WORK'}
        title={role === 'admin' ? 'Task management' : 'My tasks'}
        description={role === 'admin' ? 'Assign work and monitor progress across projects.' : 'Update task status and collaborate through comments.'}
        action={canCreate ? <button className="primary-button" type="button" onClick={() => setOpen(true)}><Plus size={16} /> {canManage ? 'Assign task' : 'Create task'}</button> : null}
      />
      <section className="panel table-panel">
        <div className="table-scroll">
          <table>
            <thead><tr><th>Task</th><th>Project</th>{canManage && <th>Assignee</th>}<th>Priority</th><th>Due</th><th>Time logged</th><th>Status</th><th>Comments</th><th>Files</th>{role === 'employee' && <th>Actions</th>}</tr></thead>
            <tbody>{loading ? <tr><td className="table-empty" colSpan={canManage ? 9 : role === 'employee' ? 9 : 8}>Loading tasks…</td></tr> : tasks.length ? tasks.map((task) => (
              <FragmentRow
                key={task.id}
                task={task}
                role={role}
                comments={comments[task.id]}
                onStatus={updateStatus}
                onToggleComments={toggleComments}
                onAddComment={addComment}
                onLogTime={logTime}
                onAttachmentChange={() => {}}
              />
            )) : <tr><td className="table-empty" colSpan={canManage ? 9 : role === 'employee' ? 9 : 8}>No tasks are assigned yet.</td></tr>}</tbody>
          </table>
        </div>
      </section>
      {open && (
        <Modal title={canManage ? 'Assign task' : 'Create personal task'} onClose={() => setOpen(false)}>
          <form className="dialog-form" onSubmit={createTask}>
            <div className="form-grid">
              <FormField label="Task title"><input required minLength={2} maxLength={180} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} /></FormField>
              {canManage && <FormField label="Assignee"><select required value={form.assigned_to} onChange={(event) => setForm({ ...form, assigned_to: event.target.value })}>{employees.map((employee) => <option key={employee.user_id} value={employee.user_id}>{employee.name} · {employee.employee_code}</option>)}</select></FormField>}
              <FormField label="Project"><select value={form.project_id} onChange={(event) => setForm({ ...form, project_id: event.target.value })}><option value="">No project</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></FormField>
              <FormField label="Priority"><select value={form.priority} onChange={(event) => setForm({ ...form, priority: event.target.value })}><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option></select></FormField>
              <FormField label="Due date"><input type="date" value={form.due_date} onChange={(event) => setForm({ ...form, due_date: event.target.value })} /></FormField>
              <FormField label="Description"><textarea maxLength={10000} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></FormField>
            </div>
            <div className="dialog-actions"><button type="button" className="secondary-button" onClick={() => setOpen(false)}>Cancel</button><button className="primary-button" type="submit" disabled={canManage && !employees.length}>{canManage ? 'Assign task' : 'Create task'}</button></div>
          </form>
        </Modal>
      )}
    </div>
  )
}

function FragmentRow({ task, role, comments, onStatus, onToggleComments, onAddComment, onLogTime }) {
  const canManage = role === 'admin' || role === 'team_lead'
  return (
    <>
      <tr>
        <td><strong>{task.title}</strong><small className="task-description">{task.description}</small></td>
        <td>{task.project_name || '—'}</td>
        {canManage && <td>{task.assignee || 'Unassigned'}</td>}
        <td><span className={`priority-label priority-${task.priority}`}>{task.priority}</span></td>
        <td>{task.due_date || '—'}</td>
        <td>{Math.floor((task.time_minutes || 0) / 60)}h {(task.time_minutes || 0) % 60}m</td>
        <td>{role === 'employee' ? <select className="task-status-select" value={task.status} onChange={(event) => onStatus(task, event.target.value)}><option value="pending">Pending</option><option value="in_progress">In progress</option><option value="blocked">Blocked</option><option value="completed">Completed</option></select> : <span className={`status-pill status-${task.status}`}>{task.status.replace('_', ' ')}</span>}</td>
        <td><div className="inline-actions"><button className="table-action" type="button" onClick={() => onToggleComments(task)}>View</button><button className="table-action" type="button" onClick={() => onAddComment(task)}>Add</button></div></td>
        <td><TaskAttachments task={task} /></td>
        {role === 'employee' && <td><button className="table-action" type="button" onClick={() => onLogTime(task)}>Log time</button></td>}
      </tr>
      {comments && <tr><td className="task-comments" colSpan={canManage ? 9 : role === 'employee' ? 9 : 8}>{comments.length ? comments.map((comment) => <p key={comment.id}><strong>{comment.author}</strong><span>{comment.body}</span></p>) : 'No comments yet.'}</td></tr>}
    </>
  )
}

function TaskAttachments({ task }) {
  const [items, setItems] = useState([])
  const [expanded, setExpanded] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = async () => {
    try {
      setItems(await api(`/api/workforce/tasks/${task.id}/attachments`))
    } catch (error) {
      toast.error(error.message)
    }
  }

  const toggle = async () => {
    if (!expanded) await load()
    setExpanded((value) => !value)
  }

  const upload = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    const body = new FormData()
    body.append('upload', file)
    setBusy(true)
    try {
      await api(`/api/workforce/tasks/${task.id}/attachments`, { method: 'POST', body })
      toast.success('Task attachment uploaded privately.')
      await load()
      setExpanded(true)
    } catch (error) {
      toast.error(error.message)
    } finally {
      setBusy(false)
      event.target.value = ''
    }
  }

  const download = async (item) => {
    try {
      const blob = await api(`/api/workforce/tasks/${task.id}/attachments/${item.id}`)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = item.filename
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="attachment-cell">
      <div className="inline-actions"><button className="table-action" type="button" onClick={toggle}>Files</button><label className="table-action file-picker">{busy ? 'Uploading…' : 'Upload'}<input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,.docx" disabled={busy} onChange={upload} /></label></div>
      {expanded && <div className="attachment-list">{items.length ? items.map((item) => <button key={item.id} className="file-download" type="button" onClick={() => download(item)}>{item.filename}</button>) : <small>No attachments</small>}</div>}
    </div>
  )
}

function ProjectDocuments({ projectId, canUpload }) {
  const [documents, setDocuments] = useState([])
  const [expanded, setExpanded] = useState(false)

  const load = async () => {
    try {
      setDocuments(await api(`/api/workforce/projects/${projectId}/documents`))
    } catch (error) {
      toast.error(error.message)
    }
  }

  const toggle = async () => {
    if (!expanded) await load()
    setExpanded((value) => !value)
  }

  const upload = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    const body = new FormData()
    body.append('upload', file)
    try {
      await api(`/api/workforce/projects/${projectId}/documents`, { method: 'POST', body })
      toast.success('Project document uploaded privately.')
      await load()
      setExpanded(true)
    } catch (error) {
      toast.error(error.message)
    } finally {
      event.target.value = ''
    }
  }

  const download = async (item) => {
    try {
      const blob = await api(`/api/workforce/projects/${projectId}/documents/${item.id}`)
      const url = URL.createObjectURL(blob)
      const link = documentElementLink(url, item.filename)
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="attachment-cell">
      <div className="inline-actions"><button className="table-action" type="button" onClick={toggle}>Documents</button>{canUpload && <label className="table-action file-picker">Upload<input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,.docx" onChange={upload} /></label>}</div>
      {expanded && <div className="attachment-list">{documents.length ? documents.map((item) => <button key={item.id} className="file-download" type="button" onClick={() => download(item)}>{item.filename}</button>) : <small>No project documents</small>}</div>}
    </div>
  )
}

function LeavePage({ role }) {
  const isManager = role === 'admin' || role === 'team_lead'
  const [types, setTypes] = useState([])
  const [balances, setBalances] = useState([])
  const [requests, setRequests] = useState([])
  const [summary, setSummary] = useState(null)
  const [holidays, setHolidays] = useState([])
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [today] = useState(() => format(new Date(), 'yyyy-MM-dd'))
  const [typeName, setTypeName] = useState('')
  const [annualAllowance, setAnnualAllowance] = useState('10')
  const [newHoliday, setNewHoliday] = useState({ name: '', date: '' })
  const [form, setForm] = useState({ leave_type_id: '', start_date: '', end_date: '', reason: '' })

  const load = useCallback(async () => {
    try {
      if (role === 'ceo') {
        const [result, holidayItems] = await Promise.all([
          api('/api/workforce/leave/summary'),
          api('/api/workforce/leave/holidays'),
        ])
        setSummary(result)
        setHolidays(holidayItems)
        return
      }
      if (role === 'team_lead') {
        const [requestResult, teamSummary] = await Promise.all([
          api('/api/workforce/leave/requests'),
          api('/api/workforce/leave/summary'),
        ])
        setRequests(requestResult.items)
        setSummary(teamSummary)
        return
      }

      const tasks = [
        api('/api/workforce/leave/types'),
        api('/api/workforce/leave/requests'),
        api('/api/workforce/leave/holidays'),
      ]
      if (role === 'employee') tasks.push(api('/api/workforce/leave/balances/me'))
      const [leaveTypes, leaveRequests, holidayItems, leaveBalances] = await Promise.all(tasks)
      setTypes(leaveTypes)
      setRequests(leaveRequests.items)
      setHolidays(holidayItems)
      setBalances(leaveBalances || [])
      setForm((current) => ({
        ...current,
        leave_type_id: current.leave_type_id || leaveTypes[0]?.id || '',
      }))
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [role])

  useEffect(() => { load() }, [load])

  const apply = async (event) => {
    event.preventDefault()
    setSubmitting(true)
    try {
      await api('/api/workforce/leave/requests', { method: 'POST', body: form })
      toast.success('Leave request submitted and logged.')
      setForm((current) => ({ ...current, start_date: '', end_date: '', reason: '' }))
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  const decide = async (item, decision) => {
    const comment = decision === 'rejected' ? window.prompt('Reason for rejection:') : ''
    if (decision === 'rejected' && comment === null) return
    try {
      await api(`/api/workforce/leave/requests/${item.id}/decision`, {
        method: 'POST',
        body: { decision, comment: comment || '' },
      })
      toast.success(`Leave request ${decision}.`)
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  const cancel = async (item) => {
    try {
      await api(`/api/workforce/leave/requests/${item.id}/cancel`, { method: 'POST' })
      toast.success('Leave request cancelled.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  const addLeaveType = async (event) => {
    event.preventDefault()
    setSubmitting(true)
    try {
      await api('/api/workforce/leave/types', {
        method: 'POST',
        body: { name: typeName, annual_allowance: Number(annualAllowance), requires_approval: true },
      })
      setTypeName('')
      toast.success('Leave type created.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  const addHoliday = async (event) => {
    event.preventDefault()
    setSubmitting(true)
    try {
      await api('/api/workforce/leave/holidays', { method: 'POST', body: newHoliday })
      setNewHoliday({ name: '', date: '' })
      toast.success('Holiday added to the calendar.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <LoadingView label="Loading leave records" />

  if (role === 'ceo') {
    return (
      <div className="page-view">
        <PageHeader eyebrow="EXECUTIVE INSIGHTS" title="Leave insights" description="Company-level leave trends and upcoming holidays." />
        <section className="stats-grid">
          <StatCard icon={CalendarCheck} label="Pending requests" value={summary?.pending ?? 0} detail="Awaiting operational approval" accent />
          {Object.entries(summary?.by_status || {}).map(([name, count]) => (
            <StatCard key={name} icon={CalendarDays} label={`${name} requests`} value={count} detail={`Current year ${summary.year}`} />
          ))}
        </section>
        <HolidayList holidays={holidays} />
      </div>
    )
  }

  return (
    <div className="page-view">
      <PageHeader
        eyebrow={isManager ? 'PEOPLE OPERATIONS' : 'PERSONAL RECORDS'}
        title={role === 'admin' ? 'Leave management' : role === 'team_lead' ? 'Team leave approvals' : 'My leave'}
        description={role === 'admin' ? 'Review requests and maintain leave categories and holiday dates.' : role === 'team_lead' ? 'Review and decide leave requests for your teams.' : 'Apply for leave, check available balance, and follow request decisions.'}
      />
      {role === 'employee' ? (
        <>
          <section className="stats-grid">
            {balances.length ? balances.map((balance) => (
              <StatCard
                key={balance.leave_type_id}
                icon={CalendarDays}
                label={balance.leave_type}
                value={`${balance.remaining_days} days`}
                detail={`${balance.used_days} used · ${balance.pending_days} pending`}
              />
            )) : <div className="panel leave-empty">No leave balances are set up yet. Contact your administrator.</div>}
          </section>
          <section className="panel leave-form-panel">
            <div className="panel-heading"><div><h2>Request time off</h2><p>Working days exclude weekends and configured holidays.</p></div><CalendarCheck className="lime-icon" size={19} /></div>
            <form className="dialog-form" onSubmit={apply}>
              <div className="form-grid">
                <FormField label="Leave type">
                  <select required value={form.leave_type_id} onChange={(event) => setForm({ ...form, leave_type_id: event.target.value })}>
                    <option value="">Select a leave type</option>
                    {types.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.annual_allowance} days/year)</option>)}
                  </select>
                </FormField>
                <FormField label="Start date"><input required type="date" min={today} value={form.start_date} onChange={(event) => setForm({ ...form, start_date: event.target.value })} /></FormField>
                <FormField label="End date"><input required type="date" min={form.start_date || today} value={form.end_date} onChange={(event) => setForm({ ...form, end_date: event.target.value })} /></FormField>
                <FormField label="Reason"><textarea required minLength={3} maxLength={2000} value={form.reason} onChange={(event) => setForm({ ...form, reason: event.target.value })} /></FormField>
              </div>
              <div className="dialog-actions"><button className="primary-button" type="submit" disabled={submitting || !types.length}>{submitting ? 'Submitting…' : 'Submit request'}</button></div>
            </form>
          </section>
        </>
      ) : role === 'admin' ? (
        <>
          <section className="panel leave-form-panel">
            <div className="panel-heading"><div><h2>Configuration</h2><p>Configure a leave type and company holiday schedule.</p></div><CalendarDays className="lime-icon" size={19} /></div>
            <div className="leave-config-grid">
              <form className="dialog-form" onSubmit={addLeaveType}>
                <strong className="config-title">Add leave type</strong>
                <FormField label="Name"><input required minLength={2} maxLength={100} value={typeName} onChange={(event) => setTypeName(event.target.value)} placeholder="Annual leave" /></FormField>
                <FormField label="Annual allowance (days)"><input required type="number" min="0" max="366" step="0.5" value={annualAllowance} onChange={(event) => setAnnualAllowance(event.target.value)} /></FormField>
                <button className="secondary-button" type="submit" disabled={submitting}>Save leave type</button>
              </form>
              <form className="dialog-form" onSubmit={addHoliday}>
                <strong className="config-title">Add holiday</strong>
                <FormField label="Name"><input required minLength={2} maxLength={120} value={newHoliday.name} onChange={(event) => setNewHoliday({ ...newHoliday, name: event.target.value })} /></FormField>
                <FormField label="Date"><input required type="date" value={newHoliday.date} onChange={(event) => setNewHoliday({ ...newHoliday, date: event.target.value })} /></FormField>
                <button className="secondary-button" type="submit" disabled={submitting}>Save holiday</button>
              </form>
            </div>
          </section>
        </>
      ) : <section className="stats-grid">
        <StatCard icon={CalendarCheck} label="Pending approvals" value={summary?.pending ?? 0} detail="Requests from your managed teams" accent />
        {Object.entries(summary?.by_status || {}).map(([name, count]) => <StatCard key={name} icon={CalendarDays} label={`${name} requests`} value={count} detail="This calendar year" />)}
      </section>}
      <section className="panel table-panel">
        <div className="table-toolbar"><div><strong>{role === 'admin' ? 'Employee requests' : 'My requests'}</strong><small>{requests.length} records</small></div></div>
        <div className="table-scroll">
          <table>
            <thead><tr>{isManager && <th>Employee</th>}<th>Leave type</th><th>Dates</th><th>Days</th><th>Status</th><th>Reason</th>{isManager && <th>Decision</th>}</tr></thead>
            <tbody>
              {requests.length ? requests.map((item) => (
                <tr key={item.id}>
                  {isManager && <td>{item.employee_name}</td>}
                  <td>{item.leave_type}</td>
                  <td>{item.start_date} – {item.end_date}</td>
                  <td>{item.requested_days}</td>
                  <td><span className={`status-pill status-${item.status}`}>{item.status}</span></td>
                  <td className="leave-reason">{item.reason}</td>
                  <td>{isManager && item.status === 'pending' ? <div className="inline-actions"><button className="table-action" type="button" onClick={() => decide(item, 'approved')}>Approve</button><button className="table-action danger-action" type="button" onClick={() => decide(item, 'rejected')}>Reject</button></div> : role === 'employee' && item.status === 'pending' ? <button className="table-action danger-action" type="button" onClick={() => cancel(item)}>Cancel request</button> : null}</td>
                </tr>
              )) : <tr><td className="table-empty" colSpan={isManager ? 7 : 6}>No leave requests yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      {role === 'admin' && <HolidayList holidays={holidays} />}
    </div>
  )
}

function HolidayList({ holidays }) {
  return (
    <section className="panel table-panel">
      <div className="table-toolbar"><div><strong>Holiday calendar</strong><small>Company-wide and department holidays</small></div></div>
      <div className="table-scroll">
        <table>
          <thead><tr><th>Date</th><th>Holiday</th><th>Department</th></tr></thead>
          <tbody>{holidays.length ? holidays.map((holiday) => <tr key={holiday.id}><td>{holiday.date}</td><td>{holiday.name}</td><td>{holiday.department || 'Company-wide'}</td></tr>) : <tr><td className="table-empty" colSpan={3}>No holidays configured.</td></tr>}</tbody>
        </table>
      </div>
    </section>
  )
}

function EmployeeCreateDialog({ onClose, onCreate }) {
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(employeeSchema),
    defaultValues: { name: '', email: '', password: '', role: 'employee', employee_code: '', joining_date: '' },
  })
  const [error, setError] = useState('')
  const submit = async (data) => {
    setError('')
    try {
      await onCreate(data)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <Modal title="Add employee" onClose={onClose}>
      <form className="dialog-form" onSubmit={handleSubmit(submit)} noValidate>
        <p className="dialog-help">Choose Employee or Team Lead access. The new account must enroll MFA at first sign-in.</p>
        <div className="form-grid">
          <FormField label="Full name" error={errors.name?.message}><input {...register('name')} /></FormField>
          <FormField label="Work email" error={errors.email?.message}><input type="email" {...register('email')} /></FormField>
          <FormField label="Access role"><select {...register('role')}><option value="employee">Employee</option><option value="team_lead">Team Lead</option></select></FormField>
          <FormField label="Employee code" error={errors.employee_code?.message}><input {...register('employee_code')} /></FormField>
          <FormField label="Joining date"><input type="date" {...register('joining_date')} /></FormField>
          <FormField label="Temporary password" error={errors.password?.message}><input type="password" autoComplete="new-password" {...register('password')} /></FormField>
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="dialog-actions"><button className="secondary-button" type="button" onClick={onClose}>Cancel</button><button className="primary-button" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Creating…' : 'Create employee'}</button></div>
      </form>
    </Modal>
  )
}

function DeactivateDialog({ employee, onClose, onConfirm }) {
  const [reason, setReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    try {
      await onConfirm(reason)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title="Deactivate employee" onClose={onClose}>
      <form className="dialog-form" onSubmit={submit}>
        <p className="dialog-help">This will immediately revoke {employee.name}’s active sessions. Historical workforce records are retained.</p>
        <FormField label="Reason"><textarea required minLength={8} maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} /></FormField>
        <label className="confirm-check"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span>I confirm deactivation for this employee account.</span></label>
        <div className="dialog-actions"><button className="secondary-button" type="button" onClick={onClose}>Cancel</button><button className="danger-button" type="submit" disabled={!confirmed || reason.trim().length < 8 || busy}>{busy ? 'Deactivating…' : 'Confirm deactivation'}</button></div>
      </form>
    </Modal>
  )
}

function AttendancePage({ role }) {
  const isManager = role === 'admin' || role === 'team_lead'
  const [records, setRecords] = useState([])
  const [loading, setLoading] = useState(true)
  const [selectedDate, setSelectedDate] = useState(() => format(new Date(), 'yyyy-MM-dd'))
  const [correction, setCorrection] = useState(null)
  const [internProfile, setInternProfile] = useState(false)

  const load = useCallback(async () => {
    try {
      if (role === 'employee') {
        const profile = await api('/api/workforce/profile')
        if (!profile.employee) {
          const interns = await api('/api/workforce/interns')
          setInternProfile(interns.length > 0)
          setRecords([])
          return
        }
        setInternProfile(false)
        const result = await api('/api/workforce/attendance/me?page_size=100')
        setRecords(result.items || [])
      } else if (role === 'admin') {
        const result = await api(`/api/workforce/attendance?attendance_date=${selectedDate}&page_size=100`)
        setRecords(result.items || [])
      } else {
        const monthStart = format(startOfMonth(new Date(`${selectedDate}T00:00:00`)), 'yyyy-MM-dd')
        const result = await api(`/api/workforce/attendance/summary?start_date=${monthStart}&end_date=${selectedDate}`)
        setRecords(result)
      }
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [role, selectedDate])

  useEffect(() => { load() }, [load])

  const saveCorrection = async (payload) => {
    await api(`/api/workforce/attendance/${correction.id}`, { method: 'PATCH', body: payload })
    toast.success('Attendance correction saved and audited.')
    setCorrection(null)
    setLoading(true)
    await load()
  }

  return (
    <div className="page-view">
      <PageHeader
          eyebrow={role === 'employee' ? 'PERSONAL RECORDS' : role === 'ceo' ? 'EXECUTIVE INSIGHTS' : 'ATTENDANCE OPERATIONS'}
          title={role === 'employee' ? 'My attendance' : role === 'ceo' ? 'Attendance insights' : role === 'team_lead' ? 'Team attendance' : 'Attendance management'}
          description={role === 'employee' ? internProfile ? 'Attendance tracking is not configured for intern-only profiles.' : 'Your check-in, check-out, and attendance history.' : role === 'team_lead' ? 'Review attendance and request corrections for your teams.' : 'Attendance records and trends from the workforce database.'}
        action={role !== 'employee' ? <label className="date-filter">Date <input type="date" value={selectedDate} onChange={(event) => { setLoading(true); setSelectedDate(event.target.value) }} /></label> : null}
      />
      {role === 'ceo' ? (
        <AttendanceSummary records={records} loading={loading} />
      ) : (
        <section className="panel table-panel">
          <div className="table-toolbar"><div><strong>{role === 'employee' ? 'Attendance history' : `Records for ${format(new Date(`${selectedDate}T00:00:00`), 'MMMM d, yyyy')}`}</strong><small>{records.length} {records.length === 1 ? 'entry' : 'entries'}</small></div></div>
          <div className="table-scroll">
            <table>
              <thead><tr>{isManager && <th>Employee</th>}<th>Date</th><th>Check in</th><th>Check out</th><th>Status</th>{isManager && <th>Correction</th>}</tr></thead>
              <tbody>
                {loading ? <tr><td className="table-empty" colSpan={isManager ? 6 : 4}>Loading attendance…</td></tr> :
                  records.length ? records.map((record) => (
                    <tr key={record.id}>
                      {isManager && <td><div className="person-cell"><span className="table-avatar">{record.employee_name?.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</span><span><strong>{record.employee_name}</strong><small>{record.employee_code}</small></span></div></td>}
                      <td>{format(new Date(`${record.date}T00:00:00`), 'MMM d, yyyy')}</td>
                      <td>{record.check_in ? format(new Date(record.check_in), 'p') : '—'}</td>
                      <td>{record.check_out ? format(new Date(record.check_out), 'p') : '—'}</td>
                      <td><span className={`status-pill status-${record.status}`}>{record.status}</span></td>
                      {isManager && <td><button className="table-action" type="button" onClick={() => setCorrection(record)}>Correct record</button></td>}
                    </tr>
                  )) : <tr><td className="table-empty" colSpan={isManager ? 6 : 4}>{internProfile ? 'Intern-only profiles do not have employee attendance records.' : 'No attendance entries found for this view.'}</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {correction && <AttendanceCorrectionDialog record={correction} onClose={() => setCorrection(null)} onSave={saveCorrection} />}
    </div>
  )
}

function AttendanceSummary({ records, loading }) {
  const chartData = toTrendData(records)
  return (
    <section className="panel chart-panel large-chart">
      <div className="panel-heading"><div><h2>Attendance trend</h2><p>Daily present, late, and absent records</p></div><Activity size={18} className="lime-icon" /></div>
      {loading ? <div className="empty-chart">Loading attendance insights…</div> : chartData.length ? (
        <Suspense fallback={<div className="chart-loading">Loading attendance insights…</div>}>
          <AttendanceTrendChart data={chartData} height={340} fillId="execAttendanceFill" />
        </Suspense>
      ) : <div className="empty-chart"><Activity size={21} /><strong>No attendance records yet</strong><span>Insights appear when real attendance records are recorded.</span></div>}
    </section>
  )
}

function AttendanceCorrectionDialog({ record, onClose, onSave }) {
  const [status, setStatus] = useState(record.status)
  const [checkIn, setCheckIn] = useState(record.check_in ? format(new Date(record.check_in), "yyyy-MM-dd'T'HH:mm") : '')
  const [checkOut, setCheckOut] = useState(record.check_out ? format(new Date(record.check_out), "yyyy-MM-dd'T'HH:mm") : '')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    const payload = { status, reason }
    if (checkIn) payload.check_in = new Date(checkIn).toISOString()
    if (checkOut) payload.check_out = new Date(checkOut).toISOString()
    try {
      await onSave(payload)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title={`Correct ${record.employee_name}’s attendance`} onClose={onClose}>
      <form className="dialog-form" onSubmit={submit}>
        <p className="dialog-help">A reason is required and the correction is written to the audit log.</p>
        <div className="form-grid">
          <FormField label="Status"><select value={status} onChange={(event) => setStatus(event.target.value)}><option value="present">Present</option><option value="late">Late</option><option value="absent">Absent</option></select></FormField>
          <FormField label="Reason"><textarea required minLength={8} value={reason} onChange={(event) => setReason(event.target.value)} /></FormField>
          <FormField label="Check in (optional)"><input type="datetime-local" value={checkIn} onChange={(event) => setCheckIn(event.target.value)} /></FormField>
          <FormField label="Check out (optional)"><input type="datetime-local" value={checkOut} onChange={(event) => setCheckOut(event.target.value)} /></FormField>
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="dialog-actions"><button className="secondary-button" type="button" onClick={onClose}>Cancel</button><button className="primary-button" type="submit" disabled={busy || reason.trim().length < 8}>{busy ? 'Saving…' : 'Save correction'}</button></div>
      </form>
    </Modal>
  )
}

function ProfilePage({ user }) {
  const [profile, setProfile] = useState(null)
  const [intern, setIntern] = useState(null)
  const [loading, setLoading] = useState(true)
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(profileSchema),
    defaultValues: { phone: '', address: '', emergency_contact_name: '', emergency_contact_phone: '' },
  })

  useEffect(() => {
    const loadProfile = async () => {
      try {
        const result = await api('/api/workforce/profile')
        setProfile(result)
        reset({
          phone: result.employee?.phone || '',
          address: result.employee?.address || '',
          emergency_contact_name: result.employee?.emergency_contact_name || '',
          emergency_contact_phone: result.employee?.emergency_contact_phone || '',
        })
        if (!result.employee && result.role === 'employee') {
          const records = await api('/api/workforce/interns')
          setIntern(records[0] || null)
        }
      } catch (error) {
        toast.error(error.message)
      } finally {
        setLoading(false)
      }
    }
    loadProfile()
  }, [reset])

  const save = async (values) => {
    try {
      const result = await api('/api/workforce/profile', { method: 'PATCH', body: values })
      setProfile(result)
      toast.success('Profile updated.')
    } catch (error) {
      toast.error(error.message)
    }
  }

  if (loading) return <LoadingView label="Loading your profile" />
  if (!profile?.employee && intern) {
    return (
      <div className="page-view">
        <PageHeader eyebrow="INTERN PROFILE" title="My profile" description="Your internship record and account identity." />
        <section className="profile-layout">
          <article className="panel profile-summary">
            <span className="profile-avatar">{user.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</span>
            <h2>{profile.name}</h2><p>{profile.email}</p><span className="status-pill status-active">Intern</span>
            <div className="profile-meta"><span>Intern code</span><strong>{intern.intern_code}</strong></div>
            <div className="profile-meta"><span>Department</span><strong>{intern.department || '—'}</strong></div>
            <div className="profile-meta"><span>Mentor</span><strong>{intern.mentor || 'Not assigned'}</strong></div>
            <div className="profile-meta"><span>Duration</span><strong>{intern.start_date} – {intern.end_date}</strong></div>
            <div className="profile-meta"><span>Certificate</span><strong>{intern.certificate_status}</strong></div>
          </article>
          <article className="panel profile-form-panel"><div className="panel-heading"><div><h2>Account details</h2><p>Contact an administrator to correct internship or account details.</p></div><ShieldCheck size={18} className="lime-icon" /></div><div className="focus-row"><span>Account email</span><strong>{profile.email}</strong></div><div className="focus-row"><span>Internship status</span><strong>{intern.status}</strong></div></article>
        </section>
      </div>
    )
  }
  if (!profile?.employee) return <div className="empty-panel">No employee or intern profile is linked to this account.</div>

  return (
    <div className="page-view">
      <PageHeader eyebrow="PERSONAL DETAILS" title="My profile" description="Review your account and update permitted personal fields." />
      <section className="profile-layout">
        <article className="panel profile-summary">
          <span className="profile-avatar">{user.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</span>
          <h2>{profile.name}</h2><p>{profile.email}</p>
          <span className="status-pill status-active">{profile.role}</span>
          <div className="profile-meta"><span>Employee code</span><strong>{profile.employee.employee_code}</strong></div>
          <div className="profile-meta"><span>Department</span><strong>{profile.employee.department || '—'}</strong></div>
          <div className="profile-meta"><span>Designation</span><strong>{profile.employee.designation || '—'}</strong></div>
        </article>
        <article className="panel profile-form-panel">
          <div className="panel-heading"><div><h2>Contact information</h2><p>Update your contact and emergency information.</p></div><UserRound size={18} className="lime-icon" /></div>
          <form className="dialog-form" onSubmit={handleSubmit(save)}>
            <FormField label="Phone number" error={errors.phone?.message}><input {...register('phone')} /></FormField>
            <FormField label="Address" error={errors.address?.message}><textarea rows={4} {...register('address')} /></FormField>
            <FormField label="Emergency contact name" error={errors.emergency_contact_name?.message}><input {...register('emergency_contact_name')} /></FormField>
            <FormField label="Emergency contact phone" error={errors.emergency_contact_phone?.message}><input {...register('emergency_contact_phone')} /></FormField>
            <div className="dialog-actions"><button className="primary-button" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Saving…' : 'Save profile'}</button></div>
          </form>
        </article>
      </section>
      <section className="panel document-panel">
        <div className="panel-heading"><div><h2>My documents</h2><p>Private documents linked to your employee record.</p></div></div>
        <EmployeeDocumentPanel employeeId={profile.employee.id} />
      </section>
    </div>
  )
}

function EmployeeDocumentPanel({ employeeId, canUpload = false }) {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    try {
      setDocuments(await api(`/api/workforce/employees/${employeeId}/documents`))
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [employeeId])

  useEffect(() => { load() }, [load])

  const upload = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    const body = new FormData()
    body.append('upload', file)
    try {
      await api(`/api/workforce/employees/${employeeId}/documents`, { method: 'POST', body })
      toast.success('Document stored privately.')
      setLoading(true)
      await load()
    } catch (error) {
      toast.error(error.message)
    } finally {
      event.target.value = ''
    }
  }

  const download = async (document) => {
    try {
      const blob = await api(`/api/workforce/employees/${employeeId}/documents/${document.id}`)
      const url = URL.createObjectURL(blob)
      const link = documentElementLink(url, document.filename)
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="document-list">
      {canUpload && <label className="table-action file-picker">Upload document<input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,.docx" onChange={upload} /></label>}
      {loading ? <small>Loading documents…</small> : documents.length ? documents.map((document) => <div key={document.id}><button className="file-download" type="button" onClick={() => download(document)}>{document.filename}</button><small>{(document.size_bytes / 1024).toFixed(1)} KB · {format(new Date(document.created_at), 'PP')}</small></div>) : <small>No documents on file.</small>}
    </div>
  )
}

function documentElementLink(url, filename) {
  const link = window.document.createElement('a')
  link.href = url
  link.download = filename
  return link
}

function FormField({ label, error, children }) {
  return <label className="form-field"><span>{label}</span>{children}{error && <small className="form-error">{error}</small>}</label>
}

function Modal({ title, onClose, children }) {
  const reduceMotion = useReducedMotion()
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <motion.section
        className="modal-panel"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        initial={reduceMotion ? false : { opacity: 0, y: 10, scale: 0.99 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: reduceMotion ? 0 : 0.18 }}
      >
        <div className="modal-heading"><h2>{title}</h2><button className="icon-button" type="button" aria-label="Close dialog" onClick={onClose}><X size={18} /></button></div>
        {children}
      </motion.section>
    </div>
  )
}

function InternsPage({ role }) {
  const isAdmin = role === 'admin'
  const canManage = isAdmin || role === 'team_lead'
  const [interns, setInterns] = useState([])
  const [departments, setDepartments] = useState([])
  const [mentors, setMentors] = useState([])
  const [loading, setLoading] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState({
    name: '', email: '', password: '', intern_code: '', start_date: '', end_date: '',
    department_id: '', mentor_id: '', stipend: '',
  })

  const load = useCallback(async () => {
    try {
      const internRows = await api('/api/workforce/interns')
      setInterns(internRows)
      if (canManage) {
        const [departmentRows, firstEmployeePage] = await Promise.all([
          api('/api/workforce/departments'),
          api('/api/workforce/employees?page=1&page_size=100'),
        ])
        const pageCount = Math.ceil(firstEmployeePage.total / firstEmployeePage.page_size)
        const remainingPages = await Promise.all(
          Array.from(
            { length: Math.max(0, pageCount - 1) },
            (_, index) => api(`/api/workforce/employees?page=${index + 2}&page_size=100`),
          ),
        )
        setDepartments(departmentRows)
        setMentors(
          [firstEmployeePage, ...remainingPages]
            .flatMap((page) => page.items)
            .filter((employee) => employee.status === 'active'),
        )
      }
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [canManage])

  useEffect(() => { load() }, [load])

  const createIntern = async (event) => {
    event.preventDefault()
    setLoading(true)
    try {
      const payload = {
        ...form,
        department_id: form.department_id || null,
        mentor_id: form.mentor_id || null,
        stipend: form.stipend ? Number(form.stipend) : null,
      }
      await api('/api/workforce/interns', { method: 'POST', body: payload })
      setFormOpen(false)
      setForm({ name: '', email: '', password: '', intern_code: '', start_date: '', end_date: '', department_id: '', mentor_id: '', stipend: '' })
      toast.success('Intern account created. The intern must enroll an authenticator at first sign-in.')
      await load()
    } catch (error) {
      setLoading(false)
      toast.error(error.message)
    }
  }

  const updateIntern = async (intern, changes) => {
    try {
      await api(`/api/workforce/interns/${intern.id}`, { method: 'PATCH', body: changes })
      toast.success('Intern record updated.')
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  const evaluate = async (intern) => {
    const scoreText = window.prompt('Evaluation score (0-100):')
    if (scoreText === null) return
    const score = Number(scoreText)
    if (!Number.isFinite(score) || score < 0 || score > 100) {
      toast.error('Enter a score from 0 to 100.')
      return
    }
    const feedback = window.prompt('Evaluation feedback:') || ''
    try {
      await api(`/api/workforce/interns/${intern.id}/evaluations`, { method: 'POST', body: { score, feedback } })
      toast.success('Evaluation saved.')
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader
        eyebrow={role === 'employee' ? 'PERSONAL RECORD' : 'INTERNSHIP PROGRAM'}
        title={role === 'employee' ? 'My internship' : role === 'team_lead' ? 'Team interns' : 'Intern management'}
        description={role === 'employee' ? 'Your mentor, internship dates, and certificate progress.' : role === 'team_lead' ? 'Onboard and evaluate interns assigned to your teams.' : 'Track intern status and program outcomes.'}
        action={canManage ? <button className="primary-button" type="button" onClick={() => setFormOpen(true)}><Plus size={16} /> Add intern</button> : null}
      />
      <section className="panel table-panel">
        <div className="table-scroll"><table>
          <thead><tr><th>Intern</th><th>Code</th><th>Department</th><th>Mentor</th><th>Duration</th><th>Status</th><th>Certificate</th>{isAdmin && <th>Stipend</th>}{canManage && <th>Actions</th>}</tr></thead>
          <tbody>{loading ? <tr><td className="table-empty" colSpan={isAdmin ? 9 : canManage ? 8 : 7}>Loading intern records…</td></tr> : interns.length ? interns.map((intern) => (
            <tr key={intern.id}>
              <td><strong>{intern.name}</strong><small className="table-subtext">{intern.email}</small></td>
              <td>{intern.intern_code}</td><td>{intern.department || '—'}</td><td>{intern.mentor || '—'}</td>
              <td>{intern.start_date} – {intern.end_date}</td>
              <td>{canManage ? <select aria-label={`Status for ${intern.name}`} value={intern.status} onChange={(event) => updateIntern(intern, { status: event.target.value })}><option value="active">Active</option><option value="completed">Completed</option><option value="withdrawn">Withdrawn</option></select> : <span className={`status-pill status-${intern.status}`}>{intern.status}</span>}</td>
              <td>{isAdmin ? <select aria-label={`Certificate status for ${intern.name}`} value={intern.certificate_status} onChange={(event) => updateIntern(intern, { certificate_status: event.target.value })}><option value="pending">Pending</option><option value="eligible">Eligible</option><option value="issued">Issued</option><option value="not_eligible">Not eligible</option></select> : intern.certificate_status}</td>
              {isAdmin && <td>{intern.stipend == null ? '—' : Number(intern.stipend).toLocaleString()}</td>}
              {canManage && <td><button className="table-action" type="button" onClick={() => evaluate(intern)}>Evaluate</button></td>}
            </tr>
          )) : <tr><td className="table-empty" colSpan={isAdmin ? 9 : canManage ? 8 : 7}>{role === 'employee' ? 'No internship is linked to your account.' : 'No intern records yet.'}</td></tr>}</tbody>
        </table></div>
      </section>
      {formOpen && <Modal title="Create intern account" onClose={() => setFormOpen(false)}>
        <form className="dialog-form" onSubmit={createIntern}>
          <p className="dialog-help">The intern will enroll MFA at first login. Share the temporary password privately.</p>
          <div className="form-grid">
            <FormField label="Full name"><input required minLength={2} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></FormField>
            <FormField label="Work email"><input required type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></FormField>
            <FormField label="Temporary password"><input required minLength={12} type="password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} /></FormField>
            <FormField label="Intern code"><input required value={form.intern_code} onChange={(event) => setForm({ ...form, intern_code: event.target.value })} /></FormField>
            <FormField label="Start date"><input required type="date" value={form.start_date} onChange={(event) => setForm({ ...form, start_date: event.target.value })} /></FormField>
            <FormField label="End date"><input required type="date" value={form.end_date} onChange={(event) => setForm({ ...form, end_date: event.target.value })} /></FormField>
            {isAdmin && <FormField label="Department (optional)"><select value={form.department_id} onChange={(event) => setForm({ ...form, department_id: event.target.value })}><option value="">No department</option>{departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select></FormField>}
            <FormField label={role === 'team_lead' ? 'Team mentor' : 'Mentor (optional)'}><select required={role === 'team_lead'} value={form.mentor_id} onChange={(event) => setForm({ ...form, mentor_id: event.target.value })}><option value="">Select a mentor</option>{mentors.map((mentor) => <option key={mentor.id} value={mentor.id}>{mentor.name} · {mentor.employee_code}</option>)}</select></FormField>
            {isAdmin && <FormField label="Stipend (private)"><input type="number" min="0" step="0.01" value={form.stipend} onChange={(event) => setForm({ ...form, stipend: event.target.value })} /></FormField>}
          </div>
          <div className="dialog-actions"><button type="button" className="secondary-button" onClick={() => setFormOpen(false)}>Cancel</button><button className="primary-button" type="submit">Create intern</button></div>
        </form>
      </Modal>}
    </div>
  )
}

function MeetingsPage({ role, user }) {
  const [meetings, setMeetings] = useState([])
  const [requests, setRequests] = useState([])
  const [employees, setEmployees] = useState([])
  const [loading, setLoading] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState({ title: '', agenda: '', scheduled_at: '', ends_at: '', link: '', participant_ids: [] })
  const canSchedule = role === 'admin' || role === 'team_lead'

  const load = useCallback(async () => {
    try {
      const meetingRows = await api('/api/workforce/meetings')
      setMeetings(meetingRows)
      if (canSchedule) {
        const [requestRows, employeeRows] = await Promise.all([
          api('/api/workforce/meetings/requests'),
          api('/api/workforce/employees?page_size=100'),
        ])
        setRequests(requestRows)
        setEmployees(employeeRows.items || [])
      }
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [canSchedule])

  useEffect(() => { load() }, [load])

  const submitMeeting = async (event) => {
    event.preventDefault()
    setLoading(true)
    const endpoint = canSchedule ? '/api/workforce/meetings' : '/api/workforce/meetings/requests'
    const payload = {
      ...form,
      scheduled_at: new Date(form.scheduled_at).toISOString(),
      ends_at: form.ends_at ? new Date(form.ends_at).toISOString() : null,
      participant_ids: canSchedule ? form.participant_ids : [],
    }
    try {
      await api(endpoint, { method: 'POST', body: payload })
      setFormOpen(false)
      toast.success(canSchedule ? 'Meeting scheduled.' : 'Meeting request submitted.')
      await load()
    } catch (error) {
      setLoading(false)
      toast.error(error.message)
    }
  }

  const approveRequest = async (meeting) => {
    try {
      await api(`/api/workforce/meetings/requests/${meeting.id}/schedule`, { method: 'POST' })
      toast.success('Meeting request scheduled.')
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  const editNotes = async (meeting) => {
    const body = window.prompt('Meeting notes (published to participants):', meeting.notes || '')
    if (body === null || !body.trim()) return
    try {
      await api(`/api/workforce/meetings/${meeting.id}/notes`, { method: 'PUT', body: { body, publish: true } })
      toast.success('Meeting notes published.')
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  const addActionItem = async (meeting) => {
    const title = window.prompt('Action item title:')
    if (!title?.trim()) return
    const dueDate = window.prompt('Due date (YYYY-MM-DD, optional):') || null
    try {
      await api(`/api/workforce/meetings/${meeting.id}/actions`, {
        method: 'POST',
        body: { title: title.trim(), due_date: dueDate, assigned_to: canSchedule ? null : user.id },
      })
      toast.success('Meeting action item added.')
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  const updateActionStatus = async (meeting, action, nextStatus) => {
    try {
      await api(`/api/workforce/meetings/${meeting.id}/actions/${action.id}`, {
        method: 'PATCH',
        body: { status: nextStatus },
      })
      toast.success('Action item status updated.')
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader eyebrow="COLLABORATION" title="Meetings" description={canSchedule ? role === 'team_lead' ? 'Schedule meetings for your teams and publish minutes.' : 'Schedule meetings and review employee requests.' : 'Meetings you are invited to, and your meeting requests.'} action={<button className="primary-button" type="button" onClick={() => setFormOpen(true)}><Plus size={16} /> {canSchedule ? 'Schedule meeting' : 'Request meeting'}</button>} />
      {canSchedule && requests.length > 0 && <section className="panel table-panel"><div className="panel-heading"><div><h2>Pending requests</h2><p>Approve requests to put them on the calendar.</p></div></div><div className="table-scroll"><table><thead><tr><th>Meeting</th><th>Requested time</th><th>Participants</th><th /></tr></thead><tbody>{requests.map((meeting) => <tr key={meeting.id}><td>{meeting.title}</td><td>{format(new Date(meeting.scheduled_at), 'PPp')}</td><td>{meeting.participants.map((person) => person.name).join(', ')}</td><td><button className="table-action" type="button" onClick={() => approveRequest(meeting)}>Schedule</button></td></tr>)}</tbody></table></div></section>}
      <section className="panel table-panel"><div className="table-scroll"><table>
        <thead><tr><th>Meeting</th><th>Time</th><th>Participants</th><th>Agenda</th><th>Notes</th><th>Action items</th>{role !== 'ceo' && <th>Action</th>}</tr></thead>
        <tbody>{loading ? <tr><td className="table-empty" colSpan={role === 'ceo' ? 6 : 7}>Loading meetings…</td></tr> : meetings.length ? meetings.map((meeting) => <tr key={meeting.id}><td><strong>{meeting.title}</strong>{meeting.link && <small className="table-subtext"><a href={meeting.link} target="_blank" rel="noreferrer">Join meeting</a></small>}</td><td>{format(new Date(meeting.scheduled_at), 'PPp')}</td><td>{meeting.participants.map((person) => person.name).join(', ') || user.name}</td><td>{meeting.agenda || '—'}</td><td>{meeting.notes || 'Not published'}</td><td><div className="meeting-action-list">{meeting.action_items?.map((action) => <label key={action.id}><span>{action.title}{action.due_date ? ` · ${action.due_date}` : ''}</span>{role !== 'ceo' && action.assigned_to === user.id ? <select aria-label={`Status for ${action.title}`} value={action.status} onChange={(event) => updateActionStatus(meeting, action, event.target.value)}><option value="pending">Pending</option><option value="in_progress">In progress</option><option value="completed">Completed</option></select> : <small>{action.status}</small>}</label>)}{!meeting.action_items?.length && <small>No action items</small>}</div></td>{role !== 'ceo' && <td><div className="inline-actions"><button className="table-action" type="button" onClick={() => editNotes(meeting)}>Notes</button><button className="table-action" type="button" onClick={() => addActionItem(meeting)}>Add item</button></div></td>}</tr>) : <tr><td className="table-empty" colSpan={role === 'ceo' ? 6 : 7}>No meetings found.</td></tr>}</tbody>
      </table></div></section>
      {formOpen && <Modal title={canSchedule ? 'Schedule meeting' : 'Request a meeting'} onClose={() => setFormOpen(false)}>
        <form className="dialog-form" onSubmit={submitMeeting}><div className="form-grid">
          <FormField label="Title"><input required minLength={2} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} /></FormField>
          <FormField label="Agenda"><textarea value={form.agenda} onChange={(event) => setForm({ ...form, agenda: event.target.value })} /></FormField>
          <FormField label="Starts"><input required type="datetime-local" value={form.scheduled_at} onChange={(event) => setForm({ ...form, scheduled_at: event.target.value })} /></FormField>
          <FormField label="Ends (optional)"><input type="datetime-local" value={form.ends_at} onChange={(event) => setForm({ ...form, ends_at: event.target.value })} /></FormField>
          {canSchedule && <><FormField label="Join link (optional)"><input type="url" value={form.link} onChange={(event) => setForm({ ...form, link: event.target.value })} /></FormField><FormField label="Participants"><select multiple value={form.participant_ids} onChange={(event) => setForm({ ...form, participant_ids: [...event.target.selectedOptions].map((option) => option.value) })}>{employees.map((employee) => <option key={employee.user_id} value={employee.user_id}>{employee.name}</option>)}</select></FormField></>}
        </div><div className="dialog-actions"><button type="button" className="secondary-button" onClick={() => setFormOpen(false)}>Cancel</button><button className="primary-button" type="submit">{canSchedule ? 'Schedule meeting' : 'Send request'}</button></div></form>
      </Modal>}
    </div>
  )
}

function AnnouncementsPage({ role }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState({ title: '', body: '', category: 'general', priority: 'normal', department_id: '' })
  const canPublish = role === 'admin' || role === 'ceo'

  const load = useCallback(async () => {
    try {
      setItems(await api('/api/workforce/announcements'))
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const publish = async (event) => {
    event.preventDefault()
    try {
      await api('/api/workforce/announcements', { method: 'POST', body: { ...form, department_id: form.department_id || null } })
      setFormOpen(false)
      setForm({ title: '', body: '', category: 'general', priority: 'normal', department_id: '' })
      toast.success('Announcement published to authorized users.')
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  const archive = async (item) => {
    if (!window.confirm(`Archive “${item.title}”?`)) return
    try {
      await api(`/api/workforce/announcements/${item.id}/archive`, { method: 'POST' })
      toast.success('Announcement archived.')
      await load()
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader eyebrow="COMPANY COMMUNICATION" title="Announcements" description="Company-wide and department notices for your access scope." action={canPublish ? <button className="primary-button" type="button" onClick={() => setFormOpen(true)}><Plus size={16} /> Publish notice</button> : null} />
      {loading ? <LoadingView label="Loading announcements" /> : items.length ? <section className="dashboard-grid">{items.map((item) => <article className="panel" key={item.id}><div className="panel-heading"><div><span className="eyebrow">{item.category} · {item.priority}</span><h2>{item.title}</h2></div>{canPublish && <button className="table-action" type="button" onClick={() => archive(item)}>Archive</button>}</div><p>{item.body}</p><small className="table-subtext">Published {format(new Date(item.published_at), 'PPp')}{item.expires_at ? ` · Expires ${format(new Date(item.expires_at), 'PP')}` : ''}</small></article>)}</section> : <div className="empty-panel">No announcements are currently published for your access scope.</div>}
      {formOpen && <Modal title="Publish announcement" onClose={() => setFormOpen(false)}><form className="dialog-form" onSubmit={publish}><div className="form-grid">
        <FormField label="Title"><input required minLength={2} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} /></FormField>
        <FormField label="Category"><input required value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} /></FormField>
        <FormField label="Priority"><select value={form.priority} onChange={(event) => setForm({ ...form, priority: event.target.value })}><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option></select></FormField>
        <FormField label="Department ID (blank for company-wide)"><input value={form.department_id} onChange={(event) => setForm({ ...form, department_id: event.target.value })} /></FormField>
        <FormField label="Message"><textarea required minLength={1} rows={6} value={form.body} onChange={(event) => setForm({ ...form, body: event.target.value })} /></FormField>
      </div><div className="dialog-actions"><button type="button" className="secondary-button" onClick={() => setFormOpen(false)}>Cancel</button><button className="primary-button" type="submit">Publish announcement</button></div></form></Modal>}
    </div>
  )
}

function ReportsPage({ role }) {
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [range, setRange] = useState({ start_date: '', end_date: '' })
  const isPersonal = role === 'employee'

  const load = useCallback(async () => {
    setLoading(true)
    const params = new URLSearchParams()
    if (range.start_date) params.set('start_date', range.start_date)
    if (range.end_date) params.set('end_date', range.end_date)
    try {
      setSummary(await api(`/api/workforce/reports/summary${params.size ? `?${params}` : ''}`))
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [range])

  useEffect(() => { load() }, [load])

  const exportCsv = async (resource) => {
    try {
      const blob = await api(`/api/workforce/reports/export/${resource}`)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `deepvision-${resource}.csv`
      link.click()
      URL.revokeObjectURL(url)
      toast.success(`${resource} report downloaded and logged.`)
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader eyebrow={isPersonal ? 'PERSONAL ANALYTICS' : 'WORKFORCE ANALYTICS'} title="Reports" description={isPersonal ? 'Your own attendance, leave, and task totals.' : 'Database-backed workforce totals and operational insights.'} />
      <section className="panel table-panel"><div className="panel-heading"><div><h2>Report period</h2><p>Choose an optional date range.</p></div></div><div className="form-grid report-filters"><FormField label="From"><input type="date" value={range.start_date} onChange={(event) => setRange({ ...range, start_date: event.target.value })} /></FormField><FormField label="To"><input type="date" value={range.end_date} onChange={(event) => setRange({ ...range, end_date: event.target.value })} /></FormField></div></section>
      {loading ? <LoadingView label="Loading report data" /> : summary && <section className="stats-grid">{Object.entries(summary).filter(([key, value]) => key !== 'scope' && (typeof value !== 'object' || value === null)).map(([key, value]) => <StatCard key={key} icon={FileBarChart} label={key.replaceAll('_', ' ')} value={value ?? '—'} detail={summary.scope === 'personal' ? 'Personal scope' : 'Current database totals'} />)}</section>}
      {summary && <section className="dashboard-grid">{Object.entries(summary).filter(([, value]) => value && typeof value === 'object').map(([key, value]) => <article className="panel" key={key}><div className="panel-heading"><div><h2>{key.replaceAll('_', ' ')}</h2></div></div><pre className="report-json">{JSON.stringify(value, null, 2)}</pre></article>)}</section>}
      {!isPersonal && <section className="panel"><div className="panel-heading"><div><h2>CSV exports</h2><p>Exports are permission checked and audit logged.</p></div></div><div className="header-actions">{['attendance', 'projects', 'tasks', 'leave'].map((resource) => <button key={resource} className="secondary-button" type="button" onClick={() => exportCsv(resource)}>Export {resource}</button>)}</div></section>}
    </div>
  )
}

function NotificationsPage() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    try {
      setItems(await api('/api/workforce/notifications'))
    } catch (error) {
      toast.error(error.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const markRead = async (item) => {
    if (item.read_at) return
    try {
      const result = await api(`/api/workforce/notifications/${item.id}/read`, { method: 'PATCH' })
      setItems((current) => current.map((notification) => notification.id === item.id ? { ...notification, read_at: result.read_at } : notification))
    } catch (error) {
      toast.error(error.message)
    }
  }

  const markAllRead = async () => {
    try {
      await api('/api/workforce/notifications/read-all', { method: 'POST' })
      await load()
      toast.success('All notifications marked as read.')
    } catch (error) {
      toast.error(error.message)
    }
  }

  return (
    <div className="page-view">
      <PageHeader eyebrow="PERSONAL INBOX" title="Notifications" description="Updates addressed to your account." action={<button className="secondary-button" type="button" disabled={!items.some((item) => !item.read_at)} onClick={markAllRead}>Mark all read</button>} />
      {loading ? <LoadingView label="Loading notifications" /> : items.length ? <section className="notification-list">{items.map((item) => <article className={`panel notification-card${item.read_at ? '' : ' notification-unread'}`} key={item.id}><div><span className="eyebrow">{item.kind.replaceAll('_', ' ')}</span><h2>{item.title}</h2><p>{item.body}</p><small>{format(new Date(item.created_at), 'PPp')}</small></div>{!item.read_at && <button className="table-action" type="button" onClick={() => markRead(item)}>Mark read</button>}</article>)}</section> : <div className="empty-panel">You have no notifications.</div>}
    </div>
  )
}

function ProtectedArea({ user, requiredRole, onLogout }) {
  if (!user) return <Navigate to="/login" replace />
  if (user.role !== requiredRole) return <Navigate to={ROLE_HOME[user.role] || '/login'} replace />
  return <AppShell user={user} onLogout={onLogout} />
}

function AppRouter() {
  const [user, setUser] = useState(null)
  const [recoveryCodes, setRecoveryCodes] = useState([])
  const [ready, setReady] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    api('/api/workforce/auth/me')
      .then(setUser)
      .catch((error) => {
        if (error.status !== 401) toast.error(error.message)
        setUser(null)
      })
      .finally(() => setReady(true))
  }, [])

  const authenticated = (nextUser, codes) => {
    setUser(nextUser)
    setRecoveryCodes(codes)
    navigate(codes.length ? '/auth/recovery' : ROLE_HOME[nextUser.role] || '/login', { replace: true })
  }

  const logout = async () => {
    try {
      await api('/api/workforce/auth/logout', { method: 'POST' })
      setUser(null)
      setRecoveryCodes([])
      navigate('/login', { replace: true })
    } catch (error) {
      toast.error(error.message)
    }
  }

  if (!ready) return <LoadingView />

  return (
    <>
      <Toaster theme="dark" position="top-right" richColors />
      <Routes>
        <Route path="/login" element={user ? <Navigate to={ROLE_HOME[user.role] || '/login'} replace /> : <AuthFlow onAuthenticated={authenticated} />} />
        <Route path="/reset-password" element={<PasswordResetPage />} />
        <Route path="/auth/recovery" element={user && recoveryCodes.length ? <RecoveryCodesPage codes={recoveryCodes} onContinue={() => { setRecoveryCodes([]); navigate(ROLE_HOME[user.role], { replace: true }) }} /> : <Navigate to={user ? ROLE_HOME[user.role] : '/login'} replace />} />
        <Route path="/employee" element={<ProtectedArea user={user} requiredRole="employee" onLogout={logout} />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage user={user} />} />
          <Route path="attendance" element={<AttendancePage role="employee" />} />
          <Route path="leave" element={<LeavePage role="employee" />} />
          <Route path="projects" element={<ProjectsPage role="employee" />} />
          <Route path="tasks" element={<TasksPage role="employee" />} />
          <Route path="interns" element={<InternsPage role="employee" />} />
          <Route path="meetings" element={<MeetingsPage role="employee" user={user} />} />
          <Route path="announcements" element={<AnnouncementsPage role="employee" />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="directory" element={<EmployeesPage role="employee" />} />
          <Route path="profile" element={<ProfilePage user={user} />} />
        </Route>
        <Route path="/team-lead" element={<ProtectedArea user={user} requiredRole="team_lead" onLogout={logout} />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage user={user} />} />
          <Route path="employees" element={<EmployeesPage role="team_lead" />} />
          <Route path="attendance" element={<AttendancePage role="team_lead" />} />
          <Route path="leave" element={<LeavePage role="team_lead" />} />
          <Route path="projects" element={<ProjectsPage role="team_lead" />} />
          <Route path="tasks" element={<TasksPage role="team_lead" />} />
          <Route path="interns" element={<InternsPage role="team_lead" />} />
          <Route path="meetings" element={<MeetingsPage role="team_lead" user={user} />} />
          <Route path="reports" element={<ReportsPage role="team_lead" />} />
          <Route path="notifications" element={<NotificationsPage />} />
        </Route>
        <Route path="/admin" element={<ProtectedArea user={user} requiredRole="admin" onLogout={logout} />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage user={user} />} />
          <Route path="employees" element={<EmployeesPage role="admin" />} />
          <Route path="attendance" element={<AttendancePage role="admin" />} />
          <Route path="leave" element={<LeavePage role="admin" />} />
          <Route path="projects" element={<ProjectsPage role="admin" />} />
          <Route path="tasks" element={<TasksPage role="admin" />} />
          <Route path="interns" element={<InternsPage role="admin" />} />
          <Route path="meetings" element={<MeetingsPage role="admin" user={user} />} />
          <Route path="announcements" element={<AnnouncementsPage role="admin" />} />
          <Route path="reports" element={<ReportsPage role="admin" />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="audit-logs" element={<AuditLogsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="roles" element={<RolesPage />} />
        </Route>
        <Route path="/ceo" element={<ProtectedArea user={user} requiredRole="ceo" onLogout={logout} />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage user={user} />} />
          <Route path="employees" element={<EmployeesPage role="ceo" />} />
          <Route path="attendance" element={<AttendancePage role="ceo" />} />
          <Route path="leave" element={<LeavePage role="ceo" />} />
          <Route path="projects" element={<ProjectsPage role="ceo" />} />
          <Route path="interns" element={<InternsPage role="ceo" />} />
          <Route path="meetings" element={<MeetingsPage role="ceo" user={user} />} />
          <Route path="announcements" element={<AnnouncementsPage role="ceo" />} />
          <Route path="reports" element={<ReportsPage role="ceo" />} />
          <Route path="notifications" element={<NotificationsPage />} />
        </Route>
        <Route path="/" element={<Navigate to={user ? ROLE_HOME[user.role] : '/login'} replace />} />
        <Route path="*" element={<Navigate to={user ? ROLE_HOME[user.role] : '/login'} replace />} />
      </Routes>
    </>
  )
}

export default function WorkforceApp() {
  return <BrowserRouter><AppRouter /></BrowserRouter>
}
