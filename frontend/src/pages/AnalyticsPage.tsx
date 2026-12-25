import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  AlertCircle,
  BarChart3,
  CheckCircle2,
  CircleX,
  Clock3,
  RefreshCw,
  Send,
  TrendingUp,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, getApiError } from '../lib/api'

interface Campaign {
  id: string
  name: string
  status: string
  created_at: string
  scheduled_at: string | null
}

interface CampaignAnalytics {
  campaign_id: string
  campaign_status: string
  total_deliveries: number
  by_status: Record<string, number>
  sent: number
  pending: number
  processing: number
  failed: number
  unknown: number
  skipped: number
  success_rate: number
}

interface CampaignResult {
  campaign: Campaign
  analytics: CampaignAnalytics
}

const STATUS_COLORS: Record<string, string> = {
  sent: '#16a36a',
  pending: '#d69e36',
  processing: '#4385d7',
  failed: '#dc5555',
  unknown: '#8993a4',
  skipped: '#9b83c8',
}

function formatNumber(value: number) {
  return new Intl.NumberFormat('en-IN').format(value)
}

function formatDate(value: string) {
  if (!value) return '—'

  return new Date(value).toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

async function fetchAnalytics() {
  const campaignResponse = await api.get<Campaign[]>(
    '/api/v1/campaigns/?limit=100'
  )

  const campaigns = campaignResponse.data

  const analyticsResults = await Promise.all(
    campaigns.map(async (campaign) => {
      try {
        const response = await api.get<CampaignAnalytics>(
          `/api/v1/analytics/campaigns/${campaign.id}`
        )

        return {
          campaign,
          analytics: response.data,
        } satisfies CampaignResult
      } catch {
        return null
      }
    })
  )

  const validResults = analyticsResults.filter(
    (item): item is CampaignResult => item !== null
  )

  return { validResults, partial: validResults.length !== campaigns.length }
}

function AnalyticsPage() {
  const [results, setResults] = useState<CampaignResult[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [partialError, setPartialError] = useState(false)

  const loadAnalytics = useCallback(() => {
    return fetchAnalytics()
      .then(({ validResults, partial }) => {
        setResults(validResults)
        setPartialError(partial)
      })
      .catch((err) => {
        setError(getApiError(err))
        setResults([])
      })
      .finally(() => setLoading(false))
  }, [])

  function refreshAnalytics() {
    setLoading(true)
    setError('')
    setPartialError(false)
    void loadAnalytics()
  }

  useEffect(() => {
    void loadAnalytics()
  }, [loadAnalytics])

  const totals = useMemo(() => {
    return results.reduce(
      (total, item) => {
        const analytics = item.analytics

        total.deliveries += analytics.total_deliveries
        total.sent += analytics.sent
        total.pending += analytics.pending
        total.processing += analytics.processing
        total.failed += analytics.failed
        total.unknown += analytics.unknown
        total.skipped += analytics.skipped

        return total
      },
      {
        deliveries: 0,
        sent: 0,
        pending: 0,
        processing: 0,
        failed: 0,
        unknown: 0,
        skipped: 0,
      }
    )
  }, [results])

  const sentRate = totals.deliveries
    ? (totals.sent / totals.deliveries) * 100
    : 0

  const statusData = useMemo(() => {
    return Object.entries(STATUS_COLORS)
      .map(([name, color]) => ({
        name: name.charAt(0).toUpperCase() + name.slice(1),
        value: totals[name as keyof typeof totals],
        color,
      }))
      .filter((item) => item.value > 0)
  }, [totals])

  const campaignChartData = useMemo(() => {
    return [...results]
      .sort(
        (a, b) =>
          b.analytics.total_deliveries -
          a.analytics.total_deliveries
      )
      .slice(0, 8)
      .map((item) => ({
        name:
          item.campaign.name.length > 18
            ? `${item.campaign.name.slice(0, 18)}…`
            : item.campaign.name,
        Sent: item.analytics.sent,
        Failed: item.analytics.failed,
        Pending:
          item.analytics.pending + item.analytics.processing,
      }))
  }, [results])

  if (loading) {
    return (
      <section className="analytics-page">
        <div className="analytics-loading">
          <RefreshCw size={22} className="analytics-spin" />
          <p>Loading campaign analytics...</p>
        </div>
      </section>
    )
  }

  return (
    <section className="analytics-page">
      <div className="analytics-header">
        <div>
          <div className="analytics-eyebrow">PERFORMANCE OVERVIEW</div>
          <h1>Analytics</h1>
          <p>
            Track campaign delivery performance across your campaigns.
          </p>
        </div>

        <button
          className="analytics-refresh"
          onClick={refreshAnalytics}
          type="button"
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="analytics-alert analytics-alert-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {partialError && !error && (
        <div className="analytics-alert analytics-alert-warning">
          <AlertCircle size={18} />
          Some campaign analytics could not be loaded. Figures may be
          incomplete.
        </div>
      )}

      {!error && (
        <>
          <div className="analytics-stats">
            <article className="analytics-stat-card">
              <div className="analytics-stat-top">
                <span>Total campaigns</span>
                <BarChart3 size={19} />
              </div>
              <strong>{formatNumber(results.length)}</strong>
              <small>Campaigns with available analytics</small>
            </article>

            <article className="analytics-stat-card">
              <div className="analytics-stat-top">
                <span>Total deliveries</span>
                <Activity size={19} />
              </div>
              <strong>{formatNumber(totals.deliveries)}</strong>
              <small>Delivery records across campaigns</small>
            </article>

            <article className="analytics-stat-card">
              <div className="analytics-stat-top">
                <span>Sent</span>
                <Send size={19} />
              </div>
              <strong>{formatNumber(totals.sent)}</strong>
              <small>Successfully sent by provider</small>
            </article>

            <article className="analytics-stat-card">
              <div className="analytics-stat-top">
                <span>Sent rate</span>
                <TrendingUp size={19} />
              </div>
              <strong>{sentRate.toFixed(1)}%</strong>
              <small>Sent deliveries / total deliveries</small>
            </article>
          </div>

          <div className="analytics-secondary-stats">
            <div>
              <Clock3 size={17} />
              <span>Pending</span>
              <strong>{formatNumber(totals.pending + totals.processing)}</strong>
            </div>
            <div>
              <CircleX size={17} />
              <span>Failed</span>
              <strong>{formatNumber(totals.failed)}</strong>
            </div>
            <div>
              <AlertCircle size={17} />
              <span>Unknown</span>
              <strong>{formatNumber(totals.unknown)}</strong>
            </div>
            <div>
              <CheckCircle2 size={17} />
              <span>Skipped</span>
              <strong>{formatNumber(totals.skipped)}</strong>
            </div>
          </div>

          <div className="analytics-chart-grid">
            <article className="analytics-panel analytics-wide-panel">
              <div className="analytics-panel-heading">
                <div>
                  <h2>Campaign performance</h2>
                  <p>Delivery status comparison by campaign</p>
                </div>
              </div>

              {campaignChartData.length === 0 ? (
                <div className="analytics-empty">
                  No campaign delivery data available yet.
                </div>
              ) : (
                <div className="analytics-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={campaignChartData}
                      margin={{ top: 12, right: 12, left: 0, bottom: 8 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="name"
                        tick={{ fontSize: 11 }}
                        interval={0}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 11 }}
                      />
                      <Tooltip />
                      <Legend />
                      <Bar
                        dataKey="Sent"
                        stackId="delivery"
                        fill="#16a36a"
                        radius={[0, 0, 0, 0]}
                      />
                      <Bar
                        dataKey="Pending"
                        stackId="delivery"
                        fill="#d69e36"
                      />
                      <Bar
                        dataKey="Failed"
                        stackId="delivery"
                        fill="#dc5555"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </article>

            <article className="analytics-panel">
              <div className="analytics-panel-heading">
                <div>
                  <h2>Delivery distribution</h2>
                  <p>All available delivery statuses</p>
                </div>
              </div>

              {statusData.length === 0 ? (
                <div className="analytics-empty">
                  No delivery records yet.
                </div>
              ) : (
                <>
                  <div className="analytics-pie-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={statusData}
                          dataKey="value"
                          nameKey="name"
                          cx="50%"
                          cy="50%"
                          innerRadius={55}
                          outerRadius={88}
                          paddingAngle={3}
                        >
                          {statusData.map((entry) => (
                            <Cell
                              key={entry.name}
                              fill={entry.color}
                            />
                          ))}
                        </Pie>
                        <Tooltip />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>

                  <div className="analytics-status-legend">
                    {statusData.map((item) => (
                      <div key={item.name}>
                        <span>
                          <i style={{ background: item.color }} />
                          {item.name}
                        </span>
                        <strong>{formatNumber(item.value)}</strong>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </article>
          </div>

          <article className="analytics-panel analytics-table-panel">
            <div className="analytics-panel-heading">
              <div>
                <h2>Campaign breakdown</h2>
                <p>
                  Individual delivery statistics for each campaign
                </p>
              </div>
              <span className="analytics-count">
                {results.length} campaigns
              </span>
            </div>

            {results.length === 0 ? (
              <div className="analytics-empty">
                No campaigns available. Create a campaign to start
                tracking performance.
              </div>
            ) : (
              <div className="analytics-table-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Campaign</th>
                      <th>Status</th>
                      <th>Created</th>
                      <th>Deliveries</th>
                      <th>Sent</th>
                      <th>Failed</th>
                      <th>Sent rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {results.map((item) => (
                      <tr key={item.campaign.id}>
                        <td className="analytics-campaign-name">
                          {item.campaign.name}
                        </td>
                        <td>
                          <span
                            className={`analytics-status analytics-status-${item.campaign.status}`}
                          >
                            {item.campaign.status}
                          </span>
                        </td>
                        <td>{formatDate(item.campaign.created_at)}</td>
                        <td>
                          {formatNumber(item.analytics.total_deliveries)}
                        </td>
                        <td className="analytics-positive">
                          {formatNumber(item.analytics.sent)}
                        </td>
                        <td className="analytics-negative">
                          {formatNumber(item.analytics.failed)}
                        </td>
                        <td>
                          {item.analytics.success_rate.toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </article>

          <p className="analytics-footnote">
            Sent means accepted as sent by the messaging provider. This
            dashboard does not currently measure WhatsApp read receipts,
            clicks, conversions, or actual recipient engagement.
          </p>
        </>
      )}
    </section>
  )
}

export default AnalyticsPage
