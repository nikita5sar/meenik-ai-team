# StayPing - Deployment Guide

StayPing is a zero-cost single-file PWA built with Tailwind CSS and Web Speech API.

## Deploy to GitHub Pages (Free)
1. Create a new public repository on GitHub named `stayping`.
2. Upload `index.html` directly into the repository root.
3. Go to **Settings > Pages**.
4. Set Branch to `main` / `root` and click Save.
5. Your live app will be available instantly at `https://<your-username>.github.io/stayping/`.

## Optional Google Sheets Backend Setup
1. Create a Google Sheet with columns: `id`, `room`, `issue`, `urgency`, `status`, `timestamp`.
2. Go to **Extensions > Apps Script** and paste the following zero-cost webhook:
```javascript
function doPost(e) {
  var sheet = SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  var data = JSON.parse(e.postData.contents);
  sheet.appendRow([data.id, data.room, data.issue, data.urgency, data.status, data.timestamp]);
  return ContentService.createTextOutput(JSON.stringify({'status':'success'})).setMimeType(ContentService.MimeType.JSON);
}
```
3. Click **Deploy > New Deployment**, select type **Web App**, set Execute as **Me** and Who has access **Anyone**.
4. Copy the Web App URL and paste it into the StayPing Settings modal inside the app.