import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { ApiClient } from './api'
import { registerDevice } from './deviceApi'
import type { DeviceCreate } from './deviceApi'

interface DeviceFormProps {
  api: ApiClient
  onCancel: () => void
  onSuccess: () => void
}

function validIPv4(value: string): boolean {
  const parts = value.split('.')
  return parts.length === 4 && parts.every((part) =>
    /^(0|[1-9]\d{0,2})$/.test(part) && Number(part) <= 255,
  )
}

function DeviceForm({ api, onCancel, onSuccess }: DeviceFormProps) {
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)

  useEffect(() => () => request.current?.abort(), [])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const name = String(form.get('name') ?? '').trim()
    const deviceType = form.get('device_type')
    const ipAddress = String(form.get('ip_address') ?? '').trim()
    const status = form.get('status')
    const deviceId = String(form.get('device_id') ?? '').trim()

    if (!name) {
      setError('Enter a device name.')
      return
    }
    if (deviceType !== 'router' && deviceType !== 'switch' && deviceType !== 'server') {
      setError('Select a device type.')
      return
    }
    if (!validIPv4(ipAddress)) {
      setError('Enter a valid IPv4 address, such as 192.0.2.1.')
      return
    }
    if (status !== 'online' && status !== 'offline') {
      setError('Select a valid status.')
      return
    }

    const device: DeviceCreate = {
      name, device_type: deviceType, ip_address: ipAddress, status,
      ...(deviceId ? { device_id: deviceId } : {}),
    }
    setError('')
    setSubmitting(true)
    const controller = new AbortController()
    request.current = controller
    try {
      await registerDevice(api, device, controller.signal)
      if (!controller.signal.aborted) onSuccess()
    } catch (reason: unknown) {
      if (!controller.signal.aborted) {
        setError(reason instanceof Error ? reason.message : 'Unable to register the device.')
        setSubmitting(false)
      }
    }
  }

  return (
    <section className="registration" aria-labelledby="registration-heading">
      <h2 id="registration-heading">Add device</h2>
      <p>Enter the device details below. Fields marked * are required.</p>
      <form onSubmit={handleSubmit} noValidate aria-busy={submitting}>
        {error && <p className="form-error" role="alert">{error}</p>}
        <fieldset disabled={submitting}>
          <div className="form-grid">
            <label>
              Device name *
              <input name="name" required autoComplete="off" />
            </label>
            <label>
              Device type *
              <select name="device_type" required defaultValue="">
                <option value="" disabled>Select a type</option>
                <option value="router">Router</option>
                <option value="switch">Switch</option>
                <option value="server">Server</option>
              </select>
            </label>
            <label>
              IPv4 address *
              <input name="ip_address" required inputMode="decimal" placeholder="192.0.2.1" autoComplete="off" />
            </label>
            <label>
              Status
              <select name="status" defaultValue="online">
                <option value="online">Online</option>
                <option value="offline">Offline</option>
              </select>
            </label>
            <label>
              Device ID (optional)
              <input name="device_id" autoComplete="off" aria-describedby="device-id-help" />
              <span id="device-id-help">Leave blank to generate an ID.</span>
            </label>
          </div>
          <div className="form-actions">
            <button type="submit" className="primary-button">Add device</button>
            <button type="button" className="secondary-button" onClick={onCancel}>Cancel</button>
          </div>
        </fieldset>
        {submitting && <p className="form-progress" role="status">Adding device...</p>}
      </form>
    </section>
  )
}

export default DeviceForm
