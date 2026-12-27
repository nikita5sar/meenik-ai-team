# Prruvi - Deployment Guide (Netlify & GitHub Pages)

Prruvi is engineered as a single-file, zero-dependency PWA (`index.html`) requiring zero server or database costs. You can publish this live in under 60 seconds.

## Option 1: Instant Netlify Deploy (Recommended for Founder Live Push)
1. Save the generated HTML content into a file named `index.html`.
2. Go to [Netlify Drop](https://drop.netlify.com/).
3. Drag and drop the folder containing your `index.html`.
4. Your site is instantly live with an HTTPS URL (`https://random-name.netlify.app`). Rename the site slug to `prruvi` in Netlify settings.

## Option 2: GitHub Pages
1. Create a public GitHub repository named `prruvi`.
2. Upload `index.html` to the repository root.
3. Go to **Settings > Pages**, select `main` branch / `root`, and click Save.
4. Your app will be live at `https://yourusername.github.io/prruvi`.

## PWA Installation
- Clients and agency staff can open the URL on mobile Safari or Chrome and select **"Add to Home Screen"** for an app-like standalone proofing experience.