// Sends Healix emails from your own Gmail account, for hosts that block SMTP.
// Google Apps Script: Project Settings > Script Properties > SECRET (the same value as GMAIL_SCRIPT_SECRET),
// then Deploy > New deployment > Web app, Execute as: Me, Who has access: Anyone.
// The address is public, so nothing is sent without the secret. Never write the secret in this file.

function doPost(e) {
  try {
    const secret = PropertiesService.getScriptProperties().getProperty('SECRET') || ''
    const m = JSON.parse(e.postData.contents)
    if (secret.length < 32 || m.secret !== secret) return answer(false)
    MailApp.sendEmail({ to: m.to, subject: m.subject, body: m.text, htmlBody: m.html, name: 'Healix' })
    return answer(true)
  } catch (error) {
    return answer(false)
  }
}

// Run this once in the editor: Google asks for permission to send, and shows how many emails are left today.
function authorize() {
  console.log(MailApp.getRemainingDailyQuota())
}

function answer(ok) {
  return ContentService.createTextOutput(JSON.stringify({ ok })).setMimeType(ContentService.MimeType.JSON)
}
