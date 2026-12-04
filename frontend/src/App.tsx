import { useEffect, useState } from 'react'
import './App.css'

interface Device {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
}

type DeviceState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; devices: Device[] }

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false
  return (
    'device_id' in value && typeof value.device_id === 'string' &&
    'name' in value && typeof value.name === 'string' &&
    'ip_address' in value && typeof value.ip_address === 'string' &&
    'device_type' in value &&
    (value.device_type === 'router' || value.device_type === 'switch' ||
      value.device_type === 'server') &&
    'status' in value && (value.status === 'online' || value.status === 'offline')
  )
}

function App() {
  const [state, setState] = useState<DeviceState>({ status: 'loading' })

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      try {
        const response = await fetch('/devices', { signal: controller.signal })
        if (!response.ok) {
          throw new Error(`Device request failed (HTTP ${response.status}).`)
        }
        const data: unknown = await response.json()
        if (!Array.isArray(data) || !data.every(isDevice)) {
          throw new Error('The API returned an invalid device list.')
        }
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
  }, [])

  const devices = state.status === 'ready' ? state.devices : null
  const summaries = [
    { label: 'Total Devices', value: devices?.length, className: 'total' },
    {
      label: 'Online Devices',
      value: devices?.filter((device) => device.status === 'online').length,
      className: 'online',
    },
    {
      label: 'Offline Devices',
      value: devices?.filter((device) => device.status === 'offline').length,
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
        </div>
      </header>
      <main id="main">
        <div className="page-heading">
          <h2>Network overview</h2>
          <p>Device inventory and current network status.</p>
        </div>
        <section aria-label="Device summary" className="summary-grid">
          {summaries.map((summary) => (
            <article className={`summary-card ${summary.className}`} key={summary.label}>
              <h3>{summary.label}</h3>
              <p>{summary.value ?? (state.status === 'loading' ? 'Loading...' : 'Unavailable')}</p>
            </article>
          ))}
        </section>
        <section className="inventory" aria-labelledby="inventory-heading" aria-busy={state.status === 'loading'}>
          <div className="inventory-heading">
            <h2 id="inventory-heading">Device inventory</h2>
            <p>Records from your NetPulse API</p>
          </div>
          {state.status === 'loading' && (
            <p className="state-message" role="status">Loading devices...</p>
          )}
          {state.status === 'error' && (
            <div className="state-message error" role="alert">
              <p>{state.message}</p>
              <p>Check that FastAPI is running at http://127.0.0.1:8000, then refresh this page.</p>
            </div>
          )}
          {state.status === 'ready' && state.devices.length === 0 && (
            <p className="state-message" role="status">No devices found.</p>
          )}
          {state.status === 'ready' && state.devices.length > 0 && (
            <div className="table-scroll" role="region" aria-label="Device inventory table" tabIndex={0}>
              <table>
                <caption className="sr-only">All registered network devices and their current status</caption>
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Name</th>
                    <th scope="col">Type</th>
                    <th scope="col">IP address</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {state.devices.map((device) => (
                    <tr key={device.device_id}>
                      <td className="device-id">{device.device_id}</td>
                      <th scope="row">{device.name}</th>
                      <td className="device-type">{device.device_type}</td>
                      <td className="ip-address">{device.ip_address}</td>
                      <td><span className={`status-badge ${device.status}`}>{device.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>
    </>
  )
}

export default App
