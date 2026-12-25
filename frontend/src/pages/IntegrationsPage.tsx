import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  Activity,
  CheckCircle2,
  CirclePlus,
  MessageCircle,
  Plug,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { api, getApiError } from '../lib/api'

interface Channel {
  id: string
  name: string
  channel_type: string
  provider_name: string
  capabilities: Record<string, unknown>
  is_active: boolean
}

interface ProviderAccount {
  id: string
  channel_id: string
  provider_key: string
  display_name: string
  is_active: boolean
  created_at: string
}

export default function IntegrationsPage() {
  const [channels, setChannels] = useState<Channel[]>([])
  const [accounts, setAccounts] = useState<ProviderAccount[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [showChannelForm, setShowChannelForm] = useState(false)
  const [showAccountForm, setShowAccountForm] = useState(false)

  const [channelForm, setChannelForm] = useState({
    name: 'WhatsApp',
    channel_type: 'whatsapp',
    provider_name: 'MSG91',
  })

  const [accountForm, setAccountForm] = useState({
    channel_id: '',
    provider_key: 'msg91',
    display_name: 'MSG91 WhatsApp Account',
    authkey: '',
    integrated_number: '',
  })

  const loadData = useCallback(() => {
    return Promise.all([
      api.get<Channel[]>('/api/v1/channels/'),
      api.get<ProviderAccount[]>('/api/v1/provider-accounts/'),
    ])
      .then(([channelResponse, accountResponse]) => {
        setChannels(channelResponse.data)
        setAccounts(accountResponse.data)

        if (channelResponse.data.length) {
          setAccountForm((current) => ({
            ...current,
            channel_id: current.channel_id || channelResponse.data[0].id,
          }))
        }
      })
      .catch((err) => setError(getApiError(err)))
      .finally(() => setLoading(false))
  }, [])

  function refreshData() {
    setLoading(true)
    setError('')
    return loadData()
  }

  useEffect(() => {
    void loadData()
  }, [loadData])

  async function createChannel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    try {
      await api.post('/api/v1/channels/', {
        ...channelForm,
        capabilities: { templates: true },
        is_active: false,
      })

      setNotice('Channel created successfully.')
      setShowChannelForm(false)
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  function closeAccountForm() {
    setAccountForm((current) => ({
      ...current,
      authkey: '',
      integrated_number: '',
    }))
    setShowAccountForm(false)
  }

  async function createAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    try {
      await api.post('/api/v1/provider-accounts/', {
        channel_id: accountForm.channel_id,
        provider_key: accountForm.provider_key,
        display_name: accountForm.display_name,
        config:
          accountForm.provider_key === 'msg91'
            ? {
                authkey: accountForm.authkey,
                integrated_number: accountForm.integrated_number,
              }
            : {},
        is_active: false,
      })

      setNotice('Provider account created successfully.')
      setShowAccountForm(false)
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setAccountForm((current) => ({
        ...current,
        authkey: '',
        integrated_number: '',
      }))
      setSaving(false)
    }
  }

  async function toggleChannel(channel: Channel) {
    setError('')
    setNotice('')

    try {
      await api.patch(`/api/v1/channels/${channel.id}`, {
        is_active: !channel.is_active,
      })

      setNotice(
        !channel.is_active
          ? 'Channel activated.'
          : 'Channel deactivated.',
      )
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    }
  }

  async function toggleAccount(account: ProviderAccount) {
    const channel = channels.find((item) => item.id === account.channel_id)

    if (!account.is_active && !channel?.is_active) {
      setError('Activate the associated channel before activating this account.')
      return
    }

    setError('')
    setNotice('')

    try {
      await api.patch(`/api/v1/provider-accounts/${account.id}`, {
        is_active: !account.is_active,
      })

      setNotice(
        !account.is_active
          ? 'Provider account activated.'
          : 'Provider account deactivated.',
      )
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    }
  }

  const activeChannels = channels.filter((item) => item.is_active).length
  const activeAccounts = accounts.filter((item) => item.is_active).length

  return (
    <section className="integrations-page">
      <header className="integrations-header">
        <div>
          <div className="page-eyebrow">PLATFORM CONNECTIONS</div>
          <h1>Integrations</h1>
          <p>Manage your messaging channels and provider accounts.</p>
        </div>

        <button
          className="integration-refresh"
          onClick={() => void refreshData()}
          disabled={loading}
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </header>

      {error && (
        <div className="integration-alert error">
          <XCircle size={18} />
          {error}
        </div>
      )}

      {notice && (
        <div className="integration-alert success">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}

      <div className="integration-stats">
        <article className="integration-stat">
          <span>Channels</span>
          <strong>{channels.length}</strong>
          <small>{activeChannels} active</small>
        </article>

        <article className="integration-stat">
          <span>Provider accounts</span>
          <strong>{accounts.length}</strong>
          <small>{activeAccounts} active</small>
        </article>

        <article className="integration-stat">
          <span>Available providers</span>
          <strong>2</strong>
          <small>MSG91 and Mock</small>
        </article>
      </div>

      <div className="integration-section-heading">
        <div>
          <h2>Messaging channels</h2>
          <p>Channels define how your campaigns communicate.</p>
        </div>
        <button
          className="integration-primary"
          onClick={() => setShowChannelForm(!showChannelForm)}
        >
          <CirclePlus size={16} />
          Add channel
        </button>
      </div>

      {showChannelForm && (
        <form className="integration-form" onSubmit={createChannel}>
          <h3>Create channel</h3>

          <label>
            Channel name
            <input
              required
              maxLength={50}
              value={channelForm.name}
              onChange={(e) =>
                setChannelForm({ ...channelForm, name: e.target.value })
              }
            />
          </label>

          <label>
            Channel type
            <select
              value={channelForm.channel_type}
              onChange={(e) =>
                setChannelForm({
                  ...channelForm,
                  channel_type: e.target.value,
                })
              }
            >
              <option value="whatsapp">WhatsApp</option>
            </select>
          </label>

          <label>
            Provider name
            <input
              required
              value={channelForm.provider_name}
              onChange={(e) =>
                setChannelForm({
                  ...channelForm,
                  provider_name: e.target.value,
                })
              }
            />
          </label>

          <div className="integration-form-actions">
            <button type="button" className="integration-secondary"
              onClick={() => setShowChannelForm(false)}>
              Cancel
            </button>
            <button className="integration-primary" disabled={saving}>
              {saving ? 'Creating...' : 'Create channel'}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="integration-empty">Loading integrations...</div>
      ) : channels.length === 0 ? (
        <div className="integration-empty">
          <Plug size={27} />
          <strong>No channels configured</strong>
          <span>Create a channel to get started.</span>
        </div>
      ) : (
        <div className="integration-grid">
          {channels.map((channel) => (
            <article className="integration-card" key={channel.id}>
              <div className="integration-card-top">
                <div className="integration-icon">
                  <MessageCircle size={22} />
                </div>
                <span className={`integration-status ${channel.is_active ? 'active' : 'inactive'}`}>
                  {channel.is_active ? 'Active' : 'Inactive'}
                </span>
              </div>

              <h3>{channel.name}</h3>
              <p>{channel.channel_type} · {channel.provider_name}</p>

              <div className="integration-card-footer">
                <span>
                  {accounts.filter((item) => item.channel_id === channel.id).length}
                  {' '}provider accounts
                </span>
                <button
                  className="integration-text-button"
                  onClick={() => void toggleChannel(channel)}
                >
                  {channel.is_active ? 'Deactivate' : 'Activate'}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <div className="integration-section-heading account-heading">
        <div>
          <h2>Provider accounts</h2>
          <p>Manage the external services used by your channels.</p>
        </div>
        <button
          className="integration-primary"
          onClick={() => {
            if (showAccountForm) {
              closeAccountForm()
            } else {
              setShowAccountForm(true)
            }
          }}
          disabled={channels.length === 0}
        >
          <CirclePlus size={16} />
          Add provider
        </button>
      </div>

      {showAccountForm && (
        <form className="integration-form" onSubmit={createAccount}>
          <h3>Add provider account</h3>

          <label>
            Connected channel
            <select
              required
              value={accountForm.channel_id}
              onChange={(e) =>
                setAccountForm({ ...accountForm, channel_id: e.target.value })
              }
            >
              {channels.map((channel) => (
                <option key={channel.id} value={channel.id}>
                  {channel.name} ({channel.is_active ? 'Active' : 'Inactive'})
                </option>
              ))}
            </select>
          </label>

          <label>
            Provider
            <select
              value={accountForm.provider_key}
              onChange={(e) =>
                setAccountForm({
                  ...accountForm,
                  provider_key: e.target.value,
                })
              }
            >
              <option value="msg91">MSG91</option>
              <option value="mock">Mock provider (testing)</option>
            </select>
          </label>

          <label>
            Account display name
            <input
              required
              maxLength={150}
              value={accountForm.display_name}
              onChange={(e) =>
                setAccountForm({
                  ...accountForm,
                  display_name: e.target.value,
                })
              }
            />
          </label>

          {accountForm.provider_key === 'msg91' && (
            <>
              <label>
                MSG91 Authkey
                <input
                  type="password"
                  required
                  autoComplete="off"
                  spellCheck={false}
                  maxLength={512}
                  value={accountForm.authkey}
                  placeholder="Enter your MSG91 Authkey"
                  onChange={(e) =>
                    setAccountForm({
                      ...accountForm,
                      authkey: e.target.value,
                    })
                  }
                />
              </label>

              <label>
                Connected WhatsApp Integrated Number
                <input
                  type="text"
                  required
                  autoComplete="off"
                  inputMode="numeric"
                  spellCheck={false}
                  maxLength={32}
                  value={accountForm.integrated_number}
                  placeholder="e.g. 919876543210"
                  onChange={(e) =>
                    setAccountForm({
                      ...accountForm,
                      integrated_number: e.target.value,
                    })
                  }
                />
              </label>

              <div className="integration-security-note">
                <ShieldCheck size={18} />
                <span>
                  Credentials are sent to the backend and encrypted before
                  being stored. The Authkey is not returned by the API.
                  It will need to be entered again if account creation fails.
                </span>
              </div>
            </>
          )}

          {accountForm.provider_key === 'mock' && (
            <div className="integration-security-note">
              <ShieldCheck size={18} />
              <span>
                Mock provider is for testing and does not require MSG91 credentials.
              </span>
            </div>
          )}

          <div className="integration-form-actions">
            <button
              type="button"
              className="integration-secondary"
              onClick={closeAccountForm}
              disabled={saving}
            >
              Cancel
            </button>
            <button className="integration-primary" disabled={saving}>
              {saving ? 'Creating...' : 'Create provider account'}
            </button>
          </div>
        </form>
      )}

      {loading ? null : accounts.length === 0 ? (
        <div className="integration-empty compact">
          No provider accounts configured yet.
        </div>
      ) : (
        <div className="integration-account-list">
          {accounts.map((account) => {
            const channel = channels.find(
              (item) => item.id === account.channel_id,
            )

            return (
              <article className="integration-account" key={account.id}>
                <div className="integration-account-icon">
                  <Activity size={19} />
                </div>

                <div className="integration-account-info">
                  <strong>{account.display_name}</strong>
                  <span>
                    {account.provider_key.toUpperCase()} · {channel?.name || 'Unknown channel'}
                  </span>
                  <small>
                    Added {new Date(account.created_at).toLocaleDateString()}
                  </small>
                </div>

                <span className={`integration-status ${account.is_active ? 'active' : 'inactive'}`}>
                  {account.is_active ? 'Active' : 'Inactive'}
                </span>

                <button
                  className="integration-text-button"
                  onClick={() => void toggleAccount(account)}
                >
                  {account.is_active ? 'Deactivate' : 'Activate'}
                </button>
              </article>
            )
          })}
        </div>
      )}

      <div className="integration-info">
        <ShieldCheck size={19} />
        <div>
          <strong>Credential security</strong>
          <p>
            MSG91 credentials are encrypted by the backend before database
            storage. They are never included in provider-account API responses.
            Keep your Authkey private and never commit it to source control.
          </p>
        </div>
      </div>
    </section>
  )
}
