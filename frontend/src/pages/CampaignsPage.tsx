import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  Plus, RefreshCw, Search, Megaphone, Send, CalendarClock,
  Eye, BarChart3, X, AlertCircle, CheckCircle2, Clock3,
  Users, Ban, FileText
} from 'lucide-react'
import { api, getApiError } from '../lib/api'

interface Campaign {
  id: string
  name: string
  description: string | null
  contact_list_id: string
  channel_id: string
  provider_account_id: string
  template_name: string
  template_language: string
  status: string
  scheduled_at: string | null
  created_at: string
}

interface ContactList {
  id: string
  name: string
}

interface Channel {
  id: string
  name: string
  channel_type: string
  provider_name: string
  is_active: boolean
}

interface ProviderAccount {
  id: string
  channel_id: string
  provider_key: string
  display_name: string
  is_active: boolean
}

interface Eligibility {
  campaign_id: string
  total_contacts: number
  eligible_count: number
  excluded_count: number
  eligible: Array<Record<string, unknown>>
  excluded: Array<Record<string, unknown>>
}

interface Analytics {
  campaign_id: string
  campaign_status: string
  total_deliveries: number
  sent: number
  pending: number
  processing: number
  failed: number
  unknown: number
  skipped: number
  success_rate: number
  by_status: Record<string, number>
}

function rows<T>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[]
  if (value && typeof value === 'object') {
    const object = value as Record<string, unknown>
    for (const key of ['items', 'results', 'data', 'records']) {
      if (Array.isArray(object[key])) return object[key] as T[]
    }
  }
  return []
}

function dateLabel(value: string | null) {
  if (!value) return 'Not scheduled'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function statusClass(status: string) {
  return `campaign-status campaign-status-${status.toLowerCase()}`
}

export default function CampaignsPage() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([])
  const [lists, setLists] = useState<ContactList[]>([])
  const [channels, setChannels] = useState<Channel[]>([])
  const [accounts, setAccounts] = useState<ProviderAccount[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [search, setSearch] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [scheduleTarget, setScheduleTarget] = useState<Campaign | null>(null)
  const [scheduleDate, setScheduleDate] = useState('')
  const [scheduleHour, setScheduleHour] = useState('9')
  const [scheduleMinute, setScheduleMinute] = useState('00')
  const [schedulePeriod, setSchedulePeriod] = useState<'AM' | 'PM'>('AM')

  const [selected, setSelected] = useState<Campaign | null>(null)
  const [preview, setPreview] = useState<Eligibility | null>(null)
  const [analytics, setAnalytics] = useState<Analytics | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const [form, setForm] = useState({
    name: '',
    description: '',
    contact_list_id: '',
    channel_id: '',
    provider_account_id: '',
    template_name: '',
    template_language: 'en',
  })

  function loadData() {
    return Promise.all([
      api.get('/api/v1/campaigns/'),
      api.get('/api/v1/contact-lists/'),
      api.get('/api/v1/channels/'),
      api.get('/api/v1/provider-accounts/'),
    ])
      .then(([campaignResponse, listResponse, channelResponse, accountResponse]) => {
        setCampaigns(rows<Campaign>(campaignResponse.data))
        setLists(rows<ContactList>(listResponse.data))
        setChannels(rows<Channel>(channelResponse.data))
        setAccounts(rows<ProviderAccount>(accountResponse.data))
      })
      .catch((err) => setError(getApiError(err)))
      .finally(() => setLoading(false))
  }

  function refreshData() {
    setLoading(true)
    setError('')
    return loadData()
  }

  useEffect(() => {
    void loadData()
  }, [])

  const availableChannels = useMemo(
    () => channels.filter((channel) => channel.is_active),
    [channels],
  )

  const availableAccounts = useMemo(
    () => accounts.filter((account) =>
      account.is_active && account.channel_id === form.channel_id
    ),
    [accounts, form.channel_id],
  )

  const visibleCampaigns = useMemo(() => {
    const term = search.trim().toLowerCase()
    return campaigns.filter((campaign) =>
      !term || [
        campaign.name,
        campaign.template_name,
        campaign.status,
      ].some((value) => String(value || '').toLowerCase().includes(term))
    )
  }, [campaigns, search])

  const draftCount = campaigns.filter((item) => item.status === 'draft').length
  const scheduledCount = campaigns.filter((item) => item.status === 'scheduled').length
  const runningCount = campaigns.filter((item) => item.status === 'running').length
  const completedCount = campaigns.filter((item) => item.status === 'completed').length

  function updateForm(field: string, value: string) {
    setForm((current) => ({
      ...current,
      [field]: value,
      ...(field === 'channel_id' ? { provider_account_id: '' } : {}),
    }))
  }

  function openCreateForm() {
    setError('')
    setNotice('')
    setForm({
      name: '',
      description: '',
      contact_list_id: lists[0]?.id || '',
      channel_id: availableChannels[0]?.id || '',
      provider_account_id: '',
      template_name: '',
      template_language: 'en',
    })
    setShowForm(true)
  }

  async function createCampaign(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    try {
      const payload = {
        name: form.name.trim(),
        description: form.description.trim() || null,
        contact_list_id: form.contact_list_id,
        channel_id: form.channel_id,
        provider_account_id: form.provider_account_id,
        template_name: form.template_name.trim(),
        template_language: form.template_language.trim(),
      }

      await api.post('/api/v1/campaigns/', payload)
      setShowForm(false)
      setNotice('Campaign created as a draft. Review recipients before scheduling.')
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  async function showPreview(campaign: Campaign) {
    setSelected(campaign)
    setPreview(null)
    setAnalytics(null)
    setDetailLoading(true)
    setError('')
    try {
      const response = await api.get(
        `/api/v1/campaigns/${campaign.id}/recipients/preview`
      )
      setPreview(response.data as Eligibility)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setDetailLoading(false)
    }
  }

  async function showAnalytics(campaign: Campaign) {
    setSelected(campaign)
    setPreview(null)
    setAnalytics(null)
    setDetailLoading(true)
    setError('')
    try {
      const response = await api.get(
        `/api/v1/analytics/campaigns/${campaign.id}`
      )
      setAnalytics(response.data as Analytics)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setDetailLoading(false)
    }
  }

  function scheduleCampaign(campaign: Campaign) {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Kolkata',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h12',
    }).formatToParts(new Date())

    const part = (type: string) =>
      parts.find((item) => item.type === type)?.value ?? ''

    setScheduleDate(`${part('year')}-${part('month')}-${part('day')}`)
    setScheduleHour(String(Number(part('hour')) || 12))
    setScheduleMinute(part('minute') || '00')
    setSchedulePeriod(part('dayPeriod').toUpperCase() === 'PM' ? 'PM' : 'AM')
    setScheduleTarget(campaign)
    setError('')
    setNotice('')
  }

  async function submitSchedule() {
    if (!scheduleTarget) return

    if (!/^\d{4}-\d{2}-\d{2}$/.test(scheduleDate)) {
      setError('Please enter a valid date.')
      return
    }

    const hour = Number(scheduleHour)
    const minute = Number(scheduleMinute)

    if (!Number.isInteger(hour) || hour < 1 || hour > 12) {
      setError('Hour must be between 1 and 12.')
      return
    }

    if (!Number.isInteger(minute) || minute < 0 || minute > 59) {
      setError('Minute must be between 0 and 59.')
      return
    }

    const [year, month, day] = scheduleDate.split('-').map(Number)
    const hour24 = (hour % 12) + (schedulePeriod === 'PM' ? 12 : 0)
    const localAsUtc = Date.UTC(year, month - 1, day, hour24, minute)
    const checkDate = new Date(localAsUtc)

    if (
      checkDate.getUTCFullYear() !== year ||
      checkDate.getUTCMonth() !== month - 1 ||
      checkDate.getUTCDate() !== day
    ) {
      setError('Please enter a valid calendar date.')
      return
    }

    // India Standard Time is UTC+05:30.
    const scheduledUtc = new Date(localAsUtc - (330 * 60 * 1000))

    if (scheduledUtc.getTime() <= Date.now()) {
      setError('Please select a future date and time in India Standard Time.')
      return
    }

    setError('')
    setNotice('')
    setSaving(true)

    try {
      await api.patch(`/api/v1/campaigns/${scheduleTarget.id}/schedule`, {
        scheduled_at: scheduledUtc.toISOString(),
      })
      setNotice('Campaign scheduled successfully.')
      setScheduleTarget(null)
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  async function dispatchNowCampaign(campaign: Campaign) {
    setError('')
    setNotice('')
    setSaving(true)

    try {
      const previewResponse = await api.get(
        `/api/v1/campaigns/${campaign.id}/recipients/preview`
      )
      const eligibility = previewResponse.data as Eligibility

      if (!eligibility || eligibility.eligible_count <= 0) {
        setError(
          'This campaign has no eligible recipients. Check the contact list, active contacts, WhatsApp consent, and suppression status.'
        )
        return
      }

      const confirmed = window.confirm(
        `Send "${campaign.name}" immediately to ${eligibility.eligible_count} eligible recipient(s)? This will queue real messages through the selected provider.`
      )

      if (!confirmed) return

      const response = await api.post(
        `/api/v1/campaigns/${campaign.id}/dispatch-now`
      )
      const result = response.data as Record<string, unknown>

      setNotice(
        typeof result.message === 'string'
          ? result.message
          : 'Campaign queued for immediate dispatch.'
      )
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  async function dispatchCampaign(campaign: Campaign) {
    if (!window.confirm(
      `Dispatch "${campaign.name}" now? This may send messages to eligible recipients.`
    )) return

    setError('')
    setNotice('')
    setSaving(true)
    try {
      const response = await api.post(
        `/api/v1/campaigns/${campaign.id}/dispatch`
      )
      const result = response.data as Record<string, unknown>
      setNotice(
        typeof result.message === 'string'
          ? result.message
          : 'Dispatch request submitted. Check campaign status and delivery analytics.'
      )
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  async function cancelCampaign(campaign: Campaign) {
    if (!window.confirm(`Cancel campaign "${campaign.name}"?`)) return

    setError('')
    setNotice('')
    setSaving(true)
    try {
      await api.patch(`/api/v1/campaigns/${campaign.id}/status`, {
        status: 'cancelled',
      })
      setNotice('Campaign cancelled.')
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  function closeDetails() {
    setSelected(null)
    setPreview(null)
    setAnalytics(null)
  }

  return (
    <div className="module-page campaign-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">CAMPAIGN MANAGEMENT</div>
          <h1>Campaigns</h1>
          <p>Create, schedule and monitor your messaging campaigns.</p>
        </div>
        <div className="campaign-heading-actions">
          <button className="secondary-button" onClick={() => void refreshData()} disabled={loading}>
            <RefreshCw size={16} /> Refresh
          </button>
          <button className="primary-button" onClick={openCreateForm}>
            <Plus size={17} /> Create campaign
          </button>
        </div>
      </div>

      {error && (
        <div className="error-banner">
          <AlertCircle size={17} /> <span>{error}</span>
          <button onClick={() => setError('')} aria-label="Dismiss error"><X size={16} /></button>
        </div>
      )}

      {notice && (
        <div className="campaign-notice">
          <CheckCircle2 size={17} /> <span>{notice}</span>
          <button onClick={() => setNotice('')} aria-label="Dismiss notice"><X size={16} /></button>
        </div>
      )}

      <div className="campaign-metrics">
        <div className="campaign-metric">
          <div className="campaign-metric-icon"><Megaphone size={19} /></div>
          <span>Total campaigns</span>
          <strong>{campaigns.length}</strong>
        </div>
        <div className="campaign-metric">
          <div className="campaign-metric-icon"><FileText size={19} /></div>
          <span>Drafts</span>
          <strong>{draftCount}</strong>
        </div>
        <div className="campaign-metric">
          <div className="campaign-metric-icon"><CalendarClock size={19} /></div>
          <span>Scheduled</span>
          <strong>{scheduledCount}</strong>
        </div>
        <div className="campaign-metric">
          <div className="campaign-metric-icon"><Clock3 size={19} /></div>
          <span>Running</span>
          <strong>{runningCount}</strong>
        </div>
        <div className="campaign-metric">
          <div className="campaign-metric-icon"><CheckCircle2 size={19} /></div>
          <span>Completed</span>
          <strong>{completedCount}</strong>
        </div>
      </div>

      {showForm && (
        <section className="campaign-panel campaign-create-panel">
          <div className="campaign-panel-heading">
            <div>
              <h2>Create campaign</h2>
              <p>Configure the audience, messaging channel and template.</p>
            </div>
            <button className="campaign-icon-button" onClick={() => setShowForm(false)} aria-label="Close form">
              <X size={19} />
            </button>
          </div>

          <form onSubmit={createCampaign} className="campaign-form">
            <label>
              Campaign name *
              <input
                required maxLength={150}
                value={form.name}
                onChange={(event) => updateForm('name', event.target.value)}
                placeholder="e.g. December admission campaign"
              />
            </label>

            <label>
              Description
              <textarea
                rows={2}
                value={form.description}
                onChange={(event) => updateForm('description', event.target.value)}
                placeholder="Purpose of this campaign"
              />
            </label>

            <div className="campaign-form-grid">
              <label>
                Contact list *
                <select required value={form.contact_list_id} onChange={(event) => updateForm('contact_list_id', event.target.value)}>
                  <option value="">Select contact list</option>
                  {lists.map((list) => <option key={list.id} value={list.id}>{list.name}</option>)}
                </select>
              </label>

              <label>
                Channel *
                <select required value={form.channel_id} onChange={(event) => updateForm('channel_id', event.target.value)}>
                  <option value="">Select channel</option>
                  {availableChannels.map((channel) => (
                    <option key={channel.id} value={channel.id}>
                      {channel.name} ({channel.provider_name})
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Provider account *
                <select required value={form.provider_account_id} onChange={(event) => updateForm('provider_account_id', event.target.value)}>
                  <option value="">Select provider account</option>
                  {availableAccounts.map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.display_name} ({account.provider_key})
                    </option>
                  ))}
                </select>
              </label>

              <label>
                WhatsApp template name *
                <input
                  required maxLength={512}
                  value={form.template_name}
                  onChange={(event) => updateForm('template_name', event.target.value)}
                  placeholder="approved_template_name"
                />
              </label>

              <label>
                Template language *
                <input
                  required minLength={2} maxLength={20}
                  value={form.template_language}
                  onChange={(event) => updateForm('template_language', event.target.value)}
                  placeholder="en"
                />
              </label>
            </div>

            {(lists.length === 0 || availableChannels.length === 0 || availableAccounts.length === 0) && (
              <div className="campaign-form-hint">
                <AlertCircle size={16} />
                Before creating a campaign, ensure you have a contact list, an active channel,
                and an active provider account linked to that channel.
              </div>
            )}

            <div className="campaign-form-actions">
              <button type="button" className="secondary-button" onClick={() => setShowForm(false)}>Cancel</button>
              <button
                type="submit"
                className="primary-button"
                disabled={saving || !lists.length || !availableChannels.length || !availableAccounts.length}
              >
                {saving ? 'Creating...' : 'Create draft'}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="campaign-panel">
        <div className="campaign-panel-heading campaign-list-heading">
          <div>
            <h2>All campaigns</h2>
            <p>{visibleCampaigns.length} campaign{visibleCampaigns.length === 1 ? '' : 's'} found</p>
          </div>
          <div className="campaign-search">
            <Search size={16} />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search campaigns..."
            />
          </div>
        </div>

        {loading ? (
          <div className="campaign-empty"><RefreshCw size={20} /> Loading campaigns...</div>
        ) : visibleCampaigns.length === 0 ? (
          <div className="campaign-empty">
            <Megaphone size={28} />
            <strong>No campaigns found</strong>
            <span>Create your first campaign to get started.</span>
            <button className="primary-button" onClick={openCreateForm}><Plus size={16} /> Create campaign</button>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="campaign-table">
              <thead>
                <tr>
                  <th>Campaign</th>
                  <th>Template</th>
                  <th>Status</th>
                  <th>Scheduled at</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {visibleCampaigns.map((campaign) => (
                  <tr key={campaign.id}>
                    <td>
                      <strong>{campaign.name}</strong>
                      <small>{campaign.description || 'No description'}</small>
                    </td>
                    <td>
                      <span>{campaign.template_name}</span>
                      <small>{campaign.template_language}</small>
                    </td>
                    <td><span className={statusClass(campaign.status)}>{campaign.status}</span></td>
                    <td>{dateLabel(campaign.scheduled_at)}</td>
                    <td>{dateLabel(campaign.created_at)}</td>
                    <td>
                      <div className="campaign-row-actions">
                        <button title="Preview recipients" onClick={() => void showPreview(campaign)}><Users size={16} /></button>
                        <button title="View analytics" onClick={() => void showAnalytics(campaign)}><BarChart3 size={16} /></button>
                        {campaign.status === 'draft' && (
                          <>
                            <button title="Send campaign now" onClick={() => void dispatchNowCampaign(campaign)} disabled={saving}><Send size={16} /></button>
                            <button title="Schedule campaign" onClick={() => scheduleCampaign(campaign)} disabled={saving}><CalendarClock size={16} /></button>
                          </>
                        )}
                        {campaign.status === 'scheduled' && (
                          <button title="Dispatch campaign" onClick={() => void dispatchCampaign(campaign)} disabled={saving}><Send size={16} /></button>
                        )}
                        {!['completed', 'failed', 'cancelled'].includes(campaign.status) && (
                          <button title="Cancel campaign" onClick={() => void cancelCampaign(campaign)} disabled={saving}><Ban size={16} /></button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {scheduleTarget && (
        <div
          className="campaign-schedule-backdrop"
          onClick={() => !saving && setScheduleTarget(null)}
        >
          <section
            className="campaign-schedule-panel"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-labelledby="campaign-schedule-title"
          >
            <div className="campaign-panel-heading">
              <div>
                <div className="eyebrow">CAMPAIGN SCHEDULER</div>
                <h2 id="campaign-schedule-title">Schedule campaign</h2>
                <p>{scheduleTarget.name}</p>
              </div>
              <button
                className="campaign-icon-button"
                onClick={() => setScheduleTarget(null)}
                disabled={saving}
                aria-label="Close scheduler"
              >
                <X size={19} />
              </button>
            </div>

            <div className="campaign-schedule-content">
              <p className="campaign-muted">
                Select a future date and time. All times are India Standard Time (IST, UTC+05:30).
              </p>

              <label className="campaign-schedule-date">
                Date
                <input
                  type="date"
                  value={scheduleDate}
                  onChange={(event) => setScheduleDate(event.target.value)}
                  disabled={saving}
                />
              </label>

              <div className="campaign-schedule-time-heading">Time (12-hour clock)</div>
              <div className="campaign-schedule-time">
                <label>
                  Hour
                  <select
                    size={5}
                    value={scheduleHour}
                    onChange={(event) => setScheduleHour(event.target.value)}
                    disabled={saving}
                  >
                    {Array.from({ length: 12 }, (_, index) => String(index + 1)).map((hour) => (
                      <option key={hour} value={hour}>{hour}</option>
                    ))}
                  </select>
                  <input
                    aria-label="Type hour"
                    type="number"
                    min={1}
                    max={12}
                    value={scheduleHour}
                    onChange={(event) => setScheduleHour(event.target.value)}
                    disabled={saving}
                  />
                </label>

                <label>
                  Minute
                  <select
                    size={5}
                    value={scheduleMinute}
                    onChange={(event) => setScheduleMinute(event.target.value)}
                    disabled={saving}
                  >
                    {Array.from({ length: 60 }, (_, index) => String(index).padStart(2, '0')).map((minute) => (
                      <option key={minute} value={minute}>{minute}</option>
                    ))}
                  </select>
                  <input
                    aria-label="Type minute"
                    type="number"
                    min={0}
                    max={59}
                    value={scheduleMinute}
                    onChange={(event) => setScheduleMinute(event.target.value)}
                    disabled={saving}
                  />
                </label>

                <label>
                  AM / PM
                  <select
                    value={schedulePeriod}
                    onChange={(event) => setSchedulePeriod(event.target.value as 'AM' | 'PM')}
                    disabled={saving}
                  >
                    <option value="AM">AM</option>
                    <option value="PM">PM</option>
                  </select>
                </label>
              </div>

              <p className="campaign-schedule-hint">
                You can scroll the hour and minute lists or type values directly into the number fields.
              </p>

              <div className="campaign-schedule-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setScheduleTarget(null)}
                  disabled={saving}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="primary-button"
                  onClick={() => void submitSchedule()}
                  disabled={saving}
                >
                  {saving ? 'Scheduling...' : 'Confirm schedule'}
                </button>
              </div>
            </div>
          </section>
        </div>
      )}

      {selected && (
        <div className="campaign-detail-backdrop" onClick={closeDetails}>
          <section className="campaign-detail-panel" onClick={(event) => event.stopPropagation()}>
            <div className="campaign-panel-heading">
              <div>
                <div className="eyebrow">CAMPAIGN DETAILS</div>
                <h2>{selected.name}</h2>
                <p>{selected.template_name} · {selected.template_language}</p>
              </div>
              <button className="campaign-icon-button" onClick={closeDetails} aria-label="Close details"><X size={19} /></button>
            </div>

            {detailLoading ? (
              <div className="campaign-empty"><RefreshCw size={20} /> Loading details...</div>
            ) : preview ? (
              <div className="campaign-detail-content">
                <h3>Recipient eligibility</h3>
                <div className="campaign-detail-stats">
                  <div><span>Total contacts</span><strong>{preview.total_contacts}</strong></div>
                  <div><span>Eligible</span><strong>{preview.eligible_count}</strong></div>
                  <div><span>Excluded</span><strong>{preview.excluded_count}</strong></div>
                </div>
                <h3>Excluded recipients</h3>
                {preview.excluded.length === 0 ? (
                  <p className="campaign-muted">No excluded recipients.</p>
                ) : (
                  <div className="campaign-json-list">
                    {preview.excluded.slice(0, 30).map((item, index) => (
                      <pre key={index}>{JSON.stringify(item, null, 2)}</pre>
                    ))}
                    {preview.excluded.length > 30 && <p>Showing first 30 excluded recipients.</p>}
                  </div>
                )}
                <h3>Eligible recipients</h3>
                <p className="campaign-muted">
                  {preview.eligible_count} recipients are currently eligible for this campaign.
                </p>
              </div>
            ) : analytics ? (
              <div className="campaign-detail-content">
                <h3>Delivery analytics</h3>
                <div className="campaign-detail-stats">
                  <div><span>Total deliveries</span><strong>{analytics.total_deliveries}</strong></div>
                  <div><span>Sent</span><strong>{analytics.sent}</strong></div>
                  <div><span>Failed</span><strong>{analytics.failed}</strong></div>
                  <div><span>Success rate</span><strong>{Number(analytics.success_rate).toFixed(1)}%</strong></div>
                </div>
                <h3>Delivery breakdown</h3>
                <div className="campaign-breakdown">
                  {Object.entries(analytics.by_status || {}).map(([key, value]) => (
                    <div key={key}><span>{key}</span><strong>{value}</strong></div>
                  ))}
                </div>
                <p className="campaign-muted">
                  Pending: {analytics.pending} · Processing: {analytics.processing} ·
                  Unknown: {analytics.unknown} · Skipped: {analytics.skipped}
                </p>
              </div>
            ) : (
              <div className="campaign-empty"><Eye size={20} /> No details available.</div>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
