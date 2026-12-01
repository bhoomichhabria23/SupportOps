import { useState } from 'react'
import { ArrowLeft, ArrowRight, Eye, EyeOff, Headset, KeyRound, ShieldCheck } from 'lucide-react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import api from '../services/api'
import './AuthPage.css'

function getErrorMessage(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail

  if (Array.isArray(detail)) {
    const messages = detail
      .map((issue) => {
        if (typeof issue.msg !== 'string') return ''
        const field = Array.isArray(issue.loc)
          ? issue.loc.filter((part) => part !== 'body').join('.')
          : ''
        return field ? `${field}: ${issue.msg}` : issue.msg
      })
      .filter(Boolean)
    if (messages.length) return messages.join(' ')
  }

  if (error.request && !error.response) {
    return 'Could not reach the SupportOps API. Check that the backend is running and try again.'
  }

  if (error.response) {
    return `Sign-in failed (HTTP ${error.response.status}). The API returned an unexpected response.`
  }

  return 'Your request could not be completed. Check the SupportOps API and try again.'
}

function getNextPath(search) {
  const params = new URLSearchParams(search)
  const next = params.get('next') || ''
  return next.startsWith('/dashboard') || next.startsWith('/tickets') || next.startsWith('/admin') || next.startsWith('/customer')
    ? next
    : '/dashboard'
}

function AuthPage({ mode }) {
  const isRegister = mode === 'register'
  const isForgot = mode === 'forgot'
  const isReset = mode === 'reset'
  const isChangePassword = mode === 'change-password'
  const location = useLocation()
  const navigate = useNavigate()
  const { status, user, signIn, signUp, refresh } = useAuth()
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [isPasswordVisible, setIsPasswordVisible] = useState(false)
  const requestedRole = new URLSearchParams(location.search).get('role')
  const [role, setRole] = useState(
    !isRegister && ['agent', 'admin'].includes(requestedRole)
      ? requestedRole
      : 'customer',
  )
  const [errorMessage, setErrorMessage] = useState('')
  const [confirmationMessage, setConfirmationMessage] = useState(location.state?.message || '')
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (status === 'authenticated' && !isChangePassword) {
    return <Navigate replace to={user?.role === 'admin'
      ? getNextPath(location.search).startsWith('/admin') ? getNextPath(location.search) : '/admin'
      : user?.role === 'agent'
        ? getNextPath(location.search)
        : getNextPath(location.search).startsWith('/customer') ? getNextPath(location.search) : '/customer'} />
  }
  if (isChangePassword && status === 'unauthenticated') {
    return <Navigate replace to="/login" />
  }

  async function submit(event) {
    event.preventDefault()
    setErrorMessage('')
    setConfirmationMessage('')
    setIsSubmitting(true)
    try {
        if (isForgot) {
          const response = await api.post('/auth/password/reset-request', { email: email.trim() })
          setConfirmationMessage(response.data.message)
          return
        }
        if (isReset) {
          if (!new URLSearchParams(location.search).get('token')) {
            setErrorMessage('This password reset link is invalid or expired.')
            return
          }
          if (password !== confirmPassword) {
            setErrorMessage('The new passwords do not match.')
            return
          }
          await api.post('/auth/password/reset', {
            token: new URLSearchParams(location.search).get('token'),
            new_password: password,
          })
          navigate('/login', { replace: true, state: { message: 'Your password has been reset. Sign in with your new password.' } })
          return
        }
        if (isChangePassword) {
          if (password !== confirmPassword) {
            setErrorMessage('The new passwords do not match.')
            return
          }
          await api.post('/auth/password/change', {
            current_password: currentPassword,
            new_password: password,
          })
          const updatedUser = await refresh()
          navigate(updatedUser?.role === 'admin'
            ? '/admin'
            : updatedUser?.role === 'agent'
              ? '/dashboard'
              : '/customer', { replace: true })
          return
        }
      const account = isRegister
        ? await signUp({
            full_name: fullName.trim(),
            email: email.trim(),
            password,
              role: 'customer',
          })
        : await signIn({ email: email.trim(), password, role })
        if (account.must_change_password) {
          navigate('/change-password', { replace: true })
          return
        }
      navigate(account.role === 'admin'
        ? '/admin'
        : account.role === 'agent'
          ? getNextPath(location.search)
          : getNextPath(location.search).startsWith('/customer') ? getNextPath(location.search) : '/customer', { replace: true })
    } catch (error) {
      setErrorMessage(getErrorMessage(error))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="auth-page">
      <section aria-label={isRegister ? 'Create a SupportOps account' : 'Sign in to SupportOps'} className="auth-card">
        <div className="auth-card-main">
          <Link aria-label="Back to SupportOps home" className="auth-back-link" to="/">
            <ArrowLeft aria-hidden="true" size={16} /> Back to SupportOps
          </Link>

          <Link aria-label="SupportOps home" className="auth-brand" to="/">
            <span className="auth-brand-mark"><Headset aria-hidden="true" size={20} /></span>
            <span>Support<span>Ops</span></span>
          </Link>

          <div className="auth-heading">
            <span className="auth-eyebrow">{isRegister ? 'START WITH THE RIGHT ACCESS' : 'WELCOME BACK'}</span>
            <h1>
              {isRegister ? 'Create your account'
                : isForgot ? 'Reset your password'
                  : isReset ? 'Choose a new password'
                    : isChangePassword ? 'Update your password'
                      : 'Good to see you.'}
            </h1>
            <p>
              {isRegister
                ? 'Create a customer account. Support agents are added by an administrator.'
                : isForgot
                  ? 'Enter your account email and we’ll send a secure reset link if it matches an active account.'
                  : isReset
                    ? 'Choose a strong password with at least 10 characters.'
                    : isChangePassword
                      ? 'Set a new password to continue to your workspace.'
                      : 'Sign in with the account type you selected when you registered.'}
            </p>
          </div>

          <form className="auth-form" onSubmit={submit}>
            {isRegister && (
              <label>
                <span>Full name</span>
                <input
                  autoComplete="name"
                  maxLength={100}
                  minLength={2}
                  onChange={(event) => setFullName(event.target.value)}
                  required
                  value={fullName}
                />
              </label>
            )}

            {!isReset && !isChangePassword && <label>
              <span>Email address</span>
              <input
                autoComplete="email"
                maxLength={254}
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
            </label>}

            {isChangePassword && <label>
              <span>Current password</span>
              <input
                autoComplete="current-password"
                onChange={(event) => setCurrentPassword(event.target.value)}
                required
                type="password"
                value={currentPassword}
              />
            </label>}

            {!isForgot && <label>
              <span>{isChangePassword || isReset ? 'New password' : 'Password'}</span>
              <div className="auth-password-wrap">
                <input
                  autoComplete={isRegister || isReset || isChangePassword ? 'new-password' : 'current-password'}
                  id="auth-password"
                  maxLength={128}
                  minLength={isRegister || isReset || isChangePassword ? 10 : 1}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type={isPasswordVisible ? 'text' : 'password'}
                  value={password}
                />
                <button
                  aria-controls="auth-password"
                  aria-label={isPasswordVisible ? 'Hide password' : 'Show password'}
                  aria-pressed={isPasswordVisible}
                  className="auth-password-toggle"
                  onClick={() => setIsPasswordVisible((visible) => !visible)}
                  type="button"
                >
                  {isPasswordVisible
                    ? <EyeOff aria-hidden="true" size={17} />
                    : <Eye aria-hidden="true" size={17} />}
                </button>
              </div>
              {(isRegister || isReset || isChangePassword) && <small>Use at least 10 characters.</small>}
            </label>}

            {(isReset || isChangePassword) && <label>
              <span>Confirm new password</span>
              <input
                autoComplete="new-password"
                maxLength={128}
                minLength={10}
                onChange={(event) => setConfirmPassword(event.target.value)}
                required
                type="password"
                value={confirmPassword}
              />
            </label>}

            {!isRegister && !isForgot && !isReset && !isChangePassword && <label>
              <span>Account type</span>
              <select onChange={(event) => setRole(event.target.value)} value={role}>
                <option value="customer">Customer</option>
                <option value="agent">Support agent</option>
                {!isRegister && <option value="admin">Administrator</option>}
              </select>
            </label>}


            {errorMessage && (
              <p aria-live="assertive" className="auth-error">
                {errorMessage}
              </p>
            )}
            {confirmationMessage && <p aria-live="polite" className="auth-confirmation">{confirmationMessage}</p>}

            {!isRegister && !isForgot && !isReset && !isChangePassword && (
              <Link className="auth-forgot-link" to="/forgot-password">Forgot password?</Link>
            )}

            <button className="auth-submit" disabled={isSubmitting} type="submit">
              {isSubmitting
                ? 'Please wait…'
                : isRegister
                  ? 'Create account'
                  : isForgot
                    ? 'Send reset link'
                    : isReset
                      ? 'Reset password'
                      : isChangePassword
                        ? 'Update password'
                        : 'Sign in'}
              {!isSubmitting && <ArrowRight aria-hidden="true" size={17} />}
            </button>
          </form>

          {!isChangePassword && <p className="auth-switch">
            {isRegister ? 'Already have an account?' : isForgot || isReset ? 'Remembered your password?' : 'New to SupportOps?'}{' '}
            <Link to={isRegister || isForgot || isReset ? '/login' : '/register'}>
              {isRegister || isForgot || isReset ? 'Sign in' : 'Create an account'}
              <ArrowRight aria-hidden="true" size={14} />
            </Link>
          </p>}

          <p className="auth-privacy">
            <KeyRound aria-hidden="true" size={14} />
            Passwords are securely hashed. Your session is stored in a protected cookie.
          </p>
        </div>

        <aside aria-label="SupportOps access information" className="auth-card-aside">
          <div className="auth-aside-glow" />
          <span className="auth-aside-icon"><ShieldCheck aria-hidden="true" size={24} /></span>
          <span className="auth-aside-kicker">THE SUPPORT WORKSPACE</span>
          <h2>One team.<br />A clearer way forward.</h2>
          <p>
            Support agents get a focused workspace for ticket ownership, customer conversations,
            and service health.
          </p>
          <div className="auth-aside-note">
            <span />
            <span>Agent access is invitation-only</span>
          </div>
        </aside>
      </section>
    </main>
  )
}

export default AuthPage
