import type { DeviceAnalytics } from './deviceApi'

export type AnalyticsState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: DeviceAnalytics }

function AnalyticsPanel({ state }: { state: AnalyticsState }) {
  return (
    <div className="analytics" aria-busy={state.status === 'loading'}>
      {state.status === 'loading' && <p className="state-message" role="status">Loading analytics...</p>}
      {state.status === 'error' && (
        <p className="state-message error" role="alert">Unable to load analytics: {state.message}</p>
      )}
      {state.status === 'ready' && (
        <>
          <section className="analytics-section" aria-labelledby="device-analytics-heading">
            <h2 id="device-analytics-heading">Device Analytics</h2>
            <p className="analytics-description">Online and offline devices by type</p>
            {state.data.counts_by_type_and_status.length === 0 ? (
              <p className="analytics-empty">No device analytics available.</p>
            ) : (
              <div className="device-bars">
                {state.data.counts_by_type_and_status.map((group) => {
                  const total = group.online_count + group.offline_count
                  return (
                    <div className="device-bar-row" key={group.device_type === null ? 'null:' : `type:${group.device_type}`}>
                      <div className="device-bar-label">
                        <strong>{group.device_type ?? 'Unspecified'}</strong>
                        <span>Online: {group.online_count} &nbsp; Offline: {group.offline_count}</span>
                      </div>
                      <div className="device-bar" role="img" aria-label={`${group.device_type ?? 'Unspecified'}: ${group.online_count} online, ${group.offline_count} offline`}>
                        {total > 0 && (
                          <>
                            <span className="bar-online" style={{ width: `${group.online_count / total * 100}%` }} />
                            <span className="bar-offline" style={{ width: `${group.offline_count / total * 100}%` }} />
                          </>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </section>
          <section className="analytics-section" aria-labelledby="alert-analytics-heading">
            <h2 id="alert-analytics-heading">Alert Analytics</h2>
            <div className="alert-totals">
              <p>Total alerts <strong>{state.data.total_alerts}</strong></p>
              <p>Devices with repeated alerts <strong>{state.data.repeated_alert_devices.length}</strong></p>
            </div>
            <h3>Repeated-alert devices</h3>
            {state.data.repeated_alert_devices.length === 0 ? (
              <p className="analytics-empty">No devices have repeated alerts.</p>
            ) : (
              <div className="table-scroll" role="region" aria-label="Repeated-alert devices table" tabIndex={0}>
                <table>
                  <thead><tr><th scope="col">Device ID</th><th scope="col">Name</th><th scope="col">Alerts</th></tr></thead>
                  <tbody>
                    {state.data.repeated_alert_devices.map((device) => (
                      <tr key={device.device_id}>
                        <td className="device-id">{device.device_id}</td>
                        <th scope="row">{device.name}</th>
                        <td>{device.alert_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <h3>Latest alerts</h3>
            {state.data.latest_alerts.length === 0 ? (
              <p className="analytics-empty">No alerts available.</p>
            ) : (
              <div className="latest-alerts">
                {state.data.latest_alerts.map((alert) => (
                  <article className="alert-card" key={alert.id}>
                    <strong>{alert.device_id}</strong>
                    <p>{alert.message}</p>
                    <p>{alert.severity} &middot; <time dateTime={alert.timestamp}>{new Date(alert.timestamp).toLocaleString()}</time></p>
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}

export default AnalyticsPanel
