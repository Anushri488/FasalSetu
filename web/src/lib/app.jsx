/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, tokens } from './api'
import { STRINGS } from './strings'

const AppContext = createContext(null)
const LANG_KEY = 'fs_lang'
const PLACE_KEY = 'fs_place'

export function AppProvider({ children }) {
  const [lang, setLangState] = useState(() => localStorage.getItem(LANG_KEY) || 'hi')
  const [user, setUser] = useState(null)
  const [authReady, setAuthReady] = useState(false)
  const [place, setPlaceState] = useState(() => JSON.parse(localStorage.getItem(PLACE_KEY) || 'null'))

  const setLang = useCallback(
    (l) => {
      setLangState(l)
      localStorage.setItem(LANG_KEY, l)
      document.documentElement.lang = l
      if (user && user.language !== l) api('/auth/me/', { method: 'PATCH', body: { language: l } }).catch(() => {})
    },
    [user],
  )

  const setPlace = useCallback((p) => {
    setPlaceState(p)
    if (p) localStorage.setItem(PLACE_KEY, JSON.stringify(p))
    else localStorage.removeItem(PLACE_KEY)
  }, [])

  const loadMe = useCallback(async () => {
    if (!tokens.get()) {
      setUser(null)
      setAuthReady(true)
      return null
    }
    try {
      const me = await api('/auth/me/')
      setUser(me)
      if (me.latitude && !localStorage.getItem(PLACE_KEY)) {
        setPlace({ lat: me.latitude, lon: me.longitude, name: me.village || 'Home' })
      }
      return me
    } catch {
      setUser(null)
      return null
    } finally {
      setAuthReady(true)
    }
  }, [setPlace])

  useEffect(() => {
    loadMe()
    const onLogout = () => setUser(null)
    window.addEventListener('fs:logout', onLogout)
    return () => window.removeEventListener('fs:logout', onLogout)
  }, [loadMe])

  const login = useCallback(
    async (phone, password) => {
      const t = await api('/auth/token/', { method: 'POST', body: { phone, password }, auth: false })
      tokens.set(t)
      const me = await loadMe()
      if (me?.language) setLangState(me.language)
      return me
    },
    [loadMe],
  )

  const register = useCallback(async (data) => {
    const r = await api('/auth/register/', { method: 'POST', body: data, auth: false })
    tokens.set({ access: r.access, refresh: r.refresh })
    setUser(r.user)
    return r.user
  }, [])

  const logout = useCallback(() => {
    tokens.clear()
    setUser(null)
  }, [])

  const t = useCallback((key) => STRINGS[lang]?.[key] ?? STRINGS.en[key] ?? key, [lang])

  const value = useMemo(
    () => ({ lang, setLang, t, user, setUser, authReady, login, register, logout, loadMe, place, setPlace }),
    [lang, setLang, t, user, authReady, login, register, logout, loadMe, place, setPlace],
  )
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export const useApp = () => useContext(AppContext)

/** Run an async loader and track {data, error, loading}; re-runs when deps change. */
export function useAsync(fn, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const [nonce, setNonce] = useState(0)
  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, loading: true, error: null }))
    Promise.resolve()
      .then(fn)
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((error) => alive && setState({ data: null, error, loading: false }))
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce])
  return { ...state, reload: () => setNonce((n) => n + 1) }
}

/** Persist a piece of UI state (e.g. selected crop) across visits. */
export function usePersistent(key, initial) {
  const [v, setV] = useState(() => {
    const s = localStorage.getItem('fs_pref:' + key)
    return s !== null ? JSON.parse(s) : initial
  })
  useEffect(() => {
    localStorage.setItem('fs_pref:' + key, JSON.stringify(v))
  }, [key, v])
  return [v, setV]
}
