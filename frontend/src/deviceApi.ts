import { ApiError } from './api'
import type { ApiClient } from './api'

export interface Device {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
}

export interface DeviceCreate {
  name: string
  device_type: Device['device_type']
  ip_address: string
  status: Device['status']
  device_id?: string
}

export interface DeviceFilters {
  search: string
  status: '' | Device['status']
  deviceType: '' | Device['device_type']
}

export interface DeviceAnalytics {
  total_devices: number
  online_count: number
  offline_count: number
  counts_by_device_type: { device_type: string | null; count: number }[]
  counts_by_status: { status: string | null; count: number }[]
  counts_by_type_and_status: {
    device_type: string | null
    online_count: number
    offline_count: number
  }[]
  total_alerts: number
  alerts_per_device: DeviceAlertCount[]
  repeated_alert_devices: DeviceAlertCount[]
  latest_alerts: {
    id: string
    device_id: string
    message: string
    severity: string
    timestamp: string
  }[]
}

interface DeviceAlertCount {
  device_id: string
  name: string
  alert_count: number
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function isNullableString(value: unknown): value is string | null {
  return typeof value === 'string' || value === null
}

function isAlertCount(value: unknown): value is DeviceAlertCount {
  return isRecord(value) && typeof value.device_id === 'string' &&
    typeof value.name === 'string' && isCount(value.alert_count)
}

function isAnalytics(value: unknown): value is DeviceAnalytics {
  return isRecord(value) &&
    isCount(value.total_devices) && isCount(value.online_count) &&
    isCount(value.offline_count) && isCount(value.total_alerts) &&
    Array.isArray(value.counts_by_device_type) &&
    value.counts_by_device_type.every((item: unknown) =>
      isRecord(item) && isNullableString(item.device_type) && isCount(item.count)) &&
    Array.isArray(value.counts_by_status) &&
    value.counts_by_status.every((item: unknown) =>
      isRecord(item) && isNullableString(item.status) && isCount(item.count)) &&
    Array.isArray(value.counts_by_type_and_status) &&
    value.counts_by_type_and_status.every((item: unknown) =>
      isRecord(item) && isNullableString(item.device_type) &&
      isCount(item.online_count) && isCount(item.offline_count)) &&
    Array.isArray(value.alerts_per_device) && value.alerts_per_device.every(isAlertCount) &&
    Array.isArray(value.repeated_alert_devices) && value.repeated_alert_devices.every(isAlertCount) &&
    Array.isArray(value.latest_alerts) && value.latest_alerts.every((item: unknown) =>
      isRecord(item) && typeof item.id === 'string' && typeof item.device_id === 'string' &&
      typeof item.message === 'string' && typeof item.severity === 'string' &&
      typeof item.timestamp === 'string' && !Number.isNaN(Date.parse(item.timestamp)))
}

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

export async function listDevices(api: ApiClient, signal: AbortSignal, filters?: DeviceFilters): Promise<Device[]> {
  const params = new URLSearchParams()
  if (filters?.search) params.set('search', filters.search)
  if (filters?.status) params.set('status', filters.status)
  if (filters?.deviceType) params.set('device_type', filters.deviceType)
  const query = params.toString()
  const response = await api.request(`/devices${query ? `?${query}` : ''}`, { signal })
  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isDevice)) {
    throw new Error('The API returned an invalid device list.')
  }
  return data
}

export async function getDeviceAnalytics(api: ApiClient, signal: AbortSignal): Promise<DeviceAnalytics> {
  const response = await api.request('/analytics/devices', { signal })
  const data: unknown = await response.json()
  if (!isAnalytics(data)) throw new Error('The API returned invalid analytics data.')
  return data
}

export async function registerDevice(api: ApiClient, device: DeviceCreate, signal: AbortSignal): Promise<void> {
  try {
    await api.request('/devices', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(device),
      signal,
    })
  } catch (error: unknown) {
    if (error instanceof ApiError && error.status === 0) {
      throw new Error('Unable to confirm registration due to a network error. Check the inventory before retrying; the device may have been registered.')
    }
    throw error
  }
}

export async function updateDeviceStatus(
  api: ApiClient, device: Device, signal: AbortSignal,
): Promise<void> {
  try {
    await api.request(`/devices/${encodeURIComponent(device.device_id)}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: device.status === 'online' ? 'offline' : 'online' }),
      signal,
    })
  } catch (error: unknown) {
    if (error instanceof ApiError && error.status === 0) {
      throw new Error('Unable to confirm the status update. Check the inventory before retrying; the status may have changed.')
    }
    throw error
  }
}
