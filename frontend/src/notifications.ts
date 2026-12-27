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
