// Shows the reminders that the server pushes, also while no page of Healix is open. It stores nothing.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

self.addEventListener('push', (event) => {
  let message = {}
  try {
    message = event.data.json()
  } catch {
    // Browsers expect a notification for every push, so the general one below is shown.
  }
  event.waitUntil(
    self.registration.showNotification(message.title || 'Healix', {
      body: message.body || '',
      tag: message.tag, // a second message about the same dose replaces the first
      renotify: Boolean(message.tag),
      requireInteraction: true,
      icon: '/icon-192.png',
      badge: '/badge.png',
      dir: 'auto',
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      const app = clients.find((client) => 'focus' in client)
      return app ? app.focus() : self.clients.openWindow('/patient')
    }),
  )
})
