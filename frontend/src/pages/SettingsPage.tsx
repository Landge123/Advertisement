import { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  CircleUserRound,
  KeyRound,
  LogOut,
  Mail,
  RefreshCw,
  ShieldCheck,
  UserRound,
} from 'lucide-react'

import {
  getApiError,
  getCurrentUser,
  type AuthUser,
} from '../lib/api'

interface SettingsPageProps {
  user: AuthUser | null
  onSignOut: () => void
}

export default function SettingsPage({
  user,
  onSignOut,
}: SettingsPageProps) {
  const [account, setAccount] = useState<AuthUser | null>(user)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null)

  useEffect(() => {
    setAccount(user)
  }, [user])

  async function refreshAccount() {
    setRefreshing(true)
    setError('')

    try {
      const currentUser = await getCurrentUser()
      setAccount(currentUser)
      setLastRefreshed(new Date())
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setRefreshing(false)
    }
  }

  const initials = (account?.full_name || account?.email || 'U')
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join('')

  return (
    <section className="settings-page">
      <div className="settings-header">
        <div>
          <div className="settings-eyebrow">WORKSPACE CONFIGURATION</div>
          <h1>Settings</h1>
          <p>Manage your account information and security.</p>
        </div>

        <button
          className="settings-refresh-button"
          type="button"
          onClick={refreshAccount}
          disabled={refreshing}
        >
          <RefreshCw size={15} className={refreshing ? 'settings-spin' : ''} />
          {refreshing ? 'Refreshing...' : 'Refresh account'}
        </button>
      </div>

      {error && (
        <div className="settings-alert settings-alert-error">
          <AlertCircle size={17} />
          <span>{error}</span>
        </div>
      )}

      <div className="settings-section-heading">
        <h2>Account</h2>
        <p>Your account details currently registered with EduReach.</p>
      </div>

      <div className="settings-profile-card">
        <div className="settings-profile-main">
          <div className="settings-avatar">{initials}</div>
          <div className="settings-profile-copy">
            <h2>{account?.full_name || 'Account user'}</h2>
            <p>{account?.email || 'Email unavailable'}</p>
            <div className="settings-profile-tags">
              <span className="settings-role-tag">
                {(account?.role || 'user').toUpperCase()}
              </span>
              <span
                className={`settings-account-tag ${
                  account?.is_active
                    ? 'settings-account-active'
                    : 'settings-account-inactive'
                }`}
              >
                <span />
                {account?.is_active ? 'Active account' : 'Inactive account'}
              </span>
            </div>
          </div>
        </div>

        <div className="settings-profile-icon">
          <CircleUserRound size={23} />
        </div>
      </div>

      <div className="settings-card-grid">
        <article className="settings-card">
          <div className="settings-card-heading">
            <div className="settings-card-icon">
              <UserRound size={18} />
            </div>
            <div>
              <h3>Personal information</h3>
              <p>Identity details associated with your account.</p>
            </div>
          </div>

          <div className="settings-detail-list">
            <div className="settings-detail-row">
              <div className="settings-detail-label">
                <UserRound size={15} />
                Full name
              </div>
              <strong>{account?.full_name || 'Not available'}</strong>
            </div>

            <div className="settings-detail-row">
              <div className="settings-detail-label">
                <Mail size={15} />
                Email address
              </div>
              <strong>{account?.email || 'Not available'}</strong>
            </div>

            <div className="settings-detail-row">
              <div className="settings-detail-label">
                <ShieldCheck size={15} />
                Account role
              </div>
              <strong className="settings-capitalize">
                {account?.role || 'Not available'}
              </strong>
            </div>
          </div>

          <div className="settings-card-note">
            <AlertCircle size={15} />
            Profile editing is not available yet. These details are read
            directly from your authenticated account.
          </div>
        </article>

        <article className="settings-card">
          <div className="settings-card-heading">
            <div className="settings-card-icon">
              <KeyRound size={18} />
            </div>
            <div>
              <h3>Security and access</h3>
              <p>Information about your current workspace access.</p>
            </div>
          </div>

          <div className="settings-security-status">
            <div className="settings-security-check">
              <CheckCircle2 size={19} />
            </div>
            <div>
              <strong>Authenticated session</strong>
              <span>
                Your account is currently signed in to EduReach.
              </span>
            </div>
          </div>

          <div className="settings-detail-list">
            <div className="settings-detail-row">
              <span className="settings-detail-label">Session</span>
              <strong>Bearer token</strong>
            </div>
            <div className="settings-detail-row">
              <span className="settings-detail-label">Account status</span>
              <strong>{account?.is_active ? 'Enabled' : 'Disabled'}</strong>
            </div>
          </div>

          <div className="settings-card-note">
            <AlertCircle size={15} />
            Password changes and password-reset workflows are not currently
            supported by the backend.
          </div>
        </article>
      </div>

      <div className="settings-section-heading settings-session-heading">
        <h2>Session management</h2>
        <p>Sign out of this browser session when you are finished.</p>
      </div>

      <div className="settings-session-card">
        <div className="settings-session-copy">
          <div className="settings-session-icon">
            <LogOut size={19} />
          </div>
          <div>
            <h3>Sign out of EduReach</h3>
            <p>
              Your local authentication token will be cleared and you will
              return to the login screen.
            </p>
          </div>
        </div>

        <button
          className="settings-signout-button"
          type="button"
          onClick={onSignOut}
        >
          <LogOut size={16} />
          Sign out
        </button>
      </div>

      {lastRefreshed && (
        <p className="settings-refresh-meta">
          Account information refreshed at{' '}
          {lastRefreshed.toLocaleTimeString()}
        </p>
      )}

      <div className="settings-footer">
        <span>EDUREACH WORKSPACE</span>
        <span>Account settings</span>
      </div>
    </section>
  )
}
