import { Link, NavLink, Outlet } from 'react-router-dom'
import { useApp } from '../lib/app'

const NAV = [
  ['/', 'nav_prices', '💰'],
  ['/nearby', 'nav_nearby', '📍'],
  ['/profit', 'nav_profit', '🧮'],
  ['/trends', 'nav_trends', '📈'],
  ['/forecast', 'nav_forecast', '🔮'],
  ['/dashboard', 'nav_dashboard', '👤'],
]
const MOBILE_NAV = NAV.filter(([p]) => p !== '/forecast')

export default function Layout() {
  const { t, lang, setLang, user, logout } = useApp()
  return (
    <div className="flex min-h-screen flex-col pb-20 md:pb-0">
      <header className="sticky top-0 z-[1100] bg-brand-800 text-white shadow">
        <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3">
          <Link to="/" className="flex items-center gap-2 text-xl font-bold">
            <img src="/favicon.svg" alt="" className="h-8 w-8" />
            {t('appName')}
          </Link>
          <nav className="ml-4 hidden gap-1 md:flex" aria-label="Main">
            {NAV.map(([to, key]) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-sm font-medium ${isActive ? 'bg-white/20' : 'hover:bg-white/10'}`
                }
              >
                {t(key)}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <button
              onClick={() => setLang(lang === 'hi' ? 'en' : 'hi')}
              className="rounded-lg bg-white/15 px-3 py-1.5 text-sm font-semibold hover:bg-white/25"
              aria-label="Change language"
            >
              {lang === 'hi' ? 'English' : 'हिन्दी'}
            </button>
            {user ? (
              <>
                <Link to="/profile" className="hidden rounded-lg px-2 py-1.5 text-sm hover:bg-white/10 sm:block">
                  {user.name}
                </Link>
                <button onClick={logout} className="rounded-lg px-2 py-1.5 text-sm hover:bg-white/10">
                  {t('logout')}
                </button>
              </>
            ) : (
              <Link to="/login" className="rounded-lg bg-harvest px-3 py-1.5 text-sm font-semibold text-stone-900">
                {t('login')}
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Outlet />
      </main>

      <footer className="hidden border-t border-stone-200 py-6 text-center text-xs text-stone-500 md:block">
        Data: AGMARKNET / data.gov.in (Govt. of India, OGD licence) · Maps © OpenStreetMap contributors · Routing: OSRM
      </footer>

      <nav
        className="fixed inset-x-0 bottom-0 z-[1100] grid grid-cols-5 border-t border-stone-200 bg-white md:hidden"
        aria-label="Bottom"
      >
        {MOBILE_NAV.map(([to, key, icon]) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) =>
              `flex flex-col items-center gap-0.5 py-2 text-[11px] leading-tight font-medium ${isActive ? 'text-brand-700' : 'text-stone-500'}`
            }
          >
            <span className="text-xl" aria-hidden>
              {icon}
            </span>
            <span className="text-center">{t(key)}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
