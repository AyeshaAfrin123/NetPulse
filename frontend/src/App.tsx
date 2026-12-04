import { useEffect, useRef, useState } from 'react'
import AnalyticsPanel from './AnalyticsPanel'
import type { AnalyticsState } from './AnalyticsPanel'
import { useAuth } from './authContext'
import type { Session } from './authContext'
import DeviceForm from './DeviceForm'
import { getDeviceAnalytics, listDevices, updateDeviceStatus } from './deviceApi'
import type { Device, DeviceFilters } from './deviceApi'
import LoginPage from './LoginPage'
import './App.css'

type DeviceState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; devices: Device[] }

type FilteredResult = DeviceFilters & { refresh: number; state: DeviceState }

function App() {
  const { session } = useAuth()
  return session ? <Dashboard /> : <LoginPage />
}

function Dashboard() {
  const { session, logout } = useAuth()
  if (!session) throw new Error('Dashboard requires an authenticated session.')
  return <AuthenticatedDashboard session={session} logout={logout} />
}

function AuthenticatedDashboard({ session, logout }: {
  session: Session
  logout: () => void
}) {
  const { api, user } = session
  const [state, setState] = useState<DeviceState>({ status: 'loading' })
  const [analyticsState, setAnalyticsState] = useState<AnalyticsState>({ status: 'loading' })
  const [filteredResult, setFilteredResult] = useState<FilteredResult | null>(null)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<DeviceFilters['status']>('')
  const [deviceType, setDeviceType] = useState<DeviceFilters['deviceType']>('')
  const [showForm, setShowForm] = useState(false)
  const [success, setSuccess] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [updating, setUpdating] = useState<string | null>(null)
  const [updateError, setUpdateError] = useState('')
  const updateRequest = useRef<AbortController | null>(null)

  useEffect(() => () => updateRequest.current?.abort(), [])

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      try {
        const data = await listDevices(api, controller.signal)
        if (!controller.signal.aborted) {
          setState({ status: 'ready', devices: data })
        }
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setState({
            status: 'error',
            message: error instanceof Error ? error.message : 'Unable to load devices.',
          })
        }
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [api, refresh])

  useEffect(() => {
    const controller = new AbortController()

    async function loadAnalytics() {
      try {
        const data = await getDeviceAnalytics(api, controller.signal)
        if (!controller.signal.aborted) setAnalyticsState({ status: 'ready', data })
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setAnalyticsState({
            status: 'error',
            message: error instanceof Error ? error.message : 'Unable to load analytics.',
          })
        }
      }
    }

    void loadAnalytics()
    return () => controller.abort()
  }, [api, refresh])

  useEffect(() => {
    if (!search && !status && !deviceType) return
    const controller = new AbortController()
    const filters = { search, status, deviceType }

    async function loadFilteredDevices() {
      try {
        const devices = await listDevices(api, controller.signal, filters)
        if (!controller.signal.aborted) {
          setFilteredResult({ ...filters, refresh, state: { status: 'ready', devices } })
        }
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setFilteredResult({
            ...filters, refresh,
            state: {
              status: 'error',
              message: error instanceof Error ? error.message : 'Unable to load devices.',
            },
          })
        }
      }
    }

    void loadFilteredDevices()
    return () => controller.abort()
  }, [api, search, status, deviceType, refresh])

  function handleRegistrationSuccess() {
    setShowForm(false)
    setSuccess(true)
    setState({ status: 'loading' })
    setAnalyticsState({ status: 'loading' })
    setRefresh((current) => current + 1)
  }

  async function handleStatusUpdate(device: Device) {
    const controller = new AbortController()
    updateRequest.current = controller
    setUpdateError('')
    setUpdating(device.device_id)
    try {
      await updateDeviceStatus(api, device, controller.signal)
      if (!controller.signal.aborted) {
        setState({ status: 'loading' })
        setAnalyticsState({ status: 'loading' })
        setRefresh((current) => current + 1)
      }
    } catch (reason: unknown) {
      if (!controller.signal.aborted) {
        setUpdateError(reason instanceof Error ? reason.message : 'Unable to update device status.')
      }
    } finally {
      if (!controller.signal.aborted) setUpdating(null)
    }
  }

  const analytics = analyticsState.status === 'ready' ? analyticsState.data : null
  const filtersActive = Boolean(search || status || deviceType)
  const inventoryState: DeviceState = !filtersActive
    ? state
    : filteredResult?.search === search && filteredResult.status === status &&
      filteredResult.deviceType === deviceType && filteredResult.refresh === refresh
      ? filteredResult.state
      : { status: 'loading' }
  const summaries = [
    { label: 'Total Devices', value: analytics?.total_devices, className: 'total' },
    {
      label: 'Online Devices',
      value: analytics?.online_count,
      className: 'online',
    },
    {
      label: 'Offline Devices',
      value: analytics?.offline_count,
      className: 'offline',
    },
  ]

  return (
    <>
      <a className="skip-link" href="#main">Skip to dashboard</a>
      <header className="app-header">
        <div className="header-content">
          <span className="brand-mark" aria-hidden="true">N</span>
          <div>
            <h1>NetPulse</h1>
            <p>Network monitoring dashboard</p>
          </div>
          <div className="account-controls">
            <span>{user.username} <span className="account-role">{user.role}</span></span>
            <button type="button" className="logout-button" onClick={logout}>Log out</button>
          </div>
        </div>
      </header>
      <main id="main">
        <div className="page-heading">
          <div>
            <h2>Network overview</h2>
            <p>Device inventory and current network status.</p>
          </div>
          {user.role === 'admin' && !showForm && (
            <button type="button" className="primary-button" onClick={() => {
              setSuccess(false)
              setShowForm(true)
            }}>Add Device</button>
          )}
        </div>
        {success && <p className="success-message" role="status">Device registered successfully.</p>}
        {showForm && (
          <DeviceForm api={api} onCancel={() => setShowForm(false)} onSuccess={handleRegistrationSuccess} />
        )}
        <section aria-label="Device summary" className="summary-grid">
          {summaries.map((summary) => (
            <article className={`summary-card ${summary.className}`} key={summary.label}>
              <h3>{summary.label}</h3>
              <p>{summary.value ?? (analyticsState.status === 'loading' ? 'Loading...' : 'Unavailable')}</p>
            </article>
          ))}
        </section>
        <section className="inventory" aria-labelledby="inventory-heading" aria-busy={inventoryState.status === 'loading'}>
          <div className="inventory-heading">
            <h2 id="inventory-heading">Device inventory</h2>
            <p>Records from your NetPulse API</p>
          </div>
          {updateError && <p className="form-error inventory-error" role="alert">{updateError}</p>}
          <div className="inventory-filters">
            <label>
              Search devices
              <input type="search" value={search} onChange={(event) => {
                setFilteredResult(null)
                setSearch(event.target.value)
              }} />
            </label>
            <label>
              Status
              <select value={status} onChange={(event) => {
                const value = event.target.value
                if (value === '' || value === 'online' || value === 'offline') {
                  setFilteredResult(null)
                  setStatus(value)
                }
              }}>
                <option value="">All</option>
                <option value="online">Online</option>
                <option value="offline">Offline</option>
              </select>
            </label>
            <label>
              Device type
              <select value={deviceType} onChange={(event) => {
                const value = event.target.value
                if (value === '' || value === 'router' || value === 'switch' || value === 'server') {
                  setFilteredResult(null)
                  setDeviceType(value)
                }
              }}>
                <option value="">All</option>
                <option value="router">Router</option>
                <option value="switch">Switch</option>
                <option value="server">Server</option>
              </select>
            </label>
            <button type="button" className="secondary-button" disabled={!filtersActive} onClick={() => {
              setFilteredResult(null)
              setSearch('')
              setStatus('')
              setDeviceType('')
            }}>Clear Filters</button>
          </div>
          {inventoryState.status === 'loading' && (
            <p className="state-message" role="status">Loading devices...</p>
          )}
          {inventoryState.status === 'error' && (
            <div className="state-message error" role="alert">
              <p>{inventoryState.message}</p>
            </div>
          )}
          {inventoryState.status === 'ready' && inventoryState.devices.length === 0 && (
            <p className="state-message" role="status">
              {filtersActive ? 'No devices match the current filters.' : 'No devices found.'}
            </p>
          )}
          {inventoryState.status === 'ready' && inventoryState.devices.length > 0 && (
            <div className="table-scroll" role="region" aria-label="Device inventory table" tabIndex={0}>
              <table>
                <caption className="sr-only">Registered network devices and their current status</caption>
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Name</th>
                    <th scope="col">Type</th>
                    <th scope="col">IP address</th>
                    <th scope="col">Status</th>
                    {user.role === 'admin' && <th scope="col">Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {inventoryState.devices.map((device) => (
                    <tr key={device.device_id}>
                      <td className="device-id">{device.device_id}</td>
                      <th scope="row">{device.name}</th>
                      <td className="device-type">{device.device_type}</td>
                      <td className="ip-address">{device.ip_address}</td>
                      <td><span className={`status-badge ${device.status}`}>{device.status}</span></td>
                      {user.role === 'admin' && (
                        <td><button type="button" className="secondary-button status-action"
                          disabled={updating !== null}
                          onClick={() => void handleStatusUpdate(device)}
                          aria-label={`Mark ${device.name} (${device.device_id}) ${device.status === 'online' ? 'offline' : 'online'}`}>
                          {updating === device.device_id ? 'Updating...' : `Mark ${device.status === 'online' ? 'offline' : 'online'}`}
                        </button></td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <AnalyticsPanel state={analyticsState} />
      </main>
    </>
  )
}

export default App
