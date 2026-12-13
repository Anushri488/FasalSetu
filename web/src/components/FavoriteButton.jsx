import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useApp } from '../lib/app'

// Tiny shared store so every star on the page reflects the same favourites.
let favs = null // Map mandiId -> favoriteId
let loading = null
const listeners = new Set()
const emit = () => listeners.forEach((l) => l(new Map(favs)))

async function loadFavs() {
  loading ??= api('/me/favorites/')
    .then((list) => {
      favs = new Map(list.map((f) => [f.mandi, f.id]))
      emit()
    })
    .finally(() => (loading = null))
  return loading
}

export function resetFavorites() {
  favs = null
}

export default function FavoriteButton({ mandiId }) {
  const { user, t } = useApp()
  const [map, setMap] = useState(favs || new Map())

  useEffect(() => {
    if (!user) return
    listeners.add(setMap)
    if (!favs) loadFavs().catch(() => {})
    else setMap(new Map(favs))
    return () => listeners.delete(setMap)
  }, [user])

  if (!user) return null
  const favId = map.get(mandiId)
  const toggle = async () => {
    if (favId) {
      await api(`/me/favorites/${favId}/`, { method: 'DELETE' })
      favs.delete(mandiId)
    } else {
      const f = await api('/me/favorites/', { method: 'POST', body: { mandi: mandiId } })
      favs.set(mandiId, f.id)
    }
    emit()
  }
  return (
    <button
      onClick={toggle}
      className="text-xl leading-none"
      title={favId ? t('removeFavorite') : t('addFavorite')}
      aria-label={favId ? t('removeFavorite') : t('addFavorite')}
      aria-pressed={!!favId}
    >
      {favId ? '★' : '☆'}
    </button>
  )
}
