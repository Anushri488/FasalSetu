import { lazy, Suspense } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import { AppProvider } from './lib/app'
import Explorer from './pages/Explorer'

// Heavier pages (maps, charts) load on demand to keep the first load small
// on slow connections.
const Nearby = lazy(() => import('./pages/Nearby'))
const Profit = lazy(() => import('./pages/Profit'))
const Trends = lazy(() => import('./pages/Trends'))
const Forecast = lazy(() => import('./pages/Forecast'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Alerts = lazy(() => import('./pages/Alerts'))
const Login = lazy(() => import('./pages/Auth').then((m) => ({ default: m.Login })))
const Register = lazy(() => import('./pages/Auth').then((m) => ({ default: m.Register })))
const Profile = lazy(() => import('./pages/Auth').then((m) => ({ default: m.Profile })))

function NotFound() {
  return <p className="py-10 text-center text-stone-500">404</p>
}

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Suspense fallback={<Spinner />}>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<Explorer />} />
              <Route path="nearby" element={<Nearby />} />
              <Route path="profit" element={<Profit />} />
              <Route path="trends" element={<Trends />} />
              <Route path="forecast" element={<Forecast />} />
              <Route path="dashboard" element={<Dashboard />} />
              <Route path="alerts" element={<Alerts />} />
              <Route path="login" element={<Login />} />
              <Route path="register" element={<Register />} />
              <Route path="profile" element={<Profile />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AppProvider>
  )
}
