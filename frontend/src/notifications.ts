import { ApiError, api } from './api'

// Two kinds of notification: those the server pushes to this device, also while Healix is closed, and those an
// open page shows by itself.

export type PushState = 'on' | 'off' | 'blocked' | 'iphone' | 'insecure' | 'unsupported'

// Whose reminders this browser receives, so that they stop when somebody else signs in here.
const OWNER = 'healix-push'

const possible = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
const onIPhone = () =>
  /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)
const onHomeScreen = () => window.matchMedia('(display-mode: standalone)').matches

async function current(): Promise<PushSubscription | null> {
  if (!possible()) return null
  const registration = await navigator.serviceWorker.getRegistration()
  return (await registration?.pushManager.getSubscription()) ?? null
}

const encode = (key: ArrayBuffer | null) =>
  btoa(String.fromCharCode(...new Uint8Array(key ?? new ArrayBuffer(0)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')

async function connect(userId: number): Promise<void> {
  await navigator.serviceWorker.register('/sw.js')
  const registration = await navigator.serviceWorker.ready
  const { key } = await api.pushKey()
  let subscription = await registration.pushManager.getSubscription()
  if (subscription && encode(subscription.options.applicationServerKey) !== key) {
    await subscription.unsubscribe() // made for an earlier key of the server
    subscription = null
  }
  subscription ??= await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }).catch(() => {
    throw new ApiError('This browser could not reach its notification service. Try again, or use another browser.', 0)
  })
  const { endpoint, keys } = subscription.toJSON()
  await api.pushSubscribe({ endpoint, keys })
  localStorage.setItem(OWNER, String(userId))
}

export async function pushState(): Promise<PushState> {
  if (!window.isSecureContext) return 'insecure'
  if (!possible()) return onIPhone() && !onHomeScreen() ? 'iphone' : 'unsupported'
  if (Notification.permission === 'denied') return 'blocked'
  return Notification.permission === 'granted' && localStorage.getItem(OWNER) && (await current()) ? 'on' : 'off'
}

export async function turnOnPush(userId: number): Promise<PushState> {
  // Safari allows this question only directly after a tap, so nothing may come before it.
  if ((await Notification.requestPermission()) === 'granted') await connect(userId)
  return pushState()
}

export async function turnOffPush(): Promise<void> {
  const subscription = await current()
  localStorage.removeItem(OWNER)
  if (!subscription) return
  await api.pushUnsubscribe(subscription.endpoint).catch(() => undefined)
  await subscription.unsubscribe()
}

/** On every visit: connects again after a password change or a new server key, but never for another person. */
export async function syncPush(userId: number): Promise<void> {
  const owner = localStorage.getItem(OWNER)
  if (!owner || !possible() || Notification.permission !== 'granted') return
  if (owner === String(userId)) return connect(userId)
  localStorage.removeItem(OWNER)
  await (await current())?.unsubscribe()
}

export async function showSystemNotification(title: string, body: string, tag: string) {
  const options: NotificationOptions = { body, tag }

  if ('serviceWorker' in navigator) {
    const registration = await navigator.serviceWorker.getRegistration()
    if (registration) {
      try {
        await registration.showNotification(title, options)
        return
      } catch (error) {
        console.error('Could not show a service-worker notification; using the browser notification API.', error)
      }
    }
  }

  const notification = new Notification(title, options)
  notification.onclick = () => {
    window.focus()
    notification.close()
  }
}
