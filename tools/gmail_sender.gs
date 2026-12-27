// Sends Healix emails from your own Gmail account, for hosts that block SMTP.
// Google Apps Script: put the output of "python mailer.py" in KEY_HASH, then Deploy > New deployment > Web app,
// Execute as: Me, Who has access: Anyone. The address is public, so nothing is sent without the server's key.
// Only the hash of that key is here, and the key cannot be worked out from it.

const KEY_HASH = ''

function doPost(e) {
  try {
    const m = JSON.parse(e.postData.contents)
    if (KEY_HASH.length !== 64 || sha256(String(m.secret)) !== KEY_HASH) return answer(false)
    MailApp.sendEmail({ to: m.to, subject: m.subject, body: m.text, htmlBody: m.html, name: 'Healix' })
    return answer(true)
  } catch (error) {
    return answer(false)
  }
}

function sha256(text) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, text)
    .map((b) => ('0' + (b & 255).toString(16)).slice(-2)).join('')
}

// Run this once in the editor: Google asks for permission to send, and shows how many emails are left today.
function authorize() {
  console.log(MailApp.getRemainingDailyQuota())
}

function answer(ok) {
  return ContentService.createTextOutput(JSON.stringify({ ok })).setMimeType(ContentService.MimeType.JSON)
}
