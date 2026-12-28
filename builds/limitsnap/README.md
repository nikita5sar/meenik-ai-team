# LimitSnap Deployment & Publishing Guide

LimitSnap is built as a single-file, zero-cost Progressive Web App (PWA) with client-side storage and instant deployment capability.

## 1. Instant Netlify Deployment (Recommended for live URL in <60 seconds)
1. Save the HTML code above as `index.html` in a local folder.
2. Go to [Netlify Drop](https://drop.netlify.com/).
3. Drag and drop the folder containing `index.html` onto the drop zone.
4. Netlify will instantly generate a secure live HTTPS URL (e.g. `https://limitsnap.netlify.app`).
5. Share the live URL immediately with machinists and quality inspectors in `r/Machinists` and CNC LinkedIn groups.

## 2. GitHub Pages Deployment (Zero-Cost Permanent Hosting)
1. Create a new public repository on GitHub named `limitsnap`.
2. Upload `index.html` to the repository root.
3. Go to repository **Settings** -> **Pages**.
4. Set Branch to `main` (or `master`) and folder to `/ (root)`.
5. Click Save. Your app will be live at `https://yourusername.github.io/limitsnap/`.

## 3. PWA Installation on Android & iOS
- **Android (Chrome):** Open the live URL, tap the browser menu (three dots), and select **"Install app"** or **"Add to Home Screen"**.
- **iOS (Safari):** Open the live URL, tap the **Share** button at the bottom, and select **"Add to Home Screen"**.