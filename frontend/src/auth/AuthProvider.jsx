import { useCallback, useEffect, useMemo, useState } from 'react'
import { AuthContext } from './AuthContext'
import api from '../services/api'

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  return typeof detail === 'string'
    ? detail
    : 'Authentication is unavailable. Check the SupportOps API and database connection.'
}

export function AuthProvider({ children }) {
  const [auth, setAuth] = useState({ status: 'loading', user: null, error: '' })

  const refresh = useCallback(async () => {
    try {
      const response = await api.get('/auth/me')
      setAuth({ status: 'authenticated', user: response.data.user, error: '' })
      return response.data.user
    } catch (error) {
      if (error.response?.status === 401) {
        setAuth({ status: 'unauthenticated', user: null, error: '' })
        return null
      }
      setAuth({ status: 'error', user: null, error: getErrorMessage(error) })
      return null
    }
  }, [])

  useEffect(() => {
    let active = true
    api
      .get('/auth/me')
      .then((response) => {
        if (active) {
          setAuth({ status: 'authenticated', user: response.data.user, error: '' })
        }
      })
      .catch((error) => {
        if (!active) return
        if (error.response?.status === 401) {
          setAuth({ status: 'unauthenticated', user: null, error: '' })
        } else {
          setAuth({ status: 'error', user: null, error: getErrorMessage(error) })
        }
      })
    return () => {
      active = false
    }
  }, [])

  const signIn = useCallback(async (credentials) => {
    const response = await api.post('/auth/login', credentials)
    setAuth({ status: 'authenticated', user: response.data.user, error: '' })
    return response.data.user
  }, [])

  const signUp = useCallback(async (details) => {
    const response = await api.post('/auth/register', details)
    setAuth({ status: 'authenticated', user: response.data.user, error: '' })
    return response.data.user
  }, [])

  const signOut = useCallback(async () => {
    await api.post('/auth/logout')
    setAuth({ status: 'unauthenticated', user: null, error: '' })
  }, [])

  const value = useMemo(
    () => ({ ...auth, refresh, signIn, signUp, signOut }),
    [auth, refresh, signIn, signOut, signUp],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
