import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { resetFavorites } from '../components/FavoriteButton'
import PlacePicker from '../components/PlacePicker'
import { DistrictSelect, StateSelect } from '../components/Selectors'
import { ErrorBox } from '../components/ui'
import { api } from '../lib/api'
import { useApp } from '../lib/app'

function AuthCard({ title, children }) {
  return (
    <div className="mx-auto max-w-md">
      <div className="card space-y-4">
        <h1 className="text-2xl font-bold text-brand-900">{title}</h1>
        {children}
      </div>
    </div>
  )
}

export function Login() {
  const { t, login } = useApp()
  const [params] = useSearchParams()
  const nav = useNavigate()
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      resetFavorites()
      await login(phone.trim(), password)
      nav(params.get('next') || '/dashboard')
    } catch (e2) {
      setErr(e2.status === 401 ? new Error('Wrong mobile number or password / गलत नंबर या पासवर्ड') : e2)
    } finally {
      setBusy(false)
    }
  }
  return (
    <AuthCard title={t('login')}>
      <p className="text-sm text-stone-600">{t('loginToUse')}</p>
      <form className="space-y-3" onSubmit={submit}>
        <div>
          <label className="label" htmlFor="phone">
            {t('phone')}
          </label>
          <input id="phone" className="input" inputMode="numeric" autoComplete="tel" maxLength={10} pattern="[6-9][0-9]{9}" required value={phone} onChange={(e) => setPhone(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="pw">
            {t('password')}
          </label>
          <input id="pw" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <ErrorBox error={err} />
        <button className="btn-primary w-full" disabled={busy}>
          {t('login')}
        </button>
      </form>
      <p className="text-sm">
        {t('noAccount')}{' '}
        <Link className="font-semibold text-brand-700" to="/register">
          {t('register')}
        </Link>
      </p>
    </AuthCard>
  )
}

export function Register() {
  const { t, lang, register, place } = useApp()
  const nav = useNavigate()
  const [f, setF] = useState({ name: '', phone: '', password: '', language: lang, village: '' })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      await register({ ...f, latitude: place?.lat ?? null, longitude: place?.lon ?? null })
      nav('/profile')
    } catch (e2) {
      setErr(e2)
    } finally {
      setBusy(false)
    }
  }
  const field = (k, label, props = {}) => (
    <div>
      <label className="label" htmlFor={k}>
        {label}
      </label>
      <input id={k} className="input" required value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} {...props} />
    </div>
  )
  return (
    <AuthCard title={t('register')}>
      <form className="space-y-3" onSubmit={submit}>
        {field('name', t('name'), { autoComplete: 'name' })}
        {field('phone', t('phone'), { inputMode: 'numeric', maxLength: 10, pattern: '[6-9][0-9]{9}', autoComplete: 'tel' })}
        {field('password', t('password'), { type: 'password', minLength: 6, autoComplete: 'new-password' })}
        {field('village', t('village'), { required: false })}
        <div>
          <label className="label" htmlFor="lang">
            {t('language')}
          </label>
          <select id="lang" className="input" value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })}>
            <option value="hi">हिन्दी</option>
            <option value="en">English</option>
          </select>
        </div>
        <ErrorBox error={err} />
        <button className="btn-primary w-full" disabled={busy}>
          {t('register')}
        </button>
      </form>
      <p className="text-sm">
        {t('haveAccount')}{' '}
        <Link className="font-semibold text-brand-700" to="/login">
          {t('login')}
        </Link>
      </p>
    </AuthCard>
  )
}

export function Profile() {
  const { t, user, setUser, authReady, place, setLang } = useApp()
  const [f, setF] = useState(null)
  const [state, setState] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState(null)

  useEffect(() => {
    if (user && !f) {
      setF({ name: user.name, village: user.village, language: user.language, home_district: user.home_district })
      setState(user.home_state_id)
    }
  }, [user, f])

  if (authReady && !user) return <Navigate to="/login?next=/profile" replace />
  if (!f) return null

  const save = async (e) => {
    e.preventDefault()
    setErr(null)
    try {
      const body = { ...f, ...(place ? { latitude: place.lat, longitude: place.lon } : {}) }
      const me = await api('/auth/me/', { method: 'PATCH', body })
      setUser(me)
      setLang(me.language)
      setMsg('✓ ' + t('saved'))
    } catch (e2) {
      setErr(e2)
    }
  }

  return (
    <AuthCard title={t('profile')}>
      <form className="space-y-3" onSubmit={save}>
        <div>
          <label className="label" htmlFor="pname">
            {t('name')}
          </label>
          <input id="pname" className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        </div>
        <div>
          <label className="label" htmlFor="pvillage">
            {t('village')}
          </label>
          <input id="pvillage" className="input" value={f.village} onChange={(e) => setF({ ...f, village: e.target.value })} />
        </div>
        <StateSelect value={state} onChange={setState} allowAll={false} id="pstate" />
        <DistrictSelect state={state} value={f.home_district} onChange={(home_district) => setF({ ...f, home_district })} id="pdistrict" />
        <PlacePicker />
        <div>
          <label className="label" htmlFor="plang">
            {t('language')}
          </label>
          <select id="plang" className="input" value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })}>
            <option value="hi">हिन्दी</option>
            <option value="en">English</option>
          </select>
        </div>
        <p className="text-xs text-stone-500">
          {t('phone')}: {user.phone}
        </p>
        <ErrorBox error={err} />
        <button className="btn-primary w-full">{t('save')}</button>
        {msg && <p className="text-center text-brand-700">{msg}</p>}
      </form>
    </AuthCard>
  )
}
